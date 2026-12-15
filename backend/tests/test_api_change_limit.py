"""Предел правок (A1216, A1217): не больше 60 записей справочника и наборов в час на учётку;
следующая — 429 `too-many-changes` и через сколько секунд можно снова. Счёт — по журналу правок
под замком учётки; предпросмотр и исход без записи не считаются, записи других действий и других
учёток — тоже. Журнал до предела ставят вставки со своим временем: журнал только дописывается,
вставка — его обычная запись.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import asyncpg
import dbtools
import httpx
from authtools import accounts, hashes, pass_of  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import (
    client,
    edit,
    journal,
    load,
    people,  # noqa: F401 -- фикстура по имени
    revisions,
    shaped,
)
from test_api_change_journal import ACTIONS
from test_sets_create import raw_set, snapshot

from ai_geo_audit.access.models import User

#: Предел — слово владельца 2026-12-14: записей в час на учётку.
LIMIT = 60
ENTRY = (
    "INSERT INTO audit_log (at, author, action, subject, details)"
    " VALUES ($1, $2, $3, 'set:1', '{}')"
)


async def seed(author: str, ages: list[float], action: str = "set_saved") -> None:
    """Записи журнала `author` с возрастом `ages` секунд от «сейчас»."""
    now = datetime.now(UTC)
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        rows = [(now - timedelta(seconds=age), author, action) for age in ages]
        await conn.executemany(ENTRY, rows)
    finally:
        await conn.close()


async def post(path: str, who: User, body: object) -> httpx.Response:
    async with client() as http:
        return await http.post(path, json=body, headers=pass_of(who))


def reference_edit(expected: int, share: str) -> dict[str, object]:
    return {"expected": expected, "changes": [edit("92", "share_percent", share)]}


async def test_a1216_the_61st_write_in_an_hour_is_refused_with_retry_after(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1216: у `m` 60 записей правок за час, старейшая — 3000 с назад; 61-я — правка справочника и
    шаг набора — 429 `too-many-changes` по образцу, `Retry-After` — секунды до выхода старейшей из
    окна (около 600); ничего не записано; `a` в то же время пишет."""
    await load()
    set_id = await raw_set("Альфа", (1, "active", 0, ["91"]))
    m, a = people["m"], people["a"]
    await seed(f"user:{m.id}", [3000.0] + [10.0] * (LIMIT - 1))
    before = (await revisions(), await snapshot(), len(await journal()))
    edited = await post("/api/reference/changes", m, reference_edit(1, "20"))
    stepped = await post(f"/api/sets/{set_id}/description", m, {"description": "н"})
    assert [shaped(answer, "too-many-changes") for answer in (edited, stepped)] == [[], []]
    waits = [int(answer.headers["retry-after"]) for answer in (edited, stepped)]
    assert all(595 <= wait <= 600 for wait in waits), waits
    assert (await revisions(), await snapshot(), len(await journal())) == before
    other = await post("/api/reference/changes", a, reference_edit(1, "20"))
    assert other.status_code == 200, other.text


async def test_a1216_other_actions_and_old_entries_do_not_count(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1216: 59 записей правок `m` в окне, одна — старше часа, 20 записей входа `m` и 60 правок
    `a` в окне — 60-я запись `m` проходит: считаются только правки своей учётки за последний час;
    следующая — 429."""
    await load()
    m, a = people["m"], people["a"]
    await seed(f"user:{m.id}", [3700.0] + [100.0] * (LIMIT - 1))
    await seed(f"user:{m.id}", [50.0] * 20, action="login")
    await seed(f"user:{a.id}", [50.0] * LIMIT, action="reference_changed")
    first = await post("/api/reference/changes", m, reference_edit(1, "20"))
    second = await post("/api/reference/changes", m, reference_edit(2, "21"))
    assert first.status_code == 200, first.text
    assert shaped(second, "too-many-changes") == []


async def test_a1216_two_writes_at_the_limit_at_once_pass_one(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1216: у `m` 59 записей в окне; две записи наборов разом — одна 200, другая 429: счёт идёт
    под замком учётки."""
    await load()
    m = people["m"]
    alpha = await raw_set("Альфа", (1, "active", 0, ["91"]))
    beta = await raw_set("Бета", (1, "active", 0, ["91"]))
    await seed(f"user:{m.id}", [100.0] * (LIMIT - 1))
    both = await asyncio.gather(
        post(f"/api/sets/{alpha}/description", m, {"description": "а"}),
        post(f"/api/sets/{beta}/description", m, {"description": "б"}),
    )
    assert sorted(answer.status_code for answer in both) == [200, 429]
    assert len(await journal(*ACTIONS)) == LIMIT


async def test_a1216_a_reference_edit_and_a_set_step_at_once_pass_one(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1216: у `m` 59 записей в окне; правка справочника и шаг набора разом — замки данных у них
    разные (`REFERENCE` и `CHECK_SETS`), друг за другом их ставит только замок строки учётки.
    Строку `m` держит своя транзакция теста (`FOR NO KEY UPDATE`, как у предела); оба запроса ждут
    её, затем замок снят — один 200, другой 429; записей правок — 60."""
    await load()
    m = people["m"]
    set_id = await raw_set("Альфа", (1, "active", 0, ["91"]))
    await seed(f"user:{m.id}", [100.0] * (LIMIT - 1))
    holder = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        lock = holder.transaction()
        await lock.start()
        await holder.execute("SELECT id FROM users WHERE id = $1 FOR NO KEY UPDATE", m.id)
        both = asyncio.gather(
            post("/api/reference/changes", m, reference_edit(1, "20")),
            post(f"/api/sets/{set_id}/description", m, {"description": "н"}),
        )
        waiting = await dbtools.row_waiters(2, timeout=5)
        await lock.rollback()
        answers: list[httpx.Response] = await both
    finally:
        await holder.close()
    assert waiting == 2
    assert sorted(answer.status_code for answer in answers) == [200, 429]
    assert len(await journal(*ACTIONS)) == LIMIT


async def test_a1217_preview_and_no_write_are_free_and_the_window_moves(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1217: `m` у предела (60 в окне, старейшая — 3000 с назад): предпросмотр и шаг без записи —
    200 и не считаются; когда старейшая вышла из окна (у `us` — 60 записей, старейшая старше
    часа) — запись 200."""
    await load()
    m = people["m"]
    set_id = await raw_set("Альфа", (1, "active", 0, ["91"]), description="то же")
    await seed(f"user:{m.id}", [3000.0] + [10.0] * (LIMIT - 1))
    preview = await post("/api/reference/preview", m, reference_edit(1, "20"))
    same = await post(f"/api/sets/{set_id}/description", m, {"description": "то же"})
    assert (preview.status_code, same.status_code, same.json()["written"]) == (200, 200, False)
    assert len(await journal(*ACTIONS)) == LIMIT
    # журнал только дописывается: «окно сдвинулось» — у учётки `us` та же история, но её
    # старейшая запись старше часа
    moved = people["us"]
    await seed(f"user:{moved.id}", [3601.0] + [10.0] * (LIMIT - 1))
    after = await post("/api/reference/changes", moved, reference_edit(1, "20"))
    assert after.status_code == 200, after.text
