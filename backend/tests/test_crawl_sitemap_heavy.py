"""№2859, №2934. Размер результатов карт и число запросов после 25 из 50 файлов.

Две задачи штатного исполнителя работают с одной временной базой. Остановки происходят
после фиксации файла 25 и после записи общего результата, до загрузки страниц сайта.
Время записи включает транзакции файлов и итогового шага. Время продолжения включает
новый захват, восстановление очереди, чтение оставшихся файлов и заполнение Frontier.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from time import perf_counter
from typing import Any

import pytest
import test_worker_stages as sample
from page_fakes import SITE, PageSite, page
from robots_fakes import crawl_env
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import execute
from test_crawl_sitemap_read import urlset
from test_sets_create import fetch

from ai_geo_audit.audits.card import read_card
from ai_geo_audit.audits.sitemap_summary import SitemapSummary
from ai_geo_audit.crawl.sitemap_read import files_for_limit
from ai_geo_audit.worker import crawl_sitemaps, stages, stop

clean_stop = sample.clean_stop
FILES = 50
PER_FILE = 200
HALF = 25
PAGE_LIMIT = 2500
MAX_BYTES = 8 * 1024 * 1024
# Захват и восстановление — 30, каждый файл — 5, итог — 2, возврат в очередь — 5.
MAX_RESUME_QUERIES = 162
# Пять запросов карточки ждущего аудита и одна выборка статусов всех путей.
MAX_CARD_QUERIES = 6
FILE_ROWS = (
    "SELECT target, status, id, xmin::text, result::text FROM audit_steps"
    " WHERE audit_id = $1 AND kind = 'page' AND target LIKE 'sitemap:%' ORDER BY id"
)
TOTALS = (
    "SELECT count(result), sum(pg_column_size(result)),"
    " count(result) FILTER (WHERE target = 'sitemaps'),"
    " count(result) FILTER (WHERE target LIKE 'sitemap:%')"
    " FROM audit_steps WHERE audit_id = $1 AND kind = 'page'"
    " AND (target = 'sitemaps' OR target LIKE 'sitemap:%')"
)
SUMMARY = (
    "SELECT result::text FROM audit_steps WHERE audit_id = $1 AND kind = 'page'"
    " AND target = 'sitemaps' AND status = 'done'"
)


@dataclass(slots=True)
class _QueryCount:
    total: int = 0


@contextmanager
def _count_queries(engine: AsyncEngine) -> Iterator[_QueryCount]:
    """Считать исполнения SQL только внутри измеряемой операции без хранения запросов."""
    count = _QueryCount()

    def observe(*_: object) -> None:
        count.total += 1

    event.listen(engine.sync_engine, "before_cursor_execute", observe)
    try:
        yield count
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", observe)


def _serve(site: PageSite, paths: list[str]) -> list[str]:
    """Пятьдесят отдельных строк Sitemap не расходуют запрос на промежуточный индекс."""
    urls = [f"{SITE}/map-{number}.xml" for number in range(1, FILES + 1)]
    rules = "User-agent: *\nDisallow: /closed\n" + "".join(f"Sitemap: {url}\n" for url in urls)
    site.serve(sample.ROBOTS, page(rules.encode(), ("Content-Type", "text/plain")))
    for index, url in enumerate(urls):
        start = index * PER_FILE
        batch = paths[start : start + PER_FILE]
        assert len(batch) == PER_FILE
        body = urlset(*(SITE + path for path in batch))
        site.serve(url, page(body, ("Content-Type", "application/xml")))
    return urls


def _observe_writes(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Обе обёртки дожидаются завершения исходной транзакции перед остановкой."""
    checkpoint = crawl_sitemaps._checkpoint
    answer = stages.answer
    durations: list[float] = []

    async def save_file(
        work: stages.Work, parent: int, number: int, result: dict[str, object]
    ) -> None:
        started = perf_counter()
        await checkpoint(work, parent, number, result)
        durations.append(perf_counter() - started)
        if number == HALF:
            stop._requested.set()

    async def save_summary(work: stages.Work, step: object, result: object) -> bool:
        started = perf_counter()
        written = await answer(work, step, result)
        if written and isinstance(result, dict) and "paths" in result:
            durations.append(perf_counter() - started)
            stop._requested.set()
        return written

    monkeypatch.setattr(crawl_sitemaps, "_checkpoint", save_file)
    monkeypatch.setattr(stages, "answer", save_summary)
    return durations


