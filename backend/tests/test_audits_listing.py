"""Чтение списка аудитов (Ч3.9а; A951–A953, A955, A957–A959, A961): `read_list` одной транзакцией
REPEATABLE READ READ ONLY — страница вида, `total`, место по всей очереди, числа по статусам, N из
настройки, процент и `repeat`. Аудиты ставят сырые вставки с фиксацией, номера и время — явно.
Раскладка A951 держит и A952, A958, A959: в ней три набора — 10 (активная версия), 11 (активная и
архивная версии) и 12 (только архивная); она — без журнала смен статуса (A952, Ч3.9б)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import asyncpg
import dbtools
import params_sample
import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_models import AUDIT, BASE, PUBLISHED, insert_committed

from ai_geo_audit.audits.listing import Listing, ListRequest, read_list
from ai_geo_audit.audits.models import AuditMode, AuditStatus
from ai_geo_audit.audits.ordering import View
from ai_geo_audit.config import startup_checks
from ai_geo_audit.settings import values

SETS = (
    ("check_sets", {"id": 11, "name": "Второй", "kind": "custom"}),
    ("check_sets", {"id": 12, "name": "В архиве", "kind": "custom"}),
    *(
        (
            "check_set_versions",
            {"id": v, "set_id": s, "number": n, "status": st, "published_at": PUBLISHED} | extra,
        )
        for v, s, n, st, extra in [
            (11, 11, 2, "active", {}),
            (12, 11, 1, "archived", {"archived_at": PUBLISHED}),
            (13, 12, 1, "archived", {"archived_at": PUBLISHED}),
        ]
    ),
)


def t(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 11, hour, minute, tzinfo=UTC)


def row(n: int, status: str, created: datetime, **extra: Any) -> tuple[str, dict[str, Any]]:
    return (
        "audits",
        AUDIT
        | {"id": n, "domain": f"a{n}.example.org", "status": status, "created_at": created}
        | extra,
    )


A951 = (
    row(1, "running", t(6), started_at=t(10)),
    row(2, "running", t(6, 1), started_at=t(9)),
    row(3, "queued", t(8), check_set_version_id=11),
    row(4, "queued", t(9, 30), mode="urgent"),
    row(5, "queued", t(10, 30), started_at=t(10, 40)),
    row(6, "paused", t(11), check_set_version_id=12),
    row(7, "review", t(5)),
    row(8, "failed", t(4)),
    row(9, "done", t(3)),
    row(10, "cancelled", t(2), check_set_version_id=13),
    row(11, "paused", t(7)),
)


async def read(
    engine: AsyncEngine, view: View = View.CURRENT, page: int = 1, limit: int = 20, **filters: Any
) -> Listing:
    async with AsyncSession(engine) as session:
        return await read_list(session, ListRequest(view, page, limit, **filters))


@pytest.fixture
async def a951(committed: AsyncEngine) -> AsyncEngine:
    await insert_committed(*BASE, *SETS, *A951, journal=False)
    return committed


async def test_a951_current_order_total_and_place(a951: AsyncEngine) -> None:
    """A951: `current` — 2, 1, 5, 4, 3, 11, 6, 7, 8; `total` 9; место у № 5, 4, 3 — 1, 2, 3."""
    found = await read(a951)
    assert [i.id for i in found.items] == [2, 1, 5, 4, 3, 11, 6, 7, 8]
    assert found.total == 9
    assert {i.id: i.place for i in found.items if i.place} == {5: 1, 4: 2, 3: 3}


async def test_a952_finished_by_number_without_journal(a951: AsyncEngine) -> None:
    """A952: `finished` без журнала — 10, 9; время окончания и факт — `None`."""
    found = await read(a951, View.FINISHED)
    assert [(i.id, i.finished_at, i.fact) for i in found.items] == [
        (10, None, None),
        (9, None, None),
    ]


async def test_a958_repeat_only_with_an_active_version(a951: AsyncEngine) -> None:
    """A958: «готов» и «остановлен сбоем» при активной версии набора — `repeat`; «отменён» с
    набором в архиве и прочие статусы — нет."""
    both = (await read(a951)).items + (await read(a951, View.FINISHED)).items
    assert sorted(i.id for i in both if i.repeat) == [8, 9]


@pytest.mark.parametrize(
    ("filters", "ids"),
    [
        pytest.param(
            {"statuses": (AuditStatus.QUEUED, AuditStatus.PAUSED)}, [5, 4, 3, 11, 6], id="status"
        ),
        pytest.param({"mode": AuditMode.URGENT}, [4], id="mode"),
        pytest.param({"set_id": 11}, [3, 6], id="set-any-version"),
        pytest.param(
            {"statuses": (AuditStatus.QUEUED,), "mode": AuditMode.ECONOMY, "set_id": 11},
            [3],
            id="all",
        ),
    ],
)
async def test_a959_filters_narrow_items_not_queue(
    a951: AsyncEngine, filters: dict[str, Any], ids: list[int]
) -> None:
    """A959: фильтры сужают `items` и `total`; числа и место — как без фильтра."""
    plain, found = await read(a951), await read(a951, **filters)
    assert ([i.id for i in found.items], found.total) == (ids, len(ids))
    assert found.queue == plain.queue
    assert {i.id: i.place for i in found.items} == {
        i.id: i.place for i in plain.items if i.id in ids
    }


@pytest.mark.parametrize(("page", "ids"), [(1, range(1, 7)), (3, range(13, 18)), (4, [])])
async def test_a953_pages_by_limit(committed: AsyncEngine, page: int, ids: Any) -> None:
    """A953: 17 текущих по 6 — страница 1 — 1–6, 3 — 13–17, 4 — пусто при `total` 17."""
    await insert_committed(*BASE, *(row(n, "queued", t(0, n)) for n in range(1, 18)))
    found = await read(committed, page=page, limit=6)
    assert ([i.id for i in found.items], found.total) == (list(ids), 17)


async def test_a955_counts_waiting_max_and_live_limit(committed: AsyncEngine) -> None:
    """A955: семь ключей с нулями; `waiting_max_id` — наибольший среди ждущих и на паузе; N — 4,
    затем 6 без перезапуска; без ждущих и на паузе — `None`."""
    await insert_committed(
        *BASE,
        row(1, "queued", t(1)),
        row(5, "paused", t(2)),
        row(3, "queued", t(3)),
        row(9, "running", t(4)),
    )
    seen = []
    for limit in (4, 6):
        async with AsyncSession(committed) as session:
            await values.put_setting(session, "audits_parallel", limit)
            await session.commit()
        seen.append((await read(committed)).queue)
    zero = dict.fromkeys(AuditStatus, 0)
    counts = zero | {AuditStatus.QUEUED: 2, AuditStatus.PAUSED: 1, AuditStatus.RUNNING: 1}
    assert [(q.limit, q.counts, q.waiting_max_id) for q in seen] == [(4, counts, 5), (6, counts, 5)]
    await dbtools.truncate(committed)
    await insert_committed(*BASE, row(9, "running", t(4)))
    assert (await read(committed)).queue.waiting_max_id is None


@pytest.mark.parametrize("saved", [None, 4], ids=["из-окружения", "из-базы"])
async def test_list_reads_the_limit_with_only_the_keys_of_api(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, saved: int | None
) -> None:
    """В окружении — только ключи, что проверка старта требует от api: список читается, N — из
    настройки, а без её строки — из умолчания окружения. Общая фикстура ставит ключи всех
    процессов разом и нехватку ключа у api прячет."""
    sample = params_sample.ONE
    params_sample.unset(monkeypatch, *(set(params_sample.KEYS) - startup_checks.required("api")))
    await insert_committed(*BASE, row(1, "queued", t(1)))
    if saved is not None:
        async with AsyncSession(committed) as session:
            await values.put_setting(session, "audits_parallel", saved)
            await session.commit()
    found = await read(committed)
    assert (found.queue.limit, [i.id for i in found.items]) == (
        saved or sample.parallel_default,
        [1],
    )


async def test_a955_unfit_limit_is_none_with_a_log_line(
    committed: AsyncEngine, caplog: pytest.LogCaptureFixture
) -> None:
    """A955: негодное N в базе — `limit` `None`, строка журнала `setting-invalid` одна, список
    читается."""
    setting = ("setting_versions", {"name": "audits_parallel", "version": 1, "value": "50"})
    await insert_committed(*BASE, row(1, "queued", t(1)), setting)
    caplog.set_level(logging.ERROR, logger="ai_geo_audit.settings")
    found = await read(committed)
    records = [r for r in caplog.records if r.name == "ai_geo_audit.settings"]
    events = [(r.levelname, getattr(r, "event", None)) for r in records]
    assert (found.queue.limit, [i.id for i in found.items], events) == (
        None,
        [1],
        [("ERROR", "setting-invalid")],
    )


def step(audit: int, kind: str, target: str, attempt: int, status: str) -> tuple[str, dict]:
    ended = {"finished_at": t(12)} | ({"result": "{}"} if status == "done" else {})
    failed = {"error": "сбой", "failure": "retry"} if status == "failed" else {}
    extra = {} if status == "running" else ended | failed
    return (
        "audit_steps",
        {"audit_id": audit, "kind": kind, "target": target, "attempt": attempt, "status": status}
        | extra,
    )


async def test_a957_progress_from_steps(committed: AsyncEngine) -> None:
    """A957: цели — различные «вид, цель», сделанные — с попыткой «сделан»: 75; без шагов — `None`;
    «готов» — 100; незаконченный со всеми сделанными — 99; «остановлен сбоем» с одной из трёх —
    33."""
    await insert_committed(
        *BASE,
        *(
            row(n, s, t(n))
            for n, s in [(1, "running"), (2, "running"), (3, "done"), (4, "paused"), (5, "failed")]
        ),
        step(1, "page", "/a", 1, "done"),
        step(1, "page", "/b", 1, "done"),
        step(1, "page", "/c", 1, "running"),
        step(1, "check", "x", 1, "failed"),
        step(1, "check", "x", 2, "done"),
        step(4, "page", "/a", 1, "done"),
        step(5, "page", "/a", 1, "done"),
        step(5, "page", "/b", 1, "failed"),
        step(5, "page", "/c", 1, "running"),
    )
    items = (await read(committed)).items + (await read(committed, View.FINISHED)).items
    assert {i.id: i.progress for i in items} == {1: 75, 2: None, 3: 100, 4: 99, 5: 33}


SEED = """
INSERT INTO audits (id, domain, language, country, mode, page_limit, priority_pages,
  check_set_version_id, reference_revision_id, status, created_at, started_at)
