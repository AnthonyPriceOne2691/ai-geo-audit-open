"""Отмена очереди и выключатель «Пауза для Юзеров» по HTTP (Ч3.5б; A987, A989, A2030, A2037) —
пропусками трёх ролей, на настоящих Postgres и Redis. Ожидания — словами спеки литералом."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from actiontools import (
    KEYS,
    RUNNING,
    Site,
    entries,
    fetch,
    paused,
    rings,
    seed,
    site,  # noqa: F401 -- фикстура по имени
    statuses,
    told,
    wrong,
)
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from test_api_audits_list import row
from test_audits_models import insert_committed

CONFLICT = (409, "conflict", "Это уже изменено — обновите страницу")
QUEUE_ROLE = (403, "permission", "Отменять очередь могут только Руководитель и Админ")
SWITCH_ROLE = (
    403,
    "permission",
    "Включать и выключать паузу Юзерам могут только Руководитель и Админ",
)
#: Подтверждение примера: пять аудитов, наибольший номер — 400.
SEEN = {"expected": 5, "max_id": 400}


async def arrange(site: Site) -> None:  # noqa: F811 -- клиент примеров
    """Ждут № 10, 20, 400, на паузе № 30 и 40; «в работе» № 399; № 401 пришёл позже."""
    await seed(
        row(10, "queued"),
        row(20, "queued"),
        paused(30, site.people["u"]),
        paused(40, site.people["m"]),
        row(399, "running", **RUNNING),
        row(400, "queued"),
        row(401, "queued"),
    )


async def test_a987_cancels_exactly_what_was_confirmed(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A987: подтверждены пять до № 400 — 200 и `{"cancelled": 5}`; пришедший позже № 401 и
    идущий № 399 не тронуты; одна запись журнала с номерами; звонка нет: слот не освободился."""
    await arrange(site)
    before = rings()
    found = await site.cancel_queue("m", SEEN)
    assert (found.status_code, found.json()) == (200, {"cancelled": 5})
    assert found.headers["cache-control"] == "no-store"
    now = await statuses()
    assert {number for number, status in now.items() if status == "cancelled"} == {
        10,
        20,
        30,
        40,
        400,
    }
    assert (now[399], now[401]) == ("running", "queued")
    details = {"role": "manager", "max_id": 400, "numbers": [10, 20, 30, 40, 400]}
    author = f"user:{site.people['m'].id}"
    assert await entries() == [(author, "queue_cancelled", None, details)]
    assert rings() == before


async def test_a987_more_than_confirmed_cancels_nothing(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A987: № 399 поставили на паузу — до № 400 их уже шесть, подтверждены пять: 409 `conflict`,
    ни один не отменён, ключ не занят."""
    await arrange(site)
    assert (await site.act("m", 399, "pause")).status_code == 200
    before, kept = await statuses(), await fetch(KEYS)
    assert told(await site.cancel_queue("m", SEEN)) == CONFLICT
    assert (await statuses(), await fetch(KEYS)) == (before, kept)


async def test_a987_the_user_does_not_cancel_the_queue(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """Договор: отмена очереди от Юзера — 403 `permission` словами роли, ничего не отменено."""
    await arrange(site)
    before = await statuses()
    assert told(await site.cancel_queue("u", SEEN)) == QUEUE_ROLE
    assert (await statuses(), await fetch(KEYS)) == (before, [])


BAD = [
    pytest.param({"expected": 0}, "expected", "greater_than_equal", id="expected-0"),
    pytest.param({"expected": True}, "expected", "int_type", id="expected-true"),
    pytest.param({"expected": "5"}, "expected", "int_type", id="expected-text"),
    pytest.param({"expected": 2**63}, "expected", "less_than_equal", id="expected-big"),
    pytest.param({"max_id": 0}, "max_id", "greater_than_equal", id="max-0"),
    pytest.param({"max_id": True}, "max_id", "int_type", id="max-true"),
    pytest.param({"max_id": "400"}, "max_id", "int_type", id="max-text"),
    pytest.param({"max_id": 2**63}, "max_id", "less_than_equal", id="max-big"),
    pytest.param({"zz": 1}, "zz", "extra_forbidden", id="extra"),
]


@pytest.mark.parametrize(("change", "field", "kind"), BAD)
async def test_a987_a2030_a_bad_confirmation_is_422(
    site: Site,  # noqa: F811 -- фикстура
    change: dict[str, Any],
    field: str,
    kind: str,
) -> None:
    """A987, A2030: `expected` 0, края и чужие типы, лишнее поле — 422 у поля, без введённого;
    ничего не отменено."""
    await seed(row(1, "queued"))
    found = await site.cancel_queue("m", SEEN | change)
    assert wrong(found) == [{"loc": ["body", field], "type": kind}]
    assert await statuses() == {1: "queued"}


async def test_a2037_the_same_key_answers_the_same_number(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A2037: отменили пять, пришли новые ждущие с номерами не выше подтверждённого, тот же ключ
    ещё раз — 200 и прежние пять; новые не тронуты, второй записи журнала нет."""
    await arrange(site)
    key = str(uuid.uuid4())
    assert (await site.cancel_queue("m", SEEN, key)).json() == {"cancelled": 5}
    await insert_committed(row(50, "queued"))
    again = await site.cancel_queue("m", SEEN, key)
    assert (again.status_code, again.json()) == (200, {"cancelled": 5})
    assert (await statuses())[50] == "queued"
    assert len(await entries()) == 1


async def test_a989_the_switch_is_a_setting_for_the_managers(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A989: выключить — 200 с тем же полем от Руководителя, от Юзера — 403 `permission`; список
    видит новое значение; повтор того же — 200 без второй версии и записи; включить обратно
    может Админ."""
    await seed(row(1, "queued"))
    off = await site.switch("m", {"user_pause": False})
    assert (off.status_code, off.json()) == (200, {"user_pause": False})
    assert off.headers["cache-control"] == "no-store"
    assert told(await site.switch("u", {"user_pause": True})) == SWITCH_ROLE
    assert (await site.listing("u"))["queue"]["user_pause"] is False
    assert (await site.switch("m", {"user_pause": False})).json() == {"user_pause": False}
    assert [found[1:] for found in await entries()] == [
        ("user_pause_changed", None, {"role": "manager", "value": False})
    ]
    assert (await site.switch("a", {"user_pause": True})).json() == {"user_pause": True}
    assert (await site.listing("u"))["queue"]["user_pause"] is True


@pytest.mark.parametrize(
    ("body", "field", "kind"),
    [
        ({"user_pause": "false"}, "user_pause", "bool_type"),
        ({"user_pause": 0}, "user_pause", "bool_type"),
        ({"user_pause": None}, "user_pause", "bool_type"),
        ({}, "user_pause", "missing"),
        ({"user_pause": False, "zz": 1}, "zz", "extra_forbidden"),
    ],
)
async def test_a2030_the_switch_takes_only_true_and_false(
    site: Site,  # noqa: F811 -- фикстура
    body: dict[str, Any],
    field: str,
    kind: str,
) -> None:
    """A2030: у выключателя годятся только `true` и `false` — прочее 422, настройка прежняя."""
    assert wrong(await site.switch("m", body)) == [{"loc": ["body", field], "type": kind}]
    assert await entries() == []
