"""Чтение карт сайта (Ч4.3б) — края, которые показали неубитые порчи CI №89 и ручные порчи приёмки
(2026-12-09), без номера примера. Файл без ответа — запись целиком: источник, исход, причина; сбой
без текста — именем класса; без единого запроса причина конца пустая. Сбой соединения при сроке не
больше `CRAWL_PAGE_SECONDS` — «не прочитан», чтение идёт дальше; после «время чтения карт вышло» в
записи ничего нет. Индекс на чужом хосте: карты на его хосте и свои читаются, повтор — один запрос,
чужие — отсев по одному. Отсев разбора — в записи чтения; запросы — под открытым именем; семья
карты — имя после последней `/` без запроса, якоря, последнего расширения и цифр. Строки `Sitemap`
чужой схемы и битые — негодные. Граница срока на застывших часах цикла: остаток ровно 0 — срок
вышел, остаток ровно `CRAWL_PAGE_SECONDS` — обрыв цепочки кончает чтение. Обрыв цепочки при сроке
больше `CRAWL_PAGE_SECONDS` — «не прочитан» текстом ошибки, чтение идёт дальше; цепочка
перенаправлений длиннее `CRAWL_PAGE_SECONDS` из ответов короче предела ответа — оборвана (часы
цикла двигает Сайт). Ровно `CRAWL_SITEMAP_MAX_URLS` своих и за ними повторы — чтение пределом не
кончено. Сайт — подмена внутреннего транспорта клиента защиты, адрес без своих ответов — 404.
Каждый тест — под сторожем `WATCH` с."""

from __future__ import annotations

import asyncio
import gzip
import json
from collections import defaultdict
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from frontier_site import START, Robots, a, crawl, items, own
from hang_guard import WATCH, no_hang
from robots_fakes import Reply, RobotsSite, crawl_env, install_site, moved
from test_crawl_sitemap_read import (
    GUESSED,
    I_XML,
    S_XML,
    Routes,
    at,
    index,
    lines,
    maps,
    not_read,
    read,
    requested,
    robots_file,
    serve,
    told,
    urlset,
)

from ai_geo_audit import config
from ai_geo_audit.audits.sitemap_summary import sitemap_summary
from ai_geo_audit.audits.steps import Claim, ClaimState
from ai_geo_audit.checks.stage import Work
from ai_geo_audit.crawl.frontier import Frontier
from ai_geo_audit.crawl.robots_read import ChainDeadlineError, bot_headers
from ai_geo_audit.crawl.sitemap_inflate import inflate
from ai_geo_audit.crawl.sitemap_read import (
    FOREIGN_MAP,
    REPEAT,
    ReadingContext,
    _url_key,
    read_sitemaps,
)
from ai_geo_audit.crawl.sitemap_record import FileRecord, Outcome, Source
from ai_geo_audit.crawl.sitemap_state import InvalidSitemapStateError
from ai_geo_audit.crawl.sitemap_status import reading_status
from ai_geo_audit.worker import crawl_sitemaps

TIME_OUT = not_read("время чтения карт вышло")
BAD_LINE = not_read("негодный адрес карты")
#: Время цикла на застывших часах, секунд: сумма с целым сроком — без ошибки округления.
FROZEN = 1000.0


@pytest.fixture(autouse=True)
def watched() -> Iterator[None]:
    """Каждый тест модуля — под сторожем `WATCH` с, как тесты `test_crawl_sitemap_read.py`."""
    with no_hang(WATCH):
        yield


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> RobotsSite:
    """Сайт: адрес без своих ответов — 404, и типичные адреса тоже."""
    fake = install_site(monkeypatch)
    fake.routes = defaultdict(lambda: [Reply(404)])
    return fake


@pytest.mark.parametrize("paths", [None, "/a", {"/a": 1}])
async def test_summary_rejects_non_list_paths_without_query(paths: object) -> None:
    """№2910. Неверный формат путей не даёт сводки и не требует запроса страниц."""
    session = AsyncMock()
    result = await sitemap_summary(session, 1, {"paths": paths, "reading": "complete"})
    assert result is None
    session.execute.assert_not_called()


