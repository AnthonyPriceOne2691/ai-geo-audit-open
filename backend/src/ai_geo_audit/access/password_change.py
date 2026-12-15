"""Смена своего и разового пароля (Ч1.9б): текущий пароль, правило нового, окно попыток, одна
сверка в потоке, запись журнала.

Шаги — от дешёвого к дорогому, каждый следующий — только после прежнего:

1. строка учётки вошедшего — короткой транзакцией чтения;
2. новый совпал с текущим после `normalize`, как у хеша, — отказ `password_same`: оба значения
   прислал сам запрос, отказ о настоящем пароле ничего не говорит;
3. правило нового пароля Ч1.7б со словом учётки — отказ по его причине. До сих пор мест в окнах
   не взято и записи нет;
4. место в окне учётки (своё у смены) и в окне адреса (общем со входом) — `TooManyAttempts`; без
   Redis — `LoginUnavailable`: пароль не сверялся, хеш прежний, записи нет;
5. одна сверка текущего пароля в рабочем потоке. Неверный, разовый после срока, отключена, закрыта
   до сброса — отказ `password_wrong`: своей сессией одной транзакцией неудачи подряд + 1 той же
   командой, что у входа (`login.add_failure`), запись «неудачная смена пароля» с причиной, без
   значений; после этого неудач 100 и больше — счётчик сеансов + 1 там же, пропуска учётки гаснут:
   неудачи пришли по пропуску, чей держатель пароля не знает. Сотая — тревога «100 неудач подряд»
   после фиксации;
6. удача — одной транзакцией `UPDATE … WHERE id AND password_hash = сверенный` (и учётка активна и
   не закрыта): новый хеш, «сменить пароль» и срок разового сняты, неудачи подряд — 0, запись
   «смена пароля». Строки нет — тот же отказ, запись с причиной: «пароль уже сменён» (вторая смена
   разом) или «учётку изменили во время сверки»; в счёт неудач не идёт — текущий пароль был верен;
7. после фиксации — окно учётки снято; новый пропуск по строке из `RETURNING` выдаёт маршрут:
   смена — новый вход. Прежние пропуска гаснут сменой хеша (Ч1.7в A152).
"""

from __future__ import annotations

import logging
from datetime import datetime

import redis.asyncio as aredis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_geo_audit.access import attempts, journal, login, passwords
from ai_geo_audit.access.models import JournalAction, User
from ai_geo_audit.access.password_rule import WeakPasswordError, check_new_password
from ai_geo_audit.access.refusals import LoginUnavailable, SignedOutError, TooManyAttempts
from ai_geo_audit.config import sign_in
from ai_geo_audit.config.login import LoginSettings
from ai_geo_audit.storage import session_scope

#: Поля тела смены и коды отказов договора (`errors[].type`).
CURRENT, NEW = "current", "new"
WRONG, SAME = "password_wrong", "password_same"
#: Причины записи «неудачная смена пароля» сверх причин входа.
ALREADY = "пароль уже сменён"
#: Строка счёта в тревоге «100 неудач подряд», если сотая — у смены.
_LOCKED_LINE = f"Неудач подряд, последняя — смена пароля: {login.LOCK_AFTER}"

_log = logging.getLogger(__name__)


class ChangeRefusedError(ValueError):
    """Отказ смены по полю тела: `field` — `current` или `new`, `code` — код договора; паролей в
    тексте нет."""

    def __init__(self, field: str, code: str) -> None:
        super().__init__(f"смена пароля: {field} — {code}")
        self.field = field
        self.code = code


