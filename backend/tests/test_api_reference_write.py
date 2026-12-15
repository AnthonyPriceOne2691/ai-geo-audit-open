"""Правка справочника по HTTP (A1193–A1198): предпросмотр «было — станет» ничего не пишет, запись —
новая редакция с источником «правка»; правка по устаревшей редакции — 409 `conflict`; отказ правил
данных — 400 `rejected` со всеми причинами разом; форма числа — 422 `invalid` до слоя данных;
замок, сбой записи и сбой фиксации — 503 `busy`, 500 `internal`, 503 `unavailable`. Справочник —
Ф, тексты отчёта и причин — слова слоя данных Ч2.1б литералами.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

import asyncpg
import authtools
import dbtools
import httpx
import pytest
from authtools import accounts, hashes, pass_of  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import (
    client,
    edit,
    load,
    people,  # noqa: F401 -- фикстура по имени
    reasons,
    revisions,
    row_of,
    shaped,
)
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.models import User
from ai_geo_audit.api import changes
from ai_geo_audit.reference import store
from ai_geo_audit.storage import locks

#: Правки A1193: важность, доля и порог `92`.
CHANGES = [
    edit("92", "importance", "critical"),
    edit("92", "share_percent", "13.5"),
    edit("92", "param:max_seconds", "5"),
]
#: Отчёт A1193 — строки «было — станет» по порядку правок и «редакция 1 → 2».
LINES = [
    "92 · важность: Важно → Критично",
    "92 · доля: 37 % → 13.5 %",
    "92 · max_seconds 3 → 5 с",
    "редакция 1 → 2",
]
ONE = [(1, "active", "file")]


async def post(path: str, who: User, body: object) -> httpx.Response:
    """Запрос записи справочника `path` от учётки `who`."""
    async with client() as http:
        return await http.post(f"/api/reference/{path}", json=body, headers=pass_of(who))


async def test_a1193_preview_reports_old_and_new_and_writes_nothing(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1193: `preview` с `pm`, `expected` 1 — 200: `lines` — три строки «было — станет» по
    порядку правок и «редакция 1 → 2», `number` 2; после — активна редакция 1, редакций одна."""
    await load()
    response = await post("preview", people["m"], {"expected": 1, "changes": CHANGES})
    assert (response.status_code, response.json()) == (200, {"lines": LINES, "number": 2})
    assert response.headers["cache-control"] == "no-store"
    assert await revisions() == ONE


