"""Запись итога проверки (A752, A753, A760, A764): `record` под `hold` Ч3.3а на настоящих фиксациях.

Аудит A спеки — аудит № 1 на встроенном наборе при редакции 1 из Ф5, взятый захватом Ч3.3а
(`claim`) задачей `ring-…a`; счётчик аудитов — с 1, редакции, версии, итоги и шаги сдвинуты
(L250, L297). Итоги считает движок Ч5.1а над строкой `check_rows` аудита и поставщиком П; пауза и
возврат «в работу» — сырыми командами. Тексты исходов — литералами спеки (L36)."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from typing import Any

import asyncpg
import dbtools
from checks_sample import BY_CODE, F5, StubSupplier, registry
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import job, take
from test_audits_create import execute, next_revision, run
from test_checks_rows import ready

from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.models import CheckResultPage
from ai_geo_audit.checks.record import Recorded, record
from ai_geo_audit.checks.rows import CheckRow, check_rows
from ai_geo_audit.checks.verdict import Verdict
from ai_geo_audit.reference.models import Unit

#: Задачи спеки: `ring-…a` держит аудит A, `ring-…b` — другая.
JOB_A, JOB_B = job(0xA), job(0xB)
#: Номера итогов и шагов — не с 1: номер итога не совпадёт с номером аудита (L250).
SHIFT = (
    "SELECT setval(pg_get_serial_sequence('check_results', 'id'), 90),"
    " setval(pg_get_serial_sequence('audit_steps', 'id'), 60)"
)
PAUSE = "UPDATE audits SET status = 'paused' WHERE id = $1"
RESUME = "UPDATE audits SET status = 'running' WHERE id = $1"
RESULTS = (
    "SELECT id, audit_id, code, status, recommendation, created_at FROM check_results ORDER BY code"
)
COUNTS = (
    "SELECT code, pages_ok, pages_attention, pages_error, pages_no_data FROM check_results"
    " ORDER BY code"
)
PAGES = "SELECT result_id, count(*) FROM check_result_pages GROUP BY result_id"
BARE_OK = (
    "SELECT count(*) FROM check_result_pages WHERE status = 'ok' AND basis IS NULL"
    " AND value IS NULL AND threshold IS NULL AND detail IS NULL"
)
#: Колонок у вывода страницы: параметров во вставке пачки — во столько раз больше, чем строк.
PAGE_COLUMNS = len(CheckResultPage.__table__.columns)


async def audit_a(engine: AsyncEngine) -> int | None:
    """Аудит A: счётчики с 1, редакция 1 из Ф5, пары, аудит № 1 на встроенном наборе (`run`),
    номера итогов и шагов сдвинуты; захват Ч3.3а задачей `ring-…a` с первым этапом `checks`.
    Номер — из исхода захвата."""
    await run(engine, await ready(engine))
    await execute(SHIFT)
    return (await take(engine, JOB_A, "checks")).number


async def judged(
    engine: AsyncEngine, number: object, code: str, facts: StubSupplier
) -> tuple[Verdict, CheckRow]:
    """Итог движка над строкой `code` из `check_rows` аудита — и сама строка: в ней рекомендация
    редакции аудита."""
    async with AsyncSession(engine) as session:
        row = next(item for item in await check_rows(session, number) if item.code == code)
    rules, _ = registry()
    return evaluate(row, rules=rules, facts=facts, marks={}), row


def lcp(ok: int, error: int) -> StubSupplier:
    """Страницы `/p1`…: у первых `ok` LCP 1 с, у следующих `error` — 4 с, выше порога образца."""
    pages = range(1, ok + error + 1)
    return StubSupplier([(f"/p{n}", {"lcp": Decimal(1 if n <= ok else 4)}) for n in pages])


#: Четыре итога: `91` «ОК» сайта, `92` «Ошибка» (38 из 100), `93` «Внимание» (3 из 12), `94.2`
#: «Нет данных» — охват строки.
FOUR = {
    "91": StubSupplier(site_facts={"robots": "ok"}),
    "92": lcp(62, 38),
    "93": StubSupplier([(f"/p{n}", {"ok": n > 3}) for n in range(1, 13)]),
    "94.2": StubSupplier(),
}


async def write(
    engine: AsyncEngine, number: object, job_id: str, judged_row: tuple[Verdict, CheckRow]
) -> Recorded:
    """`record` в своей сессии и фиксация."""
    verdict, row = judged_row
    async with AsyncSession(engine, expire_on_commit=False) as session:
        written = await record(session, number, job_id, verdict, row)
        await session.commit()
    return written


async def four_results(engine: AsyncEngine) -> None:
    """Аудит A и `record` четырёх итогов `FOUR` задачей `ring-…a` — каждый своей фиксацией."""
    number = await audit_a(engine)
    for code, supplier in FOUR.items():
        await write(engine, number, JOB_A, await judged(engine, number, code, supplier))


async def fetch(query: str) -> list[Any]:
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return list(await conn.fetch(query))
    finally:
        await conn.close()


async def pages_count() -> int:
    """Строк выводов страниц, что видит новое соединение, — то есть зафиксированных."""
    [found] = await fetch("SELECT count(*) FROM check_result_pages")
    return int(found[0])


@contextlib.contextmanager
def page_inserts(engine: AsyncEngine) -> Iterator[list[int]]:
    """Строк в каждой вставке выводов страниц — по порядку, пока открыт блок."""
    sizes: list[int] = []

    def seen(*args: Any) -> None:
        statement, parameters = args[2], args[3]
        if statement.startswith("INSERT INTO check_result_pages"):
            sizes.append(len(parameters) // PAGE_COLUMNS)

    event.listen(engine.sync_engine, "before_cursor_execute", seen)
    try:
        yield sizes
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", seen)


async def test_a752_a_result_is_written_only_while_the_job_holds_the_audit(
    committed: AsyncEngine,
) -> None:
    """A752: аудит A; `record` итога `92` со 100 страницами (86 «ОК», 14 «Ошибка») — «записан:
    аудит № 1, проверка 92, страниц 100»; итогов 1, страниц 100 — все у него, у 86 «ОК» нет вида,
    чисел и детали; рекомендация — текст строки `92` редакции. Затем аудит «на паузе» сырой
    командой — `record` итога `93` без записи: «аудит № 1 сейчас «на паузе»»; снова «в работе»
    сырой командой — `record` итога `93` задачей `ring-…b`: «аудит № 1 держит другая задача».
    Итогов и страниц после обоих — прежние."""
    number = await audit_a(committed)
    written = await write(
        committed, number, JOB_A, await judged(committed, number, "92", lcp(86, 14))
    )
    other = await judged(committed, number, "93", StubSupplier([("/p1", {"ok": False})]))
    await execute(PAUSE, number)
    paused = await write(committed, number, JOB_A, other)
    await execute(RESUME, number)
    foreign = await write(committed, number, JOB_B, other)
    results, pages, [bare] = await fetch(RESULTS), await fetch(PAGES), await fetch(BARE_OK)
    assert (written, paused, foreign) == (
        Recorded(results[0]["id"], "записан: аудит № 1, проверка 92, страниц 100"),
        Recorded(None, "аудит № 1 сейчас «на паузе»"),
        Recorded(None, "аудит № 1 держит другая задача"),
    )
    advice = [(item["code"], item["recommendation"]) for item in results]
    assert advice == [("92", BY_CODE["92"]["recommendation"])]
    assert ([tuple(item) for item in pages], bare[0]) == ([(written.result_id, 100)], 86)


async def test_a753_pages_go_in_batches_of_the_caller_transaction(committed: AsyncEngine) -> None:
    """A753: аудит A; `record` итога `92` с 2700 страницами — вставок выводов страниц три: 1000,
    1000 и 700 строк, в транзакции вызывающего: другое соединение до фиксации видит 0 строк, после
    — 2700."""
    number = await audit_a(committed)
    verdict, row = await judged(committed, number, "92", lcp(2700, 0))
    async with AsyncSession(committed, expire_on_commit=False) as session:
        with page_inserts(committed) as sizes:
            await record(session, number, JOB_A, verdict, row)
        before = await pages_count()
        await session.commit()
    assert (sizes, before, await pages_count()) == ([1000, 1000, 700], 0, 2700)


async def test_a760_result_rows_keep_their_recommendation_over_a_new_revision(
    committed: AsyncEngine,
) -> None:
    """A760: аудит A; `record` четырёх итогов — `91` «ОК», `92` «Ошибка», `93` «Внимание», `94.2`
    «Нет данных»: у каждой строки — аудит, код, статус, время записи; рекомендация у «Ошибки» и
    «Внимания» — текст строки Ф5, у «ОК» и «Нет данных» — нет. Новая редакция с другими
    рекомендациями — строки итогов те же."""
    await four_results(committed)
    before = [dict(item) for item in await fetch(RESULTS)]
    await next_revision([item | {"recommendation": f"changed {item['code']}"} for item in F5], 2)
    after = [dict(item) for item in await fetch(RESULTS)]
    advice = {code: BY_CODE[code]["recommendation"] for code in ("92", "93")}
    rows = [(r["audit_id"], r["code"], r["status"], r["recommendation"]) for r in before]
    assert rows == [
        (1, "91", "ok", None),
        (1, "92", "error", advice["92"]),
        (1, "93", "attention", advice["93"]),
        (1, "94.2", "no_data", None),
    ]
    assert ([r["created_at"] is not None for r in before], after) == ([True] * 4, before)


async def test_page_counts_come_from_the_tally_and_a_site_result_has_none(
    committed: AsyncEngine,
) -> None:
    """Счёт страниц итога — счёт движка: у `92` — 62/0/38/0, у `93` — 9/0/3/0; у итога сайта `91`
    и у «Нет данных» по охвату `94.2` счёта нет — NULL, а не нули."""
    await four_results(committed)
    counts = [tuple(item) for item in await fetch(COUNTS)]
    assert counts == [
        ("91", None, None, None, None),
        ("92", 62, 0, 38, 0),
        ("93", 9, 0, 3, 0),
        ("94.2", None, None, None, None),
    ]


async def test_a764_record_writes_the_unit_of_each_page_finding(committed: AsyncEngine) -> None:
    """A764: итог `92` с тремя страницами — `/p1` «ОК» с единицей, `/p2` «Ошибка» с единицей,
    `/p3` «Ошибка» без неё: у страниц — NULL, «s», NULL; у «ОК» единицы нет."""
    number = await audit_a(committed)
    verdict, row = await judged(committed, number, "92", lcp(1, 2))
    units = {"/p1": Unit.SECONDS, "/p2": Unit.SECONDS, "/p3": None}
    pages = tuple(
        replace(item, finding=replace(item.finding, unit=units[item.page]))
        for item in verdict.pages
    )
    await write(committed, number, JOB_A, (replace(verdict, pages=pages), row))
    found = await fetch("SELECT page, status, unit FROM check_result_pages ORDER BY page")
    assert [(item["page"], item["status"], item["unit"]) for item in found] == [
        ("/p1", "ok", None),
        ("/p2", "error", "s"),
        ("/p3", "error", None),
    ]
