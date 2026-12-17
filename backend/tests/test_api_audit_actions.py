"""Действия с аудитом по HTTP (Ч3.5б; A983–A986, A2030, A2034, A2036): пауза, снятие, отмена и
повтор после сбоя пропусками трёх ролей, на настоящих Postgres и Redis.

Что действие оставило — из базы новым соединением: статус, журнал смен статуса с автором, журнал
действий; звонок — счёт задач очереди Redis. Ожидания — словами спеки литералом."""

from __future__ import annotations

import uuid

import authtools
import pytest
from actiontools import (
    AUDITS,
    FAILED,
    HEADER,
    KEYS,
    QUEUE_CANCEL,
    RUNNING,
    TRANSITIONS,
    USER_PAUSE,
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
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_audits_list import row
from test_audits_races import holding

CONFLICT = (409, "conflict", "Это уже изменено — обновите страницу")
PAUSE_OFF = (409, "pause-off", "Пауза для Юзеров выключена — обратитесь к Руководителю")
CANCEL_ROLE = (403, "permission", "Отменять аудиты могут только Руководитель и Админ")
SAME = "Такой же аудит уже идёт — № 1, «в очереди», example.org; дождитесь его конца"
TRIPLE = {"domain": "example.org"}


@pytest.mark.parametrize(
    ("status", "action"),
    [
        *((status, "retry") for status in ("queued", "running", "paused", "review", "done")),
        ("cancelled", "retry"),
        *((status, "resume") for status in ("queued", "running", "review", "failed", "done")),
        *((status, "pause") for status in ("paused", "review", "failed", "done", "cancelled")),
        *((status, "cancel") for status in ("review", "failed", "done", "cancelled")),
    ],
)
async def test_a983_an_action_from_another_status_changes_nothing(
    site: Site,  # noqa: F811 -- фикстура
    status: str,
    action: str,
) -> None:
    """A983: действие не из своего статуса — 409 `conflict`; статус прежний, в журнале смен и в
    журнале действий строк нет, ключ не занят, звонка нет."""
    extra = {"running": RUNNING, "failed": FAILED}.get(status, {})
    await seed(row(1, status, **extra))
    before = rings()
    assert told(await site.act("m", 1, action)) == CONFLICT
    assert await statuses() == {1: status}
    assert (await fetch(TRANSITIONS), await entries(), await fetch(KEYS)) == ([], [], [])
    assert rings() == before


async def test_a984_pause_and_resume_answer_with_the_card(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A984: пауза «в очереди» и «в работе» — 200 и карточка «на паузе» с причиной `person`, та же,
    что у `GET`; у «в работе» — звонок, слот свободен; снятие — «в очереди» и звонок; `no-store`;
    в журнале смен — учётка, в журнале действий — по записи на действие."""
    await seed(row(1, "queued"), row(2, "running", **RUNNING))
    user, manager = site.people["u"].id, site.people["m"].id
    before = rings()
    waiting = await site.act("u", 1, "pause")
    assert rings() == before
    working = await site.act("m", 2, "pause")
    assert rings() == before + 1
    for who, number, found in (("u", 1, waiting), ("m", 2, working)):
        assert (found.status_code, found.headers["cache-control"]) == (200, "no-store")
        assert found.json() == await site.card(who, number)
        assert (found.json()["status"], found.json()["pause_reason"]) == ("paused", "person")
    resumed = await site.act("u", 1, "resume")
    assert (resumed.status_code, resumed.json()["status"]) == (200, "queued")
    assert resumed.json()["pause_reason"] is None
    assert rings() == before + 2
    assert await fetch(TRANSITIONS) == [
        (1, "queued", "paused", user),
        (2, "running", "paused", manager),
        (1, "paused", "queued", user),
    ]
    assert await entries() == [
        (f"user:{user}", "audit_paused", "audit:1", {"role": "user"}),
        (f"user:{manager}", "audit_paused", "audit:2", {"role": "manager"}),
        (f"user:{user}", "audit_resumed", "audit:1", {"role": "user"}),
    ]


async def test_a984_the_user_does_not_pause_while_the_switch_is_off(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A984, A2038: выключатель выключен — пауза и снятие от Юзера — 409 `pause-off` образцом
    договора, от Руководителя — 200."""
    await seed(row(1, "queued"), paused(2, site.people["u"]))
    assert (await site.switch("m", {"user_pause": False})).status_code == 200
    refused = await site.act("u", 1, "pause")
    assert (told(refused), authtools.refused(refused, "pause-off")) == (PAUSE_OFF, [])
    assert told(await site.act("u", 2, "resume")) == PAUSE_OFF
    assert await statuses() == {1: "queued", 2: "paused"}
    assert (await site.act("m", 1, "pause")).status_code == 200


async def test_a985_retry_returns_a_failed_audit_to_the_queue(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A985: повтор упавшего — 200 «в очереди», время взятия и причина пусты, этап прежний;
    запись журнала действий с прежней причиной, строка журнала смен с учёткой, звонок."""
    await seed(row(1, "failed", **FAILED))
    user, before = site.people["u"].id, rings()
    found = await site.act("u", 1, "retry")
    card = found.json()
    assert (found.status_code, card["status"]) == (200, "queued")
    assert (card["started_at"], card["reason"], card["stage"]["name"]) == (None, None, "b")
    assert await fetch(TRANSITIONS) == [(1, "failed", "queued", user)]
    details = {"role": "user", "reason": FAILED["reason"]}
    assert await entries() == [(f"user:{user}", "audit_retried", "audit:1", details)]
    assert rings() == before + 1


@pytest.mark.parametrize(
    ("who", "words"), [("u", SAME), ("m", f"{SAME} или отмените его")], ids=["user", "manager"]
)
async def test_a985_a2034_retry_meets_the_same_audit(
    site: Site,  # noqa: F811 -- фикстура
    who: str,
    words: str,
) -> None:
    """A985, A2034: такой же аудит уже «в очереди» — 409 `same-audit`: слова с номером, статусом и
    доменом того, что идёт, и он же полем `audit`; совет «или отмените его» — только тому, кто
    отменить может. Ничего не записано."""
    await seed(row(1, "queued", **TRIPLE), row(2, "failed", **FAILED, **TRIPLE))
    found = await site.act(who, 2, "retry")
    assert told(found) == (409, "same-audit", words)
    assert found.json()["audit"] == {"id": 1, "status": "queued", "domain": "example.org"}
    assert authtools.refused(found, "same-audit") == []
    assert await statuses() == {1: "queued", 2: "failed"}
    assert (await fetch(TRANSITIONS), await entries()) == ([], [])


async def test_a985_retry_under_a_busy_lock_is_busy(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A985: замок `AUDIT_START` держит другая запись — 503 `busy` с `Retry-After`; статус
    прежний, строк нет, ключ не занят: тот же ключ после снятия замка делает работу."""
    await seed(row(1, "failed", **FAILED))
    key = str(uuid.uuid4())
    async with holding():
        found = await site.act("u", 1, "retry", key)
    assert authtools.refused(found, "busy") == []
    assert (await statuses(), await fetch(TRANSITIONS), await entries()) == ({1: "failed"}, [], [])
    assert (await site.act("u", 1, "retry", key)).status_code == 200


async def test_a986_the_manager_cancels_and_the_user_does_not(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A986: отмена «в очереди», «в работе» и «на паузе» от Руководителя — 200 «отменён» с
    временем конца; звонок — только у «в работе». От Юзера — 403 `permission` словами роли, признак
    доступа — заголовком, статус прежний."""
    await seed(
        row(1, "queued"),
        row(2, "running", **RUNNING),
        paused(3, site.people["a"]),
        row(4, "queued"),
    )
    refused = await site.act("u", 4, "cancel")
    assert told(refused) == CANCEL_ROLE
    assert refused.headers["x-access-refusal"] == "permission"
    before = rings()
    for number in (1, 2, 3):
        found = await site.act("m", number, "cancel")
        card = found.json()
        assert (found.status_code, card["status"]) == (200, "cancelled")
        assert card["finished_at"] is not None
        assert card["pause_reason"] is None
    assert rings() == before + 1
    assert await statuses() == {1: "cancelled", 2: "cancelled", 3: "cancelled", 4: "queued"}
    assert [found[1:3] for found in await entries()] == [
        ("audit_cancelled", f"audit:{number}") for number in (1, 2, 3)
    ]


ROUTES = [
    *(("POST", f"{AUDITS}/1/{action}", None) for action in ("pause", "resume", "cancel", "retry")),
    ("POST", QUEUE_CANCEL, {"expected": 1, "max_id": 1}),
    ("PUT", USER_PAUSE, {"user_pause": False}),
]


@pytest.mark.parametrize(("method", "path", "body"), ROUTES, ids=[found[1] for found in ROUTES])
async def test_a2030_each_route_needs_a_pass_and_a_lasting_password(
    site: Site,  # noqa: F811 -- фикстура
    method: str,
    path: str,
    body: object,
) -> None:
    """A2030: без пропуска — 403 `signed-out`, с временным паролем — 403 `change-password`; ничего
    не записано."""
    await seed(row(1, "queued"))
    key = {HEADER: str(uuid.uuid4())}
    out = await site.http.request(method, path, json=body, headers=key)
    flagged = await site.http.request(method, path, json=body, headers=site.headers("n") | key)
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(flagged, "change-password") == []
    assert (await statuses(), await entries()) == ({1: "queued"}, [])


@pytest.mark.parametrize(
    ("number", "kind"),
    [
        ("0", "greater_than_equal"),
        ("abc", "int_parsing"),
        ("9223372036854775808", "less_than_equal"),
    ],
)
@pytest.mark.parametrize("action", ["pause", "resume", "cancel", "retry"])
async def test_a2030_a_bad_number_is_422(
    site: Site,  # noqa: F811 -- фикстура
    action: str,
    number: str,
    kind: str,
) -> None:
    """A2030: номер `0`, `abc`, 2^63 — 422 у адреса, введённого в ответе нет."""
    assert wrong(await site.act("m", number, action)) == [{"loc": ["path", "id"], "type": kind}]


async def test_a2036_the_role_is_read_on_every_request(
    site: Site,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A2036: Руководитель отменил аудит, роль сменили на Юзера: отмена другого аудита тем же
    пропуском — 403 `permission`; повтор прежнего запроса тем же ключом — 200 и карточка с
    действиями по новой роли, второй записи нет."""
    await seed(row(1, "queued"), row(2, "queued"))
    key = str(uuid.uuid4())
    assert (await site.act("m", 1, "cancel", key)).status_code == 200
    await authtools.change(committed, site.people["m"], role="user")
    assert told(await site.act("m", 2, "cancel")) == CANCEL_ROLE
    again = await site.act("m", 1, "cancel", key)
    assert (again.status_code, again.json()["status"]) == (200, "cancelled")
    assert again.json()["actions"] == ["repeat"]
    assert len(await entries()) == 1
    assert (await site.card("m", 2))["actions"] == ["pause"]
