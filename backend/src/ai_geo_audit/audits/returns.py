"""Продолжение аудита самим сервисом (Ч3.4): возврат зависшего и сбой этапа — один счёт, предел —
`LIMIT`, дальше «остановлен сбоем» до «Продолжить» человеком.

Оба пути — в транзакции вызывающего, без фиксации и отката. Возврат зависшего берёт строку без
ожидания (`SKIP LOCKED`) и заново судит условие под замком: тот же статус, номер задачи и отметка.
Не взял — `BUSY`, если строка всё ещё такая, как прочёл проход (её держит другой), иначе
`CHANGED`: задача отметилась или аудит сняли. Этап и время первого захвата прежние — продолженный
идёт раньше новых с того же места.
"""

from __future__ import annotations

import enum
from datetime import datetime, timedelta
from typing import Final, NamedTuple

from sqlalchemy import ColumnElement, and_, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.reasons import HUNG_OUT
from ai_geo_audit.audits.status import change_status

#: Сколько раз сервис продолжает аудит сам, зависания и сбои этапа вместе.
LIMIT: Final = 2
#: Пауза после сбоя этапа, с, — по числу прежних продолжений.
RESUME_AFTER_SECONDS: Final = (60, 300)


class Verdict(enum.Enum):
    """Чем кончился разбор зависшего."""

    RETURNED = "возвращён в очередь"
    STOPPED = "остановлен сбоем"
    BUSY = "строка занята"
    CHANGED = "уже не тот"


class Hung(NamedTuple):
    """Зависший, как его прочёл проход: номер, задача, последняя отметка."""

    audit: int
    job: str | None
    beat: datetime


class Judged(NamedTuple):
    """Исход разбора: вердикт, этап, счёт продолжений, причина остановки."""

    verdict: Verdict
    stage: str | None = None
    returns: int = 0
    reason: str | None = None


def _same(hung: Hung) -> ColumnElement[bool]:
    return and_(
        Audit.id == hung.audit,
        Audit.status == AuditStatus.RUNNING,
        Audit.job_id.is_not_distinct_from(hung.job),
        Audit.beat_at == hung.beat,
    )


async def judge_hung(session: AsyncSession, hung: Hung) -> Judged:
    """Зависший — «в очередь» с пометкой и счётом +1, на исчерпанном счёте — «остановлен сбоем»."""
    row = (
        select(Audit)
        .where(_same(hung))
        .with_for_update(key_share=True, skip_locked=True)
        .execution_options(populate_existing=True)
    )
    audit = (await session.execute(row)).scalar()
    if audit is None:
        held = (await session.execute(select(exists().where(_same(hung))))).scalar_one()
        return Judged(Verdict.BUSY if held else Verdict.CHANGED)
    stage, returns = audit.stage, audit.returns
    if returns >= LIMIT:
        reason = HUNG_OUT.format(stage)
        await _put(session, audit, reason=reason, hung=True)
        await change_status(session, audit, AuditStatus.FAILED)
        return Judged(Verdict.STOPPED, stage, returns, reason)
    await _put(session, audit, returns=returns + 1, hung=True)
    await change_status(session, audit, AuditStatus.QUEUED)
    return Judged(Verdict.RETURNED, stage, returns + 1)


async def after_failure(session: AsyncSession, audit: Audit, reason: str) -> AuditStatus:
    """Сбой этапа у аудита, чью строку держит вызывающий (`hold`): «в очередь» со сроком, раньше
    которого его не берут; на исчерпанном счёте — «остановлен сбоем» с причиной. Пометки «после
    зависания» нет. → новый статус."""
    returns = audit.returns
    if returns >= LIMIT:
        await _put(session, audit, reason=reason)
        return (await change_status(session, audit, AuditStatus.FAILED)).status
    pause = timedelta(seconds=RESUME_AFTER_SECONDS[returns])
    later = func.clock_timestamp() + pause
    await _put(session, audit, returns=returns + 1, resume_at=later)
    return (await change_status(session, audit, AuditStatus.QUEUED)).status


async def _put(session: AsyncSession, audit: Audit, **columns: object) -> None:
    """Колонки строки, которую держит эта транзакция."""
    query = update(Audit).where(Audit.id == audit.id).values(**columns)
    await session.execute(query.execution_options(synchronize_session=False))
