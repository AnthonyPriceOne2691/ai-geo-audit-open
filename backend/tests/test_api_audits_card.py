"""Маршрут карточки `GET /api/audits/{id}` (Ч3.9б; A962, A963): номер в адресе — схемой параметра
на уровне модуля (L43), 422 на каждый негодный, 404 на номер, которого нет; форма карточки — поля
элемента и свои. Доступ к карточке и все запросы книги `GET /api/audits/{id}/xls` проверяются
через приложение с пропусками тестовых учёток Ч1.9. Остальные тесты карточки используют подмену
зависимости `working_user`. Книги собраны из синтетических данных Ч5.6а."""

from __future__ import annotations

import hashlib
from collections.abc import AsyncIterator
from contextlib import closing
from dataclasses import replace
from io import BytesIO
from typing import Any

import authtools
import dbtools
import httpx
import pytest
import reports_sample as sample
from api_probes import PASS, build, client, use_database
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from openpyxl import load_workbook
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_audits_list import CREATED, freeze, row, started_at_read
from test_audits_models import BASE, fetchval, insert_committed
from test_sets_models import NAME

from ai_geo_audit.access.models import User
from ai_geo_audit.api import access
from ai_geo_audit.api.app import create_app
from ai_geo_audit.reports import xls

Passes = dict[str, dict[str, str]]
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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
            "stage": {"name": "crawl", "title": "Обход сайта"},
            "place": None,
            "progress": None,
            "ready_at": ready_at,
            "created_at": "2026-12-11T09:00:00Z",
            "finished_at": None,
            "duration": {"fact": None, "forecast": took},
            "after_hang": False,
            "pause_reason": None,
            "actions": [],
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
            "file_state": "none",
        },
    )