async def test_a1194_changes_write_revision_2_from_an_edit(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1194: то же тело в `changes` — 200, те же `lines`, `number` 2; активна редакция 2 с
    источником `edit`, редакция 1 — в архиве; у `92` важность, доля и порог — новые."""
    await load()
    response = await post("changes", people["m"], {"expected": 1, "changes": CHANGES})
    assert (response.status_code, response.json()) == (200, {"lines": LINES, "number": 2})
    assert await revisions() == [(1, "archived", "file"), (2, "active", "edit")]
    assert await row_of(2, "92") == ("critical", Decimal("13.5"), [("max_seconds", Decimal("5"))])


async def test_a1195_a_stale_revision_is_a_conflict_and_two_at_once_write_once(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1195: после записи то же тело с `expected` 1 — в `preview` и в `changes` — 409 `conflict`
    по образцу, редакций две; две записи разом по редакции 2 — одна 200, другая 409, редакций
    три."""
    await load()
    body = {"expected": 1, "changes": CHANGES}
    assert (await post("changes", people["m"], body)).status_code == 200
    stale = [await post(path, people["m"], body) for path in ("preview", "changes")]
    assert [shaped(answer, "conflict") for answer in stale] == [[], []]
    assert len(await revisions()) == 2
    again = {"expected": 2, "changes": [edit("92", "share_percent", "20")]}
    both = await asyncio.gather(
        post("changes", people["m"], again), post("changes", people["a"], again)
    )
    assert sorted(answer.status_code for answer in both) == [200, 409]
    assert len(await revisions()) == 3


async def test_a1196_all_data_reasons_come_at_once_in_order_of_changes(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1196: одно тело `changes` с `pm`, `expected` 1, семь негодных правок и одна годная — 400
    `rejected` по образцу; `reasons` — семь причин слоя данных по порядку правок, у каждой `field`
    `null`; ничего не записано."""
    await load()
    body = {
        "expected": 1,
        "changes": [
            edit("77", "share_percent", "5"),
            edit("91", "share_percent", "5"),
            edit("92", "param:max_seconds", "61"),
            edit("92", "importance", "critical"),
            edit("92", "importance", "critical"),
            edit("92", "norm", "1"),
            edit("92", "share_percent", "37"),
            edit("93", "importance", "Критично"),
        ],
    }
    response = await post("changes", people["m"], body)
    assert shaped(response, "rejected") == []
    assert reasons(response) == [
        "кода 77 нет в редакции 1",
        "91 · у проверки по сайту доли нет",
        "92 · max_seconds: 61 вне пределов 0.1–60 с",
        "92 · важность: правка повторяется",
        "тексты строки этой функцией не правятся",
        "92 · доля: значение то же — ничего не меняется",
        "93 · важность — Критично, Важно или Низкий приоритет",
    ]
    assert await revisions() == ONE


#: Негодные формы числа доли `92` — каждая отдельным телом (A1197).
BAD_VALUES: list[object] = [5, "1e3", "NaN", "-1", "5,5", " 5", ""]


@pytest.mark.parametrize("value", BAD_VALUES, ids=repr)
async def test_a1197_a_number_in_a_wrong_form_is_invalid_before_the_data_layer(
    value: object,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1197: доля `92` числом JSON, степенью, не-числом, со знаком, с запятой, с пробелом и
    пустой — 422 `invalid`, одна ошибка: `type` `value_format`, `loc` — до значения; ничего не
    записано. У важности форма не судится: её судит слой данных списком причин."""
    await load()
    body = {"expected": 1, "changes": [edit("92", "share_percent", value)]}
    response = await post("changes", people["m"], body)
    assert response.status_code == 422
    assert response.json()["errors"] == [
        {"loc": ["body", "changes", 0, "value"], "type": "value_format"}
    ]
    assert await revisions() == ONE


def bodies() -> dict[str, Any]:
    """Тела A1197 с ошибкой схемы, не формы числа."""
    one = edit("92", "share_percent", "5")
    return {
        "empty-changes": {"expected": 1, "changes": []},
        "too-many-changes": {"expected": 1, "changes": [one] * 1001},
        "expected-true": {"expected": True, "changes": [one]},
        "extra-field": {"expected": 1, "changes": [one], "reason": "п"},
        "extra-field-in-change": {"expected": 1, "changes": [one | {"unit": "s"}]},
    }


@pytest.mark.parametrize("case", sorted(bodies()))
async def test_a1197_a_body_out_of_schema_is_invalid(
    case: str,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1197: `changes` пуст, 1001 правка, `expected` `true`, лишнее поле тела и правки — 422
    `invalid` по образцу формы (у ошибок только `loc` и `type`); ничего не записано."""
    await load()
    response = await post("changes", people["m"], bodies()[case])
    found = response.json()
    assert (response.status_code, found["kind"]) == (422, "invalid")
    assert found["errors"] and all(set(item) == {"loc", "type"} for item in found["errors"])
    assert await revisions() == ONE


async def test_a1198_a_held_lock_is_busy_with_retry_after(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1198: замок справочника держит другая транзакция дольше предела ожидания (подменён на 1 с)
    — 503 `busy` по образцу с `Retry-After`; редакция та же."""
    await load()
    monkeypatch.setattr(store, "LOCK_WAIT_SECONDS", 1)
    holder = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with holder.transaction():
            await holder.execute("SELECT pg_advisory_xact_lock($1)", locks.REFERENCE)
            response = await post("changes", people["m"], {"expected": 1, "changes": CHANGES})
    finally:
        await holder.close()
    assert shaped(response, "busy") == []
    assert await revisions() == ONE


async def test_a1198_a_failure_while_writing_is_internal_without_its_text(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1198: вставка строки падает (подмена) — 500 `internal` по образцу, текста исключения в
    ответе нет; редакция та же."""
    await load()

    async def fails(*args: object, **kwargs: object) -> int:
        raise RuntimeError("подмена: строка 92")

    monkeypatch.setattr(store, "insert_row", fails)
    response = await post("changes", people["m"], {"expected": 1, "changes": CHANGES})
    assert authtools.refused(response, "internal") == []
    assert "подмена" not in response.text
    assert await revisions() == ONE


class CommitFails(AsyncSession):
    """Сессия записи, у которой фиксация проходит на сервере и затем бросает."""

    async def commit(self) -> None:
        await super().commit()
        raise RuntimeError("подмена: сбой после фиксации")


async def test_a1198_a_failure_at_commit_is_unavailable_with_retry(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1198: фиксация записи бросает (подмена сессии записи) — 503 `unavailable` по образцу,
    `retry` — да: запись могла пройти."""
    await load()
    real = changes.fresh_session

    def failing() -> AsyncSession:
        made = real()
        return CommitFails(made.bind, expire_on_commit=False)

    monkeypatch.setattr(changes, "fresh_session", failing)
    response = await post("changes", people["m"], {"expected": 1, "changes": CHANGES})
    assert shaped(response, "unavailable") == []
    assert response.json()["retry"] is True
