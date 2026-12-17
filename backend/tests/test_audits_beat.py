"""Отметка жизни аудита (Ч3.4; A1815–A1817): ставится сама — захватом, границей этапа и каждой
сверкой `hold`, не чаще раза в 15 с, часами базы в миг записи. Возраст отметки — записью в базу.
Ревизия жизни: колонки отметки, счёта, пометки и срока — вверх и вниз."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import asyncpg
import dbtools
import pytest
import watchtools
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import T0, audit, job, take
from test_audits_models import BASE, insert_committed
from test_worker_stages import listed
from watchtools import GONE, World, age, hanging, put_copy, row, seed

from ai_geo_audit.audits.hold import hold
from ai_geo_audit.worker import stage_list, stages
from ai_geo_audit.worker.stages import Ended, Outcome, Work

world = watchtools.world
on_stand = watchtools.on_stand
#: Отметка «сейчас»: моложе — с запасом на медленную машину.
FRESH = 5


async def test_a1815_the_claim_and_the_stage_boundary_set_the_mark(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1815: захват ставит отметку; на границе этапа старая — новая."""
    seen: list[float] = []

    async def first(work: Work) -> Ended:
        seen.append((await row())["age"])
        await age(16)
        return Ended.DONE

    async def second(work: Work) -> Ended:
        seen.append((await row())["age"])
        return Ended.DONE

    await seed(audit("a"))
    listed(monkeypatch, a=first, b=second)
    claimed = await take(committed, job(1))
    assert claimed.number is not None
    work = Work(committed, claimed.number, job(1))
    assert await stages.execute(work, time.monotonic(), stage_list.STAGES) is Outcome.DONE
    assert [0 <= found < FRESH for found in seen] == [True, True]


async def test_a1815_a_hold_renews_the_mark_not_more_often_than_every_15_seconds(
    committed: AsyncEngine,
) -> None:
    """A1815: `hold` с фиксацией: отметке 1 с — прежняя; 16 с — новая; чужая задача и откат
    отметку не меняют."""
    await seed(hanging())
    number = (await row())["id"]

    async def after(seconds: float, holder: int, *, commit: bool = True) -> bool:
        """Отметке `seconds`, `hold` задачей `holder`; → осталась ли прежней."""
        before = await age(seconds)
        async with AsyncSession(committed) as session:
            await hold(session, number, job(holder))
            await (session.commit() if commit else session.rollback())
        return bool((await row())["beat_at"] == before)

    kept = [
        await after(1, 1),
        await after(16, 1),
        await after(16, 2),
        await after(16, 1, commit=False),
    ]
    assert kept == [True, False, True, True]


async def test_a1815_the_mark_is_the_moment_of_the_write_not_of_the_transaction(
    committed: AsyncEngine,
) -> None:
    """A1815: транзакция началась раньше, чем `hold` получил строку, — отметка позже её начала:
    ожидание замка не старит её."""
    await seed(hanging())
    number = (await row())["id"]
    await age(60)
    async with AsyncSession(committed) as session:
        begun = (await session.execute(text("SELECT now()"))).scalar_one()
        await asyncio.sleep(0.3)
        await hold(session, number, job(1))
        await session.commit()
    assert ((await row())["beat_at"] - begun).total_seconds() >= 0.3


async def test_a1816_a_returned_audit_is_marked_by_the_claim_and_left_alone(
    world: World,
) -> None:
    """A1816: вернувшийся с отметкой часовой давности взят новой задачей; сразу проход — отметка —
    миг захвата, аудит не тронут."""
    await seed(audit("a", stage="b", started_at=T0, job_id=job(1), returns=1, hung=True))
    await age(3600)
    claimed = await take(world.engine, job(2))
    assert claimed.number is not None
    await world.turn()
    found = await row()
    assert (found["status"], found["job_id"], found["returns"]) == ("running", job(2), 1)
    assert 0 <= found["age"] < FRESH


async def test_a1816_an_empty_mark_is_set_by_the_pass_and_the_count_goes_from_it(
    world: World,
) -> None:
    """A1816: «в работе» с пустой отметкой, задача у живой копии и ни у кого: первый проход ставит
    отметку, и только; ещё проход через 181 с — возврат лишь там, где задачи нет ни у кого."""
    put_copy(world.client, "w1", job(1))
    await seed(hanging("a"), hanging("b", job_id=job(2)))
    await world.turn()
    first = await watchtools.rows()
    for name in ("a", "b"):
        assert (first[name]["status"], first[name]["returns"]) == ("running", 0)
        assert 0 <= first[name]["age"] < FRESH
        await age(GONE, name)
    await world.turn()
    second = await watchtools.rows()
    assert {name: found["status"] for name, found in second.items()} == {
        "a": "running",
        "b": "queued",
    }
    assert world.commands() == []


#: Ревизия жизни и ревизия до неё — литералами; номер — по голове main в миг слияния (L394).
LIFE, BEFORE_LIFE = "0026", "0025"
COLUMNS = {"beat_at", "returns", "hung", "resume_at"}
WHOLE = "SELECT to_jsonb(a) AS whole FROM audits a ORDER BY id"


async def whole() -> list[dict[str, Any]]:
    """Строки аудитов целиком, по номеру."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return [json.loads(found["whole"]) for found in await conn.fetch(WHOLE)]
    finally:
        await conn.close()


async def test_a1817_up_marks_the_running_one_and_down_leaves_the_rest() -> None:
    """A1817: вверх при идущем и ждущем: у идущего отметка — миг ревизии, счёт 0, пометки и срока
    нет; у ждущего отметки нет; вниз — колонок нет, прочее цело; на голове `alembic check` — 0."""
    try:
        await dbtools.empty_schema(dbtools.own_url())
        runs = {"до": dbtools.alembic("upgrade", BEFORE_LIFE)}
        await insert_committed(*BASE, watchtools.hanging("a"), watchtools.audit("b"))
        before = await whole()
        runs["вверх"] = dbtools.alembic("upgrade", LIFE)
        raised = await watchtools.rows()
        names = set((await whole())[0]) - set(before[0])
        runs["вниз"] = dbtools.alembic("downgrade", BEFORE_LIFE)
        after = await whole()
        runs["снова вверх"] = dbtools.alembic("upgrade", "head")
        runs["check"] = dbtools.alembic("check")
    finally:
        await dbtools.prepare()
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (names, after) == (COLUMNS, before)
    life = {name: (row["returns"], row["hung"], row["resume_at"]) for name, row in raised.items()}
    assert life == {"a": (0, False, None), "b": (0, False, None)}
    assert 0 <= raised["a"]["age"] < 60
    assert raised["b"]["beat_at"] is None
