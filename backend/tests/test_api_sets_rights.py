"""Права маршрутов наборов (A1211): «роль × адрес», как A1199. Читать список, каталог и карточку
может каждый вошедший; шаги — право «Основные настройки»: у Админа и Руководителя по роли, у `us` —
личным правом. Без права — 403 `permission` словами права; разовый пароль — 403 `change-password`;
без пропуска — 403 `signed-out`. У отказов наборы те же.
"""

from __future__ import annotations

from collections.abc import Callable

import authtools
import httpx
import pytest
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import (
    NO_SETTINGS,
    client,
    load,
    people,  # noqa: F401 -- фикстура по имени
)
from test_sets_create import ids_of, raw_set, snapshot

from ai_geo_audit.access.models import User

Route = Callable[[dict[str, int]], tuple[str, str, object]]
#: Адреса наборов: по id наборов и версий случая — метод, путь, тело.
ROUTES: dict[str, Route] = {
    "list": lambda ids: ("GET", "/api/sets", None),
    "catalog": lambda ids: ("GET", "/api/sets/catalog", None),
    "card": lambda ids: ("GET", f"/api/sets/{ids['alpha']}", None),
    "create": lambda ids: (
        "POST",
        "/api/sets",
        {"name": "Новый", "description": "", "codes": ["91"], "platform_models": "base"},
    ),
    "draft": lambda ids: (
        "POST",
        f"/api/sets/{ids['alpha']}/draft",
        {"expected": [ids["alpha_draft"], 0], "codes": ["93"]},
    ),
    "discard": lambda ids: (
        "POST",
        f"/api/sets/{ids['alpha']}/discard",
        {"expected": [ids["alpha_draft"], 0]},
    ),
    "publish": lambda ids: (
        "POST",
        f"/api/sets/{ids['alpha']}/publish",
        {"expected": [ids["alpha_draft"], 0]},
    ),
    "archive": lambda ids: ("POST", f"/api/sets/{ids['beta']}/archive", {"expected_active": 1}),
    "copies": lambda ids: (
        "POST",
        "/api/sets/copies",
        {"version_id": ids["beta_active"], "name": "Копия"},
    ),
    "description": lambda ids: (
        "POST",
        f"/api/sets/{ids['alpha']}/description",
        {"description": "новое"},
    ),
}
READS = {"list", "catalog", "card"}
WRITERS = {"a", "m", "us"}


async def arrange() -> dict[str, int]:
    """Ф; `Альфа` — активна 1 (`91`), черновик 2 (`92`); `Бета` — активна 1 (`91`)."""
    await load()
    alpha = await raw_set("Альфа", (1, "active", 0, ["91"]), (2, "draft", 0, ["92"]))
    beta = await raw_set("Бета", (1, "active", 0, ["91"]))
    _, (_, alpha_draft) = await ids_of("Альфа")
    _, (beta_active,) = await ids_of("Бета")
    return {"alpha": alpha, "alpha_draft": alpha_draft, "beta": beta, "beta_active": beta_active}


@pytest.mark.parametrize("route", sorted(ROUTES))
@pytest.mark.parametrize("who", ["a", "m", "u", "us", "n", "none"])
async def test_a1211_sets_routes_by_role(
    who: str,
    route: str,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1211: чтение — 200 у `a`, `m`, `u`, `us`; шаги — 200 у `a`, `m`, `us`, у `u` — 403
    `permission` со словами «Основные настройки»; у `n` — 403 `change-password` всюду; без пропуска
    — 403 `signed-out`; у отказов наборы, версии и состав те же."""
    ids = await arrange()
    before = await snapshot()
    method, path, body = ROUTES[route](ids)
    headers = {} if who == "none" else authtools.pass_of(people[who])
    async with client() as http:
        response: httpx.Response = await http.request(method, path, json=body, headers=headers)
    if who == "none":
        assert authtools.refused(response, "signed-out") == []
    elif who == "n":
        assert authtools.refused(response, "change-password") == []
    elif route not in READS and who not in WRITERS:
        assert authtools.refused(response, "permission") == []
        assert response.json()["detail"] == NO_SETTINGS
    else:
        assert response.status_code == 200, response.text
        return
    assert await snapshot() == before
