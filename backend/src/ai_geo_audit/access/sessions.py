"""Выход на всех устройствах (Ч1.9а): счётчик сеансов учётки — на один вверх, и все её пропуска
гаснут сразу — их отпечаток держит прежний счётчик. Подъём — при условии: счётчик ещё тот, что
прочли ворота. Второй выход тем же пропуском, подряд или разом, строки не находит: выход уже был,
записи нет. Разом держит READ COMMITTED Postgres: ждавший замка `UPDATE` перечитывает условие по
новой строке. Запись журнала «выход» — в той же транзакции, с адресом клиента.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_geo_audit.access import journal
from ai_geo_audit.access.models import JournalAction, User
from ai_geo_audit.storage.session import session_scope


async def end_sessions(
    engine: AsyncEngine, *, user_id: int, epoch: int, address: str | None, at: datetime
) -> bool:
    """Выход учётки `user_id`, если её счётчик сеансов — `epoch`: счётчик + 1 и запись «выход»
    одной транзакцией, `True`; счётчик уже другой — `False`, ничего не меняется. `address` —
    адрес клиента в подробностях записи, `at` — время записи."""
    ended = (
        update(User)
        .where(User.id == user_id, User.session_epoch == epoch)
        .values(session_epoch=User.session_epoch + 1)
        .returning(User.id)
        .execution_options(synchronize_session=False)
    )
    async with session_scope(engine) as session:
        if (await session.execute(ended)).scalar_one_or_none() is None:
            return False
        mark = journal.account(user_id)
        await journal.write(
            session,
            at=at,
            author=mark,
            action=JournalAction.logout,
            subject=mark,
            details={"address": address},
        )
    return True
