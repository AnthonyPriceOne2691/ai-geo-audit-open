"""Дата готовности и длительность до запуска (Ч3.7, К15, К16): что обещает форма создания аудита.

Чтение — одной короткой транзакцией REPEATABLE READ READ ONLY, как у списка (`SNAPSHOT`): N, момент
чтения и очередь — из одного снимка. Ничего не пишет. N в настройках негодно — даты нет,
длительность есть. Дата — обещание на миг чтения: пока человек заполняет форму, очередь меняется.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits import forecast
from ai_geo_audit.audits.listing import SNAPSHOT
from ai_geo_audit.audits.models import AuditMode


@dataclass(frozen=True, slots=True)
class Prelaunch:
    """Прогноз ещё не созданного аудита: дата готовности и длительность, с."""

    ready_at: datetime | None
    forecast: int


async def read_prelaunch(session: AsyncSession, mode: AuditMode, pages: int) -> Prelaunch:
    """Прогноз аудита режима `mode` с пределом `pages`, если запустить его сейчас; сессия — без
    транзакции до и после."""
    await session.connection(execution_options=SNAPSHOT)
    try:
        snap = await forecast.snapshot(session, await forecast.current_parallel(session))
    finally:
        await session.rollback()
    ready_at = forecast.before_launch(snap.read_at, snap.parallel, snap.lines, mode, pages)
    return Prelaunch(ready_at, forecast.seconds(mode, pages))
