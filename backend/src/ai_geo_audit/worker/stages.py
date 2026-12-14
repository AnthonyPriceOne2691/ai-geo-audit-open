"""Исполнитель этапов аудита (Ч3.3б): этапы по списку с этапа из строки аудита; граница перед
этапом — одна фиксация (Р4); сбой этапа — причина новой сессией (Р5); потолок задачи — наружу (Р6);
мягкий срок — от захвата этой задачей (Р7).

Боевой список в Ч3.3 пуст (В5): этапы и их пачки — Части 4–7, тесты дают свой. Этап — имя (оно в
`stage` строки аудита), название для показа и функция; функция возвращает «кончен» или
«остановлен» (флаг остановки внутри этапа). Каждая запись — своя короткая транзакция под `hold`:
не держит — аудит сняли из «в работе» снаружи, откат, исход «потерян». Звонок по исходу — у задачи
(`worker/jobs.py`, Р9). Текста исключения нет ни в базе, ни в журнале: в журнале — имя этапа,
класс и кадры трассировки (файл, строка, функция) без строк исходника.
"""

from __future__ import annotations

import enum
import logging
import time
import traceback
from collections.abc import Awaitable, Callable
from typing import Final, NamedTuple

from rq.timeouts import JobTimeoutException
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.hold import hold
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.worker import stop

log = logging.getLogger("ai_geo_audit.worker")

NO_STAGES: Final = "этапов аудита ещё нет"
NOT_LISTED: Final = "этап {}: нет в списке этапов"
SOFT_LATE: Final = "этап {}: мягкий срок вышел"
STAGE_FAILED: Final = "этап {}: сбой {}"


class Ended(enum.Enum):
    """Чем кончился этап."""

    DONE = "кончен"
    STOPPED = "остановлен"


class Outcome(enum.Enum):
    """Чем кончилась работа задачи над аудитом; «идёт» — граница пройдена, этап можно начинать."""

    GOING = "идёт"
    QUEUED = "в очереди"
    DONE = "готов"
    FAILED = "остановлен сбоем"
    LOST = "потерян"


_BY_STATUS: Final = {
    AuditStatus.QUEUED: Outcome.QUEUED,
    AuditStatus.DONE: Outcome.DONE,
    AuditStatus.FAILED: Outcome.FAILED,
}


class Work(NamedTuple):
    """Работа этапа: движок задачи, номер аудита, номер задачи."""

    engine: AsyncEngine
    audit: int
    job: str


class Stage(NamedTuple):
    """Этап: имя — в `stage` строки аудита, название — для показа, функция."""

    name: str
    title: str
    run: Callable[[Work], Awaitable[Ended]]


#: Боевой список этапов — пуст до Частей 4–7 (В5).
STAGES: tuple[Stage, ...] = ()
#: Мягкий срок от захвата этой задачей, с (Р7); число — Ч4.5, до неё срока нет.
SOFT_DEADLINE_SECONDS: float | None = None


async def execute(work: Work, claimed: float) -> Outcome:
    """Этапы аудита `work.audit` с этапа из строки до конца списка; `claimed` — `time.monotonic()`
    в миг захвата этой задачей. `JobTimeoutException` — наружу: исход потолка пишет задача (Р6)."""
    listed = STAGES
    if not listed:
        return await _write(work, None, AuditStatus.FAILED, NO_STAGES)
    first = await _row_stage(work)
    if isinstance(first, Outcome):
        return first
    names = [stage.name for stage in listed]
    if first not in names:
        return await _write(work, None, AuditStatus.FAILED, NOT_LISTED.format(first))
    for stage in listed[names.index(first) :]:
        went = await _stage(work, stage, claimed)
        if went is not Outcome.GOING:
            return went
    return await _write(work, None, AuditStatus.DONE, None)


async def _stage(work: Work, stage: Stage, claimed: float) -> Outcome:
    """Граница и этап; «идёт» — этап кончен, дальше следующий."""
    crossed = await _boundary(work, stage.name, claimed)
    if crossed is not Outcome.GOING:
        return crossed
    try:
        ended = await stage.run(work)
    except JobTimeoutException:
        raise
    except Exception as error:
        kind = type(error).__name__
        log.warning("этап %s: сбой %s; кадры: %s", stage.name, kind, _frames(error))
        return await _write(work, None, AuditStatus.FAILED, STAGE_FAILED.format(stage.name, kind))
    if ended is Ended.STOPPED:
        return await _write(work, None, AuditStatus.QUEUED, None)
    return Outcome.GOING


async def _boundary(work: Work, name: str, claimed: float) -> Outcome:
    """Граница этапа — одна фиксация (Р4): имя этапа в строке; срок вышел — «остановлен сбоем»;
    иначе флаг остановки — «в очереди»; иначе «идёт». Срок раньше флага: остановка выката не
    отменяет вышедший срок."""
    if _late(claimed):
        return await _write(work, name, AuditStatus.FAILED, SOFT_LATE.format(name))
    if stop.stop_requested():
        return await _write(work, name, AuditStatus.QUEUED, None)
    return await _write(work, name, None, None)


def _late(claimed: float) -> bool:
    """Вышел ли мягкий срок: отсчёт — от захвата этой задачей, не от `started_at` (Р7)."""
    limit = SOFT_DEADLINE_SECONDS
    return limit is not None and time.monotonic() - claimed >= limit


async def _row_stage(work: Work) -> str | Outcome | None:
    """Этап из строки аудита под `hold`, без записи; не держит — «потерян»."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        held = await hold(session, work.audit, work.job)
        if not held.holds:
            await session.rollback()
            return Outcome.LOST
        stage = (await session.get_one(Audit, work.audit)).stage
        await session.rollback()
        return stage


async def _write(
    work: Work, stage: str | None, to: AuditStatus | None, reason: str | None
) -> Outcome:
    """Одна фиксация под `hold`: этап, причина, статус; не держит — откат, записи нет."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        held = await hold(session, work.audit, work.job)
        if not held.holds:
            await session.rollback()
            return Outcome.LOST
        columns = {"stage": stage, "reason": reason}
        given = {name: value for name, value in columns.items() if value is not None}
        if given:
            await session.execute(update(Audit).where(Audit.id == work.audit).values(**given))
        if to is not None:
            await change_status(session, await session.get_one(Audit, work.audit), to)
        await session.commit()
    return Outcome.GOING if to is None else _BY_STATUS[to]


def _frames(error: BaseException) -> str:
    """Кадры трассировки — файл, строка, функция; без строк исходника и текста исключения (Р5)."""
    frames = traceback.extract_tb(error.__traceback__)
    return "; ".join(f"{frame.filename}:{frame.lineno} {frame.name}" for frame in frames)
