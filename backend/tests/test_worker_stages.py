"""Исполнитель этапов (Ч3.3б; A525–A528 исполнителем напрямую): этапы-заглушки теста, граница —
одна фиксация, мягкий срок — от захвата этой задачей, причина сбоя — классом, без текста
исключения. Аудиты — сырые вставки с фиксацией (`test_audits_claim`), захват — `claim` номером
`ring-…` с первым этапом «a»; rq и звонка здесь нет — задачу и звонок судит
`test_worker_audit_run.py`. Штатная цепочка проверяется отдельно на созданном аудите с
синтетическим транспортом и тестовым стоп-листом, включая продолжение перед файлом."""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import secrets
import time
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import asyncpg
import dbtools
import httpx
import params_sample
import pytest
import reference_sample
import reports_sample as sample
from filetools import file_steps, files, outbox, use_service
from openpyxl import load_workbook
from page_fakes import SITE, PageSite, install_pages, moved, page
from rq.timeouts import JobTimeoutException
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.util import await_only
from test_audits_claim import audit, job, reason, state, take
from test_audits_create import builtin, created, execute, pairs, run
from test_audits_models import BASE, insert_committed
from test_sets_create import fetch

from ai_geo_audit.audits.models import Audit
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.worker import stages, stop
from ai_geo_audit.worker.stages import Ended, Outcome, Stage, Work

pytestmark = pytest.mark.usefixtures("hang_dump")

Run = Callable[[Work], Awaitable[Ended]]


@pytest.fixture(autouse=True)
def clean_stop() -> Iterator[None]:
    """Флаг остановки чистый до и после теста."""
    stop._requested.clear()
    yield
    stop._requested.clear()


def listed(monkeypatch: pytest.MonkeyPatch, **runs: Run) -> None:
    """Список этапов теста — по порядку имён."""
    found = tuple(Stage(name, f"этап {name}", run) for name, run in runs.items())
    monkeypatch.setattr(stages, "STAGES", found)


async def done(work: Work) -> Ended:
    return Ended.DONE


async def go(engine: AsyncEngine, first: str | None = "a") -> tuple[int, Outcome]:
    """Захват ждущего задачей `job(1)` и исполнитель с мигом захвата: номер аудита и исход."""
    claimed = await take(engine, job(1), first)
    assert claimed.number is not None, claimed
    work = Work(engine, claimed.number, job(1))
    return claimed.number, await stages.execute(work, time.monotonic())


async def row(name: str = "first") -> tuple[Any, ...]:
    """Статус, номер задачи, этап аудита — новым соединением."""
    return (await state())[name][1:4]


#: Каждая таблица схемы `public` строками (`query_to_xml`) — как `redis_text()` читает весь Redis:
#: строки аудитов, отметки шагов (`audit_steps.error`, Ч3.1в) и таблицы, что появятся позже.
EVERYTHING = (
    "SELECT string_agg(query_to_xml(format('SELECT * FROM %I.%I', schemaname, tablename), true,"
    " false, '')::text, ' ') FROM pg_tables WHERE schemaname = 'public'"
)


async def everything() -> str:
    """Вся база теста текстом — для поиска метки (A526: метки нет в базе)."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        found: str | None = await conn.fetchval(EVERYTHING)
        return found or ""
    finally:
        await conn.close()


async def test_a525_stages_go_in_order_with_their_name_in_the_row_and_end_done(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A525 (1), исполнителем: «a», затем «b»; перед каждым — имя этапа в строке аудита и «в
    работе»; итог — «готов»."""
    seen: list[tuple[str, tuple[Any, ...]]] = []

    def stage(name: str) -> Run:
        async def run(work: Work) -> Ended:
            seen.append((name, await row()))
            return Ended.DONE

        return run

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=stage("a"), b=stage("b"))
    _, ended = await go(committed)
    assert ended is Outcome.DONE
    assert seen == [("a", ("running", job(1), "a")), ("b", ("running", job(1), "b"))]
    assert await row() == ("done", job(1), "b")


async def test_a525_an_audit_paused_during_a_is_lost_at_the_boundary_without_a_write(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A525 (4), исполнителем: пока идёт «a», другое соединение — «в работе → на паузе»; на
    границе перед «b» записи нет: «на паузе», этап «a»; «b» не начат; исход — «потерян»."""
    started: list[Work] = []

    async def pause(work: Work) -> Ended:
        async with AsyncSession(committed, expire_on_commit=False) as session:
            await change_status(session, await session.get_one(Audit, work.audit), "paused")
            await session.commit()
        return Ended.DONE

    async def never(work: Work) -> Ended:
        started.append(work)
        return Ended.DONE

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=pause, b=never)
    _, ended = await go(committed)
    assert (ended, started) == (Outcome.LOST, [])
    assert await row() == ("paused", job(1), "a")


async def test_a526_a_failing_stage_stops_the_audit_by_class_without_the_text(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A526 (1), исполнителем: «b» бросает исключение с меткой — «остановлен сбоем», этап «b»,
    причина «этап b: сбой ValueError»; метки нет в базе и в журнале, в журнале — этап и класс."""
    mark = secrets.token_hex(16)

    async def fails(work: Work) -> Ended:
        raise ValueError(mark)

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=done, b=fails)
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.worker"):
        number, ended = await go(committed)
    assert ended is Outcome.FAILED
    assert await row() == ("failed", job(1), "b")
    assert await reason(number) == "этап b: сбой ValueError"
    base = await everything()
    assert ("этап b: сбой ValueError" in base, mark in base) == (True, False)
    assert mark not in caplog.text
    said = [r.getMessage() for r in caplog.records if r.name == "ai_geo_audit.worker"]
    assert [line.split(";")[0] for line in said] == ["этап b: сбой ValueError"]


