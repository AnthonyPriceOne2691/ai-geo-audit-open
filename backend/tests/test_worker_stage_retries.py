"""Сбой этапа и остановки воркером (Ч3.4; A1828, A1829): два продолжения со сроком, третий раз —
остановка; где повтор не поможет — остановка сразу. Сообщение инженеру — одно, на остановку."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator

import pytest
import watchtools
from test_audits_claim import T0, audit, job, take
from test_worker_stages import done, listed
from watchtools import World, execute, row, seed

from ai_geo_audit.audits.claim import NOT_YET
from ai_geo_audit.worker import jobs, stage_list, stages, stop
from ai_geo_audit.worker.stages import Ended, Outcome, Work

pytestmark = pytest.mark.usefixtures("hang_dump")

world = watchtools.world
on_stand = watchtools.on_stand


@pytest.fixture(autouse=True)
def clean_stop() -> Iterator[None]:
    """Флаг остановки чистый до и после теста."""
    stop._requested.clear()
    yield
    stop._requested.clear()


async def fails(work: Work) -> Ended:
    raise ValueError("текст сбоя")


async def run(world: World, n: int) -> Outcome:
    """Захват ждущего задачей `job(n)` и исполнитель."""
    claimed = await take(world.engine, job(n))
    assert claimed.number is not None, claimed
    work = Work(world.engine, claimed.number, job(n))
    return await stages.execute(work, time.monotonic(), stage_list.STAGES)


async def test_a1828_a_failing_stage_is_continued_twice_and_then_stopped(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1828: 1-й и 2-й сбой — «в очереди», раньше 60 с и 300 с не берётся, другой ждущий берётся
    сразу; пометки и тревоги нет; 3-й — «остановлен сбоем», причина прежняя, тревога одна."""
    listed(monkeypatch, a=fails)
    await seed(audit("a"), audit("next", minute=1))
    outcomes, pauses = [], []
    for n in (1, 2, 3):
        outcomes.append(await run(world, n))
        found = await row()
        pauses.append(found["later"])
        assert (found["hung"], len(world.alerts())) == (False, 1 if n == 3 else 0)
        if n == 1:
            taken = await take(world.engine, job(9))
            assert taken.number == (await row("next"))["id"]
            await execute("UPDATE audits SET status = 'done' WHERE id = $1", taken.number)
            early = await take(world.engine, job(8))
            assert (early.number, early.words) == (None, NOT_YET)
        await execute("UPDATE audits SET resume_at = now() WHERE resume_at IS NOT NULL")
    assert outcomes == [Outcome.LATER, Outcome.LATER, Outcome.FAILED]
    assert 55 < pauses[0] <= 60
    assert 295 < pauses[1] <= 300
    last = await row()
    assert (last["status"], last["reason"]) == ("failed", "этап a: сбой ValueError")
    [text] = world.alerts()
    assert "СБОЙ: аудит №" in text
    assert "ValueError" not in text
    assert "example" not in text
    assert "текст сбоя" not in caplog.text


async def soft_late(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    listed(monkeypatch, a=done)
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 0.0)
    assert await run(world, 1) is Outcome.FAILED


async def no_stages(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    listed(monkeypatch)
    assert await run(world, 1) is Outcome.FAILED


async def not_listed(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    listed(monkeypatch, b=done)
    assert await run(world, 1) is Outcome.FAILED


async def ceiling(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    claimed = await take(world.engine, job(1))
    assert claimed.number is not None
    await asyncio.to_thread(asyncio.run, jobs._ceiling(job(1), [claimed.number]))


STOPS = {
    "этапов нет": (no_stages, "этапов аудита ещё нет"),
    "этапа нет в списке": (not_listed, "этап a: нет в списке этапов"),
    "вышел мягкий срок": (soft_late, "этап a: мягкий срок вышел"),
    "вышел потолок задачи": (ceiling, "этап a: срок задачи вышел"),
}


@pytest.mark.parametrize("stop_by", STOPS)
async def test_a1829_where_a_retry_does_not_help_the_audit_stops_at_once(
    world: World, monkeypatch: pytest.MonkeyPatch, stop_by: str
) -> None:
    """A1829: сразу «остановлен сбоем», продолжений нет, тревога одна."""
    act, reason = STOPS[stop_by]
    await seed(audit("a"))
    await act(world, monkeypatch)
    found = await row()
    assert (found["status"], found["reason"], found["returns"]) == ("failed", reason, 0)
    [text] = world.alerts()
    assert f"СБОЙ: аудит № {found['id']} остановлен" in text


async def test_the_stop_names_the_last_sign_before_the_failure(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Время в команде журнала — последняя отметка до сбоя, а не миг записи остановки: сверка
    `hold` отмечает жизнь сама."""

    async def long_then_fails(work: Work) -> Ended:
        await watchtools.age(600)
        raise ValueError

    listed(monkeypatch, a=long_then_fails)
    await seed(audit("a", stage="a", started_at=T0, job_id=job(7), returns=2))
    assert await run(world, 1) is Outcome.FAILED
    beat = (await row())["beat_at"]
    [text] = world.alerts()
    assert beat.strftime("%Y-%m-%d %H:%M") not in text