async def _snapshot(count: int, paths: list[str]) -> list[tuple[Any, ...]]:
    """Отдельное соединение видит только зафиксированные результаты файлов."""
    rows = await fetch(FILE_ROWS, sample.EXISTING)
    assert len(rows) == count
    for number, (target, status, _, _, raw) in enumerate(rows, 1):
        assert (target, status) == (f"sitemap:{number}", "done")
        result = json.loads(raw)
        assert result["requests"] == number
        batch = json.loads(result["pages"])
        expected = paths[(number - 1) * PER_FILE : number * PER_FILE]
        assert batch == [[SITE + path, path, None] for path in expected]
    return rows


async def _run_until_stop(engine: AsyncEngine, task: int) -> float:
    started = perf_counter()
    outcome = await sample._claimed_run(engine, task=task)
    elapsed = perf_counter() - started
    assert outcome is stages.Outcome.QUEUED
    assert stop.stop_requested()
    stop._requested.clear()
    return elapsed


async def test_crawl_sitemap_heavy(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    record_testsuite_property: Callable[[str, object], None],
) -> None:
    """10 000 путей сохраняются один раз и доступны карточке после смены задачи."""
    started = perf_counter()
    async with asyncio.timeout(120):
        site = await sample._site(committed, monkeypatch, "13", [sample.HOME])
        crawl_env(monkeypatch, URGENT_PAUSE_SECONDS="0.05")
        assert files_for_limit(PAGE_LIMIT) >= FILES
        await execute(
            "UPDATE audits SET page_limit = $1 WHERE id = $2",
            PAGE_LIMIT,
            sample.EXISTING,
        )
        paths = [f"/catalog/item-{n}" for n in range(FILES * PER_FILE)]
        assert len(set(paths)) == 10_000
        urls = _serve(site, paths)
        durations = _observe_writes(monkeypatch)

        first = await _run_until_stop(committed, 1)
        assert len(durations) == HALF
        assert [str(req.url) for req in site.requests] == [sample.ROBOTS, *urls[:HALF]]
        before = await _snapshot(HALF, paths)
        assert await fetch(SUMMARY, sample.EXISTING) == []
        assert await fetch(sample.PAGE_STEPS) == []

        with _count_queries(committed) as resume_queries:
            resumed = await _run_until_stop(committed, 2)
        assert [str(req.url) for req in site.requests] == [sample.ROBOTS, *urls]
        assert await fetch(sample.PAGE_STEPS) == []
        after = await _snapshot(FILES, paths)
        assert after[:HALF] == before
        [(raw,)] = await fetch(SUMMARY, sample.EXISTING)
        assert json.loads(raw) == {"paths": paths, "reading": "complete"}
        [(rows, size, summaries, files)] = await fetch(TOTALS, sample.EXISTING)
        assert (rows, summaries, files) == (51, 1, 50)
        assert len(durations) == rows

        opened = perf_counter()
        async with AsyncSession(committed) as session:
            with _count_queries(committed) as card_queries:
                card = await read_card(session, sample.EXISTING)
        card_seconds = perf_counter() - opened
        assert card is not None
        assert card.sitemap == SitemapSummary(10_000, None, ())
        elapsed = perf_counter() - started
        record_testsuite_property("sitemap_resume_queries", resume_queries.total)
        record_testsuite_property("sitemap_card_queries", card_queries.total)
        with capsys.disabled():
            sys.stdout.write(
                f"\nsitemap_heavy files={files} urls={card.sitemap.count} rows={rows}"
                f" bytes={size} write_seconds={sum(durations):.6f} first_seconds={first:.6f}"
                f" resume_seconds={resumed:.6f} card_seconds={card_seconds:.6f}"
                f" total_seconds={elapsed:.6f}"
                f" resume_queries={resume_queries.total} card_queries={card_queries.total}\n"
            )
        assert 0 < size <= MAX_BYTES
        assert 0 < resume_queries.total <= MAX_RESUME_QUERIES
        assert 0 < card_queries.total <= MAX_CARD_QUERIES
        # Фиксированный сценарий позволяет сверить контрольный замер без запаса.
        measured = (resume_queries.total, card_queries.total)
        assert measured == (MAX_RESUME_QUERIES, MAX_CARD_QUERIES)