@pytest.fixture
def passes(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> Passes:
    """Пропуска трёх рабочих ролей и учётки с обязательной сменой пароля."""
    return {who: authtools.pass_of(accounts[who]) for who in "uman"}


async def test_a962_the_card_is_the_same_for_every_role(
    passes: Passes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A962: с `pu`, `pm`, `pa` — 200 и одна и та же карточка при одном времени чтения; без пропуска
    и с `pn` карточки нет."""
    freeze(monkeypatch)
    await insert_committed(*BASE, row(1, "queued"), journal=False)
    async with client(create_app()) as http:
        out = await http.get("/api/audits/1")
        flagged = await http.get("/api/audits/1", headers=passes["n"])
        roles = [await http.get("/api/audits/1", headers=passes[who]) for who in "uma"]
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(flagged, "change-password") == []
    assert [(r.status_code, r.json()["id"]) for r in roles] == [(200, 1)] * 3
    assert roles[0].json() == roles[1].json() == roles[2].json()
    assert roles[0].json()["file_state"] == "none"
    assert "results" not in roles[0].json()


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


async def test_done_card_returns_only_its_own_check_statuses(api: httpx.AsyncClient) -> None:
    """Готовая карточка отдаёт статусы своего аудита даже при совпадении кодов проверок."""
    await insert_committed(
        *BASE,
        row(1, "done"),
        row(2, "done"),
        ("check_results", {"audit_id": 1, "code": "13", "status": "ok", "basis": "finding"}),
        ("check_results", {"audit_id": 1, "code": "18", "status": "no_data", "basis": "empty"}),
        ("check_results", {"audit_id": 2, "code": "13", "status": "no_data", "basis": "empty"}),
        ("check_results", {"audit_id": 2, "code": "29", "status": "ok", "basis": "finding"}),
    )
    first = await api.get("/api/audits/1")
    second = await api.get("/api/audits/2")
    assert (first.status_code, second.status_code) == (200, 200)
    assert "sitemap" not in first.json()["results"]
    assert "sitemap" not in second.json()["results"]
    assert first.json()["results"]["statuses"] == {"13": "ok", "18": "no_data"}
    assert second.json()["results"]["statuses"] == {"13": "no_data", "29": "ok"}


def _xls(
    number: int,
    version: int,
    *,
    language: str = "ru",
    name: str | None = None,
    reason: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Версия с настоящей книгой или удержанный выпуск без тела."""
    site = f"a{number}.example.org"
    record: dict[str, Any] = {
        "audit_id": number,
        "kind": "xls",
        "language": language,
        "version": version,
        "name": name or f"{site}_2026-12-11_v{version}.xlsx",
    }
    if reason is not None:
        return "report_files", record | {"state": "withheld", "reason": reason}
    passport = replace(
        sample.PASSPORT,
        site=site,
        audit_id=number,
        file_version=version,
        language="uk",
        country="UA",
    )
    body = xls.build(replace(sample.full(), passport=passport))
    record.update(
        state="ready",
        body=body,
        size=len(body),
        sha256=hashlib.sha256(body).hexdigest(),
    )
    return "report_files", record


async def _snapshot() -> tuple[str, str]:
    """Все сохранённые поля аудитов и версий в устойчивом порядке."""
    audits = await fetchval("SELECT jsonb_agg(a ORDER BY a.id) FROM audits a")
    versions = await fetchval("SELECT jsonb_agg(f ORDER BY f.id) FROM report_files f")
    return audits, versions


def _assert_book(response: httpx.Response, expected: dict[str, Any]) -> None:
    assert response.status_code == 200
    assert response.content == expected["body"]
    assert response.headers["content-type"] == XLSX_MIME
    assert response.headers["content-length"] == str(expected["size"])
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    name = expected["name"]
    assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
    with closing(load_workbook(BytesIO(response.content))) as book:
        assert book.sheetnames == ["Сводка", "Проверки", "Страницы"]
        passport = dict(book["Сводка"].iter_rows(max_col=2, values_only=True))
    assert passport["Номер аудита"] == expected["audit_id"]
    assert passport["Версия файла"] == expected["version"]


def _assert_no_book(response: httpx.Response) -> None:
    assert (response.status_code, response.json()) == (
        404,
        {"detail": "Такого адреса нет", "kind": "not-found", "retry": False},
    )
    assert "content-disposition" not in response.headers
    assert response.headers["cache-control"] == "no-store"


async def test_card_building_hides_previous_file_for_every_role(passes: Passes) -> None:
    """При сборке прежняя версия не меняет состояние и не открывает скачивание."""
    previous = _xls(1, 1, name="previous-book.xlsx")
    await insert_committed(
        *BASE,
        row(1, "running", stage="file", started_at=CREATED),
        previous,
    )
    before = await _snapshot()
    async with client(create_app()) as http:
        for who in "uma":
            response = await http.get("/api/audits/1", headers=passes[who])
            assert response.status_code == 200
            card = response.json()
            assert (card["status"], card["file_state"]) == ("running", "building")
            assert "results" not in card
            assert previous[1]["name"] not in response.text
            assert previous[1]["body"] not in response.content
            _assert_no_book(await http.get("/api/audits/1/xls", headers=passes[who]))
    assert await _snapshot() == before


async def test_xls_latest_version_of_this_audit_for_every_role(passes: Passes) -> None:
    """Версия 2 записана раньше версии 1. Более высокие версии относятся к другому языку
    и другому аудиту. Повторное чтение оставляет все строки прежними."""
    current = _xls(1, 2)
    other = _xls(2, 4)
    await insert_committed(
        *BASE,
        row(1, "done"),
        row(2, "done"),
        current,
        _xls(1, 1),
        _xls(1, 3, language="en"),
        other,
    )
    before = await _snapshot()
    async with client(create_app()) as http:
        for who in "uma":
            response = await http.get("/api/audits/1/xls", headers=passes[who])
            _assert_book(response, current[1])
        response = await http.get("/api/audits/2/xls", headers=passes["u"])
        _assert_book(response, other[1])
    assert await _snapshot() == before


async def test_xls_requires_entry_and_password_change(passes: Passes) -> None:
    """Готовая книга недоступна без входа и до обязательной смены пароля."""
    ready = _xls(1, 1)
    await insert_committed(*BASE, row(1, "done"), ready)
    async with client(create_app()) as http:
        out = await http.get("/api/audits/1/xls")
        flagged = await http.get("/api/audits/1/xls", headers=passes["n"])
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(flagged, "change-password") == []
    for response in (out, flagged):
        assert response.status_code == 403
        assert response.headers["cache-control"] == "no-store"
        assert "content-disposition" not in response.headers
        assert ready[1]["body"] not in response.content


async def test_xls_is_hidden_until_both_audit_and_file_are_ready(passes: Passes) -> None:
    """Сборка с прежней книгой, отсутствие файла, сбой, сборка без книги, другой язык
    и отсутствие аудита дают одинаковый отказ."""
    await insert_committed(
        *BASE,
        row(1, "running", stage="file", started_at=CREATED),
        row(2, "done"),
        row(3, "failed"),
        row(4, "running", stage="file", started_at=CREATED),
        row(5, "done"),
        _xls(1, 1),
        _xls(3, 1),
        _xls(5, 1, language="en"),
    )
    before = await _snapshot()
    async with client(create_app()) as http:
        for number in (1, 2, 3, 4, 5, 6):
            response = await http.get(f"/api/audits/{number}/xls", headers=passes["u"])
            _assert_no_book(response)
    assert await _snapshot() == before


async def test_xls_withheld_next_version_hides_the_previous_book(passes: Passes) -> None:
    """После удержания версии 2 тот же адрес перестаёт отдавать версию 1 и скрывает причину."""
    ready = _xls(1, 1)
    reason = "private-hold-marker"
    await insert_committed(*BASE, row(1, "done"), ready)
    async with client(create_app()) as http:
        response = await http.get("/api/audits/1/xls", headers=passes["u"])
        _assert_book(response, ready[1])
        await insert_committed(_xls(1, 2, reason=reason))
        before = await _snapshot()
        for who in "uma":
            response = await http.get("/api/audits/1/xls", headers=passes[who])
            _assert_no_book(response)
            assert reason not in response.text
            assert all(reason not in value for value in response.headers.values())
            assert ready[1]["body"] not in response.content
    assert await _snapshot() == before


@pytest.mark.parametrize("name", ["../report.xlsx", 'bad"\r\nX-Test: 1.xlsx', "report.xlsm"])
async def test_xls_unsafe_stored_name_has_a_safe_fallback(passes: Passes, name: str) -> None:
    """Путь, разрыв заголовка и чужое расширение не переносятся в имя вложения."""
    ready = _xls(1, 1, name=name)
    await insert_committed(*BASE, row(1, "done"), ready)
    async with client(create_app()) as http:
        response = await http.get("/api/audits/1/xls", headers=passes["u"])
    assert response.status_code == 200
    assert response.content == ready[1]["body"]
    assert response.headers["content-disposition"] == 'attachment; filename="audit-1.xlsx"'
    assert "x-test" not in response.headers
