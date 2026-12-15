"""Замок строки учётки в крючке предела правок (Ч2.3, К8: замок — 503 `busy`).

Предел ожидания писатель ставит на всю транзакцию, и замок строки учётки в крючке предела ждёт под
ним же. Строку держат дольше предела — правка справочника и шаг набора отказывают одним видом,
503 `busy` с `Retry-After`, как у замков данных; ничего не записано. Пример спеки называет замки
справочника и наборов, этот случай — строка учётки: номера примера у теста нет.
"""

from __future__ import annotations

import asyncpg
import dbtools
import pytest
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import (
    journal,
    load,
    people,  # noqa: F401 -- фикстура по имени
    revisions,
    shaped,
)
from test_api_change_limit import post, reference_edit
from test_sets_create import raw_set, snapshot

from ai_geo_audit.access.models import User
from ai_geo_audit.reference import store
from ai_geo_audit.sets import service


async def test_the_account_row_held_past_the_wait_is_busy_for_both_writers(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Строку `m` держит другая транзакция дольше предела ожидания (подменён на 1 с): правка
    справочника и шаг набора ждут её в крючке предела — оба 503 `busy` по образцу; редакция,
    наборы и журнал те же."""
    await load()
    monkeypatch.setattr(store, "LOCK_WAIT_SECONDS", 1)
    monkeypatch.setattr(service, "LOCK_WAIT_SECONDS", 1)
    m = people["m"]
    set_id = await raw_set("Альфа", (1, "active", 0, ["91"]))
    before = (await revisions(), await snapshot(), len(await journal()))
    holder = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with holder.transaction():
            await holder.execute("SELECT id FROM users WHERE id = $1 FOR NO KEY UPDATE", m.id)
            edited = await post("/api/reference/changes", m, reference_edit(1, "20"))
            stepped = await post(f"/api/sets/{set_id}/description", m, {"description": "н"})
    finally:
        await holder.close()
    assert [shaped(answer, "busy") for answer in (edited, stepped)] == [[], []]
    assert (await revisions(), await snapshot(), len(await journal())) == before
