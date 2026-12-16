"""Проход разбора (A1143–A1146): `parse_pages` над страницами Ч4.4 на настоящих фиксациях. Аудит
«a» «в работе» под задачей `job(1)`, страницы — записью Ч4.4 (`facts_db`). Разборщик и запись
считаются и подменяются в модуле прохода; пачка — постоянной модуля. Строки фактов читает новое
соединение — то есть зафиксированное."""

from __future__ import annotations

import logging
import weakref
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from facts_db import audit_with, facts_rows, gone, read_page, sessions
from rq.timeouts import JobTimeoutException
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_claim import T0, job
from test_audits_models import insert_committed
from test_audits_page_store import FOUND, hop

from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.facts import parse_pass
from ai_geo_audit.facts.page import FACTS_VERSION
from ai_geo_audit.facts.parse_pass import PassEnd, parse_pages

ROOT = '<title>Главная</title><a href="/a">a</a><a href="https://other.example/">x</a>'
#: Причины строк сбоя: копии нет или она не распаковывается, разборщик упал — без текста исключения.
NO_COPY = "копии тела нет"
BAD_COPY = "копия тела не распаковывается"
PARSER = "разбор страницы не удался: ValueError"
#: Метка в тексте исключения разборщика: её нет ни в строке, ни в журнале.
MARK = "метка-текста-исключения"


def never() -> bool:
    """Остановка не запрошена."""
    return False