async def test_a526_the_soft_deadline_out_during_a_stops_the_audit_before_b(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A526 (2), исполнителем: срок выходит, пока идёт «a», — «b» не начат: «остановлен сбоем»,
    этап «b», причина «этап b: мягкий срок вышел»."""
    started: list[Work] = []

    async def slow(work: Work) -> Ended:
        await asyncio.sleep(0.3)
        return Ended.DONE

    async def never(work: Work) -> Ended:
        started.append(work)
        return Ended.DONE

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=slow, b=never)
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 0.2)
    number, ended = await go(committed)
    assert (ended, started) == (Outcome.FAILED, [])
    assert await row() == ("failed", job(1), "b")
    assert await reason(number) == "этап b: мягкий срок вышел"


async def test_the_soft_deadline_out_wins_over_the_stop_flag_at_the_boundary(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Срок раньше флага (Р4 плана): «a» идёт дольше мягкого срока и ставит флаг остановки — на
    границе «остановлен сбоем», этап «b», причина «этап b: мягкий срок вышел», «b» не начат:
    остановка выката не отменяет вышедший срок."""
    started: list[Work] = []

    async def slow_then_stop(work: Work) -> Ended:
        await asyncio.sleep(0.3)
        stop._requested.set()
        return Ended.DONE

    async def never(work: Work) -> Ended:
        started.append(work)
        return Ended.DONE

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=slow_then_stop, b=never)
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 0.2)
    number, ended = await go(committed)
    assert (ended, started) == (Outcome.FAILED, [])
    assert await row() == ("failed", job(1), "b")
    assert await reason(number) == "этап b: мягкий срок вышел"


