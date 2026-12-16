"""«Правило оценки» по HTTP (A1933, A1934): веса уровней важности и доля «Внимания» меняет
Руководитель или Админ в интерфейсе, тем же устройством, что число аудитов и список стран.

Учётки, вызовы и прямые записи — `settings_http_sample`; ожидания — литералами спеки (L317).
"""

from __future__ import annotations

from typing import Any

import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import journal, shaped
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    DEFAULT_RULE,
    RULE,
    RULE_ONE,
    RULE_TWO,
    Api,
    accounts,
    api,
    folk,
    hashes,
    people,
    raw_version,
    three,
    versions,
)
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.settings import values

NEED = (
    "Правило оценки — нужны веса всех уровней — целые больше 0 — "
    "и доля «Внимания» между 0 и 1, через точку"
)


async def test_a1933_the_rule_is_read_written_and_taken_by_the_next_reading(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1933: без строк в базе чтение отдаёт правило окружения, версию 0 и уровни по убыванию
    важности. Правка с `pm`, `expected` 0 — 200, версия 1, почта `m`; чтение — то же; следующее
    чтение правила сервисом берёт новое. Повтор — 200 без записи; в журнале одна строка с правилом
    до и после."""
    assert (await api.settings())["score_rule"] == DEFAULT_RULE
    response = await api.rule(0, RULE_TWO)
    again = await api.rule(0, RULE_TWO)
    assert (response.status_code, response.json()["written"]) == (200, True)
    shown = response.json()["setting"]
    assert shown.pop("changed_at") is not None
    expected = DEFAULT_RULE | {"value": RULE_TWO, "version": 1, "changed_by": "m@example.test"}
    assert shown == {k: v for k, v in expected.items() if k != "changed_at"}
    assert (again.status_code, again.json()["written"]) == (200, False)
    assert (await api.settings())["score_rule"] == response.json()["setting"]
    async with AsyncSession(committed) as session:
        assert await values.current(session, "score_rule") == values.Versioned(RULE_TWO, 1)
    author = f"user:{api.people['m'].id}"
    details = {"from": 0, "to": 1, "was": RULE_ONE, "now": RULE_TWO}
    entry = (author, "setting_changed", "setting:score_rule", details)
    assert await journal("setting_changed") == [entry]


WEIGHTS = {"critical": 8, "important": 7, "low": 5}
#: Правило не по реестру — 400 словами.
AGAINST_RULES: dict[str, dict[str, Any]] = {
    "zero-weight": {"weights": WEIGHTS | {"low": 0}},
    "negative-weight": {"weights": WEIGHTS | {"low": -1}},
    "no-level": {"weights": {"critical": 8, "important": 7}},
    "extra-level": {"weights": WEIGHTS | {"extra": 1}},
    "no-weights": {"weights": {}},
    "share-zero": {"middle_share": "0.0"},
    "share-one": {"middle_share": "1"},
    "share-comma": {"middle_share": "0,5"},
}


@pytest.mark.parametrize("case", list(AGAINST_RULES))
async def test_a1934_a_rule_against_the_registry_is_rejected_in_words(
    api: Api,  # noqa: F811 -- фикстура
    case: str,
) -> None:
    """A1934: вес 0 и -1, уровня нет, лишний уровень, весов нет, доля `0.0`, `1` и `0,5` — 400
    `rejected` о поле `value` словами реестра; версий и записей журнала нет."""
    response = await api.rule(0, RULE_TWO | AGAINST_RULES[case])
    assert shaped(response, "rejected") == []
    assert response.json()["reasons"] == [{"field": "value", "text": NEED}]
    assert (await versions(), await journal("setting_changed")) == ([], [])


#: Тела вне схемы: что прислано и где ошибка.
OUT_OF_SCHEMA: dict[str, tuple[object, list[str]]] = {
    "bool-weight": (RULE_TWO | {"weights": WEIGHTS | {"low": True}}, ["weights", "low"]),
    "string-weight": (RULE_TWO | {"weights": WEIGHTS | {"low": "5"}}, ["weights", "low"]),
    "fraction-weight": (RULE_TWO | {"weights": WEIGHTS | {"low": 1.5}}, ["weights", "low"]),
    "number-share": (RULE_TWO | {"middle_share": 0.5}, ["middle_share"]),
    "no-share": ({"weights": WEIGHTS}, ["middle_share"]),
    "extra-field": (RULE_TWO | {"zz": 1}, ["zz"]),
    "list": ([RULE_TWO], []),
}


@pytest.mark.parametrize("case", list(OUT_OF_SCHEMA))
async def test_a1934_a_rule_out_of_schema_is_invalid(
    api: Api,  # noqa: F811 -- фикстура
    case: str,
) -> None:
    """A1934: вес `true`, `"5"` и `1.5`, доля числом, без доли, лишнее поле, список — 422 `invalid`
    об этом месте тела; версий нет."""
    value, where = OUT_OF_SCHEMA[case]
    response = await api.rule(0, value)
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    assert [error["loc"] for error in response.json()["errors"]] == [["body", "value", *where]]
    assert await versions() == []


async def test_a1934_a_stale_sign_is_a_conflict_and_a_bad_rule_is_repaired(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1934: правка с устаревшим `expected` — 409 `conflict`. В базе негодное правило: чтение —
    200, беда словами, значения и версии нет, уровни на месте — по ним чинят; правка с `null` —
    200, версия 3, прежних версии и правила в журнале нет."""
    await api.rule(0, RULE_TWO)
    stale = await api.rule(0, RULE_ONE)
    await raw_version("score_rule", 2, {"weights": {}, "middle_share": "0.5"})
    read = (await api.settings())["score_rule"]
    repaired = await api.rule(None, RULE_ONE)
    assert shaped(stale, "conflict") == []
    assert (read["value"], read["version"], read["levels"]) == (None, None, DEFAULT_RULE["levels"])
    assert read["problem"].startswith("Правило оценки: в базе ")
    assert (repaired.status_code, repaired.json()["written"]) == (200, True)
    shown = repaired.json()["setting"]
    assert (shown["value"], shown["version"], shown["problem"]) == (RULE_ONE, 3, None)
    details = {"from": None, "to": 3, "was": None, "now": RULE_ONE}
    assert (await journal("setting_changed"))[-1][3] == details
