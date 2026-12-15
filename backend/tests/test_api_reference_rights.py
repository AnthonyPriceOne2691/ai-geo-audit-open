"""Права маршрутов справочника (A1199): «роль × адрес». Читать может каждый вошедший; предпросмотр и
запись — право «Основные настройки»: у Админа и Руководителя по роли, у Юзера — личным правом
(`us`). Без права — 403 `permission` словами права; разовый пароль — 403 `change-password` на любом
адресе; без пропуска — 403 `signed-out`. У отказов справочник тот же.
"""

from __future__ import annotations

import authtools
import httpx
import pytest
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import (
    NO_SETTINGS,
    client,
    edit,
    load,
    people,  # noqa: F401 -- фикстура по имени
    revisions,
)

from ai_geo_audit.access.models import User

#: Адреса справочника: метод, путь, тело.
ROUTES: dict[str, tuple[str, str, object]] = {
    "read": ("GET", "/api/reference", None),
    "card": ("GET", "/api/reference/checks/92", None),
    "preview": (
        "POST",
        "/api/reference/preview",
        {"expected": 1, "changes": [edit("92", "share_percent", "20")]},
    ),
    "changes": (
        "POST",
        "/api/reference/changes",
        {"expected": 1, "changes": [edit("92", "share_percent", "20")]},
    ),
}
WRITES = {"preview", "changes"}
#: Кому открыта запись — по таблице прав Ч1.7в и личному праву `us`.
WRITERS = {"a", "m", "us"}


async def ask(route: str, headers: dict[str, str]) -> httpx.Response:
    method, path, body = ROUTES[route]
    async with client() as http:
        return await http.request(method, path, json=body, headers=headers)


@pytest.mark.parametrize("route", sorted(ROUTES))
@pytest.mark.parametrize("who", ["a", "m", "u", "us", "n", "none"])
async def test_a1199_reference_routes_by_role(
    who: str,
    route: str,
    people: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1199: чтение — 200 у `a`, `m`, `u`, `us`; `preview` и `changes` — 200 у `a`, `m`, `us`, у
    `u` — 403 `permission` со словами «Основные настройки»; у `n` — 403 `change-password` всюду;
    без пропуска — 403 `signed-out`; у отказов редакций по-прежнему одна."""
    await load()
    headers = {} if who == "none" else authtools.pass_of(people[who])
    response = await ask(route, headers)
    if who == "none":
        assert authtools.refused(response, "signed-out") == []
    elif who == "n":
        assert authtools.refused(response, "change-password") == []
    elif route in WRITES and who not in WRITERS:
        assert authtools.refused(response, "permission") == []
        assert response.json()["detail"] == NO_SETTINGS
    else:
        assert response.status_code == 200, response.text
        return
    assert await revisions() == [(1, "active", "file")]
