"""Вход ядром (Ч1.8б): почта и пароль — учётка и признак «сменить пароль».

Порядок: место в окнах попыток почты и адреса — до сверки (`access/attempts.py`); учётка по почте
правила ядра; одна сверка хеша на любой исход — у незнакомой почты с подставным хешем тех же
параметров; причина отказа — только в записи «неудачный вход», наружу одни слова (`LoginRefused`).
Хеш и подставной хеш считает рабочий поток. Подставной хеш готовится до поиска учётки, при первом
входе процесса любой почтой: первый запрос незнакомой почты не стоит двух хешей.

Неудача — своей сессией: неудачи подряд `+ 1 … RETURNING` и запись без автора фиксируются до
исключения отказа; сотая неудача подряд закрывает учётку до `user-reset` и ставит тревогу; неудача
идёт в счёт всплеска, его переход порога — тревога «отказы входа». Удача — одним `UPDATE` по
сверенному хешу: последний вход, неудачи подряд — 0, перехеш старых параметров; учётку успели
сбросить, отключить или закрыть — путь неудачи. Окно своей почты удача снимает последним шагом.

Тревоги ставятся из рабочего потока: `queue_alert` синхронная и из цикла событий не ставит.
Счёт неудач подряд и тревога сотой — `add_failure` и `alert_locked`: их же зовёт смена пароля
(Ч1.9б), счёт у входа и смены один.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import secrets
from datetime import datetime
from typing import NamedTuple

import redis.asyncio as aredis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit import alerts
from ai_geo_audit.access import attempts, journal, passwords
from ai_geo_audit.access.accounts import BadEmail, normalize_email
from ai_geo_audit.access.models import JournalAction, User
from ai_geo_audit.access.refusals import LoginRefused, LoginUnavailable, TooManyAttempts
from ai_geo_audit.config import sign_in
from ai_geo_audit.config.login import LoginSettings
from ai_geo_audit.storage import session_scope

#: Почта и адрес не по правилу — в записи и в логе этими словами, набранного текста нет.
NOT_EMAIL, NOT_ADDRESS = "‹не почта›", "‹не адрес›"
#: Столько неудач подряд закрывают учётку до `user-reset`; на этой — тревога.
LOCK_AFTER = 100
#: Причины отказа — только в записи «неудачный вход».
WRONG, UNKNOWN, DISABLED = "неверный пароль", "нет учётки", "отключена"
EXPIRED, LOCKED = "разовый пароль истёк", "закрыта до сброса"
CHANGED = "учётку изменили во время сверки"
#: «Что делать» тревог входа.
_TODO_LOCKED = "закрыта до сброса: не вы — узнайте, кто подбирает пароль; открыть — user-reset"
_TODO_BURST = "узнайте, кто подбирает пароли; предел попыток держит окно, вход идёт"

_log = logging.getLogger(__name__)


class _Try(NamedTuple):
    """Попытка для записи «неудачный вход»: время, почта и адрес словами записи."""

    now: datetime
    email: str
    address: str


#: Подставной хеш — раз на процесс, при первой нужде, а не при импорте.
_dummy: list[str] = []


async def login(
    engine: AsyncEngine,
    client: aredis.Redis,
    email: str,
    password: str,
    address: str,
    *,
    now: datetime,
    limits: LoginSettings = sign_in,
) -> User:
    """Вход: учётка с признаком `must_change_password`. Отказ — `LoginRefused` на любую причину,
    `TooManyAttempts` — окно переполнено, `LoginUnavailable` — Redis не ответил; пароль в двух
    последних не сверялся."""
    shown, place = _shown_email(email), shown_address(address)
    try:
        await attempts.take_place(
            client,
            attempts.email_key(email),
            attempts.address_key(address),
            limit=limits.attempts_limit,
            window=limits.window_seconds,
        )
    except TooManyAttempts as full:
        _log.warning(
            "вход: предел попыток — почта %s, адрес %s, пауза %d с", shown, place, full.pause
        )
        raise
    except LoginUnavailable:
        _log.error("вход: Redis не ответил — вход закрыт, пароль не сверялся")
        raise
    dummy = await _dummy_hash()
    user = await _account(engine, shown)
    if user is None:
        await passwords.verify_password_async(password, dummy)
        raise await _refuse(engine, client, limits, _Try(now, shown, place), None, UNKNOWN)
    verified = user.password_hash
    right = await passwords.verify_password_async(password, verified, user_id=user.id)
    reason = reason_of(user, right=right, now=now)
    if reason is None:
        renewed = (
            await passwords.hash_password_async(password)
            if passwords.needs_rehash(verified)
            else None
        )
        entered = await _enter(engine, user, verified, renewed, now=now, address=place)
        if entered is not None:
            await _forget(client, email)
            return entered
        reason = CHANGED
    raise await _refuse(engine, client, limits, _Try(now, shown, place), user.id, reason)


def _shown_email(email: str) -> str:
    """Почта для записи и лога: по правилу ядра — она, иначе «‹не почта›»."""
    try:
        return normalize_email(email)
    except BadEmail:
        return NOT_EMAIL


def shown_address(address: str) -> str:
    """Адрес для записи и лога: разобранный — он, иначе «‹не адрес›»."""
    try:
        return str(ipaddress.ip_address(address))
    except ValueError:
        return NOT_ADDRESS


async def _account(engine: AsyncEngine, email: str) -> User | None:
    """Учётка по почте правила ядра; «‹не почта›» учётки не находит."""
    if email == NOT_EMAIL:
        return None
    async with session_scope(engine) as session:
        return await session.scalar(select(User).where(User.email == email))


async def _dummy_hash() -> str:
    """Подставной хеш тех же параметров, что у учёток: сверка с ним — той же цены."""
    if not _dummy:
        _dummy.append(await passwords.hash_password_async(secrets.token_urlsafe(32)))
    return _dummy[0]


def reason_of(user: User, *, right: bool, now: datetime) -> str | None:
    """Причина отказа после сверки — или `None`, вход можно: срок разового пароля проверен не до
    хеша. Её же берёт смена пароля (Ч1.9б): разовый после срока — не пароль."""
    if user.failed_in_row >= LOCK_AFTER:
        return LOCKED
    if not right:
        return WRONG
    if not user.is_active:
        return DISABLED
    if user.must_change_password and user.otp_expires_at is not None and user.otp_expires_at <= now:
        return EXPIRED
    return None


async def _enter(
    engine: AsyncEngine,
    user: User,
    verified: str,
    renewed: str | None,
    *,
    now: datetime,
    address: str,
) -> User | None:
    """Удача одним `UPDATE` по сверенному хешу и запись «вход» — одной фиксацией. Учётку успели
    сбросить, отключить или закрыть — `None`: строк ноль, записи нет."""
    values: dict[str, object] = {"last_login_at": now, "failed_in_row": 0}
    if renewed is not None:
        values["password_hash"] = renewed
    query = (
        update(User)
        .where(
            User.id == user.id,
            User.password_hash == verified,
            User.is_active.is_(True),
            User.failed_in_row < LOCK_AFTER,
        )
        .values(values)
        .returning(User)
        .execution_options(synchronize_session=False)
    )
    async with session_scope(engine) as session:
        entered = await session.scalar(query)
        if entered is None:
            return None
        await journal.write(
            session,
            at=now,
            author=journal.account(entered.id),
            action=JournalAction.login,
            subject=journal.account(entered.id),
            details={"address": address},
        )
    return entered


async def _forget(client: aredis.Redis, email: str) -> None:
    """Снять окно своей почты после фиксации входа; Redis не ответил — вход удачен, строка лога."""
    try:
        await attempts.forget_email(client, attempts.email_key(email))
    except LoginUnavailable:
        _log.warning("вход: Redis не ответил на снятии окна почты — окно попыток сойдёт само")


async def _refuse(
    engine: AsyncEngine,
    client: aredis.Redis,
    limits: LoginSettings,
    attempt: _Try,
    user_id: int | None,
    reason: str,
) -> LoginRefused:
    """Неудача: своей сессией неудачи подряд и запись без автора, фиксация — до отказа; сотая
    подряд и переход всплеска — тревоги; итог — отказ `LoginRefused`, его бросает вызывающий."""
    subject = None if user_id is None else journal.account(user_id)
    async with session_scope(engine) as session:
        failed = None if user_id is None else await add_failure(session, user_id)
        await journal.write(
            session,
            at=attempt.now,
            author=None,
            action=JournalAction.login_failed,
            subject=subject,
            details={"email": attempt.email, "address": attempt.address, "reason": reason},
        )
    if user_id is not None and failed == LOCK_AFTER:
        await alert_locked(user_id, f"Неудач входа подряд: {LOCK_AFTER}")
    await _burst(client, limits)
    return LoginRefused()


async def add_failure(session: AsyncSession, user_id: int) -> int | None:
    """+ 1 к неудачам подряд учётки одной командой `UPDATE … RETURNING` в сессии вызывающего: число
    после; строки нет — `None`. Ею считают вход и смена пароля (Ч1.9б)."""
    return await session.scalar(
        update(User)
        .where(User.id == user_id)
        .values(failed_in_row=User.failed_in_row + 1)
        .returning(User.failed_in_row)
    )


async def alert_locked(user_id: int, line: str) -> None:
    """Тревога «100 неудач подряд» об учётке из рабочего потока; `line` — строка счёта: вход и
    смена пароля называют, чья неудача сотая."""
    lines = [f"Учётка: {journal.account(user_id)}", line]
    await asyncio.to_thread(
        alerts.queue_alert, "ВНИМАНИЕ", "100 неудач подряд", lines, _TODO_LOCKED
    )


async def _burst(client: aredis.Redis, limits: LoginSettings) -> None:
    """Неудача — в счёт всплеска; переход порога без метки тишины — тревога «отказы входа». Redis
    не ответил — строка ERROR, неудача не посчитана, отказ тот же."""
    threshold, window = limits.burst_threshold, limits.burst_window_seconds
    try:
        rising = await attempts.count_failure(client, threshold=threshold, window=window)
    except LoginUnavailable:
        _log.error("вход: Redis не ответил на счёте всплеска — неудача не посчитана")
        return
    if rising:
        lines = [f"Окно: {window} с", f"Неудач входа за окно: больше {threshold}"]
        await asyncio.to_thread(alerts.queue_alert, "ВНИМАНИЕ", "отказы входа", lines, _TODO_BURST)
