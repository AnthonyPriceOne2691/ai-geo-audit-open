"""Шаги наборов по HTTP (A1204–A1210): создать, сохранить и удалить черновик, опубликовать, в архив,
копия и описание — исход слоя данных значением; знак увиденной версии — 409 `conflict` поимённо
(`CHANGED`, `OTHER_DRAFT`, `NO_DRAFT`, `OTHER_ACTIVE`); правила данных — 400 `rejected` словами
слоя данных; замок, сбой записи и фиксации — 503 `busy`, 500 `internal`, 503 `unavailable`; набора
нет — 404. Справочник — Ф, наборы — сырые вставки `raw_set`; тексты — литералами слоя Ч2.2б.
"""

from __future__ import annotations

import asyncio
from typing import Any

import asyncpg
import authtools
import dbtools
import httpx
import pytest
from authtools import accounts, hashes, pass_of  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import (
    NOT_LOADED,
    client,
    fetch,
    load,
    people,  # noqa: F401 -- фикстура по имени
    reasons,
    shaped,
)
from sqlalchemy.ext.asyncio import AsyncSession
from test_api_reference_write import CommitFails
from test_sets_create import ids_of, raw_set

from ai_geo_audit.access.models import User
from ai_geo_audit.api import changes
from ai_geo_audit.sets import drafts, service
from ai_geo_audit.storage import locks

OUTCOME_KEYS = {"set_id", "version_id", "number", "saves", "words", "written"}
ALL = "Все проверки"


async def step(path: str, who: User, body: object) -> httpx.Response:
    """`POST /api/sets{path}` от учётки `who`."""
    async with client() as http:
        return await http.post(f"/api/sets{path}", json=body, headers=pass_of(who))


def outcome(response: httpx.Response) -> tuple[Any, ...]:
    """Исход 200: номер, `saves`, слова и `written`; ключи — договора."""
    body = response.json()
    assert (response.status_code, set(body)) == (200, OUTCOME_KEYS), response.text
    return body["number"], body["saves"], body["words"], body["written"]


async def versions(set_id: int) -> list[tuple[int, str, int]]:
    """(номер, статус, сохранений) версий набора по номеру."""
    query = "SELECT number, status, saves FROM check_set_versions WHERE set_id = $1 ORDER BY number"
    return [tuple(found) for found in await fetch(query, set_id)]  # type: ignore[misc]


async def codes(version_id: int) -> list[str]:
    query = "SELECT code FROM check_set_items WHERE version_id = $1 ORDER BY code"
    return [code for (code,) in await fetch(query, version_id)]


async def sets() -> list[str]:
    return [name for (name,) in await fetch("SELECT name FROM check_sets ORDER BY id")]


def conflict_of(response: httpx.Response) -> list[str]:
    """Отказ 409 по образцу `conflict`: пусто — по образцу."""
    return shaped(response, "conflict")


# --- A1204: создание -----------------------------------------------------------------------------


def create(name: str, codes_: list[str], **changes_: object) -> dict[str, object]:
    return {"name": name, "description": "", "codes": codes_, "platform_models": "base"} | changes_


