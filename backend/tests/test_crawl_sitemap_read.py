"""Чтение карт сайта (A573 — исходы `read`, A575–A580): сжатая карта — «прочитан» один раз; свои
страницы — нормализатором аудита, чужие, битые и повторы — в отсев по причинам; источники — строки
`Sitemap` robots.txt, иначе два типичных адреса, если robots.txt их разрешает; исход файла — по коду
и классу ошибки, одной попыткой; индекс — каждый файл один раз, чужая карта без запроса, чередование
по семье имени; пределы файлов, адресов и срока, «просят ли кончить», пауза; запись чтения — строки,
файлы, страницы, «найдена» и «полная». Сайт — подмена внутреннего транспорта клиента защиты Ч4.1а,
адрес без своих ответов — 404; запись robots.txt — разбором тела, без сети. Каждый тест — под
сторожем `WATCH` с.

Сверх примеров — без номера: источник каждого файла; «найдена» и «полная» — «закрыт» и «не карта» у
файлов разных источников, сбой и 404 у обоих типичных, остаток после сжатых данных, битое сжатие у
типичного адреса; повтор строки `Sitemap` — один запрос; типичный адрес, уже запрошенный строкой, —
мимо; негодный `Location` перенаправления; повторы в предел адресов не идут; предел файлов — у
цепочки индексов и у карт с 404, аргументом — сильнее настройки; число файлов — края деления на 50
и потолок ниже 20; срок 0 и «просят ли кончить» до первого запроса и посреди индекса, «просят»
сильнее вышедшего срока; пауза не дольше остатка срока; «просят ли кончить» во время паузы — до
запроса; окончание имени `notsite.example` — чужое."""

from __future__ import annotations

import gzip
import json
import time
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from typing import Any

import httpx
import params_sample
import pytest
from hang_guard import WATCH, no_hang
from robots_fakes import START, Reply, RobotsSite, bad_certificate, crawl_env, install_site, moved

from ai_geo_audit import config
from ai_geo_audit.audits.address import PageRefusal, page_path
from ai_geo_audit.crawl import robots
from ai_geo_audit.crawl.robots_read import Outcome as RobotsOutcome
from ai_geo_audit.crawl.robots_read import RobotsRecord
from ai_geo_audit.crawl.sitemap_parse import Kind
from ai_geo_audit.crawl.sitemap_read import (
    FOREIGN_MAP,
    HALTED,
    REPEAT,
    ReadingContext,
    files_for_limit,
    read_sitemaps,
)
from ai_geo_audit.crawl.sitemap_record import FileRecord, Outcome, Page, SitemapRecord, Source
from ai_geo_audit.crawl.sitemap_state import Checkpoint, History, InvalidSitemapStateError

NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
#: Ответы Сайта по имени файла на `site.example` или по «хост/путь»; байты — 200 с этим телом.
Routes = Mapping[str, bytes | Reply | BaseException]
#: Файлы записи: имя и исход, у «не прочитан» — причина целиком.
Told = list[tuple[str, str]]
#: Файл записи коротко: имя, исход или причина, записей, «обрезан», признаки до двоеточия.
Brief = tuple[str, str, int, bool, list[str]]
#: Чтение коротко: файлы, найдена, полная.
Seen = tuple[list[Brief], bool, bool]


def at(path: str) -> str:
    """Адрес своего сайта."""
    return f"https://site.example{path}"


S_XML, I_XML, GONE = at("/s.xml"), at("/i.xml"), at("/gone.xml")
CDN = "https://cdn.example/s2.xml"
GUESS_NAMES = ("sitemap.xml", "sitemap_index.xml")
GUESSED = [at(f"/{name}") for name in GUESS_NAMES]
HTML = b'<!DOCTYPE html>\n<html><body><a href="/a">a</a> <a href="/b">b</a></body></html>'


def urlset(*urls: str, root: str = "urlset", item: str = "url") -> bytes:
    """Карта с пространством имён протокола: запись с одним `loc` на адрес."""
    records = "".join(f"<{item}><loc>{url}</loc></{item}>" for url in urls)
    return f'<{root} xmlns="{NS}">{records}</{root}>'.encode()


def index(*urls: str) -> bytes:
    """Индекс: `<sitemap>` с одним `loc` на адрес."""
    return urlset(*urls, root="sitemapindex", item="sitemap")


def robots_file(text: str = "", *, ignore: bool = False) -> RobotsRecord:
    """Запись robots.txt «прочитан» с телом `text` — как у чтения Ч4.2, без сети; `ignore` — «без
    robots.txt»."""
    crawl = config.crawl
    parsed = robots.parse(text.encode(), crawler=crawl.bot_name, ceiling=crawl.max_delay_seconds)
    answer = parsed.for_crawler()
    return RobotsRecord(
        RobotsOutcome.READ, "", ignore_robots=ignore, status=200, robots=parsed, answer=answer
    )


def lines(*urls: str) -> RobotsRecord:
    """robots.txt «прочитан» со строками `Sitemap` на адреса, без запретов."""
    return robots_file("".join(f"Sitemap: {url}\n" for url in urls))


def own(url: str) -> str | PageRefusal:
    """Нормализатор аудита (Ч3.1): путь страницы `site.example` или причина отказа."""
    return page_path(url, "site.example")


async def read(
    robots_txt: RobotsRecord | None = None,
    *,
    history: History = (),
    checkpoint: Checkpoint | None = None,
    **options: Any,
) -> SitemapRecord:
    """Чтение от `https://site.example/`: robots.txt «прочитан» без строк и запретов, пауза 0,
    если не сказано иное."""
    context = ReadingContext(history=history, checkpoint=checkpoint)
    return await read_sitemaps(
        START, robots_txt or lines(), own, context=context, **{"pause": 0.0, **options}
    )


def not_read(cause: str) -> str:
    """Причина исхода «не прочитан»."""
    return f"не прочитан: {cause}"


def serve(site: RobotsSite, routes: Routes) -> None:
    """Ответы Сайта по именам файлов."""
    for name, reply in routes.items():
        where = name if "/" in name else f"site.example/{name}"
        site.serve(where, Reply(200, reply) if isinstance(reply, bytes) else reply)


def maps(site: RobotsSite, count: int, *, name: str = "s", delay: float = 0.0) -> list[str]:
    """Карты `/s1.xml`… по странице `/1`…, ответ — через `delay` с; → их адреса."""
    for n in range(1, count + 1):
        site.serve(f"site.example/{name}{n}.xml", Reply(200, urlset(at(f"/{n}")), delay=delay))
    return [at(f"/{name}{n}.xml") for n in range(1, count + 1)]


def requested(site: RobotsSite) -> list[str]:
    """Адреса запросов, дошедших до Сайта, по порядку."""
    return [str(sent.url) for sent in site.requests]


def told(record: SitemapRecord) -> Told:
    """Файлы записи: имя и исход, у «не прочитан» — причина целиком."""
    return [(file.url.rpartition("/")[2], file.reason or file.outcome) for file in record.files]


def brief(name: str, outcome: str, entries: int = 0, *signs: str, cut: bool = False) -> Brief:
    """Файл записи коротко."""
    return name, outcome, entries, cut, list(signs)


