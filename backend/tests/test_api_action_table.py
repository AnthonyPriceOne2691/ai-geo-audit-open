"""Что показано, то и можно (Ч3.5б; A2033): `actions` списка и карточки, `queue.actions` и
`queue.user_pause` — по таблице «Кто что может» Ч3.5а для вошедшего; маршрут принимает ровно
предложенное, остальное отказывает и ничего не меняет.

Таблица — копия спеки Ч3.5а, а не вызов `allowed` (L317)."""

from __future__ import annotations

import logging

import pytest
from actiontools import ACTIONS, FAILED, RUNNING, Site, fetch, paused, seed, site, statuses  # noqa: F401 -- `site` — фикстура
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from test_api_audits_list import row
from test_audits_models import insert_committed

#: Аудиты примера: номер — что это.
QUEUED, WORKING, BY_USER, BY_MANAGER, BY_NOBODY, REVIEW, BROKEN, DONE, CANCELLED = range(1, 10)
CURRENT = range(1, 8)

_MANAGED = {
    QUEUED: ["pause", "cancel"],
    WORKING: ["pause", "cancel"],
    BY_USER: ["resume", "cancel"],
    BY_MANAGER: ["resume", "cancel"],
    BY_NOBODY: ["resume", "cancel"],
    REVIEW: [],
    BROKEN: ["retry", "repeat"],
    DONE: ["repeat"],
    CANCELLED: ["repeat"],
}
#: Юзеру: отмены нет; паузу Руководителя и паузу без автора он не снимает; при выключенном
#: выключателе нет ни паузы, ни снятия.
_USER_ON = _MANAGED | {
    QUEUED: ["pause"],
    WORKING: ["pause"],
    BY_USER: ["resume"],
    BY_MANAGER: [],
    BY_NOBODY: [],
}
_USER_OFF = _USER_ON | {QUEUED: [], WORKING: [], BY_USER: []}
TABLE = {
    ("u", True): _USER_ON,
    ("u", False): _USER_OFF,
    ("m", True): _MANAGED,
    ("m", False): _MANAGED,
    ("a", True): _MANAGED,
    ("a", False): _MANAGED,
}
QUEUE_ACTIONS = {
    "u": [],
    "m": ["cancel-queue", "user-pause"],
    "a": ["cancel-queue", "user-pause"],
}
CASES = [pytest.param(*case, id=f"{case[0]}-{'on' if case[1] else 'off'}") for case in TABLE]


async def arrange(site: Site, user_pause: object = None) -> None:  # noqa: F811 -- клиент примеров
    """Девять аудитов примера; `user_pause` — версия настройки сырой строкой, мимо проверки."""
    await seed(
        row(QUEUED, "queued"),
        row(WORKING, "running", **RUNNING),
        paused(BY_USER, site.people["u"]),
        paused(BY_MANAGER, site.people["m"]),
        paused(BY_NOBODY, None),
        row(REVIEW, "review"),
        row(BROKEN, "failed", **FAILED),
        row(DONE, "done"),
        row(CANCELLED, "cancelled"),
    )
    if user_pause is not None:
        setting = {"name": "user_pause", "version": 1, "value": user_pause}
        await insert_committed(("setting_versions", setting))


@pytest.mark.parametrize(("who", "switch"), CASES)
async def test_a2033_the_list_and_the_card_offer_what_the_table_allows(
    site: Site,  # noqa: F811 -- фикстура
    who: str,
    switch: bool,
) -> None:
    """A2033: `actions` каждого аудита в списке и в карточке — по таблице, `repeat` — последним;
    действия очереди — по роли; выключатель — из базы; `pause_reason` — только у паузы, и у паузы
    без колонок тоже."""
    await arrange(site, "true" if switch else "false")
    current = await site.listing(who)
    finished = await site.listing(who, view="finished")
    shown = {item["id"]: item["actions"] for item in current["items"] + finished["items"]}
    cards = {number: await site.card(who, number) for number in TABLE[who, switch]}
    assert shown == TABLE[who, switch]
    assert {number: card["actions"] for number, card in cards.items()} == shown
    for page in (current, finished):
        queue = page["queue"]
        assert (queue["user_pause"], queue["actions"]) == (switch, QUEUE_ACTIONS[who])
    reasons = {number: card["pause_reason"] for number, card in cards.items()}
    assert {n for n, reason in reasons.items() if reason == "person"} == {
        BY_USER,
        BY_MANAGER,
        BY_NOBODY,
    }
    assert {reasons[n] for n in (QUEUED, WORKING, REVIEW, BROKEN, DONE, CANCELLED)} == {None}


@pytest.mark.parametrize(("who", "switch"), CASES)
async def test_a2033_the_route_takes_exactly_what_was_offered(
    site: Site,  # noqa: F811 -- фикстура
    who: str,
    switch: bool,
) -> None:
    """A2033: действие вне `actions` — 403 или 409, и ни один статус не сменился; из каждого
    предложенного — первое принято с 200."""
    await arrange(site, "true" if switch else "false")
    before = await statuses()
    offered = TABLE[who, switch]
    for number, actions in offered.items():
        for action in ACTIONS:
            if action not in actions:
                found = await site.act(who, number, action)
                assert found.status_code in {403, 409}, (number, action, found.text)
    assert await statuses() == before
    for number, actions in offered.items():
        for action in [name for name in actions if name in ACTIONS][:1]:
            found = await site.act(who, number, action)
            assert found.status_code == 200, (number, action, found.text)


async def test_a2033_a_bad_switch_in_the_base_hides_the_pause_and_keeps_the_list(
    site: Site,  # noqa: F811 -- фикстура
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A2033: негодное значение выключателя в базе — список отвечает 200, `user_pause` — `false`,
    у Юзера нет ни паузы, ни снятия; о негодной настройке — строка журнала сервиса."""
    await arrange(site, '"false"')
    with caplog.at_level(logging.ERROR):
        found = await site.listing("u")
    assert found["queue"]["user_pause"] is False
    shown = {item["id"]: item["actions"] for item in found["items"]}
    assert shown == {number: _USER_OFF[number] for number in CURRENT}
    assert [r.event for r in caplog.records if getattr(r, "setting", "") == "user_pause"] == [
        "setting-invalid"
    ]
    assert await fetch("SELECT count(*) FROM setting_versions WHERE name = 'user_pause'") == [(1,)]
