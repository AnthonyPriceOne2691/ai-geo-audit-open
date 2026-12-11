"""Пробная задача и обвязка сервиса пробы A513 (Ч3.2б). Код продукта не растёт (В8 (а)): каталог
смонтирован только для чтения в сервисе пробы стека оракула (`compose.yaml` рядом; второй `-f` —
только в командах шага A513, `scripts/stack_oracle_worker.py`).

Задача `steps`: шаги по `seconds` с; после шага — счётчик шага в Redis и вопрос `stop_requested()`;
на «остановись» ставит продолжение со следующего шага через договор и кончается штатно — как `steps`
обвязки тестов Ч3.2а (`backend/tests/worker_jobs.py`), без базы и без номера процесса.

    python /oracle_worker/oracle_jobs.py                  обвязка: задача в списке, тот же `main()`
    python /oracle_worker/oracle_jobs.py enqueue <метка>  первая постановка (оракул, `compose exec`)
    python /oracle_worker/oracle_jobs.py steps <метка>    счётчики шагов 1…4 через пробел
    python /oracle_worker/oracle_jobs.py failed           упавших пробных задач очереди audits
"""

from __future__ import annotations

import sys
import time

from ai_geo_audit import config
from ai_geo_audit.queue.contract import audit_queue
from ai_geo_audit.worker import __main__ as entry
from ai_geo_audit.worker import jobs, service, stop
from redis import Redis
from rq import get_current_job

#: Имя задачи для очереди: модуль по имени файла, а не `__main__` обвязки.
NAME = "oracle_jobs.steps"
#: Пробная задача шага A513: 4 шага по 5 с.
COUNT, SECONDS = 4, 5.0


def step_key(label: str, step: int) -> str:
    """Счётчик шага `step` пробной задачи с меткой `label`."""
    return f"oracle-worker:{label}:step:{step}"


def steps(label: str, count: int = COUNT, seconds: float = SECONDS, start: int = 1) -> int:
    """Шаги `start`…`count`; → номер последнего сделанного шага."""
    job = get_current_job()
    if job is None:
        raise RuntimeError("пробная задача — только в процессе задачи rq")
    connection: Redis = job.connection
    for number in range(start, count + 1):
        time.sleep(seconds)
        connection.incr(step_key(label, number))
        if stop.stop_requested() and number < count:
            audit_queue(connection).enqueue(NAME, label, count, seconds, number + 1)
            return number
    return count


def counters(client: Redis, label: str) -> str:
    """Счётчики шагов 1…`COUNT` метки строкой через пробел; шага не было — 0."""
    return " ".join(str(int(client.get(step_key(label, n)) or 0)) for n in range(1, COUNT + 1))


def failed(client: Redis) -> int:
    """Пробные задачи в реестре упавших очереди договора (L226)."""
    queue = audit_queue(client)
    found = (queue.fetch_job(job_id) for job_id in queue.failed_job_registry.get_job_ids())
    return sum(1 for job in found if job is not None and job.func_name == NAME)


def main(argv: list[str]) -> None:
    """Без слов — обвязка; иначе команда оракула, ответ — одной строкой."""
    if not argv:
        jobs.AuditJob.allowed = jobs.AuditJob.allowed | {NAME}
        entry.main()
        return
    client = service.rq_client(config.storage.redis_url.get_secret_value())
    if argv[0] == "enqueue":
        print(audit_queue(client).enqueue(NAME, argv[1], COUNT, SECONDS).id)
    elif argv[0] == "steps":
        print(counters(client, argv[1]))
    elif argv[0] == "failed":
        print(failed(client))
    else:
        raise SystemExit(f"не знаю команды {argv[0]}")


if __name__ == "__main__":
    main(sys.argv[1:])
