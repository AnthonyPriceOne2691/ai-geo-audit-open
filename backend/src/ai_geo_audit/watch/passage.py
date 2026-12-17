"""Один проход сторожа (Ч3.4): копии из Redis, зависшие из базы, возврат, команда, звонок, тревоги.

Порядок — спеки. Redis читается первым: без него нельзя ни судить, ни позвонить, ни поставить
тревогу. Задача, взятая после чтения Redis, в списке копий не видна, но её отметка свежая — аудит
не тронут. Каждый зависший — своей транзакцией; после её фиксации сразу команда и тревога: обрыв
прохода их не съест. Сбой на одном аудите не останавливает разбор прочих, но проход — сорванный.

Память между проходами — у `Memory`: занятая строка, посланная команда, задача без аудита. Она
живёт в процессе: перезапуск сторожа начинает счёт заново (спека, «Чего защита не ловит»).
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from collections.abc import Awaitable, Callable, Sequence
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final, NamedTuple, Protocol, cast

from redis import Redis
from sqlalchemy import exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.ready import ready
from ai_geo_audit.audits.returns import Hung, Judged, Verdict, judge_hung
from ai_geo_audit.config.watch_limits import LOST_SECONDS, STUCK_SECONDS
from ai_geo_audit.queue.contract import audit_queue
from ai_geo_audit.queue.copies import (
    Copy,
    clear_absence,
    live_copies,
    mark_told,
    note_absence,
    stop_job,
)
from ai_geo_audit.queue.ring import ring
from ai_geo_audit.settings import values
from ai_geo_audit.watch import notices

log = logging.getLogger("ai_geo_audit.watch")

#: Живых копий нет дольше — тревога: больше срока остановки копии на выкате.
NO_WORKER_SECONDS: Final = 300
#: Задача копии без аудита «в работе» дольше — команда остановить.
ORPHAN_SECONDS: Final = LOST_SECONDS
#: Вердикты, после которых инженеру — сообщение.
SETTLED: Final = (Verdict.RETURNED, Verdict.STOPPED)
#: С какого прохода подряд занятая строка застрявшего — повод остановить его задачу.
BUSY_PASSES: Final = 2


class OnRedis(Protocol):
    """Работа с Redis сторожа: в потоке, его клиентом."""

    def __call__[T](self, work: Callable[[Redis], T]) -> Awaitable[T]: ...


class Found(NamedTuple):
    """Зависший из базы и дольше ли он порога «застрял»."""

    hung: Hung
    stuck: bool


class Busy(NamedTuple):
    """Занятая строка: отметка, при которой её видели, и сколько проходов подряд."""

    beat: datetime
    passes: int


@dataclass(slots=True)
class Memory:
    """Что сторож помнит между проходами."""

    busy: dict[int, Busy] = field(default_factory=dict)
    #: Аудиты, чьей задаче послана команда под занятой строкой: возврат назовёт её застрявшей, а
    #: не пропавшей.
    stopping: set[int] = field(default_factory=set)
    #: Задача копии без аудита «в работе» → с какого мига.
    orphans: dict[str, float] = field(default_factory=dict)


async def passage(
    engine: AsyncEngine,
    on_redis: OnRedis,
    memory: Memory,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Один проход; → сколько живых копий. Сбой — наружу, после разбора всех зависших."""
    copies = await on_redis(live_copies)
    found, running = await _read(engine)
    failure = await _judge_all(engine, on_redis, memory, copies, found)
    await _stop_orphans(on_redis, memory, copies, running, clock())
    waiting = await _ring(engine, on_redis)
    await _watch_copies(on_redis, copies, waiting)
    if failure is not None:
        raise failure
    return len(copies)


async def _read(engine: AsyncEngine) -> tuple[list[Found], set[str]]:
    """Зависшие по номеру и задачи всех «в работе». Пустой отметке — миг этого прохода: аудит взяла
    копия прежней версии, и счёт идёт отсюда; занятую строку не ждём."""
    moment = func.clock_timestamp()
    empty = (
        select(Audit.id)
        .where(Audit.status == AuditStatus.RUNNING, Audit.beat_at.is_(None))
        .with_for_update(key_share=True, skip_locked=True)
    )
    marked = update(Audit).where(Audit.id.in_(empty)).values(beat_at=moment)
    stuck = Audit.beat_at < moment - timedelta(seconds=STUCK_SECONDS)
    hung = (
        select(Audit.id, Audit.job_id, Audit.beat_at, stuck)
        .where(
            Audit.status == AuditStatus.RUNNING,
            Audit.beat_at < moment - timedelta(seconds=LOST_SECONDS),
        )
        .order_by(Audit.id)
    )
    async with AsyncSession(engine) as session:
        await session.execute(marked.execution_options(synchronize_session=False))
        await session.commit()
        rows = (await session.execute(hung)).all()
        jobs = select(Audit.job_id).where(Audit.status == AuditStatus.RUNNING)
        running = {job for job in (await session.execute(jobs)).scalars() if job}
    found = [
        Found(Hung(number, job, beat), old) for number, job, beat, old in rows if beat is not None
    ]
    return found, running


