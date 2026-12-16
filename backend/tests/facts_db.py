"""Общее тестов фактов с базой (Ч5.2а2): аудит «a» «в работе» под задачей `job(1)` (помощник
тестов сверки задачи), страницы — итогами запроса Ч4.4 на домене аудита, строки фактов — новым
соединением, то есть зафиксированные.

Страница «прочитана» — код 200, заголовок `Content-Type` с UTF-8, тело — gzip без отметки времени,
как копия запроса страницы. Адрес — `https://a.example.org<путь>`: ссылки на этот домен — свои.
"""

from __future__ import annotations

import gzip
import json
from dataclasses import replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from test_audits_hold import running
from test_audits_page_store import FOUND, fetched, hop, missing
from test_sets_create import fetch

from ai_geo_audit.audits import page_store
from ai_geo_audit.crawl.page_fetch import Outcome, PageFetch

SITE = "https://a.example.org"
HEADERS = (("content-type", "text/html; charset=utf-8"),)
FACTS = (
    "SELECT path, view, version, facts, failure, written_at FROM audit_page_facts"
    " ORDER BY path, view"
)


def read_page(path: str, html: str, **fields: Any) -> PageFetch:
    """«Прочитана» на домене аудита: тело `html` в UTF-8, копия — gzip без времени."""
    body = html.encode()
    value = fetched(
        path,
        Outcome.READ,
        200,
        headers=HEADERS,
        body_bytes=len(body),
        copy=gzip.compress(body, mtime=0),
        **fields,
    )
    url = f"{SITE}{path}"
    chain = tuple(replace(hop, url=url) for hop in value.chain)
    return replace(value, url=url, final_url=url, chain=chain)


def gone(path: str) -> PageFetch:
    """«Ошибка ответа» 404 на домене аудита — без тела и копии."""
    value = missing(path)
    return replace(value, url=f"{SITE}{path}", final_url=f"{SITE}{path}")


def moved(path: str, target: str, html: str) -> dict[str, PageFetch]:
    """Перенаправление 302 с `path` на `target` того же сайта — две строки, как их кладёт закрытие
    шага Ч4.4: у `path` — «перенаправление» на другую страницу сайта, цепочка целиком, адрес
    последнего запроса — цели; у `target` — «прочитана» с телом `html`."""
    answer = read_page(target, html)
    step = hop(path, FOUND, f"{SITE}{target}", url=f"{SITE}{path}")
    row = replace(
        answer,
        url=f"{SITE}{path}",
        path=path,
        status=FOUND,
        outcome=Outcome.REDIRECT,
        reason="на другую страницу сайта",
        chain=(step, *answer.chain),
        headers=(),
        body_bytes=0,
        copy=None,
    )
    return {path: row, target: answer}


async def audit_with(engine: AsyncEngine, pages: dict[str, PageFetch], **extra: Any) -> int:
    """Аудит «a» «в работе» под `job(1)` и его страницы — записью Ч4.4 с фиксацией; номер."""
    number = await running(**extra)
    await write_pages(engine, number, pages)
    return number


async def write_pages(engine: AsyncEngine, number: int, pages: dict[str, PageFetch]) -> None:
    """Страницы аудита `number` — записью Ч4.4 с фиксацией."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        for path, value in pages.items():
            await page_store.write_page(session, number, path, value)
        await session.commit()


def sessions(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Фабрика сессий прохода — как у воркера: без сброса загруженного при фиксации."""
    return async_sessionmaker(engine, expire_on_commit=False)


async def facts_rows() -> dict[tuple[str, str], dict[str, Any]]:
    """Строки фактов новым соединением по «путь, вид»: версия, факты разобранным JSON, причина,
    время записи."""
    found = {}
    for path, view, version, facts, failure, written_at in await fetch(FACTS):
        found[path, view] = {
            "version": version,
            "facts": None if facts is None else json.loads(facts),
            "failure": failure,
            "written_at": written_at,
        }
    return found