def counted(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Разборщик прохода считает вызовы: адрес последнего запроса — в список."""
    calls: list[str] = []
    real = parse_pass.page_facts

    def page_facts(body: bytes, url: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
        calls.append(url)
        return real(body, url, *args, **kwargs)

    monkeypatch.setattr(parse_pass, "page_facts", page_facts)
    return calls


def redirect(path: str, target: str) -> Any:
    """«Перенаправление» на другую страницу сайта: цепочка — один ответ 302 с Location."""
    value = gone(path)
    return replace(
        value,
        status=FOUND,
        outcome=Outcome.REDIRECT,
        reason="на другую страницу сайта",
        chain=(hop(path, FOUND, target),),
        headers=(("location", target),),
    )


async def test_a1143_parses_read_pages_once(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1143: `/` и `/a` — «прочитана», `/x` — 404, `/old` — перенаправление. `parse_pages` до
    конца — «кончен»; строки `raw` нынешней версии у `/` и `/a`: title и свои ссылки — по домену
    аудита; у `/x` и `/old` строк нет. Второй запуск — ни одного разбора, «кончен»."""
    pages = {
        "/": read_page("/", ROOT),
        "/a": read_page("/a", "<title>A</title>"),
        "/x": gone("/x"),
        "/old": redirect("/old", "/a"),
    }
    number = await audit_with(committed, pages)
    calls = counted(monkeypatch)
    first = await parse_pages(sessions(committed), number, job(1), stop=never)
    parsed = list(calls)
    second = await parse_pages(sessions(committed), number, job(1), stop=never)
    rows = await facts_rows()
    assert (first, second, len(parsed), len(calls)) == (PassEnd.FINISHED, PassEnd.FINISHED, 2, 2)
    assert sorted(rows) == [("/", "raw"), ("/a", "raw")]
    assert {row["version"] for row in rows.values()} == {FACTS_VERSION}
    root = rows["/", "raw"]["facts"]
    assert (root["titles"], root["links"]["internal"]) == (["Главная"], ["/a"])
    assert rows["/a", "raw"]["facts"]["titles"] == ["A"]


async def test_a1144_failures_kept_as_reasons(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1144: у `/a` копия — не gzip; разборщик бросает исключение на `/b` (подмена, с меткой в
    тексте); `/` — годная. «Кончен»: строки сбоя у `/a` и `/b` с причиной словами, без текста
    исключения; у `/` — факты. Строка журнала прохода одна: страниц 4, сбоев по классам —
    `BadGzipFile` 1, `ValueError` 1; метки в журнале нет. Сверх примера: у `/c` копии нет — строка
    сбоя и свой счёт в журнале словами: класса исключения у неё нет."""
    pages = {
        "/": read_page("/", ROOT),
        "/a": replace(read_page("/a", "<title>A</title>"), copy=b"not gzip"),
        "/b": read_page("/b", "<title>B</title>"),
        "/c": replace(read_page("/c", "<title>C</title>"), copy=None),
    }
    number = await audit_with(committed, pages)
    real = parse_pass.page_facts

    def page_facts(body: bytes, url: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
        if url.endswith("/b"):
            raise ValueError(MARK)
        return real(body, url, *args, **kwargs)

    monkeypatch.setattr(parse_pass, "page_facts", page_facts)
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.facts"):
        ended = await parse_pages(sessions(committed), number, job(1), stop=never)
    rows = await facts_rows()
    records = [r for r in caplog.records if r.name == "ai_geo_audit.facts.parse_pass"]
    assert ended == PassEnd.FINISHED
    assert {path: (row["facts"] is None, row["failure"]) for (path, _), row in rows.items()} == {
        "/": (False, None),
        "/a": (True, BAD_COPY),
        "/b": (True, PARSER),
        "/c": (True, NO_COPY),
    }
    assert [(r.audit, r.pages, r.failures) for r in records] == [  # type: ignore[attr-defined]
        (number, 4, {"BadGzipFile": 1, "ValueError": 1, NO_COPY: 1})
    ]
    assert MARK not in caplog.text


async def test_job_timeout_leaves_the_pass(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Сверх примеров: срок задачи rq вышел посреди разбора — исключение выходит из прохода, строки
    сбоя у страницы нет, в журнале исход «сбой» без страниц; следующий запуск разбирает её."""
    number = await audit_with(committed, {"/": read_page("/", ROOT)})

    def page_facts(*_: Any, **__: Any) -> dict[str, Any]:
        raise JobTimeoutException("срок")

    with monkeypatch.context() as patched, caplog.at_level(logging.INFO, logger="ai_geo_audit"):
        patched.setattr(parse_pass, "page_facts", page_facts)
        with pytest.raises(JobTimeoutException):
            await parse_pages(sessions(committed), number, job(1), stop=never)
    records = [r for r in caplog.records if r.name == "ai_geo_audit.facts.parse_pass"]
    left = await facts_rows()
    ended = await parse_pages(sessions(committed), number, job(1), stop=never)
    assert [(r.ended, r.pages, r.failures) for r in records] == [  # type: ignore[attr-defined]
        ("сбой", 0, {})
    ]
    assert (left, ended, sorted(await facts_rows())) == ({}, PassEnd.FINISHED, [("/", "raw")])


class _Facts(dict[str, Any]):
    """Факты, за которыми следит слабая ссылка: у простого словаря её нет."""


async def test_written_batch_is_released(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх примеров: факты записанной пачки отпущены до чтения следующей — в памяти не больше
    одной пачки. Пачка — одна страница; к вопросу `stop` перед каждой пачкой живых фактов нет. Кеш
    запросов сначала пуст: он бывает общим на процесс, и прогретый соседом скрыл бы удержание."""
    pages = {path: read_page(path, ROOT) for path in ("/", "/a", "/b")}
    number = await audit_with(committed, pages)
    monkeypatch.setattr(parse_pass, "BATCH", 1)
    real = parse_pass.page_facts
    kept: list[weakref.ref[_Facts]] = []
    alive: list[int] = []

    def page_facts(*args: Any, **kwargs: Any) -> dict[str, Any]:
        facts = _Facts(real(*args, **kwargs))
        kept.append(weakref.ref(facts))
        return facts

    def stop() -> bool:
        alive.append(sum(1 for item in kept if item() is not None))
        return False

    monkeypatch.setattr(parse_pass, "page_facts", page_facts)
    committed.clear_compiled_cache()
    ended = await parse_pages(sessions(committed), number, job(1), stop=stop)
    assert (ended, len(kept), alive) == (PassEnd.FINISHED, 3, [0, 0, 0, 0])


async def test_a1145_hold_lost_writes_nothing(committed: AsyncEngine) -> None:
    """A1145: задача не держит аудит перед записью пачки — проход под чужим номером `job(2)` —
    «остановлен», строк нет."""
    number = await audit_with(committed, {"/": read_page("/", ROOT)})
    ended = await parse_pages(sessions(committed), number, job(2), stop=never)
    assert (ended, await facts_rows()) == (PassEnd.STOPPED, {})


async def test_a1145_stop_before_second_batch(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1145: пачка — одна страница; `stop` запрошен перед второй пачкой — «остановлен», первая
    пачка (`/`) записана, `/a` — нет; `stop` спрошен дважды."""
    pages = {"/": read_page("/", ROOT), "/a": read_page("/a", "<title>A</title>")}
    number = await audit_with(committed, pages)
    monkeypatch.setattr(parse_pass, "BATCH", 1)
    asked: list[int] = []

    def stop() -> bool:
        asked.append(1)
        return len(asked) > 1

    ended = await parse_pages(sessions(committed), number, job(1), stop=stop)
    assert (ended, sorted(await facts_rows()), len(asked)) == (PassEnd.STOPPED, [("/", "raw")], 2)


@pytest.mark.parametrize(
    ("name", "limit", "turns"),
    [
        ("BATCH_BYTES", len(ROOT.encode()) + 1, ["|", "/", "/a", "|", "/b", "|"]),
        ("BATCH_BYTES", 1, ["|", "/", "|", "/a", "|", "/b", "|"]),
        ("FACTS_BYTES", 1, ["|", "/", "|", "/a", "|", "/b", "|"]),
    ],
    ids=["тела двух", "тело одной", "факты одной"],
)
async def test_heavy_batch_is_cut(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    limit: int,
    turns: list[str],
) -> None:
    """Сверх примеров: пачку режет и вес — тел до чтения копий, фактов до записи; страница тяжелее
    предела идёт одна. Ход прохода — вопрос `stop` («|») и разборы; каждая страница разобрана раз,
    строки — у всех."""
    pages = {"/": ROOT, "/a": "<title>A</title>", "/b": "<title>B</title>"}
    number = await audit_with(committed, {path: read_page(path, pages[path]) for path in pages})
    monkeypatch.setattr(parse_pass, name, limit)
    seen: list[str] = []
    real = parse_pass.page_facts

    def page_facts(body: bytes, url: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
        seen.append(url.rsplit(".org", 1)[1])
        return real(body, url, *args, **kwargs)

    def stop() -> bool:
        seen.append("|")
        return False

    monkeypatch.setattr(parse_pass, "page_facts", page_facts)
    ended = await parse_pages(sessions(committed), number, job(1), stop=stop)
    assert (ended, seen) == (PassEnd.FINISHED, turns)
    assert sorted(path for path, _ in await facts_rows()) == ["/", "/a", "/b"]


def breaking(monkeypatch: pytest.MonkeyPatch) -> Callable[[], None]:
    """Запись прохода падает на второй строке пачки — обрыв до фиксации; возврат — снять подмену."""
    real = parse_pass.write_facts
    written: list[str] = []

    async def write_facts(
        session: Any, audit_id: object, path: object, *args: Any, **kwargs: Any
    ) -> bool:
        written.append(str(path))
        if len(written) == 2:
            raise ConnectionResetError("обрыв до фиксации")
        return await real(session, audit_id, path, *args, **kwargs)

    monkeypatch.setattr(parse_pass, "write_facts", write_facts)
    return lambda: monkeypatch.setattr(parse_pass, "write_facts", real)


async def test_a1145_break_before_commit_reparses(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1145: обрыв посреди записи первой пачки (`/`, `/a`) — ошибка выходит из прохода, строк нет;
    новый запуск — «кончен», пачка разобрана заново: два разбора, по строке на страницу."""
    pages = {"/": read_page("/", ROOT), "/a": read_page("/a", "<title>A</title>")}
    number = await audit_with(committed, pages)
    restore = breaking(monkeypatch)
    with pytest.raises(ConnectionResetError):
        await parse_pages(sessions(committed), number, job(1), stop=never)
    left = await facts_rows()
    restore()
    calls = counted(monkeypatch)
    ended = await parse_pages(sessions(committed), number, job(1), stop=never)
    rows = await facts_rows()
    assert (left, ended, len(calls)) == ({}, PassEnd.FINISHED, 2)
    assert sorted(rows) == [("/", "raw"), ("/a", "raw")]


async def test_a1146_old_version_parsed_again(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1146: у `/` строка `raw` версии 0 (сырая, время T0), у `/a` — нынешней версии. Проход
    разбирает только `/`: строка заменена — нынешней версии, с фактами страницы, время записи
    новее T0; `/a` не тронута."""
    pages = {"/": read_page("/", ROOT), "/a": read_page("/a", "<title>A</title>")}
    number = await audit_with(committed, pages)
    old = {"audit_id": number, "view": "raw", "written_at": T0}
    await insert_committed(
        ("audit_page_facts", old | {"path": "/", "version": 0, "facts": '{"words": 0}'}),
        ("audit_page_facts", old | {"path": "/a", "version": FACTS_VERSION, "facts": "{}"}),
    )
    calls = counted(monkeypatch)
    ended = await parse_pages(sessions(committed), number, job(1), stop=never)
    rows = await facts_rows()
    root = rows["/", "raw"]
    assert (ended, [url.rsplit(".org", 1)[1] for url in calls]) == (PassEnd.FINISHED, ["/"])
    assert (root["version"], root["facts"]["titles"], root["written_at"] > T0) == (
        FACTS_VERSION,
        ["Главная"],
        True,
    )
    assert (rows["/a", "raw"]["facts"], rows["/a", "raw"]["written_at"]) == ({}, T0)