async def seen(site: RobotsSite, urls: list[str], routes: Routes) -> Seen:
    """Чтение по строкам `Sitemap` на `urls`: файлы коротко, найдена, полная."""
    serve(site, routes)
    record = await read(lines(*urls))
    heads = [[sign.partition(":")[0] for sign in file.signs] for file in record.files]
    files = [
        brief(name, outcome, file.entries, *signs, cut=file.truncated)
        for (name, outcome), file, signs in zip(told(record), record.files, heads, strict=True)
    ]
    return files, record.found, record.complete


@pytest.fixture(autouse=True)
def watched() -> Iterator[None]:
    """Каждый тест модуля — под сторожем `WATCH` с: порча, что растягивает паузу или срок чтения,
    падает своей причиной, а не уходит в срок порчи mutmut (CI №89; в пробе под порчей умолчания
    паузы тест «срок и остановка» шёл 30 с)."""
    with no_hang(WATCH):
        yield


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> RobotsSite:
    """Сайт: адрес без своих ответов — 404, и типичные адреса тоже."""
    fake = install_site(monkeypatch)
    fake.routes = defaultdict(lambda: [Reply(404)])
    return fake


#: A573, исходы `read`: сжатая карта по адресу `/sitemap.xml.gz` и та же с `Content-Encoding`.
PACKED = gzip.compress(urlset(at("/1"), at("/2")), mtime=0)
A573 = {
    "Content-Type: application/x-gzip": Reply(200, PACKED, {"Content-Type": "application/x-gzip"}),
    "Content-Encoding: gzip": Reply(200, PACKED, {"Content-Encoding": "gzip"}),
}


@pytest.mark.parametrize("reply", A573.values(), ids=A573.keys())
async def test_a573_compressed_map_is_read_once(site: RobotsSite, reply: Reply) -> None:
    """A573, `read`: сжатая карта по адресу `/sitemap.xml.gz` с `Content-Type: application/x-gzip`
    и та же с `Content-Encoding: gzip` — «прочитан» один раз, записи карты, без признака сжатия:
    тело с `Content-Encoding` распаковал транспорт (проба 3)."""
    url = at("/sitemap.xml.gz")
    files, found, complete = await seen(site, [url], {"sitemap.xml.gz": reply})
    assert (files, found, complete, requested(site)) == (
        [brief("sitemap.xml.gz", "прочитан", 2)],
        True,
        True,
        [url],
    )


A575 = (
    "https://www.site.example/a",
    "http://site.example/a",
    "https://blog.site.example/x",
    "https://other.example/y",
    "ftp://site.example/z",
    "https://user@site.example/u",
    "https://site.example:8080/p",
    "https://site.example/" + "a" * 2048,
    "https://[broken/",
)


async def test_a575_one_own_page_and_drops_by_reason(site: RobotsSite) -> None:
    """A575: карта из девяти адресов — страница одна, `https://www.site.example/a` с путём `/a`;
    `http://site.example/a` — «повтор», поддомен и `other.example` — `foreign`, `ftp` — `scheme`,
    имя пользователя — `credentials`, порт 8080 — `port`, путь 2049 знаков — «2048 знаков и
    длиннее» (граница адреса записи, Ч4.1б: раньше `own` и его `too_long`), `https://[broken/` —
    `unparsed`."""
    serve(site, {"s.xml": urlset(*A575)})
    record = await read(lines(S_XML))
    assert record.pages == (Page("https://www.site.example/a", "/a"),)
    assert record.dropped == {
        "повтор": 1,
        "foreign": 2,
        "scheme": 1,
        "credentials": 1,
        "port": 1,
        "2048 знаков и длиннее": 1,
        "unparsed": 1,
    }


async def test_a576_lines_of_any_host_and_a_bad_line(site: RobotsSite) -> None:
    """A576: строки `s1`, `s2` на `cdn.example` (в нём адреса `site.example`) и `not a url` — `s1`
    и `s2` «прочитан», страницы обоих; негодная — «не прочитан: негодный адрес карты», запроса
    нет; типичные не запрошены."""
    serve(site, {"s1.xml": urlset(at("/a")), "cdn.example/s2.xml": urlset(at("/b"))})
    record = await read(lines(at("/s1.xml"), CDN, "not a url"))
    bad = ("not a url", "не прочитан: негодный адрес карты")
    assert told(record) == [("s1.xml", "прочитан"), ("s2.xml", "прочитан"), bad]
    assert [page.path for page in record.pages] == ["/a", "/b"]
    assert requested(site) == [at("/s1.xml"), CDN]


DISALLOW = "User-agent: AIGeoAuditBot\nDisallow: /sitemap.xml\n"
UNAVAILABLE = RobotsRecord(
    RobotsOutcome.UNAVAILABLE, "недоступен (4xx): robots.txt ответил 404 — ограничений нет"
)
NOT_FOUND = [(name, "нет") for name in GUESS_NAMES]
#: Запись robots.txt без строк `Sitemap`, ответы Сайта (прочие — 404); файлы записи, запросы.
A576 = {
    "404, затем индекс одной карты": (
        lines(),
        {"sitemap_index.xml": index(at("/m.xml")), "m.xml": urlset(at("/m"))},
        [("sitemap.xml", "нет"), ("sitemap_index.xml", "прочитан"), ("m.xml", "прочитан")],
        [*GUESSED, at("/m.xml")],
    ),
    "Disallow своему имени": (
        robots_file(DISALLOW),
        {},
        [("sitemap.xml", "не прочитан: robots.txt запрещает"), ("sitemap_index.xml", "нет")],
        GUESSED[1:],
    ),
    "без robots.txt": (robots_file(DISALLOW, ignore=True), {}, NOT_FOUND, GUESSED),
    "недоступен (4xx)": (UNAVAILABLE, {}, NOT_FOUND, GUESSED),
}


@pytest.mark.parametrize(("robots_txt", "routes", "files", "asked"), A576.values(), ids=A576.keys())
async def test_a576_guesses_only_where_robots_allows(
    site: RobotsSite, robots_txt: RobotsRecord, routes: Routes, files: Told, asked: list[str]
) -> None:
    """A576: без строк `Sitemap` — `/sitemap.xml` 404 — «нет», `/sitemap_index.xml` — индекс одной
    карты — «прочитан», карта индекса прочитана; `Disallow: /sitemap.xml` своему имени — «не
    прочитан: robots.txt запрещает» без запроса, `/sitemap_index.xml` запрошен; «без robots.txt» и
    robots.txt «недоступен (4xx)» — типичные запрошены."""
    serve(site, routes)
    record = await read(robots_txt)
    assert (told(record), requested(site)) == (files, asked)


async def test_a576_empty_map_is_read_and_found(site: RobotsSite) -> None:
    """A576: строка `Sitemap` на пустую карту `<urlset/>` — «прочитан», записей 0, найдена;
    типичные не запрошены."""
    serve(site, {"s.xml": f'<urlset xmlns="{NS}"/>'.encode()})
    record = await read(lines(S_XML))
    assert [(file.outcome, file.entries) for file in record.files] == [("прочитан", 0)]
    assert (record.found, requested(site)) == (True, [S_XML])


