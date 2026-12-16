"""Смена своего и разового пароля (Ч1.9б): текущий пароль, правило нового, окно попыток, одна
сверка в потоке, запись журнала.

Шаги — от дешёвого к дорогому, каждый следующий — только после прежнего:

1. строка учётки вошедшего — короткой транзакцией чтения;
2. новый совпал с текущим после `normalize`, как у хеша, — отказ `password_same`: оба значения
   прислал сам запрос, отказ о настоящем пароле ничего не говорит;
3. правило нового пароля Ч1.7б со словом учётки — отказ по его причине. До сих пор мест в окнах
   не взято и записи нет;
4. место в окнах, одна сверка текущего пароля и счёт неудачи — `password_check.check`, общие с
   подтверждением перед правкой ключа (Ч1.12б): окно переполнено — `TooManyAttempts`, без Redis —
   `LoginUnavailable`, пароль не принят — отказ `password_wrong`, неудача уже записана;
5. удача — одной транзакцией `UPDATE … WHERE id AND password_hash = сверенный` (и учётка активна и
   не закрыта): новый хеш, «сменить пароль» и срок разового сняты, неудачи подряд — 0, запись
   «смена пароля». Строки нет — тот же отказ, запись с причиной: «пароль уже сменён» (вторая смена
   разом) или «учётку изменили во время сверки»; в счёт неудач не идёт — текущий пароль был верен;
6. после фиксации — окно учётки снято; новый пропуск по строке из `RETURNING` выдаёт маршрут:
   смена — новый вход. Прежние пропуска гаснут сменой хеша (Ч1.7в A152).
"""

from __future__ import annotations

from datetime import datetime

import redis.asyncio as aredis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_geo_audit.access import journal, login, password_check, passwords
from ai_geo_audit.access.models import JournalAction, User
from ai_geo_audit.access.password_rule import WeakPasswordError, check_new_password
from ai_geo_audit.config import sign_in
from ai_geo_audit.config.login import LoginSettings
from ai_geo_audit.storage import session_scope

#: Поля тела смены и коды отказов договора (`errors[].type`).
CURRENT, NEW = "current", "new"
WRONG, SAME = password_check.WRONG, "password_same"
#: Причины записи «неудачная смена пароля» сверх причин входа.
ALREADY = "пароль уже сменён"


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
    user = await password_check.account_of(engine, user_id)
    if passwords.normalize(new) == passwords.normalize(current):
        raise ChangeRefusedError(NEW, SAME)
    try:
        check_new_password(new, context=(user.email.partition("@")[0],))
    except WeakPasswordError as weak:
        raise ChangeRefusedError(NEW, f"password_{weak.reason}") from None
    purpose, verified = password_check.CHANGE, user.password_hash
    try:
        await password_check.check(
            engine, client, user, current, address, purpose=purpose, now=now, limits=limits
        )
    except password_check.WrongPasswordError:
        raise ChangeRefusedError(CURRENT, WRONG) from None
    renewed = await passwords.hash_password_async(new)
    place = login.shown_address(address)
    changed = await _change(engine, user_id, verified, renewed, now=now, address=place)
    if changed is None:
        raise ChangeRefusedError(CURRENT, WRONG)
    await password_check.forget(client, user_id, purpose)
    return changed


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
