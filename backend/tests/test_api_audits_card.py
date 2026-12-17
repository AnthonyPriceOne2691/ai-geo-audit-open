"""Маршрут карточки `GET /api/audits/{id}` (Ч3.9б; A962, A963): номер в адресе — схемой параметра
на уровне модуля (L43), 422 на каждый негодный, 404 на номер, которого нет; форма карточки — поля
элемента и свои. Три роли — с пропусками учёток Ч1.9; в остальных тестах вошедшего даёт подмена
зависимости `working_user`, как в тестах списка. Аудиты — сырые вставки без журнала смен
статуса."""

from __future__ import annotations

from collections.abc import AsyncIterator

import authtools
import dbtools
import httpx
import pytest
from api_probes import PASS, build, client, use_database
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_audits_list import CREATED, USER, freeze, row, started_at_read
from test_audits_models import BASE, insert_committed
from test_sets_models import NAME

from ai_geo_audit.access.models import User
from ai_geo_audit.api import access
from ai_geo_audit.api.app import create_app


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


async def test_a962_the_card_is_the_item_with_its_own_fields(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A962: карточка — поля элемента, `set` с номером, названием и версией, параметры ввода как в
    базе, `started_at`; `ready_at` и прогноз — от Ч3.7 по пределу аудита; `reason` и `launched_by`
    — `null`; время — UTC с `Z`."""
    freeze(monkeypatch)
    ready_at, took = started_at_read(300)
    extra = {"stage": "crawl", "started_at": CREATED, "page_limit": 300, "queries": ["q"]}
    extra |= {"competitors": ["b.example.org"], "sc_sitemap_submitted": True}
    await insert_committed(*BASE, row(1, "running", **extra, logs_ai_bots="served"), journal=False)
    response = await api.get("/api/audits/1")
    assert (response.status_code, response.json()) == (
        200,
        {
            "id": 1,
            "domain": "a1.example.org",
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
            "set": {"id": 10, "name": NAME, "version": 1},
            "page_limit": 300,
            "queries": ["q"],
            "competitors": ["b.example.org"],
            "priority_pages": ["/"],
            "ignore_robots": False,
            "sc_sitemap_submitted": True,
            "sc_video_indexed": None,
            "logs_ai_bots": "served",
            "launched_by": None,
            "started_at": "2026-12-11T09:00:00Z",
            "reason": None,
        },
    )


async def test_a962_the_card_is_the_same_for_every_role(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A962: с `pu`, `pm`, `pa` — 200 и одна и та же карточка при одном времени чтения, кроме
    `actions`: что кому можно, судит таблица действий (Ч3.5б, A2033); без пропуска и с `pn` карточки
    нет."""
    freeze(monkeypatch)
    await insert_committed(*BASE, row(1, "queued"), journal=False)
    async with client(create_app()) as http:
        out = await http.get("/api/audits/1")
        flagged = await http.get("/api/audits/1", headers=authtools.pass_of(accounts["n"]))
        roles = [
            await http.get("/api/audits/1", headers=authtools.pass_of(accounts[who]))
            for who in "uma"
        ]
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(flagged, "change-password") == []
    assert [(r.status_code, r.json()["id"]) for r in roles] == [(200, 1)] * 3
    bodies = [r.json() for r in roles]
    may = [body.pop("actions") for body in bodies]
    assert may == [["pause"], ["pause", "cancel"], ["pause", "cancel"]]
    assert bodies[0] == bodies[1] == bodies[2]


@pytest.mark.parametrize(
    ("number", "kind"),
    [
        ("0", "greater_than_equal"),
        ("abc", "int_parsing"),
        ("9223372036854775808", "less_than_equal"),
    ],
)
async def test_a963_a_bad_number_is_422_without_the_input(
    api: httpx.AsyncClient, number: str, kind: str
) -> None:
    """A963: `0`, `abc`, 2^63 — 422 `invalid`, у ошибки только `loc` и `type`: тело целиком."""
    response = await api.get(f"/api/audits/{number}")
    assert (response.status_code, response.json()) == (
        422,
        {
            "detail": "Запрос заполнен неверно — проверьте данные",
            "kind": "invalid",
            "retry": False,
            "errors": [{"loc": ["path", "id"], "type": kind}],
        },
    )


async def test_a963_a_missing_number_is_not_found(api: httpx.AsyncClient) -> None:
    """A963: номер, которого нет, — 404 `not-found` текстом договора."""
    response = await api.get("/api/audits/9223372036854775807")
    assert (response.status_code, response.json()) == (
        404,
        {"detail": "Такого адреса нет", "kind": "not-found", "retry": False},
    )
