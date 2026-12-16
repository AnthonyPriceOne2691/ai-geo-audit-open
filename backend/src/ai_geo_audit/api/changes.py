"""Журнал и предел правок — крючок записи справочника и наборов (Ч2.3), настроек и ключей
(Ч1.12б).

Крючок зовётся писателем после записи до фиксации, в той же транзакции: строка журнала с автором
ложится вместе с правкой — нет строки, нет правки. Предел — не больше `LIMIT` записанных правок за
`WINDOW` на учётку: счёт по журналу действий правок `ACTIONS` под замком строки учётки
(`FOR NO KEY UPDATE`), иначе две правки разом прочли бы один счёт. Сверх предела —
`TooManyChangesError` с секундами до выхода из окна той записи, после которой правка пройдёт.
Предпросмотр и исход без записи крючка не зовут — не считаются и журнала не пишут.

Замок строки, а не advisory-замок с ключом учётки: страж ключей (`test_lock_keys.py`) пускает
только `(:key)` из реестра `locks` (decisions Ч2.3). Время записи и окна — часы сервиса, как у
журнала входа.

Правка настройки и ключа — `committed`: работа в свежей сессии одной транзакцией, запись `noted`
внутри неё, отказы транзакции — видами договора. Порядок замков один у всех правок: сперва замок
предмета, потом строка учётки — иначе две правки одного человека встали бы навстречу.
"""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access import journal
from ai_geo_audit.access.models import AuditRecord, JournalAction, User
from ai_geo_audit.api.contract import Refusal
from ai_geo_audit.reference import store
from ai_geo_audit.sets import writes
from ai_geo_audit.settings import changes
from ai_geo_audit.storage.engine import get_engine
from ai_geo_audit.storage.hooks import HookRefusedError

#: Предел правок на учётку за окно — слово владельца 2026-12-14, п. 2.
LIMIT: Final = 60
WINDOW: Final = timedelta(hours=1)
#: Работа одной транзакцией в сессии `committed`.
type Work[T] = Callable[[AsyncSession], Awaitable[T]]
#: Действия правок — их записи считает предел.
ACTIONS: Final = (
    JournalAction.reference_changed,
    JournalAction.set_created,
    JournalAction.set_saved,
    JournalAction.set_discarded,
    JournalAction.set_published,
    JournalAction.set_archived,
    JournalAction.set_described,
    JournalAction.setting_changed,
    JournalAction.key_set,
    JournalAction.key_dropped,
)


class TooManyChangesError(HookRefusedError):
    """Предел правок исчерпан: `retry_after` — целые секунды до первой правки, что пройдёт."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"предел правок: повтор через {retry_after} с")
        self.retry_after = retry_after


def fresh_session() -> AsyncSession:
    """Свежая сессия записи и чтения маршрутов правок: функции справочника и наборов отказывают
    сессии в начатой транзакции."""
    return AsyncSession(get_engine("api"), expire_on_commit=False)


async def within_limit(session: AsyncSession, user_id: int, now: datetime) -> None:
    """Под замком строки учётки: записей правок в окне меньше `LIMIT` — иначе отказ с паузой."""
    lock = select(User.id).where(User.id == user_id).with_for_update(key_share=True)
    await session.execute(lock)
    window = (
        AuditRecord.author == journal.account(user_id),
        AuditRecord.action.in_(ACTIONS),
        AuditRecord.at > now - WINDOW,
    )
    count = await session.scalar(select(func.count()).select_from(AuditRecord).where(*window))
    if count is None or count < LIMIT:
        return
    edge = select(AuditRecord.at).where(*window).order_by(AuditRecord.at)
    leaves = await session.scalar(edge.offset(count - LIMIT).limit(1))
    raise TooManyChangesError(pause(leaves or now, now))


def pause(leaves: datetime, now: datetime) -> int:
    """Целые секунды, пока запись `leaves` не выйдет из окна; не меньше 1."""
    return max(1, math.ceil((leaves + WINDOW - now).total_seconds()))


def reference_hook(user_id: int, expected: int, keys: Sequence[str]) -> store.After:
    """Крючок правки справочника: предел, затем строка `reference_changed` — предмет — новая
    редакция, подробности — номера редакций и ключи правок по порядку, без значений."""

    async def after(session: AsyncSession, written: store.Written) -> None:
        now = datetime.now(UTC)
        await within_limit(session, user_id, now)
        await journal.write(
            session,
            at=now,
            author=journal.account(user_id),
            action=JournalAction.reference_changed,
            subject=f"reference:{written.number}",
            details={"from": expected, "to": written.number, "keys": list(keys)},
        )

    return after


def set_hook(
    user_id: int, action: JournalAction, *, set_id: int | None = None, source: int | None = None
) -> writes.After:
    """Крючок шага набора: предел, затем строка действия — предмет — набор исхода, а у удалённого
    целиком — набор маршрута; подробности — номер и сохранения версии исхода, у копии — ещё
    версия-источник; у исхода без версии — пусто."""

    async def after(session: AsyncSession, outcome: writes.Outcome) -> None:
        now = datetime.now(UTC)
        await within_limit(session, user_id, now)
        details: dict[str, object] = {}
        if outcome.number is not None:
            details = {"number": outcome.number, "saves": outcome.saves}
        if source is not None:
            details["source"] = source
        owner = outcome.set_id if outcome.set_id is not None else set_id
        await journal.write(
            session,
            at=now,
            author=journal.account(user_id),
            action=action,
            subject=f"set:{owner}",
            details=details,
        )

    return after


async def noted(
    session: AsyncSession,
    user_id: int,
    action: JournalAction,
    subject: str,
    details: Mapping[str, object],
) -> None:
    """Строка журнала о записанной правке настройки или ключа: предел, затем запись."""
    now = datetime.now(UTC)
    await within_limit(session, user_id, now)
    await journal.write(
        session,
        at=now,
        author=journal.account(user_id),
        action=action,
        subject=subject,
        details=details,
    )


async def committed[T](work: Work[T]) -> T:
    """Итог `work` в свежей сессии одной транзакцией; отказ и сбой — откат выходом из сессии. Замка
    не дождались — `busy`, предел правок — `too-many-changes`, сбой фиксации — `unavailable`:
    запись могла пройти, повтор того же значения безопасен. Прочее уходит вызывающему."""
    async with fresh_session() as session:
        try:
            done = await work(session)
        except TooManyChangesError as limit:
            headers = {"Retry-After": str(limit.retry_after)}
            raise Refusal("too-many-changes", headers=headers) from limit
        except DBAPIError as failure:
            if not changes.waited_out(failure):
                raise
            raise Refusal("busy") from failure
        try:
            await session.commit()
        except Exception as failure:
            raise Refusal("unavailable") from failure
    return done