async def test_a526_the_soft_deadline_counts_from_this_claim_not_from_the_first(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A526 (2), исполнителем: продолженный аудит — время первого захвата сутки назад, срок —
    минута: «готов»."""
    day_ago = datetime.now(UTC) - timedelta(days=1)
    await insert_committed(*BASE, audit("first", started_at=day_ago, stage="a", job_id=job(9)))
    listed(monkeypatch, a=done, b=done)
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 60.0)
    _, ended = await go(committed)
    assert ended is Outcome.DONE
    assert await row() == ("done", job(1), "b")


async def test_a527_a_stage_that_sees_the_stop_flag_returns_the_audit_to_the_queue(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A527 (1), исполнителем: «a» видит флаг остановки и возвращает «остановлен» — «в работе → в
    очереди», этап «a» и время первого захвата прежние; следующий захват берёт аудит первым и
    начинает с «a»."""

    async def stops(work: Work) -> Ended:
        stop._requested.set()
        return Ended.STOPPED

    await insert_committed(*BASE, audit("first"), audit("second", minute=1))
    listed(monkeypatch, a=stops, b=done)
    number, ended = await go(committed)
    first_claim = (await state())["first"][4]
    assert first_claim is not None
    assert ended is Outcome.QUEUED
    assert await row() == ("queued", job(1), "a")
    assert (await take(committed, job(2))).number == number
    assert await row() == ("running", job(2), "a")
    assert (await state())["first"][4] == first_claim


async def test_a527_a_stop_flag_after_a_returns_the_audit_at_the_boundary_with_b(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A527 (2), исполнителем: флаг ставится, когда «a» кончен, — на границе этап «b», «в
    очереди»; следующий захват начинает с «b»."""
    started: list[Work] = []

    async def then_stop(work: Work) -> Ended:
        stop._requested.set()
        return Ended.DONE

    async def never(work: Work) -> Ended:
        started.append(work)
        return Ended.DONE

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=then_stop, b=never)
    number, ended = await go(committed)
    assert (ended, started) == (Outcome.QUEUED, [])
    assert await row() == ("queued", job(1), "b")
    assert (await take(committed, job(2))).number == number
    assert await row() == ("running", job(2), "b")


async def test_a528_an_explicitly_empty_list_fails_the_audit_in_words(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A528 (1). Явно пустой список сохраняет отказ с полной причиной."""
    listed(monkeypatch)
    assert stages.STAGES == ()
    await insert_committed(*BASE, audit("first"))
    number, ended = await go(committed, first=None)
    assert ended is Outcome.FAILED
    assert await row() == ("failed", job(1), None)
    assert await reason(number) == "этапов аудита ещё нет"


async def test_a528_a_stage_not_in_the_list_fails_the_audit_in_words(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A528 (2), исполнителем: этапы «a» и «b», в строке аудита — этап «z»: «остановлен сбоем»,
    причина «этап z: нет в списке этапов»."""
    day_ago = datetime.now(UTC) - timedelta(days=1)
    await insert_committed(*BASE, audit("first", started_at=day_ago, stage="z", job_id=job(9)))
    listed(monkeypatch, a=done, b=done)
    number, ended = await go(committed)
    assert ended is Outcome.FAILED
    assert await row() == ("failed", job(1), "z")
    assert await reason(number) == "этап z: нет в списке этапов"


async def test_the_task_ceiling_in_a_stage_goes_out_and_is_not_a_stage_failure(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Р6, исполнителем: потолок задачи внутри «b» — наружу, не «сбой этапа»: исход потолка пишет
    задача; в строке — «в работе», этап «b», причины нет."""

    async def ceiling(work: Work) -> Ended:
        raise JobTimeoutException

    await insert_committed(*BASE, audit("first"))
    listed(monkeypatch, a=done, b=ceiling)
    with pytest.raises(JobTimeoutException):
        await go(committed)
    number = (await state())["first"][0]
    assert await row() == ("running", job(1), "b")
    assert await reason(number) is None


#: Номер заведомо отличается от первого номера чистой базы.
EXISTING = 41
HOME = f"{SITE}/"
NEXT = f"{SITE}/a"
ROBOTS = f"{SITE}/robots.txt"
MAP = f"{SITE}/sitemap.xml"
INDEX = f"{SITE}/sitemap_index.xml"
WITHOUT_MAP = [ROBOTS, MAP, INDEX, HOME, NEXT]
ROOT_HTML = (
    b'<html><head><title>Home</title><meta name="description" content="About us"></head>'
    b'<body><h1>Overview</h1><nav><a href="/a">Next</a></nav>'
    b'<a href="/closed">Closed</a><a href="/a#again">Again</a>'
    b'<a href="https://other.example/x">Away</a></body></html>'
)
NEXT_HTML = (
    b'<html><head><title>Details</title><meta name="description" content="More"></head>'
    b'<body><h1>Information</h1><a href="/">Home</a></body></html>'
)
AUDIT_ROW = "SELECT id, status, job_id, stage, reason FROM audits ORDER BY id"
PAGE_STEPS = (
    "SELECT audit_id, target, attempt, status FROM audit_steps"
    " WHERE kind = 'page' AND target LIKE '/%' ORDER BY id"
)
CRAWL_END = (
    "SELECT audit_id, attempt, status, result->>'end' FROM audit_steps"
    " WHERE kind = 'page' AND target = 'crawl_end' ORDER BY id"
)


@pytest.fixture
def report_service(
    redis_url: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[None]:
    """Настройки отчёта, тестовый стоп-лист и отдельная папка временных файлов."""
    use_service(monkeypatch, redis_url, tmp_path)
    yield
    assert list((tmp_path / "tmp").iterdir()) == []


@pytest.fixture
async def existing_site(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, report_service: None
) -> PageSite:
    """Настоящее создание до захвата, синтетическая редакция с правилом 13 и транспорт."""
    return await _site(committed, monkeypatch, "13", [HOME])


async def _site(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    code: str,
    priority: list[str],
) -> PageSite:
    """Создать аудит с одной строкой набора и синтетическим транспортом до захвата."""
    params_sample.use(monkeypatch)
    await execute("SELECT setval(pg_get_serial_sequence('audits', 'id'), $1, false)", EXISTING)
    await reference_sample.insert_all([{"number": 1, "rows": [reference_sample.row(code)]}])
    await pairs(committed)
    made = await run(
        committed,
        await builtin(),
        domain="site.example",
        mode="urgent",
        priority_pages=priority,
    )
    assert made == (created(EXISTING), False, 0)
    assert await fetch(AUDIT_ROW) == [(EXISTING, "queued", None, None, None)]
    site = install_pages(monkeypatch)
    site.serve(ROBOTS, page(b"User-agent: *\nDisallow: /closed\n", ("Content-Type", "text/plain")))
    site.serve(MAP, page(status=404))
    site.serve(INDEX, page(status=404))
    site.serve(HOME, page(ROOT_HTML))
    site.serve(NEXT, page(NEXT_HTML))
    return site


async def _claimed_run(engine: AsyncEngine, task: int = 1) -> Outcome:
    """Первый этап и номер берутся тем же способом, что у задачи воркера."""
    claimed = await take(engine, job(task), stages.STAGES[0].name)
    assert claimed.number == EXISTING
    return await stages.execute(Work(engine, claimed.number, job(task)), time.monotonic())


async def _assert_recorded() -> None:
    """Страницы, факты, выводы правила и ссылки шагов читаются после фиксации."""
    pages = await fetch(
        "SELECT audit_id, path, outcome, status, copy IS NOT NULL FROM audit_pages ORDER BY path"
    )
    assert pages == [(EXISTING, "/", "read", 200, True), (EXISTING, "/a", "read", 200, True)]
    facts = await fetch(
        "SELECT audit_id, path, view, facts->'titles'->>0 FROM audit_page_facts ORDER BY path"
    )
    assert facts == [(EXISTING, "/", "raw", "Home"), (EXISTING, "/a", "raw", "Details")]
    results = await fetch("SELECT audit_id, code, status FROM check_results")
    assert results == [(EXISTING, "13", "ok")]
    findings = await fetch(
        "SELECT r.audit_id, r.code, p.page, p.status FROM check_results r"
        " JOIN check_result_pages p ON p.result_id = r.id ORDER BY p.page"
    )
    assert findings == [(EXISTING, "13", "/", "ok"), (EXISTING, "13", "/a", "ok")]
    steps = await fetch(
        "SELECT s.audit_id, s.target, s.status FROM audit_steps s JOIN check_results r"
        " ON r.audit_id = s.audit_id AND r.id = (s.result->>'result')::bigint"
        " WHERE s.kind = 'check'"
    )
    assert steps == [(EXISTING, "13", "done")]


async def _assert_report() -> None:
    """Одна версия XLS, её содержимое и ровно одна закрытая попытка сборки."""
    [found] = await files()
    assert (found["audit_id"], found["kind"], found["language"]) == (EXISTING, "xls", "ru")
    assert (found["version"], found["state"], found["reason"]) == (1, "ready", None)
    body = found["body"]
    assert isinstance(body, bytes) and body
    assert found["size"] == len(body)
    assert found["sha256"] == hashlib.sha256(body).hexdigest()
    book = load_workbook(io.BytesIO(body))
    try:
        assert book.sheetnames == ["Сводка", "Проверки", "Страницы"]
        assert book["Проверки"].max_row >= 2
    finally:
        book.close()
    assert inspect(body, parse(sample.STOPLIST)).ok
    assert (await file_steps(), outbox()) == ([("xls:ru", "done")], [])
    attempts = await fetch(
        "SELECT audit_id, attempt, result->>'state', result->>'version'"
        " FROM audit_steps WHERE kind = 'file' ORDER BY id"
    )
    assert attempts == [(EXISTING, 1, "ready", "1")]


async def test_real_stages_claim_existing_id_crawl_parse_and_save_rule_results(
    committed: AsyncEngine, existing_site: PageSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Штатная цепочка, попытки видны до запросов, закрытые и чужие пути не запрашиваются."""
    assert [stage.name for stage in stages.STAGES] == ["crawl", "parse", "checks", "file"]
    assert stages.STAGES[-1] is stages.FILE
    observed: list[tuple[Any, ...]] = []
    send = existing_site.handle_async_request

    async def observe(request: httpx.Request) -> httpx.Response:
        [entry] = await fetch(
            "SELECT a.id, a.stage, s.target FROM audits a JOIN audit_steps s ON s.audit_id = a.id"
            " WHERE a.status = 'running' AND s.kind = 'page' AND s.status = 'running'"
        )
        observed.append(tuple(entry))
        return await send(request)

    monkeypatch.setattr(existing_site, "handle_async_request", observe)
    assert await _claimed_run(committed) is Outcome.DONE
    assert observed == [
        (EXISTING, "crawl", "robots.txt"),
        (EXISTING, "crawl", "sitemaps"),
        (EXISTING, "crawl", "sitemaps"),
        (EXISTING, "crawl", "/"),
        (EXISTING, "crawl", "/a"),
    ]
    assert [str(req.url) for req in existing_site.requests] == WITHOUT_MAP
    assert await fetch(AUDIT_ROW) == [(EXISTING, "done", job(1), "file", None)]
    assert await fetch(PAGE_STEPS) == [
        (EXISTING, "/", 1, "done"),
        (EXISTING, "/a", 1, "done"),
    ]
    await _assert_recorded()
    await _assert_report()


@pytest.mark.parametrize("resume", [False, True])
async def test_sitemap_fills_limit_without_home_links(
    committed: AsyncEngine, existing_site: PageSite, monkeypatch: pytest.MonkeyPatch, resume: bool
) -> None:
    """Только главная приоритетна. Два пути доступны исключительно через карту."""
    await execute("UPDATE audits SET page_limit = 3 WHERE id = $1", EXISTING)
    site = existing_site
    declared = f"{SITE}/pages.xml"
    rules = f"User-agent: *\nDisallow: /closed\nSitemap: {declared}\n"
    site.serve(ROBOTS, page(rules.encode(), ("Content-Type", "text/plain")))
    third = f"{SITE}/b"
    urls = [HOME, f"{SITE}/closed", "https://other.example/x", NEXT, NEXT, third, f"{SITE}/c"]
    entries = "".join(f"<url><loc>{url}</loc></url>" for url in urls)
    xml = f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'
    site.serve(declared, page(xml.encode(), ("Content-Type", "application/xml")))
    site.serve(HOME, page(b"<html><title>Home</title><body>Overview</body></html>"))
    site.serve(NEXT, page(b"<html><title>Details</title><body>A</body></html>"))
    site.serve(third, page(b"<html><title>More</title><body>B</body></html>"))
    if resume:
        send = site.handle_async_request

        async def stopping(request: httpx.Request) -> httpx.Response:
            response = await send(request)
            if str(request.url) == HOME:
                stop._requested.set()
            return response

        with monkeypatch.context() as patch:
            patch.setattr(site, "handle_async_request", stopping)
            assert await _claimed_run(committed) is Outcome.QUEUED
        assert await fetch(CRAWL_END) == []
        assert await fetch(PAGE_STEPS) == [(EXISTING, "/", 1, "done")]
        stop._requested.clear()
    assert await _claimed_run(committed, task=2 if resume else 1) is Outcome.DONE
    assert [str(req.url) for req in site.requests] == [ROBOTS, declared, HOME, NEXT, third]
    assert await fetch(CRAWL_END) == [(EXISTING, 1, "done", "лимит 3")]
    assert await fetch(PAGE_STEPS) == [
        (EXISTING, "/", 1, "done"),
        (EXISTING, "/a", 1, "done"),
        (EXISTING, "/b", 1, "done"),
    ]
    assert await fetch("SELECT path FROM audit_pages ORDER BY path") == [("/",), ("/a",), ("/b",)]


async def test_sitemap_resume_after_second_file_uses_committed_queue(
    committed: AsyncEngine, existing_site: PageSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Другой захват восстанавливает индекс и первую карту без повторных запросов."""
    site = existing_site
    await execute("UPDATE audits SET page_limit = 3 WHERE id = $1", EXISTING)
    first, second = f"{SITE}/map1.xml", f"{SITE}/map2.xml"
    third = f"{SITE}/b"
    namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
    index = (
        f'<sitemapindex xmlns="{namespace}">'
        f"<sitemap><loc>{first}</loc></sitemap>"
        f"<sitemap><loc>{second}</loc></sitemap></sitemapindex>"
    )
    xml = ("Content-Type", "application/xml")
    site.serve(MAP, page(index.encode(), xml))
    for address, paths in ((first, [NEXT]), (second, [NEXT, third])):
        entries = "".join(f"<url><loc>{url}</loc></url>" for url in paths)
        body = f'<urlset xmlns="{namespace}">{entries}</urlset>'
        site.serve(address, page(body.encode(), xml))
    site.serve(HOME, page(b"<html><title>Home</title><body>Overview</body></html>"))
    site.serve(third, page(b"<html><title>Third</title><body>More</body></html>"))
    send = site.handle_async_request

    async def interrupt(request: httpx.Request) -> httpx.Response:
        response = await send(request)
        if str(request.url) == first:
            stop._requested.set()
        return response

    with monkeypatch.context() as patch:
        patch.setattr(site, "handle_async_request", interrupt)
        assert await _claimed_run(committed) is Outcome.QUEUED
    assert [str(req.url) for req in site.requests] == [ROBOTS, MAP, first]
    assert await fetch(PAGE_STEPS) == []
    assert await fetch(CRAWL_END) == []
    query = (
        "SELECT target, status, result->>'requests', result->>'files_left',"
        " result->>'queue', result->>'pages', xmin::text FROM audit_steps"
        " WHERE audit_id = $1 AND kind = 'page' AND target LIKE 'sitemap:%' ORDER BY id"
    )
    before = await fetch(query, EXISTING)
    assert [row[:3] for row in before] == [
        ("sitemap:1", "done", "1"),
        ("sitemap:2", "done", "2"),
    ]
    assert int(before[0][3]) == int(before[1][3]) + 1
    assert second in before[1][4] and first not in before[1][4]
    assert NEXT in before[1][5]
    stop._requested.clear()
    assert await _claimed_run(committed, task=2) is Outcome.DONE
    assert [str(req.url) for req in site.requests] == [
        ROBOTS,
        MAP,
        first,
        second,
        HOME,
        NEXT,
        third,
    ]
    after = await fetch(query, EXISTING)
    assert after[:2] == before
    assert len(after) == 3
    assert after[2][:3] == ("sitemap:3", "done", "3")
    assert after[2][4] == "[]"
    assert await fetch(PAGE_STEPS) == [
        (EXISTING, "/", 1, "done"),
        (EXISTING, "/a", 1, "done"),
        (EXISTING, "/b", 1, "done"),
    ]
    assert await fetch(CRAWL_END) == [(EXISTING, 1, "done", "лимит 3")]
    assert await fetch(AUDIT_ROW) == [(EXISTING, "done", job(2), "file", None)]


@pytest.mark.parametrize("action", ["stop", "redirect-stop", "pause"])
async def test_sitemap_interruption_prevents_next_request(
    committed: AsyncEngine, existing_site: PageSite, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    site = existing_site
    if action != "stop":
        site.serve(MAP, moved("/redirected.xml"))
    send = site.handle_async_request

    async def interrupt(request: httpx.Request) -> httpx.Response:
        response = await send(request)
        if str(request.url) == MAP:
            if action == "pause":
                async with AsyncSession(committed) as session:
                    await change_status(session, await session.get_one(Audit, EXISTING), "paused")
                    await session.commit()
            else:
                stop._requested.set()
        return response

    monkeypatch.setattr(site, "handle_async_request", interrupt)
    expected = Outcome.LOST if action == "pause" else Outcome.QUEUED
    assert await _claimed_run(committed) is expected
    assert [str(req.url) for req in site.requests] == [ROBOTS, MAP]
    assert await fetch(PAGE_STEPS) == []
    assert await fetch(CRAWL_END) == []
    assert await fetch("SELECT path FROM audit_pages") == []
    rows = await fetch("SELECT status, failure FROM audit_steps WHERE target = 'sitemaps'")
    assert rows == [("failed", "retry")]


async def test_real_crawl_failure_keeps_finished_page_and_hides_exception_text(
    committed: AsyncEngine, existing_site: PageSite, caplog: pytest.LogCaptureFixture
) -> None:
    """Сбой второго запроса сохраняет закрытый шаг и останавливает аудит до разбора."""
    mark = secrets.token_hex(16)
    existing_site.serve(NEXT, ValueError(mark))
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.worker"):
        assert await _claimed_run(committed) is Outcome.FAILED
    failed = (EXISTING, "failed", job(1), "crawl", "этап crawl: сбой ValueError")
    assert await fetch(AUDIT_ROW) == [failed]
    assert await fetch(PAGE_STEPS) == [
        (EXISTING, "/", 1, "done"),
        (EXISTING, "/a", 1, "failed"),
    ]
    kept = await fetch(
        "SELECT p.audit_id, p.path, p.status FROM audit_pages p JOIN audit_steps s"
        " ON s.audit_id = p.audit_id AND s.target = p.path AND s.kind = 'page'"
        " AND (s.result->>'page')::bigint = p.id WHERE s.status = 'done'"
    )
    assert kept == [(EXISTING, "/", 200)]
    assert await fetch("SELECT path FROM audit_page_facts") == []
    assert await fetch("SELECT code FROM check_results") == []
    assert mark not in await everything()
    assert mark not in caplog.text
    assert "этап crawl: сбой ValueError" in caplog.text


async def test_real_crawl_resume_replays_saved_links_without_duplicate_requests(
    committed: AsyncEngine, existing_site: PageSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Остановка при ответе главной, новый захват и продолжение со ссылки сохранённой копии."""
    send = existing_site.handle_async_request

    async def stopping(request: httpx.Request) -> httpx.Response:
        response = await send(request)
        if str(request.url) == HOME:
            stop._requested.set()
        return response

    with monkeypatch.context() as patch:
        patch.setattr(existing_site, "handle_async_request", stopping)
        assert await _claimed_run(committed) is Outcome.QUEUED
    assert await fetch(AUDIT_ROW) == [(EXISTING, "queued", job(1), "crawl", None)]
    assert await fetch(PAGE_STEPS) == [(EXISTING, "/", 1, "done")]
    before = await fetch("SELECT id, copy FROM audit_pages WHERE path = '/'")
    stop._requested.clear()
    assert await _claimed_run(committed, task=2) is Outcome.DONE
    assert [str(req.url) for req in existing_site.requests] == WITHOUT_MAP
    assert await fetch(AUDIT_ROW) == [(EXISTING, "done", job(2), "file", None)]
    assert await fetch("SELECT id, copy FROM audit_pages WHERE path = '/'") == before
    assert await fetch(PAGE_STEPS) == [
        (EXISTING, "/", 1, "done"),
        (EXISTING, "/a", 1, "done"),
    ]
    await _assert_recorded()
    await _assert_report()


async def test_real_crawl_lost_claim_accepts_started_answer_and_preserves_pause(
    committed: AsyncEngine, existing_site: PageSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Пауза на другом соединении разрешает ответ начатой попытки и запрещает следующую."""
    send = existing_site.handle_async_request

    async def pause(request: httpx.Request) -> httpx.Response:
        response = await send(request)
        if str(request.url) == HOME:
            async with AsyncSession(committed) as session:
                await change_status(session, await session.get_one(Audit, EXISTING), "paused")
                await session.commit()
        return response

    monkeypatch.setattr(existing_site, "handle_async_request", pause)
    assert await _claimed_run(committed) is Outcome.LOST
    assert await fetch(AUDIT_ROW) == [(EXISTING, "paused", job(1), "crawl", None)]
    assert [str(req.url) for req in existing_site.requests] == [ROBOTS, MAP, INDEX, HOME]
    assert await fetch(PAGE_STEPS) == [(EXISTING, "/", 1, "done")]
    assert await fetch("SELECT audit_id, path FROM audit_pages") == [(EXISTING, "/")]
    assert await fetch("SELECT code FROM check_results") == []


async def test_real_crawl_retries_transient_failure_before_saving_one_page(
    committed: AsyncEngine, existing_site: PageSite
) -> None:
    """Временный отказ транспорта оставляет две попытки и одну окончательную запись пути."""
    existing_site.serve(NEXT, httpx.ConnectError("обрыв"), page(NEXT_HTML))
    assert await _claimed_run(committed) is Outcome.DONE
    assert await fetch(PAGE_STEPS) == [
        (EXISTING, "/", 1, "done"),
        (EXISTING, "/a", 1, "failed"),
        (EXISTING, "/a", 2, "done"),
    ]
    assert existing_site.asked(NEXT) == 2
    await _assert_recorded()


RULE_29 = (
    "SELECT r.audit_id, r.code, r.status, p.page, p.status, p.basis FROM check_results r"
    " JOIN check_result_pages p ON p.result_id = r.id WHERE r.code = '29' ORDER BY p.page"
)
COMPLETE_29 = [
    (EXISTING, "29", "error", "/", "ok", None),
    (EXISTING, "29", "error", "/a", "error", "finding"),
]


@pytest.fixture
async def unlinked_site(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, report_service: None
) -> PageSite:
    """Две индексируемые страницы без ссылок. Приоритетный путь /a недостижим с главной."""
    site = await _site(committed, monkeypatch, "29", [HOME, NEXT])
    site.serve(HOME, page(b"<html><title>Home</title><body>Overview</body></html>"))
    site.serve(NEXT, page(b"<html><title>Details</title><body>Information</body></html>"))
    return site


async def _resume_after_crawl(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    site: PageSite,
    stage: str,
    end: str,
) -> None:
    """Поставить флаг на настоящей границе и продолжить другой задачей с того же этапа."""
    boundary = stages._boundary

    async def stopping(work: Work, name: str, claimed: float) -> Outcome:
        if name == stage:
            stop._requested.set()
        return await boundary(work, name, claimed)

    with monkeypatch.context() as patch:
        patch.setattr(stages, "_boundary", stopping)
        assert await _claimed_run(committed) is Outcome.QUEUED
    assert await fetch(AUDIT_ROW) == [(EXISTING, "queued", job(1), stage, None)]
    assert await fetch(CRAWL_END) == [(EXISTING, 1, "done", end)]
    assert await fetch("SELECT code FROM check_results") == []
    facts = await fetch("SELECT audit_id, path FROM audit_page_facts ORDER BY path")
    expected = [(EXISTING, "/"), (EXISTING, "/a")] if stage == "checks" else []
    assert facts == expected
    assert [str(req.url) for req in site.requests] == WITHOUT_MAP
    copies = "SELECT id, audit_id, path, copy FROM audit_pages ORDER BY path"
    before = await fetch(copies)
    assert [(item[1], item[2]) for item in before] == [(EXISTING, "/"), (EXISTING, "/a")]
    stop._requested.clear()
    assert await _claimed_run(committed, task=2) is Outcome.DONE
    assert await fetch(AUDIT_ROW) == [(EXISTING, "done", job(2), "file", None)]
    assert await fetch(CRAWL_END) == [(EXISTING, 1, "done", end)]
    assert await fetch(copies) == before
    assert [str(req.url) for req in site.requests] == WITHOUT_MAP
    assert await fetch(PAGE_STEPS) == [
        (EXISTING, "/", 1, "done"),
        (EXISTING, "/a", 1, "done"),
    ]


async def test_rule_29_uninterrupted_empty_frontier_reports_missing_inbound_link(
    committed: AsyncEngine, unlinked_site: PageSite
) -> None:
    """Непрерывный обход исчерпал очередь. У приоритетной /a нет входящих ссылок."""
    assert await _claimed_run(committed) is Outcome.DONE
    assert await fetch(AUDIT_ROW) == [(EXISTING, "done", job(1), "file", None)]
    assert await fetch(CRAWL_END) == [(EXISTING, 1, "done", "")]
    assert await fetch(RULE_29) == COMPLETE_29
    assert [str(req.url) for req in unlinked_site.requests] == WITHOUT_MAP


@pytest.mark.parametrize("stage", ["parse", "checks"])
async def test_rule_29_resumed_after_crawl_matches_uninterrupted_result(
    committed: AsyncEngine,
    unlinked_site: PageSite,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    """После нового захвата полный граф даёт те же выводы правила 29 по обеим страницам."""
    await _resume_after_crawl(committed, monkeypatch, unlinked_site, stage, "")
    assert await fetch(RULE_29) == COMPLETE_29


async def test_rule_29_resumed_at_page_limit_keeps_graph_incomplete(
    committed: AsyncEngine,
    unlinked_site: PageSite,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Те же две страницы при лимите 2 не доказывают отсутствие входящих ссылок."""
    await execute("UPDATE audits SET page_limit = 2 WHERE id = $1", EXISTING)
    await _resume_after_crawl(committed, monkeypatch, unlinked_site, "checks", "лимит 2")
    assert await fetch(RULE_29) == [
        (EXISTING, "29", "no_data", "/", "no_data", "empty"),
        (EXISTING, "29", "no_data", "/a", "no_data", "empty"),
    ]


#: Наблюдатель читает только зафиксированные данные другим соединением.
RUNNING_STAGE = (
    "SELECT a.job_id, a.stage, EXISTS ("
    " SELECT 1 FROM audit_steps s JOIN check_results r"
    " ON r.audit_id = s.audit_id AND r.id::text = s.result->>'result'"
    " WHERE s.audit_id = a.id AND s.kind = 'check' AND s.target = '13'"
    " AND s.status = 'done' AND r.code = '13' AND r.status = 'ok')"
    " FROM audits a WHERE a.id = $1 AND a.status = 'running'"
)


@pytest.fixture
def stop_after_checks(committed: AsyncEngine) -> Iterator[list[tuple[str, str]]]:
    """После фиксации итога единственной проверки поставить штатный флаг остановки."""
    seen: list[tuple[str, str]] = []

    def observe(session: Session) -> None:
        if session.bind is not committed.sync_engine or session.in_nested_transaction():
            return
        for owner, name, checked in await_only(fetch(RUNNING_STAGE, EXISTING)):
            if not seen or seen[-1] != (owner, name):
                seen.append((owner, name))
            if (owner, name, checked) == (job(1), "checks", True):
                stop._requested.set()

    event.listen(Session, "after_commit", observe)
    try:
        yield seen
    finally:
        event.remove(Session, "after_commit", observe)


async def _previous_rows() -> list[list[tuple[Any, ...]]]:
    """Снимок прежних этапов. xmin обнаруживает и перезапись теми же значениями."""
    queries = (
        "SELECT id, started_at FROM audits ORDER BY id",
        "SELECT *, xmin::text FROM audit_pages ORDER BY audit_id, path",
        "SELECT *, xmin::text FROM audit_page_facts ORDER BY audit_id, path, view",
        "SELECT *, xmin::text FROM check_results ORDER BY id",
        "SELECT *, xmin::text FROM check_result_pages ORDER BY result_id, page",
        "SELECT *, xmin::text FROM audit_steps WHERE kind <> 'file' ORDER BY id",
    )
    return [await fetch(query) for query in queries]


async def test_worker_resumes_file_after_checks(
    committed: AsyncEngine,
    existing_site: PageSite,
    stop_after_checks: list[tuple[str, str]],
) -> None:
    """Штатный исполнитель продолжает тот же аудит с FILE без повторов прежних этапов."""
    assert [stage.name for stage in stages.STAGES] == ["crawl", "parse", "checks", "file"]
    assert stages.STAGES[-1] is stages.FILE
    assert await _claimed_run(committed) is Outcome.QUEUED
    assert stop.stop_requested()
    assert stop_after_checks == [(job(1), "crawl"), (job(1), "parse"), (job(1), "checks")]
    assert await fetch(AUDIT_ROW) == [(EXISTING, "queued", job(1), "file", None)]
    assert (await files(), await file_steps(), outbox()) == ([], [], [])
    assert await fetch(CRAWL_END) == [(EXISTING, 1, "done", "")]
    assert [str(req.url) for req in existing_site.requests] == WITHOUT_MAP
    await _assert_recorded()
    attempts = await fetch(
        "SELECT audit_id, kind, target, attempt, status FROM audit_steps ORDER BY id"
    )
    assert attempts == [
        (EXISTING, "page", "robots.txt", 1, "done"),
        (EXISTING, "page", "sitemaps", 1, "done"),
        (EXISTING, "page", "sitemap:1", 1, "done"),
        (EXISTING, "page", "sitemap:2", 1, "done"),
        (EXISTING, "page", "/", 1, "done"),
        (EXISTING, "page", "/a", 1, "done"),
        (EXISTING, "page", "crawl_end", 1, "done"),
        (EXISTING, "check", "13", 1, "done"),
    ]
    before = await _previous_rows()
    assert before[0][0][1] is not None
    stop._requested.clear()
    claimed = await take(committed, job(2), stages.STAGES[0].name)
    assert claimed.number == EXISTING
    assert await fetch(AUDIT_ROW) == [(EXISTING, "running", job(2), "file", None)]
    work = Work(committed, claimed.number, job(2))
    assert await stages.execute(work, time.monotonic()) is Outcome.DONE
    assert await fetch(AUDIT_ROW) == [(EXISTING, "done", job(2), "file", None)]
    assert stop_after_checks == [
        (job(1), "crawl"),
        (job(1), "parse"),
        (job(1), "checks"),
        (job(2), "file"),
    ]
    assert await _previous_rows() == before
    assert [str(req.url) for req in existing_site.requests] == WITHOUT_MAP
    await _assert_recorded()
    await _assert_report()
