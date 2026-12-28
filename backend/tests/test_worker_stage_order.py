"""Порядок трёх этапов при непрерывной работе и повторном захвате аудита.

Захват вызывает штатный claim через take. Состояние каждой границы читает state
отдельным соединением с тестовым PostgreSQL. Список этапов и флаг локальны для теста.
"""

from __future__ import annotations

import time
from functools import partial
from pathlib import Path
from threading import Event
from typing import Any

import mypy.api
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_claim import T0, audit, job, reason, state, take
from test_audits_models import BASE, insert_committed

from ai_geo_audit.worker import crawl, stages, stop
from ai_geo_audit.worker.stages import Ended, Outcome, Stage, Work

pytestmark = pytest.mark.usefixtures("hang_dump")

ORDER = ("scan", "verify", "report")


@pytest.fixture(autouse=True)
def stop_flag(monkeypatch: pytest.MonkeyPatch) -> Event:
    """Свой флаг процесса. После теста pytest восстанавливает прежний объект и его состояние."""
    flag = Event()
    monkeypatch.setattr(stop, "_requested", flag)
    return flag


async def claim_work(engine: AsyncEngine, job_id: str) -> Work:
    """Первый этап при каждом захвате берётся из списка, как в задаче воркера."""
    first = stages.STAGES[0].name if stages.STAGES else None
    claimed = await take(engine, job_id, first)
    assert claimed.number is not None, claimed.words
    return Work(engine, claimed.number, job_id)


@pytest.mark.parametrize("restart", [False, True], ids=["continuous", "restart"])
async def test_worker_stage_order_across_claims(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    stop_flag: Event,
    restart: bool,
) -> None:
    """A525 и A527. Оба пути дают один порядок вызовов и одну запись каждой стадии."""
    visits: list[tuple[str, Work, tuple[Any, ...]]] = []

    async def observe(name: str, work: Work) -> Ended:
        visits.append((name, work, (await state())["route"]))
        if restart and name == "scan":
            stop_flag.set()
        return Ended.DONE

    sequence = tuple(Stage(name, name, partial(observe, name)) for name in ORDER)
    monkeypatch.setattr(stages, "STAGES", sequence)
    await insert_committed(*BASE, audit("route"))
    first = await claim_work(committed, job(1))
    number = first.audit
    initial = (await state())["route"]
    started = initial[4]
    assert started is not None
    assert initial == (number, "running", job(1), "scan", started)

    last = first
    outcome = await stages.execute(first, time.monotonic())
    if restart:
        assert outcome is Outcome.QUEUED
        assert visits == [("scan", first, initial)]
        assert (await state())["route"] == (number, "queued", job(1), "verify", started)
        stop_flag.clear()
        last = await claim_work(committed, job(2))
        assert last == Work(committed, number, job(2))
        assert (await state())["route"] == (number, "running", job(2), "verify", started)
        outcome = await stages.execute(last, time.monotonic())

    assert outcome is Outcome.DONE
    assert visits == [
        ("scan", first, initial),
        ("verify", last, (number, "running", last.job, "verify", started)),
        ("report", last, (number, "running", last.job, "report", started)),
    ]
    assert (await state())["route"] == (number, "done", last.job, "report", started)
    assert await reason(number) is None


@pytest.mark.parametrize("saved", [None, "verify"], ids=["new", "continued"])
async def test_a528_empty_stage_list_rejects_new_and_continued_audits(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, saved: str | None
) -> None:
    """A528. Пустой список имеет приоритет даже при сохранённом имени этапа."""
    monkeypatch.setattr(stages, "STAGES", ())
    previous = {} if saved is None else {"stage": saved, "started_at": T0, "job_id": job(3)}
    await insert_committed(*BASE, audit("empty", **previous))
    work = await claim_work(committed, job(4))
    before = (await state())["empty"]
    assert before[:4] == (work.audit, "running", job(4), saved)
    assert before[4] is not None
    assert await reason(work.audit) is None

    outcome = await stages.execute(work, time.monotonic())
    assert outcome is Outcome.FAILED
    assert (await state())["empty"] == (work.audit, "failed", job(4), saved, before[4])
    assert await reason(work.audit) == "этапов аудита ещё нет"


@pytest.mark.parametrize(
    "result",
    [
        pytest.param({"outcome": "неизвестный исход"}, id="unknown"),
        pytest.param({"outcome": ""}, id="empty"),
        pytest.param({}, id="missing"),
        pytest.param({"outcome": None}, id="null"),
        pytest.param({"outcome": 1}, id="number"),
    ],
)
@pytest.mark.parametrize("ignore", [False, True], ids=["respect", "ignore"])
def test_invalid_saved_robots_outcome_prevents_crawl(
    result: dict[str, object], ignore: bool
) -> None:
    """Повреждённая запись robots.txt не разрешает начать обход при любом режиме."""
    with pytest.raises(crawl.RobotsUnavailableError):
        crawl._restore_rules(result, ignore)


def test_mypy_audits_crawl_and_ring(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Штатный mypy проверяет три исходника с конфигурацией backend."""
    monkeypatch.chdir(Path(__file__).resolve().parents[1])
    stdout, stderr, code = mypy.api.run(
        [
            "--config-file",
            "pyproject.toml",
            "--show-error-codes",
            "--no-color-output",
            "--no-pretty",
            "--cache-dir",
            str(tmp_path / "mypy"),
            "src/ai_geo_audit/api/audits.py",
            "src/ai_geo_audit/worker/crawl.py",
            "src/ai_geo_audit/queue/ring.py",
        ]
    )
    output = f"{stdout}\n{stderr}"
    errors = " | ".join(line for line in output.splitlines() if "error:" in line)
    diagnostics = f"mypy exit {code} | {errors}\nstdout:\n{stdout}\nstderr:\n{stderr}"
    assert code == 0, diagnostics
    assert "error:" not in diagnostics, diagnostics