async def test_a1204_create_makes_draft_1_behind_the_gate(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1204: `POST /api/sets` с `pm` — `Альфа` с `91`, `92`: 200, `set_id`, черновик 1, `saves` 0,
    `written` true; шаг проходит за воротами той же заявки — отказа «сессия в транзакции» нет."""
    await load()
    response = await step("", people["m"], create("Альфа", ["91", "92"]))
    body = response.json()
    assert outcome(response) == (1, 0, "создан: черновик 1", True)
    set_id, (draft,) = await ids_of("Альфа")
    assert (body["set_id"], body["version_id"]) == (set_id, draft)
    assert (await versions(set_id), await codes(draft)) == ([(1, "draft", 0)], ["91", "92"])


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (create("альфа", ["91"]), "имя занято: Альфа — выберите другое имя"),
        (
            create("я" * 201, ["91"]),
            "имя набора — от 1 до 200 знаков без пробелов по краям — поправьте имя",
        ),
        (
            create("Бета", ["77"]),
            "кода 77 нет ни в справочнике (редакция 1), ни в каталогах — уберите его из состава",
        ),
    ],
    ids=["taken", "too-long", "stranger"],
)
async def test_a1204_data_rules_refuse_in_words(
    body: dict[str, object],
    reason: str,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1204: имя `альфа` при `Альфа`, имя из 201 знака, код `77` — 400 `rejected` словами слоя
    данных; набор не заведён."""
    await load()
    await raw_set("Альфа", (1, "draft", 0, ["91"]))
    response = await step("", people["m"], body)
    assert (shaped(response, "rejected"), reasons(response)) == ([], [reason])
    assert await sets() == [ALL, "Альфа"]


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (create("Аль\x00фа", ["91"]), {"loc": ["body", "name"], "type": "control_char"}),
        (
            create("Альфа", ["91"], description="о\x07"),
            {"loc": ["body", "description"], "type": "control_char"},
        ),
        (create("Альфа", []), None),
        (create("Альфа", ["91"], platform_models="turbo"), None),
    ],
    ids=["nul-in-name", "bell-in-description", "no-codes", "turbo"],
)
async def test_a1204_body_out_of_schema_is_invalid(
    body: dict[str, object],
    error: dict[str, object] | None,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1204: нулевой знак в имени и управляющий в описании — 422 `invalid`, `type`
    `control_char`; пустые `codes` и `turbo` — 422 `invalid`; набор не заведён. Перевод строки в
    описании — годен, как у правки описания."""
    await load()
    response = await step("", people["m"], body)
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    if error is not None:
        assert response.json()["errors"] == [error]
    assert await sets() == [ALL]


async def test_a1204_without_reference_is_rejected_like_the_reference_route(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1204: справочник не загружен — `Бета` с `91` — 400 `rejected` той же причиной, что у
    маршрута справочника."""
    response = await step("", people["m"], create("Бета", ["91"]))
    assert (shaped(response, "rejected"), reasons(response)) == ([], [NOT_LOADED])


# --- A1205: сохранение черновика ------------------------------------------------------------------


async def test_a1205_save_draft_by_its_sign(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1205: черновик `v` набора `Альфа` — составом `91`, `93` со знаком `[v, 0]` — 200, `saves`
    1; тот же состав со знаком `[v, 1]` — 200 без записи; любой состав со знаком `[v, 0]` — 409
    `conflict` (`CHANGED`)."""
    await load()
    set_id = await raw_set("Альфа", (1, "draft", 0, ["91"]))
    _, (v,) = await ids_of("Альфа")
    path = f"/{set_id}/draft"
    saved = await step(path, people["m"], {"expected": [v, 0], "codes": ["91", "93"]})
    same = await step(path, people["m"], {"expected": [v, 1], "codes": ["93", "91"]})
    stale = await step(path, people["m"], {"expected": [v, 0], "codes": ["92"]})
    assert outcome(saved) == (1, 1, "сохранён: черновик 1, сохранений 1", True)
    assert outcome(same) == (1, 1, "ничего не меняется", False)
    assert conflict_of(stale) == []
    assert (await versions(set_id), await codes(v)) == ([(1, "draft", 1)], ["91", "93"])


async def test_a1205_save_from_the_active_starts_a_new_draft_and_other_draft_conflicts(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1205: у набора с активной `w` без черновика — другой состав со знаком активной — 200, новый
    черновик, `number` — старший + 1, `saves` 0; у набора с активной `w` и черновиком `v` — знак
    активной — 409 `conflict` (`OTHER_DRAFT`)."""
    await load()
    lone = await raw_set("Альфа", (1, "archived", 0, ["91"]), (2, "active", 0, ["92"]))
    _, (_, w) = await ids_of("Альфа")
    fresh = await step(f"/{lone}/draft", people["m"], {"expected": [w, 0], "codes": ["93"]})
    assert outcome(fresh) == (3, 0, "сохранён: черновик 3, сохранений 0", True)
    busy = await raw_set("Бета", (1, "active", 0, ["91"]), (2, "draft", 0, ["92"]))
    _, (w2, _) = await ids_of("Бета")
    other = await step(f"/{busy}/draft", people["m"], {"expected": [w2, 0], "codes": ["93"]})
    assert conflict_of(other) == []
    assert await versions(busy) == [(1, "active", 0), (2, "draft", 0)]


@pytest.mark.parametrize(
    ("body", "loc"),
    [
        ({"expected": [1], "codes": ["91"]}, ["body", "expected"]),
        ({"expected": [1, True], "codes": ["91"]}, ["body", "expected", 1]),
        (
            {"expected": [1, 0], "codes": ["91"], "platform_models": "turbo"},
            ["body", "platform_models"],
        ),
    ],
    ids=["short-sign", "bool-in-sign", "turbo"],
)
async def test_a1205_a_sign_and_models_out_of_schema_are_invalid(
    body: dict[str, object],
    loc: list[object],
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1205: знак не из двух целых и модели вне `base`/`lite` — 422 `invalid` с путём до поля."""
    await load()
    set_id = await raw_set("Альфа", (1, "draft", 0, ["91"]))
    response = await step(f"/{set_id}/draft", people["m"], body)
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    assert response.json()["errors"][0]["loc"][: len(loc)] == loc


# --- A1206: удаление черновика -------------------------------------------------------------------


async def test_a1206_discard_by_sign_and_whole_set_without_publications(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1206: `discard` черновика набора с активной — 200, `written` true; набора без публикаций —
    `set_id` `null`, затем `GET` — 404; устаревший знак — 409 (`CHANGED`); знак черновика, который
    уже опубликован, — 409 (`NO_DRAFT`)."""
    await load()
    kept = await raw_set("Альфа", (1, "active", 0, ["91"]), (2, "draft", 1, ["92"]))
    _, (_, v2) = await ids_of("Альфа")
    stale = await step(f"/{kept}/discard", people["m"], {"expected": [v2, 0]})
    done = await step(f"/{kept}/discard", people["m"], {"expected": [v2, 1]})
    assert conflict_of(stale) == []
    assert outcome(done) == (2, 1, "черновик 2 удалён", True)
    alone = await raw_set("Бета", (1, "draft", 0, ["91"]))
    _, (v,) = await ids_of("Бета")
    whole = await step(f"/{alone}/discard", people["m"], {"expected": [v, 0]})
    assert (whole.status_code, whole.json()["set_id"], whole.json()["written"]) == (200, None, True)
    async with client() as http:
        gone = await http.get(f"/api/sets/{alone}", headers=pass_of(people["u"]))
    assert shaped(gone, "not-found") == []
    published = await raw_set("Гамма", (1, "archived", 0, ["91"]), (2, "active", 3, ["92"]))
    _, (_, p2) = await ids_of("Гамма")
    late = await step(f"/{published}/discard", people["m"], {"expected": [p2, 3]})
    assert conflict_of(late) == []


# --- A1207: публикация ---------------------------------------------------------------------------


async def test_a1207_publish_repeat_and_two_at_once(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1207: `publish` по знаку черновика 2 — 200: активна 2, 1 — в архиве; повтор тем же знаком —
    200, `written` false; две публикации разом одним знаком — одна запись, второй ответ — 200,
    `written` false."""
    await load()
    first = await raw_set("Альфа", (1, "active", 0, ["91"]), (2, "draft", 1, ["92"]))
    _, (_, v2) = await ids_of("Альфа")
    done = await step(f"/{first}/publish", people["m"], {"expected": [v2, 1]})
    again = await step(f"/{first}/publish", people["m"], {"expected": [v2, 1]})
    assert outcome(done) == (2, 1, "опубликован: версия 2", True)
    assert outcome(again) == (2, 1, "уже опубликован: версия 2", False)
    assert await versions(first) == [(1, "archived", 0), (2, "active", 1)]
    second = await raw_set("Бета", (1, "draft", 0, ["91"]))
    _, (b1,) = await ids_of("Бета")
    both = await asyncio.gather(
        step(f"/{second}/publish", people["m"], {"expected": [b1, 0]}),
        step(f"/{second}/publish", people["a"], {"expected": [b1, 0]}),
    )
    assert sorted(outcome(answer)[3] for answer in both) == [False, True]
    assert await versions(second) == [(1, "active", 0)]


# --- A1208: архив --------------------------------------------------------------------------------


async def test_a1208_archive_by_active_number_and_repeats(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1208: набор с активной 2 — `archive` по `expected_active` 2 — 200, в архиве; повтор тем же
    номером и номер 7 у набора в архиве — 200, `written` false: активной нет, номер не сверяется;
    набор с активной 3 — `archive` по 2 — 409 `conflict`."""
    await load()
    two = await raw_set("Альфа", (1, "archived", 0, ["91"]), (2, "active", 0, ["92"]))
    done = await step(f"/{two}/archive", people["m"], {"expected_active": 2})
    again = await step(f"/{two}/archive", people["m"], {"expected_active": 2})
    seven = await step(f"/{two}/archive", people["m"], {"expected_active": 7})
    assert outcome(done) == (2, 0, "в архиве", True)
    assert [outcome(answer)[2:] for answer in (again, seven)] == [("уже в архиве", False)] * 2
    three = await raw_set(
        "Бета", (1, "archived", 0, ["91"]), (2, "archived", 0, ["92"]), (3, "active", 0, ["93"])
    )
    other = await step(f"/{three}/archive", people["m"], {"expected_active": 2})
    assert conflict_of(other) == []
    assert (await versions(three))[-1] == (3, "active", 0)


async def test_a1208_archive_refusals_are_rejected_in_words(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1208: набор с черновиком, «Все проверки» и правка набора в архиве — 400 `rejected` словами
    слоя данных."""
    await load()
    drafted = await raw_set("Альфа", (1, "active", 0, ["91"]), (2, "draft", 0, ["92"]))
    builtin, _ = await ids_of(ALL)
    archived = await raw_set("Гамма", (1, "archived", 0, ["91"]))
    _, (g1,) = await ids_of("Гамма")
    answers = [
        await step(f"/{drafted}/archive", people["m"], {"expected_active": 1}),
        await step(f"/{builtin}/archive", people["m"], {"expected_active": 1}),
        await step(f"/{archived}/draft", people["m"], {"expected": [g1, 0], "codes": ["92"]}),
    ]
    assert [shaped(answer, "rejected") for answer in answers] == [[], [], []]
    assert [reasons(answer) for answer in answers] == [
        ["у набора есть черновик правки 2 — опубликуйте или удалите его"],
        ["встроенный набор не правится и не уходит в архив — сделайте копию"],
        ["набор в архиве — сделайте копию"],
    ]


# --- A1209: копия и описание ---------------------------------------------------------------------


async def test_a1209_copy_from_a_published_version(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1209: копия активной версии с именем `Копия` — 200, новый набор, черновик 1, состав и
    описание источника; с черновика и с несуществующей версии — 400 `rejected`."""
    await load()
    await raw_set(
        "Альфа", (1, "active", 0, ["91", "93"]), (2, "draft", 0, ["92"]), description="строка\nдве"
    )
    _, (v1, v2) = await ids_of("Альфа")
    copy = await step("/copies", people["m"], {"version_id": v1, "name": "Копия"})
    assert outcome(copy) == (1, 0, "скопирован: черновик 1", True)
    new_id, (c1,) = await ids_of("Копия")
    assert copy.json()["set_id"] == new_id
    assert await codes(c1) == ["91", "93"]
    assert await fetch("SELECT description FROM check_sets WHERE id = $1", new_id) == [
        ("строка\nдве",)
    ]
    refused = [
        await step("/copies", people["m"], {"version_id": version, "name": f"Копия {version}"})
        for version in (v2, 999999)
    ]
    assert [reasons(answer) for answer in refused] == [
        ["копируется опубликованная версия — опубликуйте черновик или возьмите активную версию"],
        ["версии набора с id 999999 нет — перечитайте наборы"],
    ]


async def test_a1209_description_new_same_and_builtin(
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1209: новое описание — 200, `written` true; то же — `written` false; у «Все проверки» —
    400 `rejected`."""
    await load()
    set_id = await raw_set("Альфа", (1, "active", 0, ["91"]))
    builtin, _ = await ids_of(ALL)
    path = f"/{set_id}/description"
    new = await step(path, people["m"], {"description": "новое\nописание"})
    same = await step(path, people["m"], {"description": "новое\nописание"})
    base = await step(f"/{builtin}/description", people["m"], {"description": "о"})
    assert [outcome(answer)[2:] for answer in (new, same)] == [
        ("описание сохранено", True),
        ("ничего не меняется", False),
    ]
    assert reasons(base) == ["встроенный набор не правится и не уходит в архив — сделайте копию"]


# --- A1210: замок, сбои, набора нет --------------------------------------------------------------


async def test_a1210_held_lock_is_busy(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1210: замок наборов держит другая транзакция дольше предела (подменён на 1 с) — 503
    `busy`; набор тот же."""
    await load()
    set_id = await raw_set("Альфа", (1, "draft", 0, ["91"]))
    monkeypatch.setattr(service, "LOCK_WAIT_SECONDS", 1)
    holder = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with holder.transaction():
            await holder.execute("SELECT pg_advisory_xact_lock($1)", locks.CHECK_SETS)
            response = await step(f"/{set_id}/description", people["m"], {"description": "н"})
    finally:
        await holder.close()
    assert shaped(response, "busy") == []
    assert await fetch("SELECT description FROM check_sets WHERE id = $1", set_id) == [("",)]


async def test_a1210_a_failure_while_writing_is_internal(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1210: шаг падает на вставке (подмена) — 500 `internal` без текста исключения; наборов
    прежнее число."""
    await load()

    async def fails(*args: object, **kwargs: object) -> object:
        raise RuntimeError("подмена: вставка набора")

    monkeypatch.setattr(drafts, "new_set", fails)
    response = await step("", people["m"], create("Альфа", ["91"]))
    assert authtools.refused(response, "internal") == []
    assert "подмена" not in response.text
    assert await sets() == [ALL]


async def test_a1210_a_failure_at_commit_is_unavailable(
    people: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1210: фиксация шага бросает (подмена сессии записи) — 503 `unavailable`, `retry` — да."""
    await load()
    real = changes.fresh_session

    def failing() -> AsyncSession:
        return CommitFails(real().bind, expire_on_commit=False)

    monkeypatch.setattr(changes, "fresh_session", failing)
    response = await step("", people["m"], create("Альфа", ["91"]))
    assert shaped(response, "unavailable") == []


@pytest.mark.parametrize("action", ["draft", "discard", "publish", "archive", "description"])
async def test_a1210_a_step_of_a_missing_set_is_not_found(
    action: str,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1210: шаг у несуществующего набора — 404 `not-found`."""
    await load()
    body = {
        "draft": {"expected": [1, 0], "codes": ["91"]},
        "discard": {"expected": [1, 0]},
        "publish": {"expected": [1, 0]},
        "archive": {"expected_active": 1},
        "description": {"description": "о"},
    }[action]
    response = await step(f"/999999/{action}", people["m"], body)
    assert shaped(response, "not-found") == []
