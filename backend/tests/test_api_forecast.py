"""Срок по HTTP (Ч3.7; A1743–A1746, A1749): поля срока списка и карточки, маршрут формы.

Аудиты — сырые вставки, журнал смен статуса — со своим временем, момент чтения — подмена
`timeline.READ_AT`, как у A967: даты ожидаются точные. Настоящий момент чтения судят A1739 и форма
без подмены. Ожидания — от набора ONE (`params_sample`) и от расклада по слотам, посчитанного в
тесте, а не от модели `forecast`. Вход и роли судит A1746 — настоящей проверкой и пропусками Ч1.9;
в остальных вошедшего даёт подмена зависимости `working_user`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import authtools
import dbtools
import httpx
import params_sample
import pytest
from api_probes import PASS, build, client, use_database
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy import DateTime, event, func, insert, literal, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_api_audits_list import USER, row
from test_audit_forecast import at, expect
from test_audits_models import BASE, insert_committed
from test_audits_timeline import path

from ai_geo_audit.access.models import User
from ai_geo_audit.api import access
from ai_geo_audit.api.app import create_app
from ai_geo_audit.audits import timeline
from ai_geo_audit.audits.models import Audit, AuditMode
from ai_geo_audit.settings.models import SettingVersion
from ai_geo_audit.storage.engine import get_engine

ONE = params_sample.ONE
URGENT = expect(ONE, AuditMode.URGENT, ONE.page_limit_default)
ECONOMY = expect(ONE, AuditMode.ECONOMY, ONE.page_limit_default)
READ = at("12:00:00")
#: Вся очередь одной страницей: предел страницы списка — 100 (Ч3.9а).
ALL = "page=1&limit=100"
FORM = "/api/forecast?mode={}&page_limit={}"
URGENT_FORM = FORM.format("urgent", ONE.page_limit_default)


def reads_at(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    """Время чтения — `moment`: и факт по журналу, и даты считаются до него."""
    monkeypatch.setattr(timeline, "READ_AT", literal(moment, DateTime(timezone=True)))


def stamp(moment: datetime) -> str:
    """Дата в виде ответа: UTC с `Z`, целые секунды вниз."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def after(seconds: int) -> str:
    return stamp(READ + timedelta(seconds=seconds))


@contextmanager
def queries() -> Iterator[list[str]]:
    """Запросы движка процесса api за время блока — списком текстов."""
    seen: list[str] = []

    def note(*args: Any) -> None:
        seen.append(str(args[2]))

    engine = get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", note)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", note)