#: Ответ `s.xml`; исход, у «не прочитан» — причина целиком; код ответа в записи файла.
A577 = {
    "200": (urlset(at("/a")), "прочитан", 200),
    "404": (Reply(404), "нет", 404),
    "410": (Reply(410), "нет", 410),
    "401": (Reply(401), "закрыт", 401),
    "403": (Reply(403), "закрыт", 403),
    "429": (Reply(429), not_read("sitemap ответил 429"), 429),
    "500": (Reply(500), not_read("sitemap ответил 500"), 500),
    "503": (Reply(503), not_read("sitemap ответил 503"), 503),
    "302 без Location": (Reply(302), not_read("sitemap ответил 302 без Location"), 302),
    "304 с Location": (moved("/other", status=304), not_read("sitemap ответил 304"), 304),
    "301 на внутренний адрес": (
        moved("http://169.254.169.254/s.xml"),
        not_read("внутренний адрес 169.254.169.254 запрещён"),
        None,
    ),
    "11 перенаправлений": (moved("/r0"), not_read("перенаправлений больше 10"), None),
    "сбой соединения": (httpx.ConnectError("сбой соединения"), not_read("сбой соединения"), None),
    "сертификат": (bad_certificate(), not_read("сертификат sitemap не прошёл проверку"), None),
    "негодный адрес": (httpx.InvalidURL("адрес"), not_read("негодный адрес sitemap"), None),
    "страница HTML": (HTML, "не карта", 200),
}


@pytest.mark.parametrize(("reply", "outcome", "status"), A577.values(), ids=A577.keys())
async def test_a577_outcome_by_code_and_error_class(
    site: RobotsSite, reply: bytes | Reply | BaseException, outcome: str, status: int | None
) -> None:
    """A577: исход файла строки `Sitemap` — по коду и классу ошибки, одной попыткой: к файлу —
    один запрос, без повтора; код ответа и конечный адрес — у ответа; причина «сертификат» — у
    плохого сертификата. 11 перенаправлений — цепочка `s.xml`, `r0`…`r9`."""
    serve(site, {"s.xml": reply, **{f"r{hop}": moved(f"/r{hop + 1}") for hop in range(10)}})
    record = await read(lines(S_XML))
    file, cause = record.files[0], "сертификат" if "сертификат" in outcome else None
    assert (told(record)[0], requested(site).count(S_XML)) == (("s.xml", outcome), 1)
    assert (file.status, file.final_url, file.cause) == (status, status and S_XML, cause)


async def test_a577_broken_gzip_body_is_not_read(site: RobotsSite) -> None:
    """A577: тело `Content-Encoding: gzip` с битыми байтами — «не прочитан: сжатый ответ (gzip) не
    распаковывается: …», один запрос к файлу."""
    serve(site, {"s.xml": Reply(200, b"not gzip", {"Content-Encoding": "gzip"})})
    file = (await read(lines(S_XML))).files[0]
    head, _, cause = file.reason.partition("сжатый ответ (gzip) не распаковывается: ")
    assert (file.outcome, head, bool(cause)) == ("не прочитан", "не прочитан: ", True)
    assert requested(site).count(S_XML) == 1


async def test_bad_redirect_location_is_not_read(site: RobotsSite) -> None:
    """Без номера, сверх строк примеров: перенаправление с негодным `Location` (порт `abc`) — «не
    прочитан: негодный адрес перенаправления», к файлу один запрос, без кода и конечного адреса."""
    serve(site, {"s.xml": moved("http://site.example:abc/x")})
    record = await read(lines(S_XML))
    file = record.files[0]
    assert (told(record)[0], requested(site).count(S_XML), file.status, file.final_url) == (
        ("s.xml", not_read("негодный адрес перенаправления")),
        1,
        None,
        None,
    )


async def test_a578_each_file_is_read_once(site: RobotsSite) -> None:
    """A578: индекс `A` перечисляет карту `B`, индекс `C` и сам `A`, в `C` — карта `D`: `A`, `B`,
    `C`, `D` — по одному запросу, `A` второй раз не читается."""
    serve(site, {"a.xml": index(at("/b.xml"), at("/c.xml"), at("/a.xml"))})
    serve(site, {"c.xml": index(at("/d.xml"))})
    serve(site, {name: urlset(at(f"/{name}")) for name in ("b.xml", "d.xml")})
    await read(lines(at("/a.xml")))
    counts = Counter(requested(site))
    assert [counts[at(f"/{name}.xml")] for name in "abcd"] == [1, 1, 1, 1]


async def test_repeated_sitemap_line_is_asked_once(site: RobotsSite) -> None:
    """Без номера: две одинаковые строки `Sitemap` — строки записи как даны, к файлу один запрос,
    файл в записи один."""
    serve(site, {"s.xml": urlset(at("/a"))})
    record = await read(lines(S_XML, S_XML))
    assert (record.lines, told(record), requested(site)) == (
        (S_XML, S_XML),
        [("s.xml", "прочитан")],
        [S_XML],
    )


async def test_a578_foreign_map_is_dropped_without_a_request(site: RobotsSite) -> None:
    """A578: индекс со ссылкой на `https://other.example/x.xml` — отсев «карта чужого сайта»,
    запроса к `other.example` нет."""
    serve(site, {"i.xml": index("https://other.example/x.xml")})
    record = await read(lines(I_XML))
    assert record.dropped == {"карта чужого сайта": 1}
    assert "other.example" not in {sent.url.host for sent in site.requests}


