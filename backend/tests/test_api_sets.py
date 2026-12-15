"""Наборы по HTTP — чтение (A1201–A1203): список с пределом и счётом всех наборов, каталог для
сборки галочками, карточка набора с версиями и кодами состава. Справочник — Ф, наборы — сырые
вставки `test_sets_create.raw_set`; «Все проверки» заводит ревизия и возвращает очистка тестовой
базы.
"""

from __future__ import annotations

import re

import httpx
import pytest
from authtools import accounts, hashes, pass_of  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import client, load, people, shaped  # noqa: F401 -- фикстура
from test_sets_create import ids_of, raw_set

from ai_geo_audit.access.models import User
from ai_geo_audit.sets import catalogs

#: Время договора — ISO 8601, UTC, секунды, `Z`.
MOMENT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
ALL = "Все проверки"
METRICS = [
    {"code": m.code, "name": m.name, "in_geo_score": m.in_geo_score} for m in catalogs.METRICS
]
ANSWERS = [{"code": a.code, "name": a.name} for a in catalogs.ANSWERS]
ITEM_KEYS = {"id", "name", "kind", "status", "active", "draft"}


async def arrange() -> dict[str, tuple[int, list[int]]]:
    """Ф и наборы A1201: `Бета` активна (1), `альфа` — только черновик (1, 0), `Гамма` — в
    архиве; id наборов и их версий по имени."""
    await load()
    await raw_set("Бета", (1, "active", 0, ["91"]))
    await raw_set("альфа", (1, "draft", 0, ["92"]))
    await raw_set("Гамма", (1, "archived", 0, ["93"]))
    return {name: await ids_of(name) for name in (ALL, "Бета", "альфа", "Гамма")}


async def get(path: str, who: User) -> httpx.Response:
    async with client() as http:
        return await http.get(path, headers=pass_of(who))