async def _judge_all(
    engine: AsyncEngine,
    on_redis: OnRedis,
    memory: Memory,
    copies: Sequence[Copy],
    found: Sequence[Found],
) -> Exception | None:
    """Каждый зависший — своей транзакцией; → первый сбой, прочие разобраны."""
    seen = {item.hung.audit for item in found}
    memory.busy = {number: busy for number, busy in memory.busy.items() if number in seen}
    memory.stopping &= seen
    holders = {copy.job: copy.name for copy in copies if copy.job is not None}
    failure: Exception | None = None
    for item in found:
        holder = holders.get(item.hung.job) if item.hung.job is not None else None
        if holder is not None and not item.stuck:
            continue
        try:
            await _judge(engine, on_redis, memory, item.hung, holder)
        except Exception as error:
            log.warning("сторож: аудит № %s не разобран: %s", item.hung.audit, type(error).__name__)
            failure = failure or error
    return failure


async def _judge(
    engine: AsyncEngine, on_redis: OnRedis, memory: Memory, hung: Hung, holder: str | None
) -> None:
    """Возврат или остановка одного зависшего, затем команда его копии и тревога. `holder` — живая
    копия с его задачей: он есть только у застрявшего, прочих с живой копией проход пропустил."""
    stuck = holder is not None or hung.audit in memory.stopping
    told: Future[None] | None = None
    async with AsyncSession(engine, expire_on_commit=False) as session:
        judged = await judge_hung(session, hung)
        await session.commit()
        if judged.verdict in SETTLED:
            # Сразу за фиксацией, без ожиданий между ними: обрыв прохода сообщения не снимет.
            told = in_daemon(lambda: _tell(hung, judged, stuck=stuck))
            log.warning("сторож: аудит № %s %s", hung.audit, judged.verdict.value)
    if judged.verdict is Verdict.BUSY:
        before = memory.busy.get(hung.audit)
        passes = before.passes + 1 if before is not None and before.beat == hung.beat else 1
        memory.busy[hung.audit] = Busy(hung.beat, passes)
        if passes < BUSY_PASSES or holder is None:
            return
        memory.stopping.add(hung.audit)
    if judged.verdict is not Verdict.CHANGED and holder is not None and hung.job is not None:
        await _stop(on_redis, holder, hung.job)
    if told is not None:
        await asyncio.wrap_future(told)


def _tell(hung: Hung, judged: Judged, *, stuck: bool) -> None:
    """Тревога о возврате или остановке; не принята — строку ERROR пишет сама постановка."""
    if judged.verdict is Verdict.STOPPED:
        notices.stopped(hung.audit, judged.reason, hung.beat)
    else:
        notices.returned(hung.audit, judged.stage, judged.returns, stuck=stuck, beat=hung.beat)


async def _stop(on_redis: OnRedis, copy: str, job: str) -> None:
    """Команда копии остановить задачу; строка журнала — с номером задачи."""
    log.warning("сторож: копии %s — остановить задачу %s", copy, job)
    await on_redis(lambda client: stop_job(client, copy, job))


async def _stop_orphans(
    on_redis: OnRedis, memory: Memory, copies: Sequence[Copy], running: set[str], at: float
) -> None:
    """Задача, за которой нет аудита «в работе»: дольше предела — команда, и так каждый проход,
    пока задача не кончится."""
    alone = {copy.job: copy.name for copy in copies if copy.job and copy.job not in running}
    memory.orphans = {job: memory.orphans.get(job, at) for job in alone}
    for job, copy in alone.items():
        if at - memory.orphans[job] >= ORPHAN_SECONDS:
            await _stop(on_redis, copy, job)


async def _ring(engine: AsyncEngine, on_redis: OnRedis) -> int:
    """Звонок, если кому-то пора, свободен слот и очередь пуста; → сколько ждёт всего."""
    waiting_now = select(func.count()).select_from(Audit).where(Audit.status == AuditStatus.QUEUED)
    running_now = select(func.count()).select_from(Audit).where(Audit.status == AuditStatus.RUNNING)
    async with AsyncSession(engine) as session:
        waiting = (await session.execute(waiting_now)).scalar_one()
        if not waiting:
            return 0
        running = (await session.execute(running_now)).scalar_one()
        limit = cast(int, (await values.current(session, "audits_parallel")).value)
        due = (await session.execute(select(exists().where(ready())))).scalar_one()
    if due and running < limit:
        await on_redis(_ring_if_empty)
    return waiting


def _ring_if_empty(client: Redis) -> None:
    if audit_queue(client).is_empty():
        ring(client)


async def _watch_copies(on_redis: OnRedis, copies: Sequence[Copy], waiting: int) -> None:
    """Тревога «воркера нет» — одна на отсутствие; «сказано» — только после принятой тревоги."""
    if copies:
        await on_redis(clear_absence)
        return
    missing = await on_redis(note_absence)
    if not waiting or missing.told or missing.seconds < NO_WORKER_SECONDS:
        return
    if await asyncio.wrap_future(in_daemon(lambda: notices.no_worker(waiting))):
        await on_redis(mark_told)


def in_daemon[T](work: Callable[[], T]) -> Future[T]:
    """Синхронная работа — вне цикла событий, в потоке-демоне; итог «кончен», только когда поток
    отработал: отмена ожидания его не снимает. Не `asyncio.to_thread`: его потоки цикл дожидается
    при остановке, а поток, который держит Redis, обрыв прохода не снимает."""
    outcome: Future[T] = Future()
    outcome.set_running_or_notify_cancel()

    def run() -> None:
        try:
            outcome.set_result(work())
        except BaseException as failure:  # silent-ok: сбой — ждущему через итог
            outcome.set_exception(failure)

    threading.Thread(target=run, name="watch", daemon=True).start()
    return outcome
