"""Журнал правок справочника и наборов (A1212–A1214): каждая записанная правка — одна строка журнала
действий с автором в той же транзакции; нет строки — нет правки. Предпросмотр, отказ и исход без
записи журнал не пишут; в подробностях — ключи правок и номера версий, без значений и текстов.
"""

from __future__ import annotations

from typing import Any

import authtools
import httpx
import pytest
from authtools import accounts, hashes, pass_of  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import (
    client,
    edit,
    journal,
    load,
    people,  # noqa: F401 -- фикстура по имени
    revisions,
)
from test_api_reference_write import CHANGES
from test_sets_create import ids_of, raw_set, snapshot

from ai_geo_audit.access import journal as journal_module
from ai_geo_audit.access.models import User

#: Действия правок Ч2.3.
ACTIONS = (
    "reference_changed",
    "set_created",
    "set_saved",
    "set_discarded",
    "set_published",
    "set_archived",
    "set_described",
)


async def post(path: str, who: User, body: object) -> httpx.Response:
    async with client() as http:
        return await http.post(path, json=body, headers=pass_of(who))


async def test_a1212_a_written_edit_is_one_journal_entry_with_keys_only(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1212: запись справочника с `pm` — одна запись `reference_changed`: автор `user:<id m>`,
    предмет `reference:2`, подробности — номера редакций и ключи правок по порядку, без значений;
    у предпросмотра и отказов — устарело, правила данных, форма числа — записей нет."""
    await load()
    body = {"expected": 1, "changes": CHANGES}
    preview = await post("/api/reference/preview", people["m"], body)
    written = await post("/api/reference/changes", people["m"], body)
    stale = await post("/api/reference/changes", people["m"], body)
    rejected = await post(
        "/api/reference/changes",
        people["m"],
        {"expected": 2, "changes": [edit("77", "share_percent", "5")]},
    )
    invalid = await post(
        "/api/reference/changes",
        people["m"],
        {"expected": 2, "changes": [edit("92", "share_percent", "1e3")]},
    )
    statuses = [r.status_code for r in (preview, written, stale, rejected, invalid)]
    assert statuses == [200, 200, 409, 400, 422]
    assert await journal(*ACTIONS) == [
        (
            f"user:{people['m'].id}",
            "reference_changed",
            "reference:2",
            {
                "from": 1,
                "to": 2,
                "keys": ["92:importance", "92:share_percent", "92:param:max_seconds"],
            },
        )
    ]
    assert "13.5" not in str(await journal())


async def failing_journal(*args: Any, **kwargs: Any) -> None:
    raise RuntimeError("подмена: журнал")


async def test_a1213_a_journal_failure_rolls_back_the_reference_edit(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1213: запись журнала падает внутри правки справочника (подмена) — 500 `internal`; активна
    прежняя редакция, записей журнала нет."""
    await load()
    monkeypatch.setattr(journal_module, "write", failing_journal)
    response = await post(
        "/api/reference/changes", people["m"], {"expected": 1, "changes": CHANGES}
    )
    assert authtools.refused(response, "internal") == []
    assert (await revisions(), await journal(*ACTIONS)) == ([(1, "active", "file")], [])


async def test_a1213_a_journal_failure_rolls_back_the_set_step(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1213: запись журнала падает внутри шага набора (подмена) — 500 `internal`; набор тот же,
    записей журнала нет."""
    await load()
    set_id = await raw_set("Альфа", (1, "active", 0, ["91"]))
    before = await snapshot()
    monkeypatch.setattr(journal_module, "write", failing_journal)
    response = await post(f"/api/sets/{set_id}/description", people["m"], {"description": "н"})
    assert authtools.refused(response, "internal") == []
    assert (await snapshot(), await journal(*ACTIONS)) == (before, [])


async def test_a1214_each_set_step_writes_its_own_entry_and_no_write_writes_none(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1214: каждый шаг набора с записью — одна строка своего действия: автор, предмет
    `set:<id>`, номер и сохранения версии, у копии — версия-источник; у описания и у удалённого
    целиком набора версии в исходе нет — подробности пусты; повтор без записи (тот же состав,
    повторная публикация и архив, то же описание) строки не пишет."""
    await load()
    m = people["m"]
    author = f"user:{m.id}"
    created = await post(
        "/api/sets",
        m,
        {"name": "Альфа", "description": "", "codes": ["91"], "platform_models": "base"},
    )
    alpha = created.json()["set_id"]
    v1 = created.json()["version_id"]
    path = f"/api/sets/{alpha}"
    answers = [
        await post(f"{path}/draft", m, {"expected": [v1, 0], "codes": ["92"]}),
        await post(f"{path}/draft", m, {"expected": [v1, 1], "codes": ["92"]}),
        await post(f"{path}/publish", m, {"expected": [v1, 1]}),
        await post(f"{path}/publish", m, {"expected": [v1, 1]}),
        await post(f"{path}/description", m, {"description": "о"}),
        await post(f"{path}/description", m, {"description": "о"}),
        await post("/api/sets/copies", m, {"version_id": v1, "name": "Копия"}),
        await post(f"{path}/archive", m, {"expected_active": 1}),
        await post(f"{path}/archive", m, {"expected_active": 1}),
    ]
    written = [answer.json()["written"] for answer in answers]
    assert written == [True, False, True, False, True, False, True, True, False]
    copy_id, _ = await ids_of("Копия")
    beta = await raw_set("Бета", (1, "draft", 0, ["91"]))
    _, (b1,) = await ids_of("Бета")
    gone = await post(f"/api/sets/{beta}/discard", m, {"expected": [b1, 0]})
    assert gone.json()["written"] is True
    subject = f"set:{alpha}"
    assert await journal(*ACTIONS) == [
        (author, "set_created", subject, {"number": 1, "saves": 0}),
        (author, "set_saved", subject, {"number": 1, "saves": 1}),
        (author, "set_published", subject, {"number": 1, "saves": 1}),
        (author, "set_described", subject, {}),
        (author, "set_created", f"set:{copy_id}", {"number": 1, "saves": 0, "source": v1}),
        (author, "set_archived", subject, {"number": 1, "saves": 1}),
        (author, "set_discarded", f"set:{beta}", {}),
    ]
