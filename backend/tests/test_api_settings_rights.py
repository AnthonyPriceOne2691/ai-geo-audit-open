"""Права маршрутов настроек и ключей (A1866, A1867, A1874): «учётка × адрес» и выключатель паузы —
общим маршрутом его не поменять. У отказов настройка и ключ те же, место в окне попыток не взято.

У каждой строки реестра настроек — свой маршрут правки или поимённое исключение с причиной: новая
строка реестра без того и другого — красное.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import authtools
import entrytools
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import journal
from routetools import flatten
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    ACTIONS,
    KEYS,
    LOCALES,
    PARALLEL,
    RULE,
    RULE_TWO,
    SETTINGS,
    Api,
    accounts,
    api,
    folk,
    hashes,
    people,
    resolved,
    seed_key,
    three,
    versions,
)
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_geo_audit.api.app import create_app
from ai_geo_audit.settings import registry

#: Настройки без общего маршрута правки: имя в реестре и причина.
OWN_PATH = {
    "user_pause": "свой маршрут и своя роль — Руководитель и Админ",
}
VALUE = "metka-klyucha-000000"
NO_SETTINGS = "Действие «Основные настройки» не выдано этой учётке — права выдаёт Админ"
NO_KEYS = "Действие «Ключи API» не выдано этой учётке — права выдаёт Админ"


def uncovered(names: Sequence[str], paths: Sequence[str], own: Mapping[str, str]) -> list[str]:
    """Находки: строка реестра без маршрута правки и без причины; лишнее исключение; исключение без
    причины."""
    routed = {name for name in names if f"{SETTINGS}/{name.replace('_', '-')}" in paths}
    found = [f"без маршрута и причины: {n}" for n in names if n not in routed and n not in own]
    found += [f"исключение лишнее: {n}" for n in own if n in routed or n not in names]
    return found + [f"исключение без причины: {n}" for n, why in own.items() if not why.strip()]


def test_a1866_every_setting_has_its_route_or_a_named_reason() -> None:
    """A1866: реестр настроек против маршрутов `create_app()`: у каждой строки — свой маршрут правки
    или строка в списке исключений с причиной."""
    names = [spec.name for spec in registry.SETTINGS]
    writes = [p for p, _, methods in flatten(create_app().routes) if "POST" in methods]
    assert names
    assert uncovered(names, writes, OWN_PATH) == []


def test_a1866_a_setting_without_both_is_named() -> None:
    """A1866: новая строка реестра без маршрута и без причины — находка; исключение для строки с
    маршрутом, для снятой строки и без причины — тоже."""
    own = {"audits_parallel": "свой путь", "gone": "свой путь", "quiet": " "}
    assert uncovered(["audits_parallel", "quiet", "fresh"], [PARALLEL], own) == [
        "без маршрута и причины: fresh",
        "исключение лишнее: audits_parallel",
        "исключение лишнее: gone",
        "исключение без причины: quiet",
    ]


@pytest.mark.parametrize("who", ["a", "us"])
@pytest.mark.parametrize("path", ["user-pause", "user_pause"])
async def test_a1866_the_user_pause_has_no_common_route(
    api: Api,  # noqa: F811 -- фикстура
    path: str,
    who: str,
) -> None:
    """A1866: правка `user-pause` и `user_pause` с `pa` и с `pus` — 404 `not-found`, версий нет; в
    чтении настроек выключателя нет."""
    response = await api.post(f"{SETTINGS}/{path}", who, {"expected": 0, "value": True})
    assert authtools.refused(response, "not-found") == []
    assert set(await api.settings()) == {"audits_parallel", "audit_locales", "score_rule"}
    assert await versions() == []


#: Маршруты настроек и ключей: метод, путь, тело.
OF_SETTINGS: dict[str, tuple[str, str, object]] = {
    "read": ("GET", SETTINGS, None),
    "parallel": ("POST", PARALLEL, {"expected": 0, "value": 4}),
    "locales": ("POST", LOCALES, {"expected": 0, "value": [["DE", "de"]]}),
    "rule": ("POST", RULE, {"expected": 0, "value": RULE_TWO}),
}
OF_KEYS: dict[str, tuple[str, str, object]] = {
    "read": ("GET", KEYS, None),
    "set": (
        "POST",
        f"{KEYS}/gemini",
        {"expected": None, "value": VALUE, "password": authtools.P},
    ),
    "drop": ("POST", f"{KEYS}/gemini/drop", {"expected": None, "password": authtools.P}),
}
EVERYONE = ["a", "m", "us", "uk", "u", "n", "none"]


async def judged(api: Api, route: tuple[str, str, object], who: str, words: str) -> bool:  # noqa: F811
    """Запрос учёткой `who`: пропущен — да; отказ — своим видом и словами права."""
    method, path, body = route
    headers = {} if who == "none" else authtools.pass_of(api.people[who])
    response = await api.http.request(method, path, json=body, headers=headers)
    if response.status_code == 200:
        return True
    kind = {"none": "signed-out", "n": "change-password"}.get(who, "permission")
    assert authtools.refused(response, kind) == []
    if kind == "permission":
        assert response.json()["detail"] == words
    return False


@pytest.mark.parametrize("route", list(OF_SETTINGS))
@pytest.mark.parametrize("who", EVERYONE)
async def test_a1867_settings_routes_by_account(
    api: Api,  # noqa: F811 -- фикстура
    who: str,
    route: str,
) -> None:
    """A1867, A1933: чтение и три правки — 200 у `a`, `m` и `us`; у `u` и `uk` — 403
    `permission` словами «Основные настройки»; у `n` — 403 `change-password`; без пропуска — 403
    `signed-out`; у отказов версий нет."""
    passed = await judged(api, OF_SETTINGS[route], who, NO_SETTINGS)
    assert passed == (who in {"a", "m", "us"})
    assert len(await versions()) == (1 if passed and route != "read" else 0)


@pytest.mark.parametrize("route", list(OF_KEYS))
@pytest.mark.parametrize("who", EVERYONE)
async def test_a1874_key_routes_by_account(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    who: str,
    route: str,
) -> None:
    """A1874: чтение, запись и снятие ключа — 200 у `a` и `uk`; у `m`, `us`, `u` — 403 `permission`
    словами «Ключи API»; у `n` — 403 `change-password`; без пропуска — 403 `signed-out`; у отказов
    ключи те же, журнал пуст, место в окне попыток не взято."""
    await seed_key(committed, "openai", VALUE)
    passed = await judged(api, OF_KEYS[route], who, NO_KEYS)
    assert passed == (who in {"a", "uk"})
    assert await resolved(committed) == VALUE
    if not passed:
        assert await resolved(committed, "gemini") is None
        assert (entrytools.keys(), await journal(*ACTIONS)) == ([], [])
