"""Исполнитель этапов аудита (Ч3.3б): этапы по списку с этапа из строки аудита; граница перед
этапом — одна фиксация (Р4); сбой этапа — новой сессией (Р5): продолжение со сроком, а на
исчерпанном счёте — остановка с причиной (Ч3.4); потолок задачи — наружу (Р6);
мягкий срок — от захвата этой задачей (Р7).

Боевой список в Ч3.3 пуст (В5): этапы и их пачки — Части 4–7, тесты дают свой. Этап — имя (оно в
`stage` строки аудита), название для показа и функция; функция возвращает «кончен» или
«остановлен» (флаг остановки внутри этапа). Каждая запись — своя короткая транзакция под `hold`:
не держит — аудит сняли из «в работе» снаружи, откат, исход «потерян». Звонок по исходу — у задачи
(`worker/jobs.py`, Р9). Текста исключения нет ни в базе, ни в журнале: в журнале — имя этапа,
класс и кадры трассировки (файл, строка, функция) без строк исходника.

Внешний запрос этапа (Ч3.5а) — только внутри попытки, взятой `take`: `hold` этой задачи и взятие
шага — одной транзакцией, зафиксированной до запроса; не держит — попытки нет, этап кончается
«остановлен». Ответ пишет `answer`: `hold_answer` и закрытие шага — одной транзакцией; ответ
принадлежит попытке, не задаче. Шаг с открытой попыткой `take` не запрашивает, пока не истёк
предел: срок запроса этапа и запас `ANSWER_MARGIN_SECONDS` по часам базы. `take_in` и `answer_in` —
то же в транзакции вызывающего.
"""

from __future__ import annotations

import asyncio
import enum
import logging
import time
import traceback
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Final, NamedTuple

from rq.timeouts import JobTimeoutException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.closing import LIMIT as ATTEMPT_LIMIT
from ai_geo_audit.audits.closing import expire_step, finish_step
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.hold import hold, hold_answer
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.returns import after_failure
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.audits.steps import LIMIT as TRIES_LIMIT
from ai_geo_audit.audits.steps import Claim, ClaimState, claim_step, next_attempt
from ai_geo_audit.config.watch_limits import ANSWER_MARGIN_SECONDS
from ai_geo_audit.reports.stage import run_file
from ai_geo_audit.reports.state import FILE_STAGE
from ai_geo_audit.watch import notices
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
    LATER = "в очереди до срока"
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


async def _file(work: Work) -> Ended:
    """Этап «файл» Ч5.6в под исполнителем: исход — его, флаг остановки — этого процесса."""
    ended = await run_file(work, stopping=stop.stop_requested)
    return Ended(ended.value)


#: Готовый этап «файл»: в боевом списке он стоит только после проверок сайта (Ч4.5 и Ч5.2б).
FILE: Final = Stage(FILE_STAGE, "Файл отчёта", _file)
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