SELECT n, 'a' || n || '.example.org', 'uk', 'UA',
  (ARRAY['urgent', 'economy'])[n % 2 + 1], 1, '{/}', 10, 10,
  (ARRAY['queued', 'running', 'paused', 'review', 'failed', 'done', 'cancelled'])[n % 7 + 1],
  timestamptz '2026-12-11 00:00Z' + (n * 37 % 101) * interval '1 minute',
  CASE WHEN n % 7 = 1 OR n % 3 = 0
    THEN timestamptz '2026-12-11 12:00Z' + (n % 13) * interval '1 minute' END
FROM generate_series(FIRST, LAST) AS n;
INSERT INTO audit_steps (audit_id, kind, target, status, result, finished_at)
SELECT n, 'page', '/' || k, 'done', '{}', now() FROM generate_series(FIRST, LAST) AS n,
  generate_series(1, n % 4) AS k;
"""


def contract(rows: list[asyncpg.Record]) -> list[int]:
    """Порядок `current` по договору, посчитанный без SQL."""
    group = {"running": 0, "queued": 1, "paused": 2, "review": 3, "failed": 4}
    key: dict[str, Callable[[Any], tuple[Any, ...]]] = {
        "running": lambda r: (r["started_at"], r["id"]),
        "queued": lambda r: (
            r["started_at"] is None,
            r["mode"] != "urgent",
            r["created_at"],
            r["id"],
        ),
    }
    current = [r for r in rows if r["status"] in group]
    ordered = sorted(
        current,
        key=lambda r: (
            group[r["status"]],
            *key.get(r["status"], lambda r: (r["created_at"], r["id"]))(r),
        ),
    )
    return [r["id"] for r in ordered]


async def test_a961_constant_queries_and_the_whole_contract_order(committed: AsyncEngine) -> None:
    """A961: число запросов на чтение — одно и то же на малом засеве и на сотнях аудитов,
    страницах малого и наибольшего `limit`. Вся выдача `current` по страницам наибольшего `limit` —
    порядок договора, посчитанный в тесте; вторая страница малого `limit` — срез того же порядка."""
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await insert_committed(*BASE)
        counted = []
        for first, last, limit in ((1, 17, 6), (18, 300, 100)):
            for part in SEED.split(";")[:2]:
                await conn.execute(part.replace("FIRST", str(first)).replace("LAST", str(last)))
            event.listen(committed.sync_engine, "before_cursor_execute", listener)
            try:
                await read(committed, limit=limit)
            finally:
                event.remove(committed.sync_engine, "before_cursor_execute", listener)
            counted.append(len(sent))
            sent.clear()
        expected = contract(await conn.fetch("SELECT * FROM audits"))
    finally:
        await conn.close()
    pages = [await read(committed, page=p, limit=100) for p in range(1, 4)]
    second = await read(committed, page=2, limit=6)
    assert counted[0] == counted[1] > 0
    assert [i.id for p in pages for i in p.items] == expected
    assert [i.id for i in second.items] == expected[6:12]


async def test_read_list_is_one_repeatable_read_read_only_transaction(a951: AsyncEngine) -> None:
    """Р3: все запросы чтения — одной транзакцией REPEATABLE READ READ ONLY; после чтения сессия
    без открытой транзакции."""
    seen: list[tuple[object, object]] = []

    def listener(conn: Any, *_: Any) -> None:
        options = conn.get_execution_options()
        seen.append((options.get("isolation_level"), options.get("postgresql_readonly")))

    event.listen(a951.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(a951) as session:
            await read_list(session, ListRequest(View.CURRENT, 1, 20))
            still = session.in_transaction()
    finally:
        event.remove(a951.sync_engine, "before_cursor_execute", listener)
    assert set(seen) == {("REPEATABLE READ", True)}
    assert still is False
