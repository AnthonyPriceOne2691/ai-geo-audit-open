"""Маршрут списка аудитов `GET /api/audits` (Ч3.9а; A952–A956): схема параметров, 422 на каждый
негодный, форма ответа и поля элемента до своих сдач. Вошедшего даёт подмена зависимости
`working_user`: роли, смену пароля и `no-store` у трёх ролей судит A950 с пропусками Ч1.9.
Аудиты ставят сырые вставки с фиксацией; движок процесса смотрит в базу копии."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import dbtools
import httpx
import pytest
from api_probes import PASS, build, client, use_database
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_models import AUDIT, BASE, insert_committed

from ai_geo_audit.api import access
from ai_geo_audit.audits import stage_names

CREATED = datetime(2026, 12, 11, 9, tzinfo=UTC)


def row(n: int, status: str, **extra: Any) -> tuple[str, dict[str, Any]]:
    base = {"id": n, "domain": f"a{n}.example.org", "status": status, "created_at": CREATED}
    return ("audits", AUDIT | base | extra)


@pytest.fixture
async def api(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    use_database(monkeypatch, dbtools.own_url())
    app = build()
    app.dependency_overrides[access.working_user] = lambda: None
    async with client(app) as found:
        found.headers[access.TOKEN_HEADER] = PASS
        yield found


async def test_a953_defaults_from_the_address_numbers(api: httpx.AsyncClient) -> None:
    """A953: без параметров — `current` и умолчания из «Числа в адресе»; пустой список — `total`
    0; числа семи статусов — нулями; `actions` очереди пуст, `user_pause` — `true`."""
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


async def test_a952_finished_items_carry_results_none(api: httpx.AsyncClient) -> None:
    """A952: элемент вида `finished` — с `results` `null` и `finished_at` `null`; у `current` поля
    `results` нет."""
    await insert_committed(*BASE, row(1, "done"), row(2, "queued"))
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
    без этапа — `null`; `pause_reason` `person` только у паузы; `ready_at`, `finished_at` —
    `null`; `duration` — оба поля `null`; `after_hang` — `false`; время — UTC с `Z`."""
    await insert_committed(
        *BASE,
        row(1, "running", domain="xn--80aikifvh.example", stage="crawl", started_at=CREATED),
        row(2, "paused"),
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
        "ready_at": None,
        "created_at": "2026-12-11T09:00:00Z",
        "finished_at": None,
        "duration": {"fact": None, "forecast": None},
        "after_hang": False,
        "pause_reason": None,
        "actions": [],
    }
    assert second[0]["stage"] == {"name": "crawl", "title": "Обход сайта"}
    assert (first[1]["stage"], first[1]["pause_reason"]) == (None, "person")