async def change_password(
    engine: AsyncEngine,
    client: aredis.Redis,
    user_id: int,
    current: str,
    new: str,
    address: str,
    *,
    now: datetime,
    limits: LoginSettings = sign_in,
) -> User:
    """Смена пароля учётки `user_id`: строка после смены. Отказы — `ChangeRefusedError`,
    `TooManyAttempts`, `LoginUnavailable`; строки учётки нет — `SignedOutError`."""
    user = await _account(engine, user_id)
    if user is None:
        raise SignedOutError("Нужен вход — войдите заново")
    if passwords.normalize(new) == passwords.normalize(current):
        raise ChangeRefusedError(NEW, SAME)
    try:
        check_new_password(new, context=(user.email.partition("@")[0],))
    except WeakPasswordError as weak:
        raise ChangeRefusedError(NEW, f"password_{weak.reason}") from None
    place = login.shown_address(address)
    await _take_place(client, user_id, address, place, limits)
    verified = user.password_hash
    right = await passwords.verify_password_async(current, verified, user_id=user_id)
    reason = login.reason_of(user, right=right, now=now)
    if reason is not None:
        raise await _refuse(engine, user_id, reason, now=now, address=place)
    renewed = await passwords.hash_password_async(new)
    changed = await _change(engine, user_id, verified, renewed, now=now, address=place)
    if changed is None:
        raise ChangeRefusedError(CURRENT, WRONG)
    await _forget(client, user_id)
    return changed


async def _account(engine: AsyncEngine, user_id: int) -> User | None:
    """Строка учётки вошедшего — короткой транзакцией чтения."""
    async with session_scope(engine) as session:
        return await session.scalar(select(User).where(User.id == user_id))


async def _take_place(
    client: aredis.Redis, user_id: int, address: str, place: str, limits: LoginSettings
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
            "смена пароля: предел попыток — учётка %d, адрес %s, пауза %d с",
            user_id,
            place,
            full.pause,
        )
        raise
    except LoginUnavailable:
        _log.error("смена пароля: Redis не ответил — смена закрыта, пароль не сверялся")
        raise


async def _refuse(
    engine: AsyncEngine, user_id: int, reason: str, *, now: datetime, address: str
) -> ChangeRefusedError:
    """Отказ сверки: своей сессией неудачи подряд + 1, при 100 и больше — счётчик сеансов + 1,
    запись с причиной; фиксация — до отказа, сотая — тревога. Итог — отказ, бросает вызывающий."""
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
            action=JournalAction.password_change_failed,
            subject=mark,
            details={"address": address, "reason": reason},
        )
    if failed == login.LOCK_AFTER:
        await login.alert_locked(user_id, _LOCKED_LINE)
    return ChangeRefusedError(CURRENT, WRONG)


async def _change(
    engine: AsyncEngine,
    user_id: int,
    verified: str,
    renewed: str,
    *,
    now: datetime,
    address: str,
) -> User | None:
    """Удача одним `UPDATE` по сверенному хешу и запись «смена пароля» — одной фиксацией. Строки
    нет — запись «неудачная смена пароля» с причиной в той же транзакции и `None`, счёт неудач не
    трогается."""
    query = (
        update(User)
        .where(
            User.id == user_id,
            User.password_hash == verified,
            User.is_active.is_(True),
            User.failed_in_row < login.LOCK_AFTER,
        )
        .values(
            password_hash=renewed,
            must_change_password=False,
            otp_expires_at=None,
            failed_in_row=0,
        )
        .returning(User)
        .execution_options(synchronize_session=False)
    )
    mark = journal.account(user_id)
    async with session_scope(engine) as session:
        changed = await session.scalar(query)
        if changed is None:
            now_hash = await session.scalar(select(User.password_hash).where(User.id == user_id))
            await journal.write(
                session,
                at=now,
                author=mark,
                action=JournalAction.password_change_failed,
                subject=mark,
                details={
                    "address": address,
                    "reason": login.CHANGED if now_hash == verified else ALREADY,
                },
            )
            return None
        await journal.write(
            session,
            at=now,
            author=mark,
            action=JournalAction.password_changed,
            subject=mark,
            details={"address": address},
        )
    return changed


async def _forget(client: aredis.Redis, user_id: int) -> None:
    """Снять окно учётки после фиксации смены; Redis не ответил — смена удачна, строка лога."""
    try:
        await attempts.forget_email(client, attempts.change_key(user_id))
    except LoginUnavailable:
        _log.warning("смена пароля: Redis не ответил на снятии окна учётки — окно сойдёт само")
