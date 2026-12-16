"""Класс задачи воркера: функция и колбэки — только из списка (A507; т[П]2, т2[П]2); задача аудита
(Ч3.3б).

rq по умолчанию импортирует функцию и колбэки задачи по именам из Redis (`rq/job.py:515–567`): кто
пишет в Redis, исполняет код в воркере. Свойства колбэков зовут и пути главного процесса —
обслуживание реестров и колбэк остановки, а исключение там не ловится (выход воркера): колбэк вне
списка — «колбэка нет» и строка журнала. Отказ задаче — в процессе задачи до функции, и колбэки
сверяются раньше функции (A507 (4)).

Задача аудита — `run_audit()`: аргументов нет, номер задачи — `ring-…` (Р2), иначе отказ до базы,
как A507. Свой движок в цикле `asyncio.run` (Р3): захват с первым этапом списка, исполнитель этапов
(`worker/stages.py`), решение о звонке; звонок — после `asyncio.run`, вне цикла и транзакции (Р9).
Потолок rq (`JobTimeoutException`) — перехват вокруг `asyncio.run` и исход «этап …: срок задачи
вышел» вторым `asyncio.run` новым движком (Р6). После отказов до базы ни одно исключение задачу не
покидает: строка журнала с именем класса, без текста (Р8).
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, ClassVar, Final

from redis import Redis
from rq import get_current_job
from rq.job import Job
from rq.timeouts import JobTimeoutException
from sqlalchemy import exists, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.claim import JOB_ID, claim
from ai_geo_audit.audits.hold import hold
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.ready import ready
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.queue.contract import JOB_NAMES
from ai_geo_audit.queue.ring import ring
from ai_geo_audit.storage.engine import build_engine, task_engine
from ai_geo_audit.worker import stage_list, stages

log = logging.getLogger("ai_geo_audit.worker")

NO_ARGUMENTS: Final = "у задачи аудита нет аргументов"
BAD_NUMBER: Final = "номер задачи не по образцу"
CEILING: Final = "этап {}: срок задачи вышел"
#: Предел ожидания замка строки аудита при записи исхода потолка, с (Р6): до убийства процесса
#: задачи главным процессом — 60 с (`rq/worker/worker_classes.py:96`).
CEILING_LOCK_SECONDS: Final = 5


class JobRefusedError(Exception):
    """Отказ задаче до функции: текст — причина сбоя задачи в rq."""


class AuditJob(Job):
    """Задача воркера: имена функции и колбэков — только из `allowed`; импорт — только их."""

    allowed: ClassVar[frozenset[str]] = JOB_NAMES

    def _unlisted(self, name: str | None) -> bool:
        """Имя задано и его нет в списке."""
        return bool(name) and name not in self.allowed

    def _callback(self, name: str | None, attr: str) -> Any:
        """Колбэк по имени — только из списка; вне списка — «колбэка нет» и строка журнала. Логика —
        здесь, а не в свойствах: декорированное mutmut не портит."""
        if self._unlisted(name):
            log.warning("колбэк не из списка: %s", name)
            return None
        return getattr(super(), attr)

    @property
    def success_callback(self) -> Any:
        return self._callback(self._success_callback_name, "success_callback")

    @property
    def failure_callback(self) -> Any:
        return self._callback(self._failure_callback_name, "failure_callback")

    @property
    def stopped_callback(self) -> Any:
        return self._callback(self._stopped_callback_name, "stopped_callback")

    def perform(self) -> Any:
        """В процессе задачи до функции: колбэки, затем функция — только из списка."""
        callbacks = (
            self._success_callback_name,
            self._failure_callback_name,
            self._stopped_callback_name,
        )
        for name in callbacks:
            if self._unlisted(name):
                raise JobRefusedError(f"колбэк не из списка: {name}")
        if self.func_name not in self.allowed:
            raise JobRefusedError(f"задача не из списка: {self.func_name}")
        return super().perform()


def run_audit(*args: object, **kwargs: object) -> None:
    """Задача аудита: отказы до базы (Р2), работа в цикле (Р3), исход потолка (Р6), звонок (Р9).
    Звонят после фиксации: «в очереди» — всегда, иначе — если есть ждущий, которому пора."""
    if args or kwargs:
        raise JobRefusedError(NO_ARGUMENTS)
    job = get_current_job()
    if job is None or JOB_ID.fullmatch(job.id) is None:
        raise JobRefusedError(BAD_NUMBER)
    taken: list[int] = []
    try:
        again = asyncio.run(_audit(job.id, taken))
    except JobTimeoutException:
        log.warning("задача аудита: срок задачи вышел")
        again = asyncio.run(_ceiling(job.id, taken))
    if again:
        _ring(job.connection)


async def _audit(job_id: str, taken: list[int]) -> bool:
    """Захват, исполнитель и решение о звонке — в цикле задачи, движок свой (Р3). Номер взятого
    аудита — в `taken`: его берёт исход потолка вне цикла (Р6)."""
    listed = stage_list.STAGES
    first = listed[0].name if listed else None
    async with task_engine() as engine:
        try:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                claimed = await claim(session, job_id, first)
            log.info("задача аудита: %s", claimed.words)
            if claimed.number is None:
                return False
            taken.append(claimed.number)
            work = stages.Work(engine, claimed.number, job_id)
            outcome = await stages.execute(work, time.monotonic(), listed)
            return outcome is stages.Outcome.QUEUED or await _waiting(engine)
        except JobTimeoutException:
            raise
        except Exception as error:
            log.warning("задача аудита: сбой %s", type(error).__name__)
            return False


async def _waiting(engine: AsyncEngine) -> bool:
    """Есть ли ждущий, которому пора (Ч3.4), — после фиксации, своим запросом (Р9). Остальных
    позовёт конец того аудита, что держит их сайт, а после срока продолжения — сторож."""
    async with AsyncSession(engine) as session:
        return bool((await session.execute(select(exists().where(ready())))).scalar())


async def _ceiling(job_id: str, taken: list[int]) -> bool:
    """Исход потолка (Р6) — новым движком (пул 1) в новом цикле: прежний привязан к закрытому.
    Захвата не было — записи нет; запись не прошла — строка журнала, аудит «в работе» до разбора
    Ч3.4."""
    if not taken:
        return False
    engine = build_engine("task", pool_size=1)
    try:
        await _write_ceiling(engine, taken[0], job_id)
        return await _waiting(engine)
    except Exception as error:
        log.warning("задача аудита: исход потолка не записан: %s", type(error).__name__)
        return False
    finally:
        await engine.dispose()


async def _write_ceiling(engine: AsyncEngine, number: int, job_id: str) -> None:
    """«Остановлен сбоем» и сообщение инженеру, причина — по этапу из строки; замок строки — не
    дольше `CEILING_LOCK_SECONDS`; `hold` не держит — откат, записи нет."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        limit = text("SELECT set_config('lock_timeout', :value, true)")
        await session.execute(limit, {"value": f"{CEILING_LOCK_SECONDS}s"})
        beat = await stages.last_beat(session, number)
        held = await hold(session, number, job_id)
        if not held.holds:
            await session.rollback()
            return
        audit = await session.get_one(Audit, number)
        reason = CEILING.format(audit.stage)
        await session.execute(update(Audit).where(Audit.id == number).values(reason=reason))
        await change_status(session, audit, AuditStatus.FAILED)
        await session.commit()
    await stages.tell_stopped(number, reason, beat)


def _ring(connection: Redis) -> None:
    """Звонок в конце задачи; сбой — строка журнала с именем класса, задача кончается без сбоя."""
    try:
        ring(connection)
    except Exception as error:
        log.warning("задача аудита: звонок не прошёл: %s", type(error).__name__)