async def take(
    work: Work, kind: object, target: object, *, limit_seconds: object, max_attempts: object
) -> Claim | None:
    """`take_in` своей короткой транзакцией: держит — фиксация до запроса, не держит — откат."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        claim = await take_in(
            session, work, kind, target, limit_seconds=limit_seconds, max_attempts=max_attempts
        )
        if claim is None:
            await session.rollback()
        else:
            await session.commit()
        return claim


async def take_in(
    session: AsyncSession,
    work: Work,
    kind: object,
    target: object,
    *,
    limit_seconds: object,
    max_attempts: object,
) -> Claim | None:
    """Попытка шага под `hold` в транзакции вызывающего; не держит — `None`, ни строки, ни запроса.
    Последняя попытка «в работе» старше предела — «не удался» (повтор поможет), берётся следующая;
    моложе — исход «уже в работе» без записи. «Не удался» — следующая по `next_attempt`.

    «Уже в работе» — не пропуск: этап не кончается, пока у него есть открытая попытка, — ждёт её
    ответа или предела и берёт снова. Иначе аудит дойдёт до «готов», а «готов» ответа не принимает:
    он потерян, хотя за запрос заплачено.

    Порядок замков — сначала строка аудита, потом шаг: `fail_step` до `take_in` в той же транзакции
    — только после `hold`, `answer_in` до `take_in` — никогда (`FOR SHARE` не поднять до `FOR NO KEY
    UPDATE` без взаимной блокировки)."""
    if type(limit_seconds) is not int or limit_seconds < 1:
        raise AuditRefusedError(ATTEMPT_LIMIT)
    if type(max_attempts) is not int or max_attempts < 1:
        raise AuditRefusedError(TRIES_LIMIT)
    held = await hold(session, work.audit, work.job)
    if not held.holds:
        return None
    claim = await claim_step(session, work.audit, kind, target)
    if claim.state is ClaimState.RUNNING:
        limit = limit_seconds + ANSWER_MARGIN_SECONDS
        if not (await expire_step(session, claim.number, seconds=limit)).written:
            return claim
    elif claim.state is not ClaimState.FAILED:
        return claim
    return await next_attempt(session, work.audit, kind, target, max_attempts=max_attempts)


async def answer(work: Work, step: object, result: object) -> bool:
    """`answer_in` своей короткой транзакцией; не записан — откат."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        written = await answer_in(session, work, step, result)
        if written:
            await session.commit()
        else:
            await session.rollback()
        return written


async def answer_in(session: AsyncSession, work: Work, step: object, result: object) -> bool:
    """Ответ начатой попытки под `hold_answer` в транзакции вызывающего: аудит не принимает
    ответ или попытка уже закрыта — не записан. `take_in` той же транзакцией после него нельзя:
    порядок замков — там."""
    held = await hold_answer(session, work.audit)
    if not held.holds:
        return False
    return (await finish_step(session, step, result)).written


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
        return await _failed(work, STAGE_FAILED.format(stage.name, kind))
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
    """Одна фиксация под `hold`: этап, причина, статус; не держит — откат, записи нет. Остановка
    (у неё есть причина) — с сообщением инженеру после фиксации."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        beat = None if reason is None else await last_beat(session, work.audit)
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
    if reason is not None and beat is not None:
        await tell_stopped(work.audit, reason, beat)
    return Outcome.GOING if to is None else _BY_STATUS[to]


async def _failed(work: Work, reason: str) -> Outcome:
    """Сбой этапа — одна фиксация под `hold`: «в очередь» со сроком или, когда счёт исчерпан,
    «остановлен сбоем» с сообщением инженеру; не держит — откат, записи нет."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        beat = await last_beat(session, work.audit)
        held = await hold(session, work.audit, work.job)
        if not held.holds:
            await session.rollback()
            return Outcome.LOST
        status = await after_failure(session, await session.get_one(Audit, work.audit), reason)
        await session.commit()
    if status is not AuditStatus.FAILED:
        return Outcome.LATER
    await tell_stopped(work.audit, reason, beat)
    return Outcome.FAILED


async def last_beat(session: AsyncSession, number: int) -> datetime:
    """Последняя отметка жизни аудита; нет её — сейчас. Читают до `hold`: сверка сама отмечает
    жизнь, и после неё в строке — миг остановки, а не последней вести."""
    beat = (await session.execute(select(Audit.beat_at).where(Audit.id == number))).scalar()
    return beat or datetime.now(UTC)


async def tell_stopped(number: int, reason: str, beat: datetime) -> None:
    """Сообщение об остановке — вне цикла событий; не принято — строку ERROR пишет постановка."""
    await asyncio.to_thread(notices.stopped, number, reason, beat)


def _frames(error: BaseException) -> str:
    """Кадры трассировки — файл, строка, функция; без строк исходника и текста исключения (Р5)."""
    frames = traceback.extract_tb(error.__traceback__)
    return "; ".join(f"{frame.filename}:{frame.lineno} {frame.name}" for frame in frames)
