"""Пробная задача и обвязка сервиса пробы A513 (`scripts/oracle_worker/oracle_jobs.py`, Ч3.2б):
задача — в процессе на Redis сессии воркером rq без форка, команды оракула и обвязка — своими
ветками (L88, L217). Живьём их исполняет шаг A513 оракула в CI.
"""

from __future__ import annotations

import runpy
import signal
import sys

import dbtools
import pytest
import redistools
import rq
from redis import Redis

from ai_geo_audit.queue.contract import SERIALIZER, audit_queue
from ai_geo_audit.worker import jobs

pytestmark = pytest.mark.usefixtures("hang_dump")

sys.path.insert(0, str(dbtools.ROOT / "scripts" / "oracle_worker"))

import oracle_jobs


@pytest.fixture
def client() -> Redis:
    """Клиент базы Redis сессии, база пустая."""
    db = redistools.session_db()
    redistools.flush(db)
    return redistools.client(db)


def burst(client: Redis, **options: int) -> None:
    """Воркер rq без форка с классом задачи продукта: исполнить очередь договора и выйти;
    обработчики сигналов, что ставит rq, — назад процессу тестов."""
    saved = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    worker = rq.SimpleWorker(
        [audit_queue(client)], connection=client, job_class=jobs.AuditJob, serializer=SERIALIZER
    )
    try:
        worker.work(burst=True, **options)
    finally:
        for number, handler in saved.items():
            signal.signal(number, handler)


def test_a513_probe_job_continues_from_the_next_step_after_the_stop(
    client: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A513, пробная задача: «остановись» после шага 2 — задача кончается штатно, счётчики
    «1 1 0 0», продолжение с шага 3 — в очереди договора; его исполнение — «1 1 1 1», упавших
    пробных нет."""
    monkeypatch.setattr(jobs.AuditJob, "allowed", jobs.AuditJob.allowed | {oracle_jobs.NAME})
    asked = iter([False, True])
    monkeypatch.setattr(oracle_jobs.stop, "stop_requested", lambda: next(asked, False))
    audit_queue(client).enqueue(oracle_jobs.NAME, "проба", 4, 0.0)
    burst(client, max_jobs=1)
    [rest] = audit_queue(client).get_jobs()
    assert (oracle_jobs.counters(client, "проба"), rest.args) == ("1 1 0 0", ["проба", 4, 0.0, 3])
    burst(client)
    assert (oracle_jobs.counters(client, "проба"), oracle_jobs.failed(client)) == ("1 1 1 1", 0)


def test_a513_probe_job_outside_the_list_fails_and_is_counted(client: Redis) -> None:
    """A513: пробную задачу взяла копия продукта (её нет в списке) — задача в упавших, счёт
    упавших пробных — 1; шаги не исполнены."""
    audit_queue(client).enqueue(oracle_jobs.NAME, "чужая", 4, 0.0)
    burst(client)
    assert (oracle_jobs.failed(client), oracle_jobs.counters(client, "чужая")) == (1, "0 0 0 0")


def test_probe_job_refuses_outside_a_job_process() -> None:
    """Пробная задача вне процесса задачи rq — отказ словами, а не молча."""
    with pytest.raises(RuntimeError, match="только в процессе задачи rq"):
        oracle_jobs.steps("вне", 1, 0.0)


def test_oracle_commands_answer_in_one_line(
    client: Redis, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A513: команды оракула через `compose exec`: постановка печатает номер задачи — задача с
    меткой в очереди договора; «steps» — счётчики строкой; «failed» — число; иной — отказ."""
    monkeypatch.setattr(oracle_jobs.service, "rq_client", lambda url: client)
    oracle_jobs.main(["enqueue", "метка"])
    [job] = audit_queue(client).get_jobs()
    assert (capsys.readouterr().out, job.func_name, job.args) == (
        f"{job.id}\n",
        oracle_jobs.NAME,
        ["метка", oracle_jobs.COUNT, oracle_jobs.SECONDS],
    )
    client.set(oracle_jobs.step_key("метка", 1), 1)
    oracle_jobs.main(["steps", "метка"])
    oracle_jobs.main(["failed"])
    assert capsys.readouterr().out == "1 0 0 0\n0\n"
    with pytest.raises(SystemExit, match="не знаю команды stop"):
        oracle_jobs.main(["stop"])


def test_harness_lists_the_probe_job_before_the_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    """A513: обвязка без слов — файл запуском, как в сервисе пробы: пробная задача — в списке
    воркера к вызову того же `main()` входа."""
    seen: list[bool] = []
    monkeypatch.setattr(jobs.AuditJob, "allowed", jobs.AuditJob.allowed)
    monkeypatch.setattr(
        oracle_jobs.entry, "main", lambda: seen.append(oracle_jobs.NAME in jobs.AuditJob.allowed)
    )
    monkeypatch.setattr(sys, "argv", [oracle_jobs.__file__])
    runpy.run_path(oracle_jobs.__file__, run_name="__main__")
    assert seen == [True]
