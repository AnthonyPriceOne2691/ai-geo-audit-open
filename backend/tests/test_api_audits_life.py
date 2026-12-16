"""Жизнь аудита в договоре списка и карточки (Ч3.4; A1837, A1838, `waits_for` из A1885): пометка
«вернулся после зависания», кого ждёт аудит на своём сайте и сколько аудитов пойдёт разом на деле.
Аудиты ставят сырые вставки; число живых копий — настоящий сторож на Redis теста."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import dbtools
import httpx
import pytest
import watchtools
from api_probes import PASS, build, client, use_database
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession
from test_api_audits_list import CREATED, USER, row
from test_audits_claim import parallel
from test_audits_models import BASE, insert_committed
from watchtools import World, put_copy

from ai_geo_audit.api import access
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.watch import loop

world = watchtools.world
on_stand = watchtools.on_stand


@pytest.fixture
def app(world: World, monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    """Приложение на базе и Redis теста; сторож — его, проходы делает тест."""
    use_database(monkeypatch, dbtools.own_url(), redis=world.url)
    made = build()
    made.dependency_overrides[access.working_user] = lambda: USER
    made.state.watcher = world.watcher
    return made


@pytest.fixture
async def api(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with client(app) as found:
        found.headers[access.TOKEN_HEADER] = PASS
        yield found


async def field(api: httpx.AsyncClient, name: str) -> dict[int, Any]:
    """Поле всех аудитов по номеру: в списке обоих видов и в карточке — одно и то же."""
    listed: dict[int, Any] = {}
    for view in ("current", "finished"):
        body = (await api.get(f"/api/audits?view={view}&limit=100")).json()
        listed |= {item["id"]: item[name] for item in body["items"]}
    cards = {number: (await api.get(f"/api/audits/{number}")).json()[name] for number in listed}
    assert cards == listed
    return listed


async def limit(api: httpx.AsyncClient) -> int | None:
    found: int | None = (await api.get("/api/audits")).json()["queue"]["limit"]
    return found


async def test_a1837_the_mark_lives_until_the_audit_ends(
    world: World, api: httpx.AsyncClient
) -> None:
    """A1837: вернувшийся после зависания ждёт, снова в работе, на паузе, ждёт подтверждения,
    остановлен сбоем — `after_hang` истинно; готов, отменён — ложно; возвращён после сбоя этапа —
    ложно; остановленному человек нажал «Продолжить» — ложно. Список и карточка — одно."""
    marked = ["queued", "running", "paused", "review", "failed", "done", "cancelled", "failed"]
    await insert_committed(
        *BASE,
        *(row(n, status, hung=True, returns=1) for n, status in enumerate(marked, 1)),
        row(9, "queued", returns=1),
    )
    async with AsyncSession(world.engine) as session:
        continued = await change_status(
            session, await session.get_one(Audit, 8), AuditStatus.QUEUED
        )
        await session.commit()
    assert continued.written
    expected = dict.fromkeys(range(1, 6), True) | dict.fromkeys(range(6, 10), False)
    assert await field(api, "after_hang") == expected


async def test_a1838_the_limit_is_what_goes_at_once(world: World, api: httpx.AsyncClient) -> None:
    """A1838: N = 3 — живых копий 2, 5 и 0: `queue.limit` — 2, 3 и `null`."""
    await parallel(world.engine, 3)
    seen = []
    for names in (("w1", "w2"), ("w1", "w2", "w3", "w4", "w5"), ()):
        for name in ("w1", "w2", "w3", "w4", "w5"):
            watchtools.drop_copy(world.client, name)
        for name in names:
            put_copy(world.client, name)
        await world.turn()
        seen.append(await limit(api))
    assert seen == [2, 3, None]


async def test_a1838_an_unknown_number_of_copies_leaves_n(
    world: World, api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1838: сторож ещё не сделал прохода — N; первый проход висит на Redis — список отвечает сразу
    и тоже N; после двух копий пять проходов подряд сорваны — снова N."""
    await parallel(world.engine, 3)
    before = await limit(api)
    hangs = asyncio.Event()

    async def stuck(*args: object) -> int:
        hangs.set()
        await asyncio.sleep(60)
        return 2

    with monkeypatch.context() as patched:
        patched.setattr(loop, "passage", stuck)
        turn = asyncio.create_task(world.watcher.turn())
        await hangs.wait()
        async with asyncio.timeout(5):
            during = await limit(api)
        turn.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await turn
    for name in ("w1", "w2"):
        put_copy(world.client, name)
    await world.turn()
    known = await limit(api)

    async def broken(*args: object) -> int:
        raise ValueError("сбой прохода")

    monkeypatch.setattr(loop, "passage", broken)
    await world.turn(4)
    four = await limit(api)
    await world.turn()
    assert (before, during, known, four, await limit(api)) == (3, 3, 2, 2, 3)


async def test_a1838_without_a_watcher_the_limit_is_n(
    world: World, app: FastAPI, api: httpx.AsyncClient
) -> None:
    """Сторож не запущен — приложение без жизненного цикла: `queue.limit` — N, ответ 200."""
    await parallel(world.engine, 3)
    app.state.watcher = None
    assert await limit(api) == 3


SITE = "x.example.org"


async def test_a1885_whom_the_second_of_a_site_waits_for(
    world: World, api: httpx.AsyncClient
) -> None:
    """A1885: сайт держит № 1 «в работе» — у № 2 `waits_for` 1, у № 1 и № 3 чужого сайта — `null`;
    № 1 ждёт срока после сбоя этапа — у № 2 по-прежнему 1; срок наступил, затем № 1 на паузе —
    `null` у всех."""
    await insert_committed(
        *BASE,
        row(1, "running", domain=SITE, started_at=CREATED),
        row(2, "queued", domain=SITE, language="de"),
        row(3, "queued"),
    )
    running = await field(api, "waits_for")
    later = datetime.now(UTC) + timedelta(hours=1)
    await watchtools.execute(
        "UPDATE audits SET status = 'queued', resume_at = $1 WHERE id = 1", later
    )
    resting = await field(api, "waits_for")
    await watchtools.execute("UPDATE audits SET resume_at = now() WHERE id = 1")
    due = await field(api, "waits_for")
    await watchtools.execute("UPDATE audits SET status = 'paused' WHERE id = 1")
    nobody = {1: None, 2: None, 3: None}
    assert (running, resting) == (nobody | {2: 1}, nobody | {2: 1})
    assert (due, await field(api, "waits_for")) == (nobody, nobody)


async def test_a1885_two_hold_the_site_and_the_running_one_is_named(
    world: World, api: httpx.AsyncClient
) -> None:
    """A1885: № 2 «в работе», № 1 снят с паузы до своего срока, ждёт ещё № 4 того же сайта — у обоих
    ждущих 2, хотя № 1 раньше по очереди; № 2 готов — № 4 ждёт № 1."""
    later = datetime.now(UTC) + timedelta(hours=1)
    await insert_committed(
        *BASE,
        row(1, "queued", domain=SITE, started_at=CREATED, resume_at=later, returns=1),
        row(2, "running", domain=SITE, language="de", started_at=CREATED),
        row(4, "queued", domain=SITE, language="pl"),
    )
    both = await field(api, "waits_for")
    await watchtools.execute("UPDATE audits SET status = 'done' WHERE id = 2")
    after = await field(api, "waits_for")
    assert (both, after) == ({1: 2, 2: None, 4: 2}, {1: None, 2: None, 4: 1})
