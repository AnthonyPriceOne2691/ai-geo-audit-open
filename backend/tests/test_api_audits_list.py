"""Маршрут списка аудитов `GET /api/audits` (Ч3.9а; A950, A952–A956, A959): доступ, схема
параметров, 422 на каждый негодный, параметры адреса в чтении, форма ответа и поля элемента до
своих сдач. Доступ судит A950 — настоящей
проверкой и пропусками Ч1.9; в остальных вошедший — Юзер, его даёт подмена `working_user`.
Аудиты ставят сырые вставки с фиксацией, у A952 и A956 — без журнала смен статуса (Ч3.9б);
движок процесса смотрит в базу копии."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import authtools
import dbtools
import httpx
import pytest
from api_probes import PASS, build, client, use_database
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from params_sample import ONE
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy import DateTime, literal
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audit_forecast import expect
from test_audits_listing import a951  # noqa: F401 -- фикстура по имени: засев A951
from test_audits_models import AUDIT, BASE, insert_committed

from ai_geo_audit.access.models import User
from ai_geo_audit.access.rights import Actor, Role
from ai_geo_audit.api import access
from ai_geo_audit.api.app import create_app
from ai_geo_audit.audits import stage_names, timeline
from ai_geo_audit.audits.models import AuditMode

CREATED = datetime(2026, 12, 11, 9, tzinfo=UTC)
#: Время чтения тестов, где важны даты готовности (Ч3.7): без подмены они идут за часами.
READ = datetime(2026, 12, 15, 12, tzinfo=UTC)


#: Вошедший тестов с подменой входа: Юзер — что ему можно, видно в `actions`.
USER = access.Visitor(Actor(1, Role.user, True), "u@example.org", False, 0)


def freeze(monkeypatch: pytest.MonkeyPatch) -> None:
    """Время чтения — `READ`: дата готовности ждущих одна у всех ответов теста."""
    monkeypatch.setattr(timeline, "READ_AT", literal(READ, DateTime(timezone=True)))


def started_at_read(pages: int) -> tuple[str, int]:
    """Дата готовности и прогноз экономного аудита в `pages` страниц, начатого в `READ`."""
    took = expect(ONE, AuditMode.ECONOMY, pages)
    return (READ + timedelta(seconds=took)).strftime("%Y-%m-%dT%H:%M:%SZ"), took


def row(n: int, status: str, **extra: Any) -> tuple[str, dict[str, Any]]:
    base = {"id": n, "domain": f"a{n}.example.org", "status": status, "created_at": CREATED}
    return ("audits", AUDIT | base | extra)


@pytest.fixture
async def api(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    use_database(monkeypatch, dbtools.own_url())
    app = build()
    app.dependency_overrides[access.working_user] = lambda: USER
    async with client(app) as found:
        found.headers[access.TOKEN_HEADER] = PASS
        yield found


async def test_a950_the_list_is_for_every_role_and_only_after_the_entry(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A950: без пропуска — 403 `signed-out`; с `pn` — 403 `change-password`; с `pu`, `pm`, `pa` —
    200 и одно тело при одном времени чтения, кроме `actions` и `queue.actions` (Ч3.5б); у каждого
    ответа — `Cache-Control: no-store`."""
    freeze(monkeypatch)
    await insert_committed(*BASE, row(1, "queued"), row(2, "running", started_at=CREATED))
    async with client(create_app()) as http:
        out = await http.get("/api/audits")
        flagged = await http.get("/api/audits", headers=authtools.pass_of(accounts["n"]))
        roles = [
            await http.get("/api/audits", headers=authtools.pass_of(accounts[who])) for who in "uma"
        ]
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(flagged, "change-password") == []
    assert [r.status_code for r in roles] == [200, 200, 200]
    assert [item["id"] for item in roles[0].json()["items"]] == [2, 1]
    bodies = [found.json() for found in roles]
    may = [[item.pop("actions") for item in body["items"]] for body in bodies]
    assert may == [[["pause"]] * 2, [["pause", "cancel"]] * 2, [["pause", "cancel"]] * 2]
    queue = [body["queue"].pop("actions") for body in bodies]
    assert queue == [[], ["cancel-queue", "user-pause"], ["cancel-queue", "user-pause"]]
    assert bodies[0] == bodies[1] == bodies[2]
    assert {r.headers["cache-control"] for r in (out, flagged, *roles)} == {"no-store"}


async def test_a953_defaults_from_the_address_numbers(api: httpx.AsyncClient) -> None:
    """A953: без параметров — `current` и умолчания из «Числа в адресе»; пустой список — `total`
    0; числа семи статусов — нулями; у Юзера `actions` очереди пуст, `user_pause` — `true`."""
    response = await api.get("/api/audits")
    body = response.json()
    assert (response.status_code, body["items"], body["total"]) == (200, [], 0)
    assert (body["page"], body["limit"]) == (1, 20)
    assert body["queue"]["counts"] == dict.fromkeys(
        ["queued", "running", "paused", "review", "done", "cancelled", "failed"], 0
    )
    assert (body["queue"]["actions"], body["queue"]["user_pause"]) == ([], True)
    assert set(body) == {"items", "total", "page", "limit", "queue"}


