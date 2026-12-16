"""Исполнитель этапов (Ч3.3б; A525–A528 исполнителем напрямую): этапы-заглушки теста, граница —
одна фиксация, мягкий срок — от захвата этой задачей, причина сбоя — классом, без текста
исключения. Аудиты — сырые вставки с фиксацией (`test_audits_claim`), захват — `claim` номером
`ring-…` с первым этапом «a»; rq и звонка здесь нет — задачу и звонок судит
`test_worker_audit_run.py`."""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import dbtools
import pytest
import watchtools
from rq.timeouts import JobTimeoutException
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import audit, job, reason, state, take
from test_audits_models import BASE, insert_committed

from ai_geo_audit.audits.models import Audit
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.worker import stage_list, stages, stop
from ai_geo_audit.worker.stages import Ended, Outcome, Stage, Work

pytestmark = pytest.mark.usefixtures("hang_dump")

Run = Callable[[Work], Awaitable[Ended]]
#: Остановка аудита ставит сообщение инженеру (Ч3.4) — в Redis теста, а не машины.
on_stand = watchtools.on_stand
pytestmark = pytest.mark.usefixtures("on_stand")


@pytest.fixture(autouse=True)
def clean_stop() -> Iterator[None]:
    """Флаг остановки чистый до и после теста."""
    stop._requested.clear()
    yield
    stop._requested.clear()


def listed(monkeypatch: pytest.MonkeyPatch, **runs: Run) -> None:
    """Список этапов теста — по порядку имён."""
    found = tuple(Stage(name, f"этап {name}", run) for name, run in runs.items())
    monkeypatch.setattr(stage_list, "STAGES", found)


async def done(work: Work) -> Ended:
    return Ended.DONE


async def go(engine: AsyncEngine, first: str | None = "a") -> tuple[int, Outcome]:
    """Захват ждущего задачей `job(1)` и исполнитель с мигом захвата: номер аудита и исход."""
    claimed = await take(engine, job(1), first)
    assert claimed.number is not None, claimed
    work = Work(engine, claimed.number, job(1))
    return claimed.number, await stages.execute(work, time.monotonic(), stage_list.STAGES)


async def row(name: str = "first") -> tuple[Any, ...]:
    """Статус, номер задачи, этап аудита — новым соединением."""
    return (await state())[name][1:4]


#: Каждая таблица схемы `public` строками (`query_to_xml`) — как `redis_text()` читает весь Redis:
#: строки аудитов, отметки шагов (`audit_steps.error`, Ч3.1в) и таблицы, что появятся позже.
EVERYTHING = (
    "SELECT string_agg(query_to_xml(format('SELECT * FROM %I.%I', schemaname, tablename), true,"
    " false, '')::text, ' ') FROM pg_tables WHERE schemaname = 'public'"
)


async def everything() -> str:
    """Вся база теста текстом — для поиска метки (A526: метки нет в базе)."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        found: str | None = await conn.fetchval(EVERYTHING)
        return found or ""
    finally:
        await conn.close()


async def test_a525_stages_go_in_order_with_their_name_in_the_row_and_end_done(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A525 (1), исполнителем: «a», затем «b»; перед каждым — имя этапа в строке аудита и «в
    работе»; итог — «готов»."""
    seen: list[tuple[str, tuple[Any, ...]]] = []

    def stage(name: str) -> Run:
        async def run(work: Work) -> Ended:
            seen.append((name, await row()))
            return Ended.DONE

        return run

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=stage("a"), b=stage("b"))
    _, ended = await go(committed)
    assert ended is Outcome.DONE
    assert seen == [("a", ("running", job(1), "a")), ("b", ("running", job(1), "b"))]
    assert await row() == ("done", job(1), "b")


async def test_a525_an_audit_paused_during_a_is_lost_at_the_boundary_without_a_write(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A525 (4), исполнителем: пока идёт «a», другое соединение — «в работе → на паузе»; на
    границе перед «b» записи нет: «на паузе», этап «a»; «b» не начат; исход — «потерян»."""
    started: list[Work] = []

    async def pause(work: Work) -> Ended:
        async with AsyncSession(committed, expire_on_commit=False) as session:
            await change_status(session, await session.get_one(Audit, work.audit), "paused")
            await session.commit()
        return Ended.DONE

    async def never(work: Work) -> Ended:
        started.append(work)
        return Ended.DONE

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=pause, b=never)
    _, ended = await go(committed)
    assert (ended, started) == (Outcome.LOST, [])
    assert await row() == ("paused", job(1), "a")


async def test_a526_a_failing_stage_stops_the_audit_by_class_without_the_text(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A526 (1), исполнителем: «b» бросает исключение с меткой, продолжений больше нет (Ч3.4: счёт
    2) — «остановлен сбоем», этап «b», причина «этап b: сбой ValueError»; метки нет в базе и в
    журнале, в журнале — этап и класс."""
    mark = secrets.token_hex(16)

    async def fails(work: Work) -> Ended:
        raise ValueError(mark)

    await insert_committed(*BASE, audit("first", returns=2))
    listed(monkeypatch, a=done, b=fails)
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.worker"):
        number, ended = await go(committed)
    assert ended is Outcome.FAILED
    assert await row() == ("failed", job(1), "b")
    assert await reason(number) == "этап b: сбой ValueError"
    base = await everything()
    assert ("этап b: сбой ValueError" in base, mark in base) == (True, False)
    assert mark not in caplog.text
    said = [r.getMessage() for r in caplog.records if r.name == "ai_geo_audit.worker"]
    assert [line.split(";")[0] for line in said] == ["этап b: сбой ValueError"]


async def test_a526_the_soft_deadline_out_during_a_stops_the_audit_before_b(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A526 (2), исполнителем: срок выходит, пока идёт «a», — «b» не начат: «остановлен сбоем»,
    этап «b», причина «этап b: мягкий срок вышел»."""
    started: list[Work] = []

    async def slow(work: Work) -> Ended:
        await asyncio.sleep(0.3)
        return Ended.DONE

    async def never(work: Work) -> Ended:
        started.append(work)
        return Ended.DONE

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=slow, b=never)
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 0.2)
    number, ended = await go(committed)
    assert (ended, started) == (Outcome.FAILED, [])
    assert await row() == ("failed", job(1), "b")
    assert await reason(number) == "этап b: мягкий срок вышел"


async def test_the_soft_deadline_out_wins_over_the_stop_flag_at_the_boundary(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Срок раньше флага (Р4 плана): «a» идёт дольше мягкого срока и ставит флаг остановки — на
    границе «остановлен сбоем», этап «b», причина «этап b: мягкий срок вышел», «b» не начат:
    остановка выката не отменяет вышедший срок."""
    started: list[Work] = []

    async def slow_then_stop(work: Work) -> Ended:
        await asyncio.sleep(0.3)
        stop._requested.set()
        return Ended.DONE

    async def never(work: Work) -> Ended:
        started.append(work)
        return Ended.DONE

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=slow_then_stop, b=never)
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 0.2)
    number, ended = await go(committed)
    assert (ended, started) == (Outcome.FAILED, [])
    assert await row() == ("failed", job(1), "b")
    assert await reason(number) == "этап b: мягкий срок вышел"