async def test_a1201_list_is_ordered_counted_and_paged(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1201: `GET /api/sets` с `pu` — 200: «Все проверки» первым, затем `альфа`, `Бета`, `Гамма`
    без учёта регистра; `total` 4 на каждой странице; страницы по 2 без повторов и пропусков; за
    концом — пустой `items`; элемент — ключи договора, статус и версии из базы."""
    ids = await arrange()
    found = {
        query: await get(f"/api/sets{query}", people["u"])
        for query in ("", "?limit=2", "?limit=2&offset=2", "?offset=8")
    }
    whole = found[""].json()
    assert [item["name"] for item in whole["items"]] == [ALL, "альфа", "Бета", "Гамма"]
    assert {query: answer.json()["total"] for query, answer in found.items()} == dict.fromkeys(
        found, 4
    )
    pages = [
        item["name"] for q in ("?limit=2", "?limit=2&offset=2") for item in found[q].json()["items"]
    ]
    assert pages == [ALL, "альфа", "Бета", "Гамма"]
    assert found["?offset=8"].json()["items"] == []
    assert all(set(item) == ITEM_KEYS for item in whole["items"])
    by_name = {item["name"]: item for item in whole["items"]}
    assert by_name[ALL] == {
        "id": ids[ALL][0],
        "name": ALL,
        "kind": "all_checks",
        "status": "active",
        "active": {"version_id": ids[ALL][1][0], "number": 1},
        "draft": None,
    }
    assert (by_name["Бета"]["status"], by_name["Бета"]["active"], by_name["Бета"]["draft"]) == (
        "active",
        {"version_id": ids["Бета"][1][0], "number": 1},
        None,
    )
    assert (by_name["альфа"]["status"], by_name["альфа"]["active"], by_name["альфа"]["draft"]) == (
        "draft",
        None,
        {"version_id": ids["альфа"][1][0], "number": 1, "saves": 0},
    )
    assert (by_name["Гамма"]["status"], by_name["Гамма"]["active"], by_name["Гамма"]["draft"]) == (
        "archived",
        None,
        None,
    )
    assert by_name["Гамма"]["kind"] == "custom"
    assert found[""].headers["cache-control"] == "no-store"


@pytest.mark.parametrize("query", ["?limit=0", "?limit=201", "?offset=-1"])
async def test_a1201_limits_out_of_range_are_invalid(
    query: str,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1201: `limit` вне 1–200 и `offset` меньше 0 — 422 `invalid`."""
    await arrange()
    response = await get(f"/api/sets{query}", people["u"])
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")


async def test_a1202_catalog_has_checks_metrics_and_answers(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1202: `GET /api/sets/catalog` с `pu` — 200: `revision` 1; `checks` — `91`–`94` по месту с
    блоком и именем; метрики с признаком «в GEO Score» и проверки выдачи — из каталогов наборов."""
    await load()
    response = await get("/api/sets/catalog", people["u"])
    assert (response.status_code, response.json()) == (
        200,
        {
            "revision": 1,
            "checks": [
                {"code": code, "block": f"блок {code}", "name": f"проверка {code}"}
                for code in ("91", "92", "93", "94")
            ],
            "metrics": METRICS,
            "answers": ANSWERS,
        },
    )


async def test_a1202_catalog_without_reference_keeps_the_catalogs(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1202: справочник не загружен — 200, `revision` `null`, `checks` пуст, метрики и проверки
    выдачи на месте."""
    response = await get("/api/sets/catalog", people["u"])
    assert (response.status_code, response.json()) == (
        200,
        {"revision": None, "checks": [], "metrics": METRICS, "answers": ANSWERS},
    )


VERSION_KEYS = {
    "version_id",
    "number",
    "status",
    "saves",
    "platform_models",
    "codes",
    "published_at",
    "archived_at",
}


async def test_a1203_card_shows_versions_with_sorted_codes(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1203: набор с активной 1 и черновиком 2 — 200: версии 1 и 2 по номеру, коды по алфавиту,
    `saves`, модели и даты; ключи — договора."""
    await load()
    await raw_set(
        "Альфа",
        (1, "active", 0, ["93", "91"]),
        (2, "draft", 2, ["94", "92"]),
        description="о наборе",
    )
    set_id, (v1, v2) = await ids_of("Альфа")
    response = await get(f"/api/sets/{set_id}", people["u"])
    body = response.json()
    assert (response.status_code, set(body)) == (
        200,
        {"id", "name", "description", "kind", "versions"},
    )
    assert (body["id"], body["name"], body["description"], body["kind"]) == (
        set_id,
        "Альфа",
        "о наборе",
        "custom",
    )
    versions = body["versions"]
    assert all(set(v) == VERSION_KEYS for v in versions)
    assert [
        (v["version_id"], v["number"], v["status"], v["saves"], v["codes"]) for v in versions
    ] == [
        (v1, 1, "active", 0, ["91", "93"]),
        (v2, 2, "draft", 2, ["92", "94"]),
    ]
    assert [v["platform_models"] for v in versions] == ["base", "base"]
    assert MOMENT.fullmatch(versions[0]["published_at"]) and versions[0]["archived_at"] is None
    assert (versions[1]["published_at"], versions[1]["archived_at"]) == (None, None)


async def test_a1203_builtin_card_lists_the_whole_revision_and_catalogs(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1203: «Все проверки» — 200, версия 1; коды — вся редакция и оба каталога, по алфавиту."""
    await load()
    set_id, (v1,) = await ids_of(ALL)
    body = (await get(f"/api/sets/{set_id}", people["u"])).json()
    codes = sorted(
        ["91", "92", "93", "94", *(m["code"] for m in METRICS), *(a["code"] for a in ANSWERS)]
    )
    assert (
        body["kind"],
        [(v["version_id"], v["number"], v["codes"]) for v in body["versions"]],
    ) == (
        "all_checks",
        [(v1, 1, codes)],
    )


async def test_a1203_archived_card_shows_the_last_archived_version(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1203: набор в архиве — версия — последняя архивная."""
    await load()
    await raw_set("Гамма", (1, "archived", 0, ["91"]), (2, "archived", 1, ["92"]))
    set_id, (_, v2) = await ids_of("Гамма")
    body = (await get(f"/api/sets/{set_id}", people["u"])).json()
    assert [(v["version_id"], v["number"], v["status"], v["codes"]) for v in body["versions"]] == [
        (v2, 2, "archived", ["92"])
    ]
    assert MOMENT.fullmatch(body["versions"][0]["archived_at"])


@pytest.mark.parametrize(
    ("path", "kind"), [("999999", "not-found"), ("abc", "invalid"), ("0", "invalid")]
)
async def test_a1203_unknown_and_malformed_ids(
    path: str,
    kind: str,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1203: несуществующий номер — 404 `not-found`; `abc` и `0` — 422 `invalid`."""
    await load()
    response = await get(f"/api/sets/{path}", people["u"])
    if kind == "not-found":
        assert shaped(response, "not-found") == []
    else:
        assert (response.status_code, response.json()["kind"]) == (422, "invalid")