async def test_a578_failed_file_counts_toward_the_file_limit(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A578: при `CRAWL_SITEMAP_MAX_FILES=3` индекс из пяти карт, первая отвечает 503, — индекс и
    две карты, первая — «не прочитан» и в счёте файлов, «не дочитан: файлов больше 3», не полная."""
    crawl_env(monkeypatch, SITEMAP_MAX_FILES="3")
    serve(site, {"i.xml": index(*maps(site, 5, name="m")), "m1.xml": Reply(503)})
    record = await read(lines(I_XML))
    assert told(record)[1:] == [("m1.xml", not_read("sitemap ответил 503")), ("m2.xml", "прочитан")]
    assert requested(site) == [I_XML, at("/m1.xml"), at("/m2.xml")]
    assert (record.end, record.complete) == ("не дочитан: файлов больше 3", False)


async def test_a578_index_files_interleave_by_name_family(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A578: при `CRAWL_SITEMAP_MAX_FILES=4` индекс `p-1.xml`, `p-2.xml`, `p-3.xml`, `b-1.xml`,
    `c-1.xml` — индекс, `p-1`, `b-1`, `c-1`, затем «не дочитан: файлов больше 4»."""
    crawl_env(monkeypatch, SITEMAP_MAX_FILES="4")
    files = {f"{name}.xml": urlset(at(f"/{name}")) for name in ("p-1", "p-2", "p-3", "b-1", "c-1")}
    serve(site, {"i.xml": index(*(at(f"/{name}") for name in files)), **files})
    record = await read(lines(I_XML))
    assert requested(site) == [at(f"/{name}.xml") for name in ("i", "p-1", "b-1", "c-1")]
    assert record.end == "не дочитан: файлов больше 4"


async def test_a578_url_limit_ends_reading(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A578: при `CRAWL_SITEMAP_MAX_URLS=1100` две карты по 800 адресов — страниц 1100, «не
    дочитан: адресов больше 1100»."""
    crawl_env(monkeypatch, SITEMAP_MAX_URLS="1100")
    serve(site, {f"{name}.xml": urlset(*(at(f"/{name}/{n}") for n in range(800))) for name in "ab"})
    record = await read(lines(at("/a.xml"), at("/b.xml")))
    assert (len(record.pages), record.end) == (1100, "не дочитан: адресов больше 1100")


#: Правило числа файлов карты: файл на начатые `PER_FILE` страниц, не меньше `FLOOR`; `EDGE` —
#: лимит, выше которого число файлов растёт.
FLOOR, PER_FILE = 20, 50
EDGE = FLOOR * PER_FILE
#: Пауза чтения карт в тестах — условная: короткая для порядка запросов, долгая — дольше срока.
PAUSE, LONG_PAUSE = 0.15, 0.95
#: Свои условные лимиты, не из вариантов: выше порога роста — и его число файлов; выше потолка.
GROWING, GROWING_FILES = 1234, 25
OVER = 23456
#: Потолок файлов карты по умолчанию.
CEILING = 256


@pytest.mark.parametrize(("ceiling", "top"), [("", CEILING), ("30", 30)])
def test_a578_files_follow_the_audit_limit(
    monkeypatch: pytest.MonkeyPatch, ceiling: str, top: int
) -> None:
    """A578: число файлов от лимита аудита: варианты лимита набора лежат не выше порога роста — у
    каждого нижний край; свой лимит выше порога — файл на начатые полсотни страниц; лимит выше
    потолка — потолок: без настроек — умолчание, при `CRAWL_SITEMAP_MAX_FILES=30` — 30."""
    if ceiling:
        crawl_env(monkeypatch, SITEMAP_MAX_FILES=ceiling)
    variants = params_sample.ONE.page_limits
    assert max(variants) <= EDGE, "условие набора: варианты не выше порога роста"
    assert [files_for_limit(limit) for limit in variants] == [FLOOR] * len(variants)
    assert (files_for_limit(GROWING), files_for_limit(OVER)) == (GROWING_FILES, top)


@pytest.mark.parametrize(
    ("ceiling", "limit", "want"),
    [
        ("", 1, FLOOR),
        ("", EDGE, FLOOR),
        ("", EDGE + 1, FLOOR + 1),
        ("", 2 * EDGE + 1, 2 * FLOOR + 1),
        ("5", OVER, 5),
    ],
)
def test_files_per_started_fifty_pages_under_the_ceiling(
    monkeypatch: pytest.MonkeyPatch, ceiling: str, limit: int, want: int
) -> None:
    """Без номера: файл на каждые начатые `PER_FILE` страниц, не меньше `FLOOR` — края у порога
    роста: сам порог, на страницу выше и вдвое выше на страницу; потолок ниже `FLOOR` сильнее
    нижнего края."""
    if ceiling:
        crawl_env(monkeypatch, SITEMAP_MAX_FILES=ceiling)
    assert files_for_limit(limit) == want


async def test_files_argument_wins_over_the_setting(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: число файлов аргументом сильнее настройки — при `CRAWL_SITEMAP_MAX_FILES=2` и
    `files=3` пять карт: три запроса, «не дочитан: файлов больше 3»."""
    crawl_env(monkeypatch, SITEMAP_MAX_FILES="2")
    record = await read(lines(*maps(site, 5)), files=3)
    assert (len(requested(site)), record.end) == (3, "не дочитан: файлов больше 3")


async def test_redirected_same_host_index_skips_self_and_resumes(site: RobotsSite) -> None:
    """№2837. При лимите два файла самоссылка индекса оставляет место для m.xml."""
    child = at("/m.xml")
    routes: Routes = {
        "s.xml": moved(I_XML),
        "i.xml": index(I_XML, child),
        "m.xml": urlset(at("/first"), at("/second")),
    }
    rules = lines(S_XML)
    expected = [S_XML, I_XML, child]
    serve(site, routes)
    uninterrupted = await read(rules, files=2)
    assert requested(site) == expected
    assert uninterrupted.files == (
        FileRecord(S_XML, Source.ROBOTS, Outcome.READ, "", 200, I_XML, Kind.INDEX, 2),
        FileRecord(child, Source.INDEX, Outcome.READ, "", 200, child, Kind.MAP, 2),
    )
    assert uninterrupted.pages == (
        Page(at("/first"), "/first"),
        Page(at("/second"), "/second"),
    )
    assert uninterrupted.complete and not uninterrupted.interrupted
    assert (uninterrupted.end, uninterrupted.dropped) == ("", {})

    site.requests.clear()
    serve(site, routes)
    history: list[dict[str, Any]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == len(history) + 1
        history.append(json.loads(json.dumps(result)))

    stopped = await read(rules, files=2, halt=lambda: bool(history), checkpoint=save)
    assert (stopped.interrupted, stopped.end) == (True, HALTED)
    assert requested(site) == [S_XML, I_XML]
    assert stopped.files == uninterrupted.files[:1]
    assert stopped.pages == ()
    [first] = history
    assert (first["requests"], first["files_left"], first["over"]) == (1, 1, False)
    assert json.loads(first["queue"]) == [[child, Source.INDEX]]
    assert json.loads(first["seen"]) == sorted([S_XML, child])
    assert json.loads(first["pages"]) == []

    resumed = await read(rules, files=2, history=tuple(history), checkpoint=save)
    assert requested(site) == expected
    assert resumed == uninterrupted
    assert len(history) == 2
    second = history[1]
    assert (second["requests"], second["files_left"], second["over"]) == (2, 0, False)
    assert json.loads(second["queue"]) == []
    assert second["urls_left"] == config.crawl.sitemap_max_urls - 2


async def test_resume_after_second_file_preserves_order_and_limits(site: RobotsSite) -> None:
    """Индекс и первая карта уже записаны. Продолжение читает только остаток очереди."""
    urls = maps(site, 4)
    routes = {
        "i.xml": index(*urls),
        "s1.xml": urlset(at("/first"), at("/shared")),
        "s2.xml": urlset(at("/shared"), at("/second")),
        "s3.xml": urlset(at("/third")),
    }
    serve(site, routes)
    rules = lines(I_XML)
    uninterrupted = await read(rules, files=4, seconds=10.0)
    expected = [I_XML, *urls[:3]]
    assert requested(site) == expected
    assert uninterrupted.end == "не дочитан: файлов больше 4"
    site.requests.clear()
    serve(site, routes)
    history: list[dict[str, Any]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == len(history) + 1
        history.append(json.loads(json.dumps(result)))

    stopped = await read(
        rules,
        files=4,
        seconds=10.0,
        halt=lambda: len(site.requests) == 2,
        checkpoint=save,
    )
    assert (stopped.interrupted, stopped.end) == (True, HALTED)
    assert requested(site) == expected[:2]
    assert len(history) == 2
    first, second = history
    assert (first["files_left"], second["files_left"]) == (3, 2)
    assert second["urls_left"] == config.crawl.sitemap_max_urls - 2
    assert 0 < second["seconds_left"] <= first["seconds_left"] <= 10.0
    assert json.loads(second["queue"]) == [[url, Source.INDEX] for url in urls[1:3]]
    resumed = await read(rules, files=9, seconds=20.0, history=tuple(history), checkpoint=save)
    assert requested(site) == expected
    assert resumed == uninterrupted
    assert [page.path for page in resumed.pages] == ["/first", "/shared", "/second", "/third"]
    assert resumed.dropped == {REPEAT: 1}
    assert len(history) == 4
    assert history[-1]["files_left"] == 0
    assert history[-1]["seconds_left"] <= second["seconds_left"]


async def test_resume_keeps_guesses_and_expired_budget(site: RobotsSite) -> None:
    """После 404 у первого типичного адреса остаток времени не обновляется."""
    history: list[dict[str, object]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == 1
        history.append(result)

    stopped = await read(halt=lambda: bool(site.requests), checkpoint=save, seconds=5.0)
    assert stopped.interrupted
    assert requested(site) == GUESSED[:1]
    assert history[0]["guesses"] == 1
    expired = await read(history=[history[0] | {"seconds_left": 0.0}], seconds=10.0)
    assert expired.end == "не дочитан: дольше 5 с"
    assert requested(site) == GUESSED[:1]
    resumed = await read(history=history)
    assert requested(site) == GUESSED
    assert told(resumed) == NOT_FOUND


async def test_resume_retains_url_limit_and_rejects_broken_history(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Смена настройки не добавляет адресов, разрыв последовательности исключает запрос."""
    crawl_env(monkeypatch, SITEMAP_MAX_URLS="1100")
    serve(site, {f"{n}.xml": urlset(*(at(f"/{n}/{i}") for i in range(600))) for n in "abc"})
    rules = lines(*(at(f"/{n}.xml") for n in "abc"))
    history: list[dict[str, object]] = []

    async def save(number: int, result: dict[str, object]) -> None:
        assert number == 1
        history.append(result)

    stopped = await read(rules, checkpoint=save, halt=lambda: bool(site.requests))
    assert stopped.interrupted and len(stopped.pages) == 600
    assert history[0]["urls_left"] == 500
    crawl_env(monkeypatch, SITEMAP_MAX_URLS="2000")
    with pytest.raises(ValueError):
        await read(rules, history=[history[0] | {"requests": 2}])
    assert requested(site) == [at("/a.xml")]
    resumed = await read(rules, history=history)
    assert (len(resumed.pages), resumed.end) == (1100, "не дочитан: адресов больше 1100")
    assert requested(site) == [at("/a.xml"), at("/b.xml")]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("files_left", -1, id="negative-files"),
        pytest.param("urls_left", True, id="boolean-url-limit"),
        pytest.param("end", None, id="missing-end-text"),
        pytest.param("over", 1, id="invalid-flag"),
        pytest.param("files", "{}", id="files-not-list"),
        pytest.param("files", "[]", id="missing-file"),
        pytest.param("files", "[null]", id="null-file"),
        pytest.param("files", "[{}]", id="incomplete-file"),
        pytest.param("pages", json.dumps(["a/b"]), id="string-page"),
        pytest.param("pages", json.dumps([[START, "/"]]), id="short-page"),
        pytest.param("pages", json.dumps([[START, "/", 1]]), id="numeric-lastmod"),
        pytest.param("queue", json.dumps([[I_XML]]), id="short-queue-item"),
        pytest.param("queue", json.dumps([[S_XML, Source.ROBOTS]]), id="replay-request"),
        pytest.param("seen", json.dumps([S_XML, I_XML, I_XML]), id="duplicate-seen"),
        pytest.param("seen", json.dumps([GONE, I_XML]), id="replaced-request"),
        pytest.param("pages", json.dumps([[START, "relative", None]]), id="relative-path"),
        pytest.param("pages", json.dumps([[START, "/", None]] * 2), id="duplicate-path"),
        pytest.param("queue", json.dumps([["invalid", Source.INDEX]]), id="invalid-url"),
        pytest.param("queue", json.dumps([[I_XML, Source.INDEX]] * 2), id="duplicate-queue"),
        pytest.param("seen", "[]", id="missing-seen"),
        pytest.param("dropped", [], id="invalid-drops"),
        pytest.param("seconds_left", -1.0, id="negative-time"),
        pytest.param("seconds_left", 11.0, id="excess-time"),
        pytest.param("seconds", True, id="boolean-time"),
        pytest.param("seconds", float("inf"), id="infinite-time"),
    ],
)
async def test_corrupt_sitemap_checkpoint_stops_before_request(
    site: RobotsSite, field: str, value: object
) -> None:
    """Испорчено одно поле настоящей записи. Второй файл запрашивать нельзя."""
    history: list[dict[str, object]] = []

    async def keep(number: int, result: dict[str, object]) -> None:
        assert number == 1
        history.append(result)

    rules = lines(S_XML, I_XML)
    serve(site, {"s.xml": urlset(at("/a")), "i.xml": urlset(at("/b"))})
    stopped = await read(rules, checkpoint=keep, halt=lambda: bool(history), seconds=10.0)
    assert stopped.interrupted
    assert stopped.pages == (Page(at("/a"), "/a"),)
    [saved] = history
    with pytest.raises(ValueError) as caught:
        await read(rules, history=[saved | {field: value}])
    assert type(caught.value).__name__ == "InvalidSitemapStateError"
    assert requested(site) == [S_XML]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("url", None),
        ("source", 1),
        ("outcome", []),
        ("reason", False),
        ("status", True),
        ("final_url", 1),
        ("kind", {}),
        ("entries", -1),
        ("with_lastmod", False),
        ("signs", "ошибка"),
        ("signs", [None]),
        ("truncated", 0),
        ("cause", []),
        ("unknown", None),
    ],
)
async def test_invalid_file_fields_prevent_resume(
    site: RobotsSite, field: str, value: object
) -> None:
    """№2910. Повреждение поля файла отклоняется до второго запроса."""
    history: list[dict[str, object]] = []

    async def keep(number: int, result: dict[str, object]) -> None:
        assert number == 1
        history.append(result)

    rules = lines(S_XML, I_XML)
    serve(site, {"s.xml": urlset(at("/a")), "i.xml": urlset(at("/b"))})
    stopped = await read(rules, checkpoint=keep, halt=lambda: bool(history))
    assert stopped.interrupted
    [saved] = history
    raw = saved["files"]
    assert isinstance(raw, str)
    [file] = json.loads(raw)
    file[field] = value
    damaged = saved | {"files": json.dumps([file])}
    with pytest.raises(InvalidSitemapStateError):
        await read(rules, history=[damaged])
    assert requested(site) == [S_XML]


async def test_repeated_request_in_two_checkpoints_prevents_resume(site: RobotsSite) -> None:
    """№2910. Две фиксации одного адреса исключают запрос следующей карты."""
    urls = maps(site, 3)
    rules = lines(*urls)
    history: list[dict[str, object]] = []

    async def keep(number: int, result: dict[str, object]) -> None:
        assert number == len(history) + 1
        history.append(result)

    stopped = await read(rules, checkpoint=keep, halt=lambda: len(history) == 2)
    assert stopped.interrupted
    assert requested(site) == urls[:2]
    first, second = history
    raw = second["files"]
    assert isinstance(raw, str)
    [file] = json.loads(raw)
    assert file["url"] == urls[1]
    file["url"] = urls[0]
    damaged = second | {"files": json.dumps([file])}
    with pytest.raises(InvalidSitemapStateError):
        await read(rules, history=(first, damaged), checkpoint=keep)
    assert requested(site) == urls[:2]
    assert len(history) == 2


async def test_restored_pages_must_fit_memory_budget(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сохранённые страницы учитываются в бюджете памяти до следующего запроса."""
    history: list[dict[str, object]] = []

    async def capture(number: int, result: dict[str, object]) -> None:
        history.append(result)
        assert number == len(history)

    rules = lines(S_XML, GONE)
    serve(site, {"s.xml": urlset(at("/kept"))})
    stopped = await read(rules, checkpoint=capture, halt=lambda: bool(history))
    assert stopped.interrupted and len(stopped.pages) == 1
    monkeypatch.setattr("ai_geo_audit.crawl.sitemap_state.PAGES_MIB", 0)
    with pytest.raises(ValueError) as caught:
        await read(rules, history=history)
    assert type(caught.value).__name__ == "InvalidSitemapStateError"
    assert requested(site) == [S_XML]


async def test_checkpoint_removes_transport_detail_and_restores_invalid_line(
    site: RobotsSite,
) -> None:
    """Ошибка транспорта очищена, негодная строка остаётся на своём месте без запроса."""
    marker = "synthetic-transport-detail-2794"
    serve(site, {"s.xml": httpx.ConnectError(marker), "i.xml": urlset(at("/kept"))})
    rules = lines(S_XML, "not a url", I_XML)
    history: list[dict[str, object]] = []

    async def capture(number: int, result: dict[str, object]) -> None:
        assert number == 1
        history.append(json.loads(json.dumps(result)))

    stopped = await read(rules, checkpoint=capture, halt=lambda: bool(history))
    assert stopped.interrupted
    assert marker in stopped.files[0].reason
    assert marker not in json.dumps(history)
    assert requested(site) == [S_XML]
    resumed = await read(rules, history=history)
    assert requested(site) == [S_XML, I_XML]
    assert told(resumed) == [
        ("s.xml", "не прочитан"),
        ("not a url", not_read("негодный адрес карты")),
        ("i.xml", "прочитан"),
    ]
    assert resumed.files[0].outcome is Outcome.NOT_READ
    assert resumed.pages == (Page(at("/kept"), "/kept"),)
    assert resumed.found and not resumed.complete


async def test_a579_halt_after_the_first_file_keeps_what_was_read(site: RobotsSite) -> None:
    """A579: три карты по строкам `Sitemap`, «просят ли кончить» — «да» после первого файла:
    второй не запрошен, «прервано: просили остановиться», отметка «прервано», страницы первого — в
    записи."""
    urls = maps(site, 3)
    record = await read(lines(*urls), halt=lambda: len(site.requests) >= 1)
    assert (requested(site), [page.path for page in record.pages]) == (urls[:1], ["/1"])
    assert (record.end, record.interrupted) == ("прервано: просили остановиться", True)


@pytest.mark.parametrize(
    ("delay", "first"), [(0.3, [("s1.xml", "прочитан")]), (2.0, [])], ids=["0,3 с", "2 с"]
)
async def test_a579_deadline_cuts_the_file_and_ends_reading(
    site: RobotsSite, delay: float, first: Told
) -> None:
    """A579: три карты по строкам `Sitemap`, срок чтения 0,5 с аргументом. Каждый файл отвечает
    через 0,3 с — первый «прочитан», второй — «не прочитан: время чтения карт вышло», третий не
    запрошен; файл отвечает через 2 с — «не прочитан: время чтения карт вышло». Чтение — «не
    дочитан: дольше 0,5 с», не раньше 0,5 и не позже 1,5 с."""
    urls = maps(site, 3, delay=delay)
    started = time.monotonic()
    record = await read(lines(*urls), seconds=0.5)
    elapsed = time.monotonic() - started
    cut = (f"s{len(first) + 1}.xml", not_read("время чтения карт вышло"))
    assert (told(record), requested(site)) == ([*first, cut], urls[: len(first) + 1])
    assert (record.end, 0.5 <= elapsed <= 1.5) == ("не дочитан: дольше 0,5 с", True)


async def test_a579_pause_between_requests_but_not_before_the_first(site: RobotsSite) -> None:
    """A579: три карты по строкам `Sitemap`, пауза 0,15 с — запросов три, между ними не меньше
    паузы, перед первым паузы нет."""
    urls = maps(site, 3)
    started = time.monotonic()
    await read(lines(*urls), pause=PAUSE)
    first, second, third = site.times
    gaps = (first - started < PAUSE, second - first >= PAUSE, third - second >= PAUSE)
    assert gaps == (True,) * 3


async def test_pause_ends_at_the_deadline(site: RobotsSite) -> None:
    """Без номера: пауза не дольше остатка срока — две карты по строкам `Sitemap`, срок 0,3 с,
    пауза дольше срока: запрос один, второго файла в записи нет, конец чтения — «не дочитан:
    дольше 0,3 с» — не раньше 0,3 с и раньше 0,9 с."""
    urls = maps(site, 2)
    started = time.monotonic()
    record = await read(lines(*urls), seconds=0.3, pause=LONG_PAUSE)
    elapsed = time.monotonic() - started
    assert (requested(site), told(record), record.end) == (
        urls[:1],
        [("s1.xml", "прочитан")],
        "не дочитан: дольше 0,3 с",
    )
    assert 0.3 <= elapsed < 0.9


async def test_halt_during_the_pause_ends_before_the_request(site: RobotsSite) -> None:
    """Без номера: «просят ли кончить» спрашивается и после паузы, перед самим запросом — две карты
    по строкам `Sitemap`, пауза долгая, «да» через 0,3 с после первого запроса: запрос один,
    страница первой карты в записи, «прервано: просили остановиться», отметка «прервано»."""
    urls = maps(site, 2)

    def halt() -> bool:
        return bool(site.times) and time.monotonic() - site.times[0] >= 0.3

    record = await read(lines(*urls), pause=LONG_PAUSE, halt=halt)
    assert (requested(site), [page.path for page in record.pages]) == (urls[:1], ["/1"])
    assert (record.end, record.interrupted) == (HALTED, True)


DATED = (
    f'<urlset xmlns="{NS}">'
    "<url><loc>https://site.example/a</loc><lastmod>2026-11-30</lastmod></url>"
    "<url><loc>https://site.example/b</loc><lastmod>2026-12-01</lastmod></url>"
    "<url><loc>https://site.example/c</loc></url></urlset>"
)


async def test_a580_record_keeps_lines_files_and_pages(site: RobotsSite) -> None:
    """A580: строки `Sitemap` на `s.xml` (карта из трёх записей, у двух — `lastmod`) и на
    `gone.xml` (404) — строки как даны; два файла из robots.txt — «прочитан» и «нет», коды 200 и
    404, вид «карта», записей 3, с `lastmod` 2; страницы — адрес, путь, `lastmod`; найдена и
    полная: «нет» полноте не мешает."""
    serve(site, {"s.xml": DATED.encode(), "gone.xml": Reply(404)})
    record = await read(lines(S_XML, GONE))
    assert record.lines == (S_XML, GONE)
    assert record.files == (
        FileRecord(S_XML, Source.ROBOTS, Outcome.READ, "", 200, S_XML, Kind.MAP, 3, 2),
        FileRecord(GONE, Source.ROBOTS, Outcome.ABSENT, "", 404, GONE),
    )
    assert record.pages == (
        Page(at("/a"), "/a", "2026-11-30"),
        Page(at("/b"), "/b", "2026-12-01"),
        Page(at("/c"), "/c"),
    )
    assert (record.found, record.complete) == (True, True)


TWO = index(at("/m1.xml"), at("/m2.xml"))
ONE_PAGE = urlset(at("/1"))
INDEX_READ = [brief("i.xml", "прочитан", 2), brief("m1.xml", "прочитан", 1)]
GONE_FILE = brief("gone.xml", "нет")
MAPPED = brief("sitemap_index.xml", "прочитан", 1)
CUT = DATED.replace("</urlset>", "<!--" + "x" * 600 * 1024 + "--></urlset>").encode()
BARE = DATED.replace("/b<", "/b?x=1&y=2<").encode()
#: Признаки разбора сжатого тела — текст до двоеточия.
BROKEN_GZIP, JUNK_AFTER = "сжатый файл (gzip) не распаковывается", "после сжатых данных — не gzip"
#: Строки `Sitemap`, ответы Сайта (прочие — 404); файлы коротко, найдена, полная.
A580 = {
    "обрезан": (
        [S_XML, GONE],
        {"s.xml": CUT, "gone.xml": Reply(404)},
        ([brief("s.xml", "прочитан", 3, cut=True), GONE_FILE], True, False),
    ),
    "голый &": (
        [S_XML, GONE],
        {"s.xml": BARE, "gone.xml": Reply(404)},
        ([brief("s.xml", "прочитан", 3, "XML не разобран"), GONE_FILE], True, False),
    ),
    "битый gzip у карты индекса": (
        [I_XML],
        {"i.xml": TWO, "m1.xml": ONE_PAGE, "m2.xml": b"\x1f\x8b" + bytes(range(3, 60))},
        ([*INDEX_READ, brief("m2.xml", "не карта", 0, BROKEN_GZIP)], True, False),
    ),
    "не карта у типичного адреса": (
        [],
        {"sitemap.xml": HTML, "sitemap_index.xml": ONE_PAGE},
        ([brief("sitemap.xml", "не карта"), MAPPED], True, True),
    ),
}


@pytest.mark.parametrize(("urls", "routes", "want"), A580.values(), ids=A580.keys())
async def test_a580_complete_only_without_losses(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch, urls: list[str], routes: Routes, want: Seen
) -> None:
    """A580, потолок ответа 512 КиБ: то же, где `s.xml` обрезан `guard_truncated`, — «обрезан», не
    полная; где в `s.xml` голый `&` — признак «XML не разобран», записи — поиском, не полная;
    индекс из двух карт, вторая — сигнатура `1f 8b` и мусор, — первая «прочитан», вторая «не
    карта» с признаком «сжатый файл (gzip) не распаковывается: …», найдена, не полная; без строк
    `Sitemap`: `/sitemap.xml` — страница HTML («не карта»), `/sitemap_index.xml` — карта, —
    полная."""
    crawl_env(monkeypatch, MAX_RESPONSE_BYTES="524288")
    assert await seen(site, urls, routes) == want


#: A576, пара 4: строки `Sitemap`, ответы Сайта (прочие — 404); файлы коротко, найдена, полная.
A576_FALLBACK = {
    "мёртвая строка Sitemap": (
        [S_XML],
        {"s.xml": Reply(404), "sitemap.xml": ONE_PAGE},
        ([brief("s.xml", "нет"), brief("sitemap.xml", "прочитан", 1)], True, True),
    ),
    "503 у /sitemap.xml": (
        [],
        {"sitemap.xml": Reply(503), "sitemap_index.xml": ONE_PAGE},
        ([brief("sitemap.xml", not_read("sitemap ответил 503")), MAPPED], True, False),
    ),
}


@pytest.mark.parametrize(
    ("urls", "routes", "want"), A576_FALLBACK.values(), ids=A576_FALLBACK.keys()
)
async def test_a576_dead_line_and_failed_guess(
    site: RobotsSite, urls: list[str], routes: Routes, want: Seen
) -> None:
    """A576: одна строка `Sitemap: https://site.example/s.xml` (404), на `/sitemap.xml` — карта:
    `s.xml` «нет», `/sitemap.xml` «прочитан», найдена, полная; без строк — `/sitemap.xml` 503, на
    `/sitemap_index.xml` — карта: `/sitemap.xml` «не прочитан» с причиной словами,
    `/sitemap_index.xml` «прочитан», найдена, не полная — сбой типичного адреса полноту гасит."""
    assert await seen(site, urls, routes) == want


async def test_guess_after_a_line_without_a_map(site: RobotsSite) -> None:
    """Без номера: источник файла — robots.txt, типичный адрес, индекс: строка `Sitemap` отвечает
    404, на `/sitemap.xml` — индекс одной карты."""
    serve(site, {"s.xml": Reply(404), "sitemap.xml": index(at("/m.xml"))})
    serve(site, {"m.xml": urlset(at("/m"))})
    record = await read(lines(S_XML))
    assert [(file.url, file.source, file.outcome) for file in record.files] == [
        (S_XML, "robots.txt", "нет"),
        (at("/sitemap.xml"), "типичный адрес", "прочитан"),
        (at("/m.xml"), "индекс", "прочитан"),
    ]


async def test_guess_already_asked_by_a_line_is_skipped(site: RobotsSite) -> None:
    """Без номера: типичный адрес, уже запрошенный строкой `Sitemap`, — мимо: строка на
    `/sitemap.xml` (404) при `Disallow: /sitemap.xml` своему имени — к нему один запрос, записи
    «robots.txt запрещает» нет, `/sitemap_index.xml` запрошен."""
    record = await read(robots_file(f"Sitemap: {GUESSED[0]}\n{DISALLOW}"))
    assert (told(record), requested(site)) == (NOT_FOUND, GUESSED)


#: Строки `Sitemap`, ответы Сайта (прочие — 404); файлы коротко, найдена, полная.
COMPLETE = {
    "сбой у обоих типичных": (
        [],
        {name: httpx.ConnectError("сбой соединения") for name in GUESS_NAMES},
        ([brief(name, not_read("сбой соединения")) for name in GUESS_NAMES], False, False),
    ),
    "404 у обоих типичных": ([], {}, ([brief(name, "нет") for name in GUESS_NAMES], False, False)),
    "закрыт у карты индекса": (
        [I_XML],
        {"i.xml": TWO, "m1.xml": ONE_PAGE, "m2.xml": Reply(403)},
        ([*INDEX_READ, brief("m2.xml", "закрыт")], True, False),
    ),
    "закрыт у типичного адреса, затем карта": (
        [],
        {"sitemap.xml": Reply(403), "sitemap_index.xml": ONE_PAGE},
        ([brief("sitemap.xml", "закрыт"), MAPPED], True, True),
    ),
    "не карта у карты индекса": (
        [I_XML],
        {"i.xml": TWO, "m1.xml": ONE_PAGE, "m2.xml": HTML},
        ([*INDEX_READ, brief("m2.xml", "не карта")], True, False),
    ),
    "закрыт у строки Sitemap, затем карта": (
        [S_XML, at("/b.xml")],
        {"s.xml": Reply(403), "b.xml": ONE_PAGE},
        ([brief("s.xml", "закрыт"), brief("b.xml", "прочитан", 1)], True, False),
    ),
    "не карта у строки Sitemap, затем карта": (
        [S_XML, at("/b.xml")],
        {"s.xml": HTML, "b.xml": ONE_PAGE},
        ([brief("s.xml", "не карта"), brief("b.xml", "прочитан", 1)], True, False),
    ),
    "остаток после сжатых данных у карты индекса": (
        [I_XML],
        {"i.xml": TWO, "m1.xml": ONE_PAGE, "m2.xml": gzip.compress(ONE_PAGE, mtime=0) + b"junk"},
        ([*INDEX_READ, brief("m2.xml", "прочитан", 1, JUNK_AFTER)], True, False),
    ),
    "битое сжатие у типичного адреса, затем карта": (
        [],
        {"sitemap.xml": b"\x1f\x8b" + bytes(range(3, 60)), "sitemap_index.xml": ONE_PAGE},
        ([brief("sitemap.xml", "не карта", 0, BROKEN_GZIP), MAPPED], True, False),
    ),
}


@pytest.mark.parametrize(("urls", "routes", "want"), COMPLETE.values(), ids=COMPLETE.keys())
async def test_found_and_complete_by_file_outcomes(
    site: RobotsSite, urls: list[str], routes: Routes, want: Seen
) -> None:
    """Без номера: «найдена» и «полная» по исходам файлов: сбой и 404 у обоих типичных — не
    найдена; «закрыт» у карты индекса — не полная, у
    типичного адреса — полная; остаток после сжатых данных у карты индекса — «прочитан» с
    признаком, не полная; «не карта» без признака у карты индекса, «закрыт» и «не карта» у строки
    `Sitemap` — не полная (решения ведущей 2026-12-08); битое сжатие у типичного адреса — «не
    карта» с признаком, не полная: признак сбоя сжатия гасит полноту у файла любого источника
    (правка 1)."""
    assert await seen(site, urls, routes) == want


async def test_repeats_stay_out_of_the_url_limit(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: две карты с одними и теми же 800 адресами при `CRAWL_SITEMAP_MAX_URLS=1100` —
    страниц 800, отсев «повтор» 800, чтение пределом не кончено, полная: предел считает свои
    страницы после отсева."""
    crawl_env(monkeypatch, SITEMAP_MAX_URLS="1100")
    same = urlset(*(at(f"/{n}") for n in range(800)))
    serve(site, {"a.xml": same, "b.xml": same})
    record = await read(lines(at("/a.xml"), at("/b.xml")))
    assert (len(record.pages), record.dropped) == (800, {REPEAT: 800})
    assert (record.end, record.complete) == ("", True)


CHAIN = {f"i{n}.xml": index(at(f"/i{n + 1}.xml")) for n in range(9)}
FIFTY = {"i0.xml": index(*(at(f"/m{n}.xml") for n in range(1, 51)))}
#: `CRAWL_SITEMAP_MAX_FILES`, тела файлов (прочие — 404), запрошенные файлы по порядку.
LIMITS = {
    "цепочка индексов без конца": (3, CHAIN, ["i0", "i1", "i2"]),
    "индекс из 50 карт, все 404": (5, FIFTY, ["i0", "m1", "m2", "m3", "m4"]),
}


@pytest.mark.parametrize(("limit", "routes", "names"), LIMITS.values(), ids=LIMITS.keys())
async def test_file_limit_counts_every_attempt(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch, limit: int, routes: Routes, names: list[str]
) -> None:
    """Без номера: предел файлов кончает чтение ровно на N запросах — и цепочку индексов, где
    каждый перечисляет новый, и индекс, чьи карты отвечают 404: «не дочитан: файлов больше N»."""
    crawl_env(monkeypatch, SITEMAP_MAX_FILES=str(limit))
    serve(site, routes)
    record = await read(lines(at("/i0.xml")))
    asked = [at(f"/{name}.xml") for name in names]
    assert (requested(site), record.end) == (asked, f"не дочитан: файлов больше {limit}")


#: После скольких запросов «просят ли кончить» отвечает «да», срок чтения; запросов, файлов
#: записи, страниц, причина конца чтения, «прервано», найдена, полная.
STOPS = {
    "без остановки": (None, None, (28, 28, 27, "", False, True, True)),
    "просят после трёх запросов": (3, None, (3, 3, 2, HALTED, True, True, False)),
    "просят до первого запроса": (0, None, (0, 0, 0, HALTED, True, False, False)),
    "срок 0": (None, 0, (0, 0, 0, "не дочитан: дольше 0 с", False, False, False)),
    "срок 0 и просят": (0, 0, (0, 0, 0, HALTED, True, False, False)),
}


@pytest.mark.parametrize(("after", "seconds", "want"), STOPS.values(), ids=STOPS.keys())
async def test_halt_and_deadline_end_reading(
    site: RobotsSite,
    monkeypatch: pytest.MonkeyPatch,
    after: int | None,
    seconds: float | None,
    want: tuple[int, int, int, str, bool, bool, bool],
) -> None:
    """Без номера: индекс из 27 карт по странице, предел файлов 33. Без остановки читается весь,
    полная; «просят ли кончить» после трёх запросов — индекс и две карты, прочитанное остаётся,
    не полная; «да» до первого запроса и срок 0 — ни одного запроса и ни одного файла в записи
    (срок спрошен до запроса), не найдена; «да» при вышедшем сроке — причина конца «прервано»."""
    crawl_env(monkeypatch, SITEMAP_MAX_FILES="33")
    serve(site, {"i.xml": index(*maps(site, 27, name="m"))})
    halt = None if after is None else lambda: len(site.requests) >= after
    record = await read(lines(I_XML), halt=halt, seconds=seconds)
    counts = (len(site.requests), len(record.files), len(record.pages))
    assert (*counts, record.end, record.interrupted, record.found, record.complete) == want


async def test_name_ending_in_the_domain_is_foreign(site: RobotsSite) -> None:
    """Без номера: `notsite.example` кончается на `site.example`, но чужой: страница
    `https://notsite.example/a` — отсев `foreign`, файл индекса `https://notsite.example/x.xml` —
    «карта чужого сайта», запроса к `notsite.example` нет; отсев полноте не мешает."""
    serve(site, {"i.xml": index("https://notsite.example/x.xml", at("/m.xml"))})
    serve(site, {"m.xml": urlset("https://notsite.example/a", at("/a"))})
    record = await read(lines(I_XML))
    assert (record.dropped, record.complete) == ({FOREIGN_MAP: 1, "foreign": 1}, True)
    assert {sent.url.host for sent in site.requests} == {"site.example"}