async def test_a526_the_soft_deadline_counts_from_this_claim_not_from_the_first(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A526 (2), исполнителем: продолженный аудит — время первого захвата сутки назад, срок —
    минута: «готов»."""
    day_ago = datetime.now(UTC) - timedelta(days=1)
    await insert_committed(*BASE, audit("first", started_at=day_ago, stage="a", job_id=job(9)))
    listed(monkeypatch, a=done, b=done)
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 60.0)
    _, ended = await go(committed)
    assert ended is Outcome.DONE
    assert await row() == ("done", job(1), "b")


async def test_a527_a_stage_that_sees_the_stop_flag_returns_the_audit_to_the_queue(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A527 (1), исполнителем: «a» видит флаг остановки и возвращает «остановлен» — «в работе → в
    очереди», этап «a» и время первого захвата прежние; следующий захват берёт аудит первым и
    начинает с «a»."""

    async def stops(work: Work) -> Ended:
        stop._requested.set()
        return Ended.STOPPED

    await insert_committed(*BASE, audit("first"), audit("second", minute=1))
    listed(monkeypatch, a=stops, b=done)
    number, ended = await go(committed)
    first_claim = (await state())["first"][4]
    assert first_claim is not None
    assert ended is Outcome.QUEUED
    assert await row() == ("queued", job(1), "a")
    assert (await take(committed, job(2))).number == number
    assert await row() == ("running", job(2), "a")
    assert (await state())["first"][4] == first_claim


async def test_a527_a_stop_flag_after_a_returns_the_audit_at_the_boundary_with_b(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A527 (2), исполнителем: флаг ставится, когда «a» кончен, — на границе этап «b», «в
    очереди»; следующий захват начинает с «b»."""
    started: list[Work] = []

    async def then_stop(work: Work) -> Ended:
        stop._requested.set()
        return Ended.DONE

    async def never(work: Work) -> Ended:
        started.append(work)
        return Ended.DONE

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=then_stop, b=never)
    number, ended = await go(committed)
    assert (ended, started) == (Outcome.QUEUED, [])
    assert await row() == ("queued", job(1), "b")
    assert (await take(committed, job(2))).number == number
    assert await row() == ("running", job(2), "b")


async def test_a528_the_battle_list_is_empty_and_fails_the_audit_in_words(
    committed: AsyncEngine,
) -> None:
    """A528 (1), исполнителем: боевой список пуст — по В5 «остановлен сбоем», причина «этапов
    аудита ещё нет»."""
    assert stage_list.STAGES == ()
    await insert_committed(*BASE, audit("first"))
    number, ended = await go(committed, first=None)
    assert ended is Outcome.FAILED
    assert await row() == ("failed", job(1), None)
    assert await reason(number) == "этапов аудита ещё нет"


async def test_a528_a_stage_not_in_the_list_fails_the_audit_in_words(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A528 (2), исполнителем: этапы «a» и «b», в строке аудита — этап «z»: «остановлен сбоем»,
    причина «этап z: нет в списке этапов»."""
    day_ago = datetime.now(UTC) - timedelta(days=1)
    await insert_committed(*BASE, audit("first", started_at=day_ago, stage="z", job_id=job(9)))
    listed(monkeypatch, a=done, b=done)
    number, ended = await go(committed)
    assert ended is Outcome.FAILED
    assert await row() == ("failed", job(1), "z")
    assert await reason(number) == "этап z: нет в списке этапов"


async def test_the_task_ceiling_in_a_stage_goes_out_and_is_not_a_stage_failure(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Р6, исполнителем: потолок задачи внутри «b» — наружу, не «сбой этапа»: исход потолка пишет
    задача; в строке — «в работе», этап «b», причины нет."""

    async def ceiling(work: Work) -> Ended:
        raise JobTimeoutException

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=done, b=ceiling)
    with pytest.raises(JobTimeoutException):
        await go(committed)
    number = (await state())["first"][0]
    assert await row() == ("running", job(1), "b")
    assert await reason(number) is None