@pytest.mark.parametrize("result", [None, {"paths": "/a"}, {"paths": ["/a", None]}])
async def test_invalid_done_sitemap_cannot_fill_frontier(
    site: RobotsSite, result: dict[str, object] | None
) -> None:
    """№2910. Повреждённый итог закрытого шага исключает повторное чтение и запись."""
    claim = Mock(spec=Claim, state=ClaimState.DONE, result=result)
    frontier = Mock(spec=Frontier)
    guard = Mock()
    save = AsyncMock()
    with pytest.raises(crawl_sitemaps.MissingPageError):
        await crawl_sitemaps.load_sitemaps(
            Mock(spec=Work),
            frontier,
            lines(S_XML),
            claim,
            pause=0.0,
            guard=guard,
            save=save,
        )
    guard.assert_not_called()
    save.assert_not_called()
    frontier.add_sitemap.assert_not_called()
    assert requested(site) == []


async def test_guard_exit_without_sitemap_result_prevents_save(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """№2910. После подавленной ошибки восстановления нет итога для сохранения."""
    work = Mock(spec=Work)
    frontier = Mock(spec=Frontier, start=START, limit=4, own=own)
    claim = Mock(spec=Claim, state=ClaimState.TAKEN, number=7)
    history = AsyncMock(return_value=[{}])
    monkeypatch.setattr(crawl_sitemaps, "_history", history)
    save = AsyncMock()
    caught: list[int] = []

    @asynccontextmanager
    async def guard(current: Work, number: int) -> AsyncIterator[None]:
        assert current is work
        try:
            yield
        except InvalidSitemapStateError:
            caught.append(number)

    next_at = await crawl_sitemaps.load_sitemaps(
        work,
        frontier,
        lines(S_XML),
        claim,
        pause=0.0,
        guard=guard,
        save=save,
    )
    assert next_at is None
    assert caught == [7]
    history.assert_awaited_once_with(work)
    save.assert_not_called()
    frontier.add_sitemap.assert_not_called()
    assert requested(site) == []


def freeze_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Часы цикла стоят на `FROZEN`: срок чтения не уходит, таймеры с ненулевой задержкой не
    срабатывают."""
    monkeypatch.setattr(asyncio.get_running_loop(), "time", lambda: FROZEN)


#: Строка `Sitemap`, ответы Сайта, срок чтения; причина «не прочитан» у первого файла записи.
NO_ANSWER = {
    "негодная строка": ("not a url", {}, None, BAD_LINE),
    "время чтения карт вышло": (
        S_XML,
        {"s.xml": Reply(200, urlset(at("/a")), delay=2.0)},
        0.5,
        TIME_OUT,
    ),
    "сбой соединения": (
        S_XML,
        {"s.xml": httpx.ConnectError("сбой соединения")},
        None,
        not_read("сбой соединения"),
    ),
    "сбой без текста": (S_XML, {"s.xml": httpx.ConnectError("")}, None, not_read("ConnectError")),
    "негодный адрес": (
        S_XML,
        {"s.xml": httpx.InvalidURL("адрес")},
        None,
        not_read("негодный адрес sitemap"),
    ),
}


@pytest.mark.parametrize(("line", "routes", "seconds", "reason"), NO_ANSWER.values(), ids=NO_ANSWER)
async def test_file_without_an_answer_is_recorded_whole(
    site: RobotsSite, line: str, routes: Routes, seconds: float | None, reason: str
) -> None:
    """Без номера: файл строки `Sitemap` без ответа — в записи целиком: источник «robots.txt», исход
    «не прочитан», причина словами, без кода, конечного адреса и причины «сертификат» — у негодной
    строки, вышедшего срока чтения, сбоя соединения, сбоя без текста (имя класса) и негодного
    адреса."""
    serve(site, routes)
    record = await read(lines(line), seconds=seconds)
    assert record.files[0] == FileRecord(line, Source.ROBOTS, Outcome.NOT_READ, reason)


async def test_disallowed_guesses_are_recorded_without_requests(site: RobotsSite) -> None:
    """Без номера: без строк `Sitemap` при `Disallow: /` всем — оба типичных адреса в записи
    целиком: источник «типичный адрес», «не прочитан: robots.txt запрещает»; запросов нет,
    причина конца чтения — пустая строка, «прервано» нет."""
    record = await read(robots_file("User-agent: *\nDisallow: /\n"))
    refused = not_read("robots.txt запрещает")
    want = tuple(FileRecord(url, Source.GUESS, Outcome.NOT_READ, refused) for url in GUESSED)
    assert (record.files, record.end, record.interrupted, requested(site)) == (want, "", False, [])


async def test_connection_failure_within_the_page_limit_keeps_reading(site: RobotsSite) -> None:
    """Без номера: срок чтения равен `CRAWL_PAGE_SECONDS` — остаток срока не больше предела адреса;
    сбой соединения у первой строки `Sitemap` — «не прочитан: сбой соединения», а не «время чтения
    карт вышло»: вторая строка прочитана, чтение не кончено."""
    serve(site, {"s.xml": httpx.ConnectError("сбой соединения"), "b.xml": urlset(at("/b"))})
    record = await read(lines(S_XML, at("/b.xml")), seconds=config.crawl.page_seconds)
    failed = ("s.xml", not_read("сбой соединения"))
    assert (told(record), record.end) == ([failed, ("b.xml", "прочитан")], "")


async def test_nothing_is_recorded_after_the_reading_deadline(site: RobotsSite) -> None:
    """Без номера: строки `Sitemap` — карта, что отвечает через 2 с, и негодная; срок чтения 0,5 с —
    карта «не прочитан: время чтения карт вышло», негодной строки в записи нет, «не дочитан: дольше
    0,5 с», типичные адреса не запрошены."""
    urls = maps(site, 1, delay=2.0)
    record = await read(lines(*urls, "not a url"), seconds=0.5)
    assert (told(record), record.end, requested(site)) == (
        [("s1.xml", TIME_OUT)],
        "не дочитан: дольше 0,5 с",
        urls,
    )


async def test_index_on_another_host_reads_its_host_and_own_maps(site: RobotsSite) -> None:
    """Без номера: строка `Sitemap` на индекс `https://cdn.example/i.xml`, в нём — карта на
    `cdn.example`, своя карта дважды и две карты `other.example`. Индекс, карта на хосте индекса и
    своя — по одному запросу, «прочитан»; карты `other.example` — отсев «карта чужого сайта» 2,
    без запроса."""
    cdn_index, cdn_map, own_map = (
        "https://cdn.example/i.xml",
        "https://cdn.example/m.xml",
        at("/o.xml"),
    )
    others = ("https://other.example/x1.xml", "https://other.example/x2.xml")
    serve(
        site,
        {
            "cdn.example/i.xml": index(cdn_map, own_map, *others, own_map),
            "cdn.example/m.xml": urlset(at("/m")),
            "o.xml": urlset(at("/o")),
        },
    )
    record = await read(lines(cdn_index))
    assert requested(site) == [cdn_index, cdn_map, own_map]
    assert (told(record), record.dropped) == (
        [("i.xml", "прочитан"), ("m.xml", "прочитан"), ("o.xml", "прочитан")],
        {FOREIGN_MAP: 2},
    )


async def test_redirected_index_reads_gzip_only_on_final_host(site: RobotsSite) -> None:
    """№2837. Индекс перенаправлен на CDN, посторонняя карта не запрашивается."""
    final = "https://cdn.example/index.xml"
    child = "https://cdn.example/pages.xml.gz"
    foreign = "https://other.example/foreign.xml"
    body = urlset(at("/fresh"), at("/lost"), "https://cdn.example/outside")
    packed = gzip.compress(body, mtime=0)
    serve(
        site,
        {
            "i.xml": moved(final),
            "cdn.example/index.xml": index(child, foreign, child),
            "cdn.example/pages.xml.gz": Reply(200, packed, {"Content-Type": "application/gzip"}),
        },
    )
    record = await read(lines(I_XML))
    assert requested(site) == [I_XML, final, child]
    assert record.lines == (I_XML,)
    parent, nested = record.files
    assert (parent.url, parent.final_url, parent.source) == (I_XML, final, Source.ROBOTS)
    assert (nested.url, nested.final_url, nested.source) == (child, child, Source.INDEX)
    assert parent.outcome is nested.outcome is Outcome.READ
    assert (parent.status, nested.status, nested.entries) == (200, 200, 3)
    assert [page.path for page in record.pages] == ["/fresh", "/lost"]
    assert record.dropped == {FOREIGN_MAP: 1, "foreign": 1}
    assert record.complete and not record.interrupted and not record.end


@pytest.mark.parametrize("host", ["site.example", "cdn.example"])
async def test_redirected_index_self_reference_preserves_last_file_and_resume(
    site: RobotsSite, host: str
) -> None:
    """№2837. Самоссылка после перенаправления не вытесняет карту при лимите два файла."""
    final = "https://cdn.example/index.xml"
    child = f"https://{host}/pages.xml.gz"
    packed = gzip.compress(urlset(at("/fresh"), at("/lost")), mtime=0)
    routes = {
        "i.xml": moved(final),
        "cdn.example/index.xml": index(final, child),
        f"{host}/pages.xml.gz": packed,
    }
    rules = lines(I_XML)
    serve(site, routes)
    uninterrupted = await read(rules, files=2)
    assert requested(site) == [I_XML, final, child]
    assert [file.url for file in uninterrupted.files] == [I_XML, child]
    assert uninterrupted.files[0].final_url == final
    assert [page.path for page in uninterrupted.pages] == ["/fresh", "/lost"]
    assert uninterrupted.complete and not uninterrupted.end
    assert uninterrupted.dropped == {}

    site.requests.clear()
    serve(site, routes)
    history: list[dict[str, object]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == len(history) + 1
        history.append(json.loads(json.dumps(result)))

    stopped = await read(rules, files=2, halt=lambda: bool(history), checkpoint=save)
    assert stopped.interrupted
    assert requested(site) == [I_XML, final]
    [first] = history
    assert (first["requests"], first["files_left"], first["over"]) == (1, 1, False)
    assert first["queue"] == json.dumps([[child, Source.INDEX]])
    assert first["seen"] == json.dumps(sorted([I_XML, child]))
    checked: list[str] = []

    async def before_request(request: httpx.Request) -> None:
        checked.append(str(request.url))

    context = ReadingContext(
        history=tuple(history),
        checkpoint=save,
        before_request=before_request,
    )
    resumed = await read_sitemaps(START, rules, own, pause=0.0, files=2, context=context)
    assert checked == [child]
    assert requested(site) == [I_XML, final, child]
    assert resumed == uninterrupted
    assert len(history) == 2
    assert (history[1]["requests"], history[1]["files_left"]) == (2, 0)
    assert history[1]["queue"] == "[]"


async def test_redirected_queued_index_keeps_child_and_resumes(site: RobotsSite) -> None:
    """№2934. Объявленный в robots конечный индекс не занимает место дочерней карты."""
    first, final, child = at("/a.xml"), at("/b.xml"), at("/c.xml")
    rules = lines(first, final)
    routes: Routes = {
        "a.xml": moved(final),
        "b.xml": index(child),
        "c.xml": urlset(at("/first"), at("/second")),
    }
    serve(site, routes)
    uninterrupted = await read(rules, files=2)
    assert requested(site) == [first, final, child]
    assert uninterrupted.lines == (first, final)
    parent, nested = uninterrupted.files
    assert (parent.url, parent.final_url, parent.source) == (first, final, Source.ROBOTS)
    assert (nested.url, nested.source) == (child, Source.INDEX)
    assert parent.outcome is nested.outcome is Outcome.READ
    assert [page.path for page in uninterrupted.pages] == ["/first", "/second"]
    assert uninterrupted.complete and not uninterrupted.interrupted
    assert (uninterrupted.end, uninterrupted.dropped) == ("", {})

    site.requests.clear()
    serve(site, routes)
    history: list[dict[str, object]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == len(history) + 1
        history.append(json.loads(json.dumps(result)))

    stopped = await read(rules, files=2, halt=lambda: bool(history), checkpoint=save)
    assert stopped.interrupted and not stopped.complete
    assert requested(site) == [first, final]
    assert stopped.files == (parent,)
    assert stopped.pages == ()
    [saved] = history
    assert (saved["requests"], saved["files_left"], saved["over"]) == (1, 1, False)
    assert saved["queue"] == json.dumps([[child, Source.INDEX]])
    assert saved["seen"] == json.dumps(sorted([first, child]))
    resumed = await read(rules, files=2, history=tuple(history), checkpoint=save)
    assert requested(site) == [first, final, child]
    assert resumed == uninterrupted
    assert len(history) == 2
    last = history[1]
    assert (last["requests"], last["files_left"], last["over"]) == (2, 0, False)
    assert last["queue"] == "[]"
    assert last["seen"] == saved["seen"]


async def test_redirected_queued_index_host_case_and_resume(site: RobotsSite) -> None:
    """№2934. Хост B в robots прописными буквами, после перенаправления — строчными."""
    first, final, child = at("/a.xml"), at("/b.xml"), at("/c.xml")
    declared = "https://SITE.EXAMPLE/b.xml"
    rules = lines(first, declared)
    routes: Routes = {
        "a.xml": moved(final),
        "b.xml": index(declared, child),
        "c.xml": urlset(at("/first"), at("/second")),
    }
    serve(site, routes)
    uninterrupted = await read(rules, files=2)
    assert requested(site) == [first, final, child]
    assert uninterrupted.lines == (first, declared)
    assert [file.url for file in uninterrupted.files] == [first, child]
    assert uninterrupted.files[0].final_url == final
    assert [page.path for page in uninterrupted.pages] == ["/first", "/second"]
    assert uninterrupted.complete and not uninterrupted.interrupted
    assert (uninterrupted.end, uninterrupted.dropped) == ("", {})

    site.requests.clear()
    serve(site, routes)
    history: list[dict[str, object]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == len(history) + 1
        history.append(json.loads(json.dumps(result)))

    stopped = await read(rules, files=2, halt=lambda: bool(history), checkpoint=save)
    assert stopped.interrupted and not stopped.complete
    assert requested(site) == [first, final]
    [saved] = history
    assert (saved["requests"], saved["files_left"], saved["over"]) == (1, 1, False)
    assert saved["queue"] == json.dumps([[child, Source.INDEX]])
    assert saved["seen"] == json.dumps(sorted([first, child]))
    resumed = await read(rules, files=2, history=tuple(history), checkpoint=save)
    assert requested(site) == [first, final, child]
    assert resumed == uninterrupted
    assert len(history) == 2
    assert history[1]["queue"] == "[]"
    assert history[1]["files_left"] == 0
    assert history[1]["over"] is False


async def test_restored_redirect_key_preserves_path_and_query_case(site: RobotsSite) -> None:
    """№2934. Вложенный индекс после восстановления исключает только тот же адрес B."""
    first, final, child = at("/a.xml"), at("/b.xml?v=X"), at("/c.xml")
    alias = "https://SITE.EXAMPLE/b.xml?v=X"
    other_path, other_query = at("/B.xml?v=X"), at("/b.xml?v=x")
    rules = lines(first)
    serve(
        site,
        {
            "a.xml": moved(final),
            "c.xml": index(alias, other_path, other_query),
            "B.xml": urlset(at("/path")),
        },
    )
    # RobotsSite выбирает ответ по хосту и пути, оба значения v идут на один маршрут.
    site.serve("site.example/b.xml", Reply(200, index(child)), Reply(200, urlset(at("/query"))))
    history: list[dict[str, object]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == 1
        history.append(json.loads(json.dumps(result)))

    stopped = await read(rules, files=4, halt=lambda: bool(history), checkpoint=save)
    assert stopped.interrupted
    assert requested(site) == [first, final]
    resumed = await read(rules, files=4, history=history)
    assert requested(site) == [first, final, child, other_path, other_query]
    assert [page.path for page in resumed.pages] == ["/path", "/query"]
    assert resumed.complete and not resumed.end and not resumed.interrupted


@pytest.mark.parametrize("stop_after", [1, 2])
async def test_redirect_keeps_earlier_index_cut_on_resume(
    site: RobotsSite, stop_after: int
) -> None:
    """№2934. Освобождение места B не возвращает ранее отсечённую индексом I карту C."""
    first, final, child = at("/a.xml"), at("/b.xml"), at("/c.xml")
    rules = lines(I_XML, first, final)
    routes: Routes = {
        "i.xml": index(child),
        "a.xml": moved(final),
        "b.xml": urlset(at("/kept")),
        "c.xml": urlset(at("/cut")),
    }
    serve(site, routes)
    uninterrupted = await read(rules, files=3)
    assert requested(site) == [I_XML, first, final]
    assert [file.url for file in uninterrupted.files] == [I_XML, first]
    assert uninterrupted.files[1].final_url == final
    assert [page.path for page in uninterrupted.pages] == ["/kept"]
    assert uninterrupted.end == "не дочитан: файлов больше 3"
    assert not uninterrupted.complete and not uninterrupted.interrupted

    site.requests.clear()
    serve(site, routes)
    history: list[dict[str, object]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == len(history) + 1
        history.append(json.loads(json.dumps(result)))

    stopped = await read(rules, files=3, halt=lambda: len(history) == stop_after, checkpoint=save)
    assert stopped.interrupted and not stopped.complete
    assert len(history) == stop_after
    assert requested(site) == ([I_XML] if stop_after == 1 else [I_XML, first, final])
    assert history[0]["over"] is True
    assert history[0]["queue"] == json.dumps([[first, Source.ROBOTS], [final, Source.ROBOTS]])
    resumed = await read(rules, files=3, history=tuple(history), checkpoint=save)
    assert requested(site) == [I_XML, first, final]
    assert resumed == uninterrupted
    assert len(history) == 2
    last = history[1]
    assert (last["requests"], last["files_left"], last["over"]) == (2, 1, True)
    assert last["queue"] == "[]"
    assert last["seen"] == json.dumps(sorted([I_XML, first]))


def test_invalid_url_key_preserves_original_address() -> None:
    """Негодный порт не прерывает сопоставление остальных адресов очереди."""
    invalid = "https://site.example:bad/map.xml"
    assert _url_key(invalid) == invalid


async def test_redirected_queued_index_still_limits_distinct_children(site: RobotsSite) -> None:
    """№2934. Освобождается ровно одно место, повтор конечного адреса его не занимает."""
    first, final, child = at("/a.xml"), at("/b.xml"), at("/c.xml")
    serve(
        site,
        {
            "a.xml": moved(final),
            "b.xml": index(final, child, at("/d.xml")),
            "c.xml": urlset(at("/kept")),
            "d.xml": urlset(at("/extra")),
        },
    )
    record = await read(lines(first, final), files=2)
    assert requested(site) == [first, final, child]
    assert [page.path for page in record.pages] == ["/kept"]
    assert record.end == "не дочитан: файлов больше 2"
    assert not record.complete and not record.interrupted


MAP_LIMIT = 65_536
MAP_XML = urlset().ljust(MAP_LIMIT, b" ")
MAP_PACKED = gzip.compress(MAP_XML, mtime=0)
MAP_RAW_OVER = gzip.compress(MAP_XML[:-1], compresslevel=0, mtime=0)
MAP_EXPANDED_OVER = gzip.compress(MAP_XML + b" ", mtime=0)
MAP_TORN = MAP_PACKED[:-1]
MAP_BAD_CRC = MAP_PACKED[:-8] + bytes([MAP_PACKED[-8] ^ 1]) + MAP_PACKED[-7:]


def test_gzip_size_limit_applies_to_the_sum_of_members() -> None:
    """№2859. Ровно предел допустим, лишний байт следующего члена отсекается."""
    exact = inflate(MAP_PACKED, MAP_LIMIT)
    assert (exact.data, exact.cut, exact.sign) == (MAP_XML, False, None)
    extra = inflate(MAP_PACKED + gzip.compress(b" ", mtime=0), MAP_LIMIT)
    assert (extra.data, extra.cut, extra.sign) == (MAP_XML, True, None)
    assert len(MAP_RAW_OVER) > MAP_LIMIT
    assert len(MAP_EXPANDED_OVER) < MAP_LIMIT
    expanded = inflate(MAP_EXPANDED_OVER, MAP_LIMIT)
    assert (expanded.data, expanded.cut, expanded.sign) == (MAP_XML, True, None)
    torn = inflate(MAP_TORN, MAP_LIMIT)
    assert (torn.data, torn.cut, torn.sign) == (MAP_XML, True, "сжатый файл (gzip) оборван")


@pytest.mark.parametrize(
    ("body", "expected", "truncated"),
    [
        pytest.param(MAP_RAW_OVER, "size", True, id="before-inflate"),
        pytest.param(MAP_EXPANDED_OVER, "size", True, id="after-inflate"),
        pytest.param(MAP_TORN, "broken", True, id="missing-trailer"),
        pytest.param(MAP_BAD_CRC, "broken", False, id="bad-checksum"),
        pytest.param(MAP_PACKED, "complete", False, id="exact-limit"),
    ],
)
async def test_gzip_reason_and_link_crawl(
    site: RobotsSite,
    monkeypatch: pytest.MonkeyPatch,
    body: bytes,
    expected: str,
    truncated: bool,
) -> None:
    """№2859. После первой карты читается следующая и доступна ссылка с главной."""
    crawl_env(monkeypatch, MAX_RESPONSE_BYTES=str(MAP_LIMIT))
    second = at("/next.xml")
    serve(site, {"s.xml": body, "next.xml": urlset(at("/kept"))})
    record = await read(lines(S_XML, second))
    assert requested(site) == [S_XML, second]
    first, following = record.files
    assert first.truncated is truncated
    assert ("сжатый файл (gzip) оборван" in first.signs) is (body == MAP_TORN)
    assert following.outcome is Outcome.READ
    assert reading_status(record) == expected
    assert record.complete is (expected == "complete")
    assert not record.end and not record.interrupted
    assert [page.path for page in record.pages] == ["/kept"]
    queue = Frontier(START, 4, own, Robots())
    queue.add_sitemap(page.url for page in record.pages)
    assert crawl(queue, {"/": a("/linked")}) == items(
        ("/", 2, 0), ("/kept", 3, None), ("/linked", 4, 1)
    )
    assert queue.end == ""


async def test_parse_drops_reach_the_record(site: RobotsSite) -> None:
    """Без номера: текстовая карта со строкой не адреса между двумя адресами — страницы обе, отсев
    разбора «не адрес» 1 — в записи чтения."""
    serve(site, {"t.txt": b"https://site.example/a\nnot a url\nhttps://site.example/b\n"})
    record = await read(lines(at("/t.txt")))
    assert ([page.path for page in record.pages], record.dropped) == (["/a", "/b"], {"не адрес": 1})


async def test_requests_go_under_the_open_name(site: RobotsSite) -> None:
    """Без номера: запрос к файлу карты — с заголовками открытого имени `bot_headers()`, а не с
    заголовками httpx по умолчанию."""
    serve(site, {"s.xml": urlset(at("/a"))})
    await read(lines(S_XML))
    sent = site.requests[0].headers
    assert {name: sent.get(name) for name in bot_headers()} == dict(bot_headers())


#: Карты индекса: запрос и якорь с точкой, папка, имя без расширения, `.txt`, точка внутри имени.
FAMILIES = (
    "p-1.xml?v=a.b",
    "p-2.xml#c.d",
    "q-1.xml",
    "p-3.txt",
    "sitemap.posts-1.xml",
    "sitemap.pages-1.xml",
    "r-1",
    "t-1",
    "a/q-2.xml",
)
#: Порядок файлов: по кругу семей `p-`, `q-`, `sitemap.posts-`, `sitemap.pages-`, `r-`, `t-`.
BY_FAMILY = (
    "p-1.xml?v=a.b",
    "q-1.xml",
    "sitemap.posts-1.xml",
    "sitemap.pages-1.xml",
    "r-1",
    "t-1",
    "p-2.xml#c.d",
    "a/q-2.xml",
    "p-3.txt",
)


async def test_index_family_is_the_last_name_without_query_anchor_extension(
    site: RobotsSite,
) -> None:
    """Без номера: семья карты индекса — имя после последней `/` без запроса, якоря, последнего
    расширения и цифр: `p-1.xml?v=a.b`, `p-2.xml#c.d` и `p-3.txt` — семья `p-`; `q-1.xml` и
    `a/q-2.xml` — `q-`; `sitemap.posts-1.xml` и `sitemap.pages-1.xml` — разные; `r-1` и `t-1` —
    разные. Файлы — по кругу семей в порядке первого появления."""
    serve(site, {"i.xml": index(*(at(f"/{name}") for name in FAMILIES))})
    record = await read(lines(I_XML), files=20)
    assert [file.url for file in record.files] == [I_XML, *(at(f"/{name}") for name in BY_FAMILY)]


@pytest.mark.parametrize("line", ["ftp://site.example/s.xml", "http://[::1"])
async def test_line_of_another_scheme_or_broken_is_bad(site: RobotsSite, line: str) -> None:
    """Без номера: строка `Sitemap` чужой схемы (`ftp://`) и битая (`http://[::1`) — «не прочитан:
    негодный адрес карты» без запроса; типичные адреса запрошены."""
    record = await read(lines(line))
    first = record.files[0]
    assert ((first.url, first.reason), requested(site)) == ((line, BAD_LINE), GUESSED)


async def test_zero_deadline_on_a_frozen_clock_makes_no_request(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: часы цикла застыли, срок чтения 0 — остаток ровно 0: срок вышел до первого
    запроса — запросов нет, файлов в записи нет, «не дочитан: дольше 0 с»."""
    freeze_clock(monkeypatch)
    record = await read(lines(S_XML), seconds=0)
    assert (requested(site), record.files, record.end) == ([], (), "не дочитан: дольше 0 с")


async def test_deadline_equal_to_the_page_limit_on_a_frozen_clock(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: часы цикла застыли, срок чтения равен `CRAWL_PAGE_SECONDS` — остаток ровно
    равен пределу адреса; обрыв цепочки — «не прочитан: время чтения карт вышло», чтение кончено:
    «не дочитан: дольше N с», типичные адреса не запрошены."""
    freeze_clock(monkeypatch)
    page = config.crawl.page_seconds
    serve(site, {"s.xml": ChainDeadlineError("адрес оборван")})
    record = await read(lines(S_XML), seconds=page)
    shown = f"{page:g}".replace(".", ",")
    assert (told(record), record.end, requested(site)) == (
        [("s.xml", TIME_OUT)],
        f"не дочитан: дольше {shown} с",
        [S_XML],
    )


async def test_chain_cut_within_a_longer_deadline_keeps_reading(site: RobotsSite) -> None:
    """Без номера: обрыв цепочки пределом адреса при сроке чтения больше `CRAWL_PAGE_SECONDS`
    (умолчания: 300 с и 60 с) — остаток срока не оборван: у первой строки «не прочитан» текстом
    ошибки, а не «время чтения карт вышло», чтение идёт дальше — вторая строка прочитана, причины
    конца нет."""
    cut = ChainDeadlineError("адрес дольше 60 с с перенаправлениями — оборван")
    serve(site, {"s.xml": cut, "b.xml": urlset(at("/b"))})
    record = await read(lines(S_XML, at("/b.xml")))
    assert (told(record), record.end) == (
        [("s.xml", not_read(str(cut))), ("b.xml", "прочитан")],
        "",
    )


async def test_redirect_chain_longer_than_the_page_limit_is_cut(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: файл — не дольше `CRAWL_PAGE_SECONDS` и цепочкой перенаправлений, а не только
    остатка срока. Часы цикла стоят, каждый ответ Сайта двигает их на 25 с — короче предела ответа
    30 с; три перенаправления и карта — 100 с при пределе адреса 60 с и сроке чтения 300 с
    (умолчания): файл «не прочитан» текстом обрыва цепочки, чтение идёт дальше — вторая строка
    прочитана, причины конца нет."""
    clock = [FROZEN]
    monkeypatch.setattr(asyncio.get_running_loop(), "time", lambda: clock[0])
    answer = site.handle_async_request

    async def slow(request: httpx.Request) -> httpx.Response:
        clock[0] += 25.0
        return await answer(request)

    monkeypatch.setattr(site, "handle_async_request", slow)
    hops = {
        name: moved(at(f"/r{n}.xml")) for n, name in enumerate(("s.xml", "r1.xml", "r2.xml"), 1)
    }
    serve(site, {**hops, "r3.xml": urlset(at("/a")), "b.xml": urlset(at("/b"))})
    record = await read(lines(S_XML, at("/b.xml")))
    shown = f"{config.crawl.page_seconds:g}".replace(".", ",")
    cut = not_read(f"адрес дольше {shown} с с перенаправлениями — оборван")
    assert (told(record), record.end) == ([("s.xml", cut), ("b.xml", "прочитан")], "")


async def test_repeats_after_exactly_the_url_limit_do_not_end_reading(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: при `CRAWL_SITEMAP_MAX_URLS=1000` карта ровно из 1000 своих адресов и за ними
    трёх повторов — предел не превышен: страниц 1000, отсев «повтор» 3, чтение пределом не
    кончено, полная."""
    crawl_env(monkeypatch, SITEMAP_MAX_URLS="1000")
    pages = [at(f"/{n}") for n in range(1000)]
    serve(site, {"s.xml": urlset(*pages, *pages[:3])})
    record = await read(lines(S_XML))
    assert (len(record.pages), record.dropped) == (1000, {REPEAT: 3})
    assert (record.end, record.complete) == ("", True)