@pytest.mark.parametrize(
    ("query", "loc", "kind"),
    [
        ("view=x", ["query", "view"], "enum"),
        ("page=0", ["query", "page"], "greater_than_equal"),
        ("page=1e3", ["query", "page"], "int_parsing"),
        ("page=9223372036854775808", ["query", "page"], "less_than_equal"),
        ("limit=0", ["query", "limit"], "greater_than_equal"),
        ("limit=101", ["query", "limit"], "less_than_equal"),
        ("page=92233720368547760&limit=100", ["query"], "offset_too_large"),
        ("foo=1", ["query", "foo"], "extra_forbidden"),
        ("status=done", ["query"], "status_not_in_view"),
    ],
)
async def test_a954_each_bad_parameter_is_422_without_the_input(
    api: httpx.AsyncClient, query: str, loc: list[str], kind: str
) -> None:
    """A954: каждый негодный параметр — 422 `invalid`; у ошибки только `loc` и `type`, введённого
    в теле нет: тело сверяется целиком."""
    response = await api.get(f"/api/audits?{query}")
    assert (response.status_code, response.json()) == (
        422,
        {
            "detail": "Запрос заполнен неверно — проверьте данные",
            "kind": "invalid",
            "retry": False,
            "errors": [{"loc": loc, "type": kind}],
        },
    )


async def test_repeated_single_parameter_takes_the_last(api: httpx.AsyncClient) -> None:
    """Повтор одиночного параметра — последнее значение, как у FastAPI (решение ведущей)."""
    response = await api.get("/api/audits?limit=5&limit=7&view=finished&view=current")
    assert (response.status_code, response.json()["limit"]) == (200, 7)


@pytest.mark.parametrize(
    ("query", "ids"),
    [
        ("status=queued&status=paused", [5, 4, 3, 11, 6]),
        ("mode=urgent", [4]),
        ("set=11", [3, 6]),
        ("status=queued&mode=economy&set=11", [3]),
    ],
)
async def test_a959_filters_of_the_address_reach_the_list(
    a951: AsyncEngine,  # noqa: F811 -- фикстура
    api: httpx.AsyncClient,
    query: str,
    ids: list[int],
) -> None:
    """A959: каждый фильтр адреса доходит до чтения — только подходящие, `total` — по фильтру."""
    body = (await api.get(f"/api/audits?{query}")).json()
    assert ([item["id"] for item in body["items"]], body["total"]) == (ids, len(ids))


async def test_page_and_limit_of_the_address_reach_the_list(
    a951: AsyncEngine,  # noqa: F811 -- фикстура
    api: httpx.AsyncClient,
) -> None:
    """Страница и её размер из адреса доходят до чтения: вторая по 4 из девяти — с пятого по восьмой
    аудит засева."""
    body = (await api.get("/api/audits?page=2&limit=4")).json()
    assert ([item["id"] for item in body["items"]], body["total"]) == ([3, 11, 6, 7], 9)


@pytest.mark.parametrize("query", ["page=92233720368547759&limit=100", "set=9223372036854775807"])
async def test_last_fit_value_of_an_edge_is_an_empty_page(
    api: httpx.AsyncClient, query: str
) -> None:
    """Последнее годное значение края — не сбой базы: 200 и пустая страница."""
    await insert_committed(*BASE, row(1, "queued"))
    response = await api.get(f"/api/audits?{query}")
    assert (response.status_code, response.json()["items"]) == (200, [])


async def test_a952_finished_items_carry_results_none(api: httpx.AsyncClient) -> None:
    """A952: элемент вида `finished` — с `results` `null` и `finished_at` `null`; у `current` поля
    `results` нет."""
    await insert_committed(*BASE, row(1, "done"), row(2, "queued"), journal=False)
    finished = (await api.get("/api/audits?view=finished")).json()["items"]
    current = (await api.get("/api/audits")).json()["items"]
    assert [(i["id"], i["results"], i["finished_at"]) for i in finished] == [(1, None, None)]
    assert "results" not in current[0]


async def test_a955_unfit_limit_is_null_and_the_list_still_answers(
    api: httpx.AsyncClient,
) -> None:
    """A955: негодное N в базе — `queue.limit` `null`, ответ 200 со списком."""
    setting = ("setting_versions", {"name": "audits_parallel", "version": 1, "value": "50"})
    await insert_committed(*BASE, row(1, "queued"), setting)
    response = await api.get("/api/audits")
    body = response.json()
    assert (response.status_code, body["queue"]["limit"], body["total"]) == (200, None, 1)


async def test_a956_item_fields_before_their_deliveries(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A956: домен — вид для показа; этап `crawl` — без названия, затем с названием из `TITLES`;
    без этапа — `null`; `pause_reason` `person` только у паузы; `finished_at` и факт — `null`;
    `ready_at` и прогноз — от Ч3.7: у аудита без журнала факт в счёт — ноль, у паузы даты нет;
    `after_hang` — `false`, `waits_for` — `null`; время — UTC с `Z`."""
    freeze(monkeypatch)
    ready_at, took = started_at_read(ONE.page_limit_default)
    await insert_committed(
        *BASE,
        row(1, "running", domain="xn--80aikifvh.example", stage="crawl", started_at=CREATED),
        row(2, "paused"),
        journal=False,
    )
    first = (await api.get("/api/audits")).json()["items"]
    monkeypatch.setitem(stage_names.TITLES, "crawl", "Обход сайта")
    second = (await api.get("/api/audits")).json()["items"]
    assert first[0] == {
        "id": 1,
        "domain": "приклад.example",
        "language": "uk",
        "country": "UA",
        "mode": "economy",
        "status": "running",
        "stage": {"name": "crawl", "title": None},
        "place": None,
        "progress": None,
        "ready_at": ready_at,
        "created_at": "2026-12-11T09:00:00Z",
        "finished_at": None,
        "duration": {"fact": None, "forecast": took},
        "after_hang": False,
        "waits_for": None,
        "pause_reason": None,
        "actions": ["pause"],
    }
    assert second[0]["stage"] == {"name": "crawl", "title": "Обход сайта"}
    assert (first[1]["stage"], first[1]["pause_reason"]) == (None, "person")
    assert (first[1]["ready_at"], first[1]["duration"]["forecast"]) == (None, took)
