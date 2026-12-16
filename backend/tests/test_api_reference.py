"""Чтение справочника по HTTP (A1190–A1192): активная редакция строками договора без текстов, слова
из одной таблицы с XLS, карточка проверки с текстами; справочник не загружен — чтение пустое, правка
— `rejected` словами маршрута, без команды. Справочник — Ф (`reference_http_sample`), учётки —
`authtools`; ожидания — литералами спеки.
"""

from __future__ import annotations

import re

import pytest
from authtools import accounts, hashes, pass_of  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import (
    CARD_KEYS,
    CHECK_KEYS,
    NOT_LOADED,
    client,
    edit,
    load,
    people,  # noqa: F401 -- фикстура по имени
    reasons,
    revisions,
    shaped,
)

from ai_geo_audit.access.models import User

#: Слова кодов — таблица спеки (A1190): важность, охват, область, единица.
WORDS = {
    "importance": {"critical": "Критично", "important": "Важно", "low": "Низкий приоритет"},
    "coverage": {"full": "проверяет", "partial": "частично", "no_data": "Нет данных"},
    "scope": {
        "site": "сайт",
        "pages": "все страницы",
        "sample": "выборка",
        "priority": "приоритетные страницы",
    },
    "unit": {
        "s": "с",
        "ms": "мс",
        "mb": "МБ",
        "percent": "%",
        "chars": "знаков",
        "clicks": "кликов",
        "count": "шт.",
        "number": "",
        "months": "мес.",
    },
}
#: Время договора — ISO 8601, UTC, секунды, `Z`.
MOMENT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
#: Порог `92` строкой договора — пределы единицы секунд.
PARAM_92 = [{"name": "max_seconds", "value": "3", "unit": "s", "min": "0.1", "max": "60"}]


@pytest.mark.parametrize("who", ["a", "m", "u"])
async def test_a1190_active_revision_reads_as_contract_rows(
    who: str,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1190: `GET /api/reference` с `pa`, `pm`, `pu` — 200: редакция 1 из файла; строки `91`–`94`
    по месту; ключи строки — ровно из договора, текстов норм, ошибок и рекомендаций нет; у `92`
    доля `"37"` и порог строками; у `91` доли нет; слова — таблица спеки; `no-store`."""
    await load()
    async with client() as http:
        response = await http.get("/api/reference", headers=pass_of(people[who]))
    body = response.json()
    assert (response.status_code, response.headers["cache-control"]) == (200, "no-store")
    assert set(body) == {"revision", "checks", "words"}
    revision = body["revision"]
    assert set(revision) == {"number", "source", "created_at", "source_date"}
    assert (revision["number"], revision["source"], revision["source_date"]) == (
        1,
        "file",
        "2001-02-03",
    )
    assert MOMENT.fullmatch(revision["created_at"]), revision["created_at"]
    checks = body["checks"]
    assert [c["code"] for c in checks] == ["91", "92", "93", "94"]
    assert [c["position"] for c in checks] == [1, 2, 3, 4]
    assert all(set(c) == CHECK_KEYS for c in checks)
    by_code = {c["code"]: c for c in checks}
    assert (by_code["92"]["share_percent"], by_code["92"]["params"]) == ("37", PARAM_92)
    assert (by_code["91"]["share_percent"], by_code["91"]["params"]) == (None, [])
    assert [by_code[c]["importance"] for c in ("91", "92")] == ["critical", "important"]
    assert [by_code[c]["scope"] for c in ("91", "92")] == ["site", "pages"]
    assert (by_code["92"]["block"], by_code["92"]["name"]) == ("блок 92", "проверка 92")
    assert (by_code["92"]["method"], by_code["92"]["coverage"]) == ("rules", "full")
    assert body["words"] == WORDS


async def test_a1191_not_loaded_reads_empty_and_refuses_edits_in_words(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1191: справочник не загружен — чтение 200, `revision` `null`, `checks` пуст; `preview` и
    `changes` с `pm` — 400 `rejected`, одна причина словами маршрута, без команды и пути; ничего не
    записано."""
    body = {"expected": 1, "changes": [edit("92", "share_percent", "12")]}
    async with client() as http:
        read = await http.get("/api/reference", headers=pass_of(people["u"]))
        answers = [
            await http.post(f"/api/reference/{path}", json=body, headers=pass_of(people["m"]))
            for path in ("preview", "changes")
        ]
    assert (read.status_code, read.json()["revision"], read.json()["checks"]) == (200, None, [])
    for answer in answers:
        assert shaped(answer, "rejected") == []
        assert reasons(answer) == [NOT_LOADED]
        assert "python" not in answer.text and "ai_geo_audit" not in answer.text
    assert await revisions() == []


async def test_a1192_check_card_has_its_texts_and_unknown_codes_are_not_found(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1192: `GET /api/reference/checks/92` с `pu` — 200, строка `92` и тексты Ф: норма, ошибка,
    рекомендация; `checks/99` (кода нет) и `checks/9a` (не код) — 404 `not-found`."""
    await load()
    async with client() as http:
        card = await http.get("/api/reference/checks/92", headers=pass_of(people["u"]))
        missing = [
            await http.get(f"/api/reference/checks/{code}", headers=pass_of(people["u"]))
            for code in ("99", "9a")
        ]
    found = card.json()
    assert (card.status_code, set(found)) == (200, CARD_KEYS)
    assert (found["code"], found["share_percent"], found["params"]) == ("92", "37", PARAM_92)
    assert (found["norm"], found["error"], found["recommendation"]) == (
        "норма 92",
        "ошибка 92",
        "рекомендация 92",
    )
    assert [shaped(answer, "not-found") for answer in missing] == [[], []]