@pytest.fixture
async def api(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    """Клиент без проверки входа, чтение — в 12:00:00Z."""
    use_database(monkeypatch, dbtools.own_url())
    reads_at(monkeypatch, READ)
    app = build()
    app.dependency_overrides[access.working_user] = lambda: USER
    async with client(app) as found:
        found.headers[access.TOKEN_HEADER] = PASS
        yield found


async def body(api: httpx.AsyncClient, address: str) -> Any:
    response = await api.get(address)
    assert response.status_code == 200, response.text
    return response.json()


async def terms(api: httpx.AsyncClient, query: str) -> dict[int, tuple[str | None, int]]:
    """Страница списка: номер аудита — дата готовности и прогноз."""
    items = (await body(api, f"/api/audits?{query}"))["items"]
    return {item["id"]: (item["ready_at"], item["duration"]["forecast"]) for item in items}


async def a1738() -> None:
    """Очередь A1738 при чтении в 12:00:00Z: № 1 — R1 срочный «в работе» 60 с; № 2 — R2 экономный
    «в работе» 0 с; № 3 — Q1 срочный; № 4 — Q2 экономный; № 5 — Q3 экономный продолженный,
    отработал 50 с."""
    came = at("11:00:00")
    audits = [
        row(1, "running", mode="urgent", started_at=at("11:59:00")),
        row(2, "running", started_at=READ),
        row(3, "queued", mode="urgent"),
        row(4, "queued"),
        row(5, "queued", started_at=at("11:10:00")),
    ]
    await insert_committed(*BASE, *audits, journal=False)
    await insert_committed(
        *path(1, ("queued", came), ("running", at("11:59:00"))),
        *path(2, ("queued", came), ("running", READ)),
        *path(3, ("queued", came)),
        *path(4, ("queued", came)),
        *path(
            5,
            ("queued", came),
            ("running", at("11:10:00")),
            ("paused", at("11:10:50")),
            ("queued", at("11:30:00")),
        ),
    )


async def unfit_n(engine: AsyncEngine) -> None:
    """N в базе выше предела набора — как после сниженного `AUDIT_PARALLEL_MAX`."""
    found = {"name": "audits_parallel", "version": 1, "value": ONE.parallel_max + 1}
    async with AsyncSession(engine) as session:
        await session.execute(insert(SettingVersion).values(**found))
        await session.commit()


def complaints(caplog: pytest.LogCaptureFixture) -> int:
    """Строк ERROR о негодной настройке в журнале с прошлого вопроса."""
    count = sum(getattr(line, "event", "") == "setting-invalid" for line in caplog.records)
    caplog.clear()
    return count


async def test_a1743_list_items_carry_forecast_and_ready_at_from_one_snapshot(
    api: httpx.AsyncClient,
) -> None:
    """A1743: 30 экономных «в очереди», N=2, страница — 10: даты третьей страницы — по всей
    очереди, парами через прогноз; запросов к базе при 1 и 30 аудитах поровну. После постановки
    срочного второе чтение пересчитывает даты: срочный первый, чётные — позже на его прогноз."""
    assert (ONE.parallel_default, URGENT < ECONOMY) == (2, True), "на этом стоит расклад по слотам"
    await insert_committed(*BASE, row(1, "queued"))
    with queries() as one:
        await terms(api, "page=1&limit=10")
    await insert_committed(*(row(n, "queued") for n in range(2, 31)))
    with queries() as thirty:
        third = await terms(api, "page=3&limit=10")
    assert len(one) == len(thirty) > 0, (one, thirty)
    assert third == {n: (after((n + 1) // 2 * ECONOMY), ECONOMY) for n in range(21, 31)}
    await insert_committed(row(31, "queued", mode="urgent"))
    late = {n: URGENT if n % 2 == 0 else 0 for n in range(1, 31)}
    assert await terms(api, ALL) == {31: (after(URGENT), URGENT)} | {
        n: (after((n + 1) // 2 * ECONOMY + late[n]), ECONOMY) for n in late
    }


async def test_a1743_the_queue_of_a1738_by_its_journal(api: httpx.AsyncClient) -> None:
    """A1743 на очереди A1738: факт идущих и продолженного — из журнала смен статуса."""
    await a1738()
    assert await terms(api, ALL) == {
        1: ("2026-12-15T12:00:43Z", URGENT),
        2: ("2026-12-15T12:02:24Z", ECONOMY),
        5: ("2026-12-15T12:02:17Z", ECONOMY),
        3: ("2026-12-15T12:04:00Z", URGENT),
        4: ("2026-12-15T12:04:48Z", ECONOMY),
    }


async def test_a1742_paused_and_finished_have_a_forecast_and_no_date(
    api: httpx.AsyncClient,
) -> None:
    """A1742 по HTTP: «на паузе», «остановлен сбоем», «готов» и «отменён» — прогноз есть, даты
    нет; прогноз, записанный при создании, сильнее ключей."""
    states = {1: "paused", 2: "failed", 3: "done", 4: "cancelled"}
    await insert_committed(*BASE, *(row(n, s, forecast_seconds=500 + n) for n, s in states.items()))
    current, finished = await terms(api, ALL), await terms(api, f"view=finished&{ALL}")
    assert current | finished == {n: (None, 500 + n) for n in states}


async def test_a1744_card_and_list_agree_and_the_running_date_stands_still(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1744: № 1 «в работе» с 11:58:59,9Z, прогноз записан — 500 с; № 2 «в очереди». Чтения в
    12:00:00,2Z и 12:00:00,95Z: у карточки те же поля, что у элемента списка; дата идущего —
    начало работы плюс его прогноз, вниз до секунды, 12:07:19Z оба раза, а факт — 60 и 61;
    у ждущего факта нет — в работу не брали."""
    start = at("11:58:59") + timedelta(milliseconds=900)
    running = row(1, "running", started_at=start, forecast_seconds=500)
    await insert_committed(*BASE, running, row(2, "queued"), journal=False)
    came = ("queued", at("11:00:00"))
    await insert_committed(*path(1, came, ("running", start)), *path(2, came))
    seen = []
    for shift in (200, 950):
        reads_at(monkeypatch, READ + timedelta(milliseconds=shift))
        items = (await body(api, f"/api/audits?{ALL}"))["items"]
        cards = [await body(api, f"/api/audits/{item['id']}") for item in items]
        assert [{key: card[key] for key in items[0]} for card in cards] == items
        seen.append([(item["id"], item["ready_at"], item["duration"]["fact"]) for item in items])
    assert seen == [
        [(1, "2026-12-15T12:07:19Z", fact), (2, "2026-12-15T12:02:24Z", None)] for fact in (60, 61)
    ]


async def test_a1745_the_form_places_a_new_audit_into_the_queue(api: httpx.AsyncClient) -> None:
    """A1745 по HTTP: очередь A1738 — срочный до запуска готов 12:04:07Z, экономный 12:06:24Z."""
    await a1738()
    found = [
        await body(api, FORM.format(mode, ONE.page_limit_default)) for mode in ("urgent", "economy")
    ]
    assert found == [
        {"ready_at": "2026-12-15T12:04:07Z", "forecast": URGENT},
        {"ready_at": "2026-12-15T12:06:24Z", "forecast": ECONOMY},
    ]


async def test_a1749_unfit_n_leaves_dates_only_to_the_running(
    api: httpx.AsyncClient, committed: AsyncEngine, caplog: pytest.LogCaptureFixture
) -> None:
    """A1749: очередь A1738, N в базе выше предела — список, карточка и форма отвечают 200: у
    идущих даты прежние, у ждущих и у формы — `null`, прогноз у всех; строка ERROR о настройке —
    одна на ответ."""
    await a1738()
    await unfit_n(committed)
    caplog.clear()
    listed = await terms(api, ALL)
    assert (listed, complaints(caplog)) == (
        {
            1: ("2026-12-15T12:00:43Z", URGENT),
            2: ("2026-12-15T12:02:24Z", ECONOMY),
            5: (None, ECONOMY),
            3: (None, URGENT),
            4: (None, ECONOMY),
        },
        1,
    )
    card = await body(api, "/api/audits/3")
    assert (card["ready_at"], card["duration"]["forecast"], complaints(caplog)) == (None, URGENT, 1)
    form = await body(api, URGENT_FORM)
    assert (form, complaints(caplog)) == ({"ready_at": None, "forecast": URGENT}, 1)


async def test_a1746_form_forecast_answers_three_roles_and_writes_nothing(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1746: три роли, что создают аудит, получают дату и прогноз набора с `no-store`; очередь
    пуста — дата есть настоящий момент чтения плюс прогноз. Без пропуска — `signed-out`, со сменой
    пароля — `change-password`; аудитов в базе не прибавилось."""

    async def ask(select_: Any) -> Any:
        async with AsyncSession(committed) as session:
            return (await session.execute(select(select_))).scalar_one()

    async with client(create_app()) as http:
        before = await ask(func.clock_timestamp())
        roles = [
            await http.get(URGENT_FORM, headers=authtools.pass_of(accounts[who])) for who in "uma"
        ]
        done = await ask(func.clock_timestamp())
        out = await http.get(URGENT_FORM)
        flagged = await http.get(URGENT_FORM, headers=authtools.pass_of(accounts["n"]))
    assert [(r.status_code, r.headers["cache-control"]) for r in roles] == [(200, "no-store")] * 3
    bodies = [r.json() for r in roles]
    assert [(set(b), b["forecast"]) for b in bodies] == [({"ready_at", "forecast"}, URGENT)] * 3
    took = timedelta(seconds=URGENT)
    reads = [datetime.fromisoformat(b["ready_at"]) - took for b in bodies]
    assert before.replace(microsecond=0) <= min(reads) <= max(reads) <= done, (before, reads, done)
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(flagged, "change-password") == []
    assert await ask(func.count(Audit.id)) == 0


@pytest.mark.parametrize(
    ("query", "errors"),
    [
        (f"mode=fast&page_limit={ONE.page_limit_default}", [("mode", "enum")]),
        (
            f"mode=urgent&page_limit={ONE.page_limit_default + 1}",
            [("page_limit", "page_limit_not_offered")],
        ),
        ("mode=urgent&page_limit=many", [("page_limit", "int_parsing")]),
        (
            f"mode=urgent&page_limit={ONE.page_limit_default}&extra=1",
            [("extra", "extra_forbidden")],
        ),
        ("", [("mode", "missing"), ("page_limit", "missing")]),
    ],
    ids=["mode", "not-a-variant", "not-a-number", "extra", "empty"],
)
async def test_a1746_unfit_form_is_422_by_the_contract(
    api: httpx.AsyncClient, query: str, errors: list[tuple[str, str]]
) -> None:
    """A1746: режим не из двух, предел не из вариантов и не число, лишний параметр, пустой запрос —
    422 `invalid`; у ошибки только `loc` и `type`."""
    response = await api.get(f"/api/forecast?{query}")
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    assert response.json()["errors"] == [
        {"loc": ["query", name], "type": kind} for name, kind in errors
    ]
