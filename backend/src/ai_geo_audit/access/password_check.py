"""Сверка пароля вошедшего — одна у смены пароля (Ч1.9б) и у подтверждения перед правкой ключа
(Ч1.12б): окно попыток учётки, счёт неудач подряд и тревога сотой у них общие, иначе второй
маршрут дал бы лишние попытки подбора.

Порядок: место в окне учётки и в окне адреса (общем со входом) — `TooManyAttempts`; без Redis —
`LoginUnavailable`, пароль не сверялся, записи нет; одна сверка в рабочем потоке. Неверный, разовый
после срока, отключена, закрыта до сброса — `WrongPasswordError`: своей сессией одной транзакцией
неудачи подряд + 1 той же командой, что у входа (`login.add_failure`), запись неудачи с причиной,
без значений; после этого неудач 100 и больше — счётчик сеансов + 1 там же, пропуска учётки
гаснут: неудачи пришли по пропуску, чей держатель пароля не знает. Сотая — тревога «100 неудач
подряд» после фиксации.

`Purpose` — чья сверка: слова лога и тревоги и действие журнала. Подтверждение отдаёт сверенный
хеш: правку пускает `hold` — под её замком строка учётки читается заново, и учётка, которую за это
время сбросили, отключили, закрыли или лишили права, ключа не меняет.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Final

import redis.asyncio as aredis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.access import attempts, journal, login, passwords
from ai_geo_audit.access.models import JournalAction, User
from ai_geo_audit.access.refusals import LoginUnavailable, SignedOutError, TooManyAttempts
from ai_geo_audit.access.rights import Right, require
from ai_geo_audit.config import sign_in
from ai_geo_audit.config.login import LoginSettings
from ai_geo_audit.storage import session_scope

#: Код отказа договора (`errors[].type`): пароль вошедшего не принят.
WRONG: Final = "password_wrong"
SIGNED_OUT: Final = "Нужен вход — войдите заново"

_log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Purpose:
    """Чья сверка: слово строк лога и тревоги, что закрыто без Redis, действие неудачи."""

    word: str
    closed: str
    failed: JournalAction


CHANGE: Final = Purpose("смена пароля", "смена закрыта", JournalAction.password_change_failed)
CONFIRM: Final = Purpose(
    "подтверждение паролем", "правка закрыта", JournalAction.password_confirm_failed
)


class WrongPasswordError(ValueError):
    """Пароль вошедшего не принят; причина — только в записи журнала."""


async def account_of(engine: AsyncEngine, user_id: int) -> User:
    """Строка учётки вошедшего — короткой транзакцией чтения; нет её — `SignedOutError`."""
    async with session_scope(engine) as session:
        user = await session.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise SignedOutError(SIGNED_OUT)
    return user


async def check(
    engine: AsyncEngine,
    client: aredis.Redis,
    user: User,
    password: str,
    address: str,
    *,
    purpose: Purpose,
    now: datetime,
    limits: LoginSettings = sign_in,
) -> None:
    """Место в окнах и одна сверка пароля учётки `user`. Отказы — `TooManyAttempts`,
    `LoginUnavailable`, `WrongPasswordError`; окна удача не снимает — это шаг вызывающего."""
    place = login.shown_address(address)
    await _take_place(client, user.id, address, place, purpose, limits)
    right = await passwords.verify_password_async(password, user.password_hash, user_id=user.id)
    reason = login.reason_of(user, right=right, now=now)
    if reason is not None:
        await _count_refusal(engine, user.id, reason, purpose=purpose, now=now, address=place)
        raise WrongPasswordError(f"{purpose.word}: пароль не принят")


async def confirm(
    engine: AsyncEngine,
    client: aredis.Redis,
    user_id: int,
    password: str,
    address: str,
    *,
    now: datetime,
    limits: LoginSettings = sign_in,
) -> str:
    """Подтверждение паролем перед правкой: сверенный хеш — для `hold`. Удача снимает окно учётки;
    неудачи подряд остаются: их снимает вход. Отказы — `check` и `SignedOutError`."""
    user = await account_of(engine, user_id)
    await check(engine, client, user, password, address, purpose=CONFIRM, now=now, limits=limits)
    await forget(client, user_id, CONFIRM)
    return user.password_hash


async def hold(session: AsyncSession, user_id: int, verified: str, right: Right) -> None:
    """Допуск правки под её замком: строка учётки — из базы, а не из карты сессии, под
    `FOR NO KEY UPDATE` до конца транзакции. Хеш не сверенный, отключена или закрыта до сброса —
    `SignedOutError`, права больше нет — `NoRightError`."""
    query = (
        select(User)
        .where(User.id == user_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    user = await session.scalar(query)
    if user is None or user.password_hash != verified or user.failed_in_row >= login.LOCK_AFTER:
        raise SignedOutError(SIGNED_OUT)
    require(user.actor(), right)


async def forget(client: aredis.Redis, user_id: int, purpose: Purpose) -> None:
    """Снять окно учётки после удачи; Redis не ответил — удача прежняя, строка лога."""
    try:
        await attempts.forget_email(client, attempts.change_key(user_id))
    except LoginUnavailable:
        _log.warning("%s: Redis не ответил на снятии окна учётки — окно сойдёт само", purpose.word)


async def _take_place(
    client: aredis.Redis,
    user_id: int,
    address: str,
    place: str,
    purpose: Purpose,
    limits: LoginSettings,
) -> None:
    """Место в окнах учётки и адреса — до сверки; отказ — строка лога и то же исключение."""
    try:
        await attempts.take_place(
            client,
            attempts.change_key(user_id),
            attempts.address_key(address),
            limit=limits.attempts_limit,
            window=limits.window_seconds,
        )
    except TooManyAttempts as full:
        _log.warning(
            "%s: предел попыток — учётка %d, адрес %s, пауза %d с",
            purpose.word,
            user_id,
            place,
            full.pause,
        )
        raise
    except LoginUnavailable:
        _log.error("%s: Redis не ответил — %s, пароль не сверялся", purpose.word, purpose.closed)
        raise


async def _count_refusal(
    engine: AsyncEngine,
    user_id: int,
    reason: str,
    *,
    purpose: Purpose,
    now: datetime,
    address: str,
) -> None:
    """Неудача сверки: своей сессией неудачи подряд + 1, при 100 и больше — счётчик сеансов + 1,
    запись с причиной; фиксация — до отказа, сотая — тревога."""
    mark = journal.account(user_id)
    async with session_scope(engine) as session:
        failed = await login.add_failure(session, user_id)
        if failed is not None and failed >= login.LOCK_AFTER:
            await session.execute(
                update(User)
                .where(User.id == user_id)
                .values(session_epoch=User.session_epoch + 1)
                .execution_options(synchronize_session=False)
            )
        await journal.write(
            session,
            at=now,
            author=mark,
            action=purpose.failed,
            subject=mark,
            details={"address": address, "reason": reason},
        )
    if failed == login.LOCK_AFTER:
        line = f"Неудач подряд, последняя — {purpose.word}: {login.LOCK_AFTER}"
        await login.alert_locked(user_id, line)
