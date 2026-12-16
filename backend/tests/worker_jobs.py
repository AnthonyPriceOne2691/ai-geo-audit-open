"""Пробные задачи воркера теста и обвязка (Ч3.2а; спека, «Воркер теста» и «Пробная задача»).

Задача `steps`: шаги по `seconds` с; после шага — счётчик шага в Redis и вопрос
`stop_requested()`; на «остановись» ставит продолжение со следующего шага через договор и кончается
штатно. Номер своего процесса задача пишет в Redis — тесты шлют ему сигнал (A504).

Обвязка: `python -B tests/worker_jobs.py` — пробные задачи в списке воркера, затем тот же `main()`
входа. Переменные `AGA_TEST_RQ_DEFAULT_TIMEOUT`, `AGA_TEST_MONITORING_SECONDS` и
`AGA_TEST_WORKER_TTL_SECONDS` подставляют умолчание срока rq, интервал признака жизни под задачей и
`worker_ttl` воркера (A508 (3), A506 (6)). `AGA_TEST_HANG` ставит этапы Ч3.4
(A1820, A1822): «a» — один шаг; «b» — шаг, который в первый раз не кончается: ждёт или крутится в
цикле, а во второй — отвечает. Который раз — по файлу.
"""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

import rq
from redis import Redis
from rq import get_current_job

from ai_geo_audit.queue.contract import audit_queue
from ai_geo_audit.worker import __main__ as entry
from ai_geo_audit.worker import jobs, service, stage_list, stop
from ai_geo_audit.worker.stages import Ended, Stage, Work, answer, take

#: Имена пробных задач — в список воркера теста.
NAMES = frozenset({"worker_jobs.steps", "worker_jobs.ok"})
RQ_DEFAULT_TIMEOUT = "AGA_TEST_RQ_DEFAULT_TIMEOUT"
MONITORING = "AGA_TEST_MONITORING_SECONDS"
WORKER_TTL = "AGA_TEST_WORKER_TTL_SECONDS"
#: Как застревает «b»: `wait` — ждёт, `spin` — крутится, циклу событий хода не даёт.
HANG = "AGA_TEST_HANG"
#: Файл «b уже застревал».
MARK = "AGA_TEST_HANG_MARK"
LIMIT_SECONDS = 60


def step_key(label: str, step: int) -> str:
    """Счётчик шага `step` задачи с меткой `label`."""
    return f"worker-test:{label}:step:{step}"


def pids_key(label: str) -> str:
    """Хеш «номер задачи → номер процесса задачи» для метки `label`."""
    return f"worker-test:{label}:pids"


def ok() -> str:
    """Задача из списка без шагов: воркер жив и исполняет (A507 (3))."""
    return "ok"


def steps(label: str, count: int, seconds: float, start: int = 1) -> int:
    """Шаги `start`…`count`; → номер последнего сделанного шага."""
    job = get_current_job()
    if job is None:
        raise RuntimeError("пробная задача — только в процессе задачи rq")
    connection: Redis = job.connection
    connection.hset(pids_key(label), job.id, os.getpid())
    for number in range(start, count + 1):
        time.sleep(seconds)
        connection.incr(step_key(label, number))
        if stop.stop_requested() and number < count:
            audit_queue(connection).enqueue(steps, label, count, seconds, number + 1)
            return number
    return count


def _first_time() -> bool:
    """«b» ещё не застревал; дальше — уже да."""
    mark = Path(os.environ[MARK])
    if mark.exists():
        return False
    mark.touch()
    return True


async def _step(work: Work, target: str) -> bool:
    """Попытка шага и её ответ; между ними — первый раз «b» — задержка."""
    claim = await take(work, "page", target, limit_seconds=LIMIT_SECONDS, max_attempts=3)
    if claim is None:
        return False
    if str(claim.state) == "done":
        return True
    if target == "/b" and _first_time():
        if os.environ[HANG] == "spin":
            while True:
                pass
        await asyncio.sleep(3600)
    return await answer(work, claim.number, {"ok": target})


async def _a(work: Work) -> Ended:
    return Ended.DONE if await _step(work, "/a") else Ended.STOPPED


async def _b(work: Work) -> Ended:
    return Ended.DONE if await _step(work, "/b") else Ended.STOPPED


def hanging_stages() -> None:
    """Список этапов воркера — эти два."""
    stage_list.STAGES = (Stage("a", "этап a", _a), Stage("b", "этап b", _b))


def harness() -> None:
    """Пробные задачи — в список воркера, подстановки чисел — из окружения, затем `main()`."""
    jobs.AuditJob.allowed = jobs.AuditJob.allowed | NAMES
    if seconds := os.environ.get(RQ_DEFAULT_TIMEOUT):
        rq.Queue.DEFAULT_TIMEOUT = int(seconds)
    if seconds := os.environ.get(MONITORING):
        service.JOB_MONITORING_INTERVAL_SECONDS = int(seconds)
    if seconds := os.environ.get(WORKER_TTL):
        service.WORKER_TTL_SECONDS = int(seconds)
    if os.environ.get(HANG):
        hanging_stages()
    entry.main()


if __name__ == "__main__":
    harness()
