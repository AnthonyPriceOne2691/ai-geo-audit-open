"""Карты, что занимают больше памяти, чем весят (Ч4.1б, К12 и К15): тела шагов перенаправления и
прочитанных файлов не копятся (A1522–A1524); длинный адрес пространства имён, длинный тег, сотни
тысяч имён и объявления атрибутов в DTD — не выше четырёх потолков (A1525–A1528). Память — пик
`tracemalloc`: память expat он видит, её выделяет Python. Тело Сайта — кусками, как из сети.

Сверх примеров — без номера: края границ разметки, имени и бесплатной доли имён; комментарий и
инструкция длиннее 64 КиБ — не стоп, в UTF-8 с меткой и в UTF-16; пространства имён — объявление
поверх прежнего, возврат после тега, приставка `xml`, атрибут с приставкой без объявления."""

from __future__ import annotations

import gc
import gzip
import itertools
import string
import tracemalloc
from collections.abc import Iterator
from xml.parsers import expat

import httpx
import pytest
from hang_guard import body_watched
from robots_fakes import Reply, RobotsSite, crawl_env
from test_crawl_sitemap_memory import (  # noqa: F401 -- фикстуры подключаются по именам
    C,
    Fresh,
    parsed_with_peak,
    site,
    watched,
)
from test_crawl_sitemap_read import NS, at, index, lines, read, requested, serve, urlset

from ai_geo_audit.crawl import sitemap_names, sitemap_parse
from ai_geo_audit.crawl.sitemap_feed import FEED, feed
from ai_geo_audit.crawl.sitemap_names import NAMES_FREE, UNBOUND, Names
from ai_geo_audit.crawl.sitemap_parse import Drop, Entry, Kind, SitemapFile, parse
from ai_geo_audit.crawl.sitemap_record import Outcome, SitemapRecord

KIB, MIB = 1024, 1024 * 1024
LONG_TOKEN = "XML не разобран: разметка длиннее 64 КиБ"
LONG_NAME = "XML не разобран: имя элемента длиннее 2048 знаков"
ATTRIBUTES = "объявление атрибутов в DTD — не читается"
HEAD, TAIL = f'<urlset xmlns="{NS}">', "</urlset>"
AFTER = f"<url><loc>{at('/after')}</loc></url>"
MOVED = {"Content-Type": "text/html"}
PAGE = (
    "<!DOCTYPE html><html><body>" + "<p>страница переехала</p>" * 8000 + "</body></html>"
).encode()


@pytest.fixture
def no_collector() -> Iterator[None]:
    """Сборщик циклов выключен: отпущено только то, что никто не держит."""
    gc.collect()
    gc.disable()
    yield
    gc.enable()


async def peak_of_reading(url: str) -> tuple[SitemapRecord, int]:
    """Чтение карт со строки robots.txt и его пик `tracemalloc`."""
    tracemalloc.start()
    try:
        record = await read(lines(url))
        return record, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def chain(fake: RobotsSite, name: str, steps: int, reply: Reply) -> str:
    """Карта `name` за `steps` перенаправлениями с телом ответа `reply` → адрес первого шага."""
    for step in range(steps):
        moved = {**reply.headers, "Location": at(f"/{name}{step + 1}.xml")}
        fake.serve(f"site.example/{name}{step}.xml", Reply(301, reply.body, moved))
    serve(fake, {f"{name}{steps}.xml": urlset(at(f"/{name}"))})
    first: str = at(f"/{name}0.xml")
    return first


@body_watched
async def test_a1522_bodies_of_redirect_steps_are_not_kept(
    site: RobotsSite,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1522: карта за десятью перенаправлениями, тело каждого — сжатые 10 МиБ: карта прочитана, пик
    чтения — ниже 4 МиБ: тела шагов — не больше 64 КиБ каждое."""
    monkeypatch.setattr(httpx, "ByteStream", Fresh)
    bomb = Reply(301, gzip.compress(bytes(10 * MIB - 100)), {"Content-Encoding": "gzip"})
    record, peak = await peak_of_reading(chain(site, "r", 10, bomb))
    assert (record.files[0].outcome, len(record.pages)) == (Outcome.READ, 1)
    assert peak < 4 * MIB, round(peak / MIB, 1)


REDIRECT_BODIES = {
    "несжатое": Reply(301, b"x" * (3 * MIB)),
    "страница HTML": Reply(301, PAGE, MOVED),
    "gzip": Reply(301, gzip.compress(PAGE), {**MOVED, "Content-Encoding": "gzip"}),
}


@pytest.mark.parametrize("reply", REDIRECT_BODIES.values(), ids=REDIRECT_BODIES.keys())
async def test_a1523_map_after_a_long_redirect_body_is_whole(
    site: RobotsSite,  # noqa: F811
    reply: Reply,
) -> None:
    """A1523: перенаправление с телом больше 64 КиБ — карта за ним прочитана целиком: «прочитан»,
    признаков и «обрезан» нет, запросов — два."""
    assert len(PAGE) > 64 * KIB
    record = await read(lines(chain(site, "r", 1, reply)))
    file = record.files[0]
    assert (file.outcome, file.signs, file.truncated) == (Outcome.READ, (), False)
    assert [page.url for page in record.pages] == [at("/r")]
    assert requested(site)[:2] == [at("/r0.xml"), at("/r1.xml")]


def big_map(size: int) -> bytes:
    """Карта из чужих страниц: записи разбора есть, страниц аудита нет."""
    one = f"<url><loc>https://other.example/{'a' * 1900}</loc></url>"
    return (HEAD + one * (size // len(one)) + TAIL).encode()


FILES = {
    "не карта": b"<html><p>" + b"t" * (MIB - 64) + b"</p></html>",
    "комментарии": (HEAD + f"<!--{'c' * 60_000}-->" * 17 + AFTER + TAIL).encode(),
    "карты с записями": big_map(MIB - 400),
}


@pytest.mark.usefixtures("no_collector")
@pytest.mark.parametrize("body", FILES.values(), ids=FILES.keys())
@body_watched
async def test_a1524_bodies_of_read_files_are_let_go(
    site: RobotsSite,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    body: bytes,
) -> None:
    """A1524: двенадцать файлов индекса у потолка 1 МиБ подряд, сборщик циклов выключен, — пик
    чтения не выше четырёх потолков: разом живо одно тело со своим разбором."""
    crawl_env(monkeypatch, MAX_RESPONSE_BYTES=str(MIB))
    monkeypatch.setattr(httpx, "ByteStream", Fresh)
    names = [f"f{letter}.xml" for letter in "abcdefghijkl"]
    serve(site, {"i.xml": index(*(at(f"/{name}") for name in names)), **dict.fromkeys(names, body)})
    record, peak = await peak_of_reading(at("/i.xml"))
    assert [file.status for file in record.files[:13]] == [200] * 13
    assert peak <= 4 * MIB, round(peak / MIB, 1)


@pytest.mark.usefixtures("no_collector")
@body_watched
async def test_a1524_redirect_steps_of_read_files_are_let_go(
    site: RobotsSite,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1524: двенадцать файлов, каждый за пятью перенаправлениями с телом больше 64 КиБ, сборщик
    выключен, — тела шагов тоже отпущены: пик ниже 1,5 МиБ, а все шаги вместе — 3,75 МиБ."""
    monkeypatch.setattr(httpx, "ByteStream", Fresh)
    urls = [chain(site, letter, 5, Reply(301, PAGE, MOVED)) for letter in "abcdefghijkl"]
    serve(site, {"i.xml": index(*urls)})
    record, peak = await peak_of_reading(at("/i.xml"))
    assert len(record.pages) == 12
    assert peak < 1.5 * MIB, round(peak / MIB, 1)


SPACE = NS + "a" * (60 * KIB)
LONG_SPACE = {
    "разные теги": f'<urlset xmlns="{SPACE}">' + "".join(f"<a{i}/>" for i in range(400)) + TAIL,
    "атрибуты с приставкой": f'<urlset xmlns="{NS}" xmlns:p="{SPACE}"><x '
    + " ".join(f'p:a{i}=""' for i in range(400))
    + f"/>{TAIL}",
    "один тег 10 000 раз": f'<urlset xmlns="{SPACE}">' + "<a/>" * 10_000 + TAIL,
}


@pytest.mark.parametrize("body", LONG_SPACE.values(), ids=LONG_SPACE.keys())
@body_watched
def test_a1525_long_namespace_is_kept_once(body: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """A1525: адрес пространства имён в 60 КиБ — разбор без признаков и не выше четырёх потолков;
    имена от разборщика — без адреса: время разбора от его длины не растёт."""
    longest = 0
    start = sitemap_parse._Reader.start

    def spy(reader: sitemap_parse._Reader, name: str, attrs: list[str]) -> None:
        nonlocal longest
        longest = max(longest, len(name), *map(len, attrs[::2]))
        start(reader, name, attrs)

    monkeypatch.setattr(sitemap_parse._Reader, "start", spy)
    result, peak = parsed_with_peak(body.encode())
    assert (result, longest <= len("xmlns:p")) == (SitemapFile(Kind.MAP), True)
    assert peak + len(body) <= 4 * C, round(peak / MIB, 1)


def test_a1525_namespace_over_128_kib_stops_the_parse() -> None:
    """A1525: адрес пространства имён длиннее 128 КиБ — «XML не разобран: разметка длиннее 64 КиБ»,
    запись после тега найдена поиском."""
    body = f'<urlset xmlns="{NS}{"a" * (128 * KIB)}">{AFTER}{TAIL}'.encode()
    assert parse(body, limit=C) == SitemapFile(Kind.MAP, (Entry(at("/after")),), (LONG_TOKEN,))


LONG_TAGS = {
    "атрибут в 11 МиБ со знаком вне BMP": (f'<x y="{"a" * (11 * MIB)}\U0001f600"/>', 16 * MIB),
    "сто тысяч атрибутов": ("<x" + "".join(f' a{i:x}=""' for i in range(100_000)) + "/>", C),
}


@pytest.mark.parametrize(("tag", "limit"), LONG_TAGS.values(), ids=LONG_TAGS.keys())
@body_watched
def test_a1526_long_tag_stops_the_parse(tag: str, limit: int) -> None:
    """A1526: тег длиннее 128 КиБ — «XML не разобран: разметка длиннее 64 КиБ», разбор с телом не
    выше четырёх потолков, запись после тега найдена поиском."""
    body = (HEAD + tag + AFTER + TAIL).encode()
    tracemalloc.start()
    try:
        result = parse(body, limit=limit)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert result == SitemapFile(Kind.MAP, (Entry(at("/after")),), (LONG_TOKEN,))
    assert peak + len(body) <= 4 * limit, round(peak / MIB, 1)


MANY_NAMES = {
    "теги": "".join(f"<a{i:x}/>" for i in range(400_000)),
    "атрибуты": "".join(f'<x a{i:x}=""/>' for i in range(280_000)),
}


@pytest.mark.parametrize("tags", MANY_NAMES.values(), ids=MANY_NAMES.keys())
@body_watched
def test_a1527_new_names_are_charged_to_the_budget(tags: str) -> None:
    """A1527: сотни тысяч разных имён — «обрезан», разбор с телом не выше четырёх потолков; записи
    до них взяты."""
    body = (HEAD + AFTER + tags + TAIL).encode()
    assert len(body) <= C
    result, peak = parsed_with_peak(body)
    assert result == SitemapFile(Kind.MAP, (Entry(at("/after")),), truncated=True)
    assert peak + len(body) <= 4 * C, round(peak / MIB, 1)


def nearly_full(tail: str, *, names: bool = False) -> bytes:
    """Тело: бюджет разбора занят почти весь — записями со знаком вне BMP или именами, — и с начала
    следующего куска expat идёт `tail`."""
    if names:
        filler = "".join(f"<a{i:x}/>" for i in range(39_000))
    else:
        record = f"<url><loc>{at('/' + ASTRAL + 'a' * 1900)}</loc></url>"
        filler = record * 1530
    head = (HEAD + filler).encode()
    return head + b" " * (-len(head) % (64 * KIB)) + (tail + TAIL).encode()


ASTRAL = "\U0001f600"
NEW_TAGS = "".join(f"<b{i:x}/>" for i in range(60_000))
WIDE_TAG = "<a/><x" + "".join(f' a{i:x}=""' for i in range(13_000)) + "/>"
FULL_AND_MORE = {
    "записи и новые имена": nearly_full(NEW_TAGS),
    "записи и тег в 13 000 атрибутов": nearly_full(WIDE_TAG),
    "имена и тег в 13 000 атрибутов": nearly_full(WIDE_TAG, names=True),
    "имена и комментарий в 1 МиБ": nearly_full(f"<!--{'c' * MIB}-->", names=True),
}


@pytest.mark.parametrize("body", FULL_AND_MORE.values(), ids=FULL_AND_MORE.keys())
@body_watched
def test_a1527_nearly_full_budget_takes_no_more(body: bytes) -> None:
    """A1527: бюджет почти занят записями или именами, дальше — кусок новых имён, тег с тысячами
    атрибутов или длинный комментарий: «обрезан», разбор с телом не выше четырёх потолков."""
    assert len(body) <= C
    result, peak = parsed_with_peak(body)
    assert (result.kind, result.signs, result.truncated) == (Kind.MAP, (), True)
    assert peak + len(body) <= 4 * C, round((peak + len(body)) / C, 2)


@pytest.mark.parametrize(("count", "truncated"), [(11_000, False), (12_000, True)])
def test_attributes_of_a_tag_in_two_chunks_are_charged_together(
    count: int, truncated: bool
) -> None:
    """Сверх примеров: тег в двух кусках разбора — атрибуты обоих в счёте вместе, по 512 байт, и
    его строки: у бюджета 8 МиБ 11 000 атрибутов проходят, 12 000 — «обрезан», хотя в каждом куске
    их меньше."""
    names = map("".join, itertools.product(string.ascii_letters, repeat=3))
    attrs = "".join(f' {name}=""' for name in itertools.islice(names, count))
    head = (HEAD + AFTER).encode()
    body = head + b" " * (64 * KIB - len(head)) + f"<a/><x{attrs}/>{TAIL}".encode()
    assert len(attrs) < 128 * KIB
    expected = SitemapFile(Kind.MAP, (Entry(at("/after")),), truncated=truncated)
    assert parse(body, limit=MIB) == expected


def filled(unit: str, room: int, *, start: int = 0) -> str:
    """Разметка по образцу `unit` с номером внутри — до `room` знаков."""
    count = room // (len(unit) + 3)
    return "".join(unit.format(f"{i:05x}") for i in range(start, start + count))


THAI = "\u0e01"
ASTRAL_RECORDS = f"<url><loc>{at('/' + ASTRAL + 'a' * 1900)}</loc></url>" * 2000
REFERENCE = "&#x1F600;"
BROKEN = "<b></c>"
TWO_BUDGETS = {
    "DTD из объявлений без атрибутов": (
        "<!DOCTYPE urlset [" + filled("<!ATTLIST d{}>", 3 * MIB) + f"]>{HEAD}{TAIL}",
        "utf-8",
    ),
    "перечень значений в однобайтной кодировке": (
        '<?xml version="1.0" encoding="iso8859-11"?><!DOCTYPE urlset [<!ATTLIST a b ('
        + "|".join([THAI * 1000] * 3000)
        + f") #IMPLIED>]>{HEAD}{TAIL}",
        "iso8859-11",
    ),
    "поле, ошибка и записи поиском": (
        HEAD + "<url><loc>" + REFERENCE * 120_000 + BROKEN + ASTRAL_RECORDS,
        "utf-8",
    ),
    "имена, ошибка и записи поиском": (
        HEAD + filled("<a{}/>", 300 * KIB) + BROKEN + ASTRAL_RECORDS,
        "utf-8",
    ),
    "закрытое поле и имена": (
        HEAD + f"<url><loc>{ASTRAL}{'a' * 1_550_000}</loc></url>" + filled("<a{}/>", 500 * KIB),
        "utf-8",
    ),
    "комментарий и поле": (
        f"{HEAD}<!--{'c' * 2_000_000}--><url><loc>{REFERENCE * 172_000}</loc></url>{TAIL}",
        "utf-8",
    ),
    "имена из знаков в три байта": (
        f'<?xml version="1.0" encoding="iso8859-11"?>{HEAD}'
        + filled("<a{}" + THAI * 1900 + "/>", 5 * MIB // 2),
        "iso8859-11",
    ),
}


@pytest.mark.parametrize(("body", "encoding"), TWO_BUDGETS.values(), ids=TWO_BUDGETS.keys())
@body_watched
def test_memory_expat_keeps_is_charged_once_and_whole(body: str, encoding: str) -> None:
    """Сверх примеров: память, что expat и разбор держат мимо записей, — внутренний DTD, буфер после
    длинной лексемы, имена, поле записи — в том же бюджете, а после ошибки отпущена до поиска:
    разбор с телом не выше четырёх потолков."""
    data = body.encode(encoding)[:C]
    _, peak = parsed_with_peak(data)
    assert peak + len(data) <= 4 * C, round((peak + len(data)) / C, 2)


@body_watched
def test_field_of_short_pieces_is_judged_inside_a_chunk() -> None:
    """Сверх примеров: поле из «знак, перевод строки» — строка на знак, около 3 МиБ за один кусок
    тела. Записи заняли почти весь бюджет — разбор с телом всё равно не выше четырёх потолков."""
    url = at("/" + ASTRAL + "a" * 1900)
    count = int(0.976 * (3 * C - MIB) / sitemap_parse._cost(Entry(url)))
    records = (HEAD + f"<url><loc>{url.replace(ASTRAL, REFERENCE)}</loc></url>" * count).encode()
    head = b'<?xml version="1.0" encoding="cp1251"?>'
    field = b"<url><loc>" + "я\n".encode("cp1251") * 40_000
    data = head + records + b" " * (-len(head + records) % FEED) + field
    result, peak = parsed_with_peak(data + b" " * (C - len(data)))
    assert (len(result.entries), result.truncated) == (count, True)
    assert peak + C <= 4 * C, round((peak + C) / C, 2)


DTD = b"<!DOCTYPE a [<!ELEMENT a ANY>" + b" " * 1000 + b"]>"
KEPT = {
    "длинный комментарий": (b"<a><!--" + b"c" * 200_000 + b"-->", 2 * (4 * FEED - 3), 0),
    "тег на границе кусков": (
        b"<a>" + b"t" * 39_997 + b"<b n='" + b"v" * 50_000 + b"'/>",
        2 * (2 * FEED - 40_000),
        8 * (FEED - 40_000),
    ),
    "DTD закрыт": (DTD + b"<a>", 2 * FEED, 16 * (len(DTD) - len(b"<!DOCTYPE a >"))),
    "DTD без внутренней части": (b"<!DOCTYPE a SYSTEM '" + b"d" * 1000 + b"'><a>", 2 * FEED, 0),
}


@pytest.mark.parametrize(("body", "buffer", "rest"), KEPT.values(), ids=list(KEPT))
def test_what_expat_keeps_stays_in_the_count(body: bytes, buffer: int, rest: int) -> None:
    """Сверх примеров: буфер, строки тега из нескольких кусков и внутренний DTD expat не отдаёт — в
    счёте они и через 600 КБ обычного текста; комментарий — только буфером."""
    names = Names()
    text = b"t" * 600_000
    feed(expat.ParserCreate(intern=None), names, body + text, cut=True, charge=lambda _extra: None)
    assert names.kept == buffer + rest, (names.kept, buffer, rest)


@pytest.mark.usefixtures("no_collector")
@pytest.mark.parametrize("tail", [TAIL, "</b>"], ids=["целая", "с ошибкой"])
def test_parser_is_freed_without_the_collector(tail: str) -> None:
    """Сверх примеров: разборщик и его обработчики отпущены разбором, а не сборщиком циклов."""
    parse(f"<!DOCTYPE urlset [ ]>{HEAD}{AFTER}{tail}".encode(), limit=C)
    assert not [kept for kept in gc.get_objects() if isinstance(kept, expat.XMLParserType)]


@body_watched
def test_field_cost_is_not_below_the_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    """Сверх примеров: счёт текста поля — не ниже живой памяти и на кусках в один знак: ссылка на
    знак вне BMP приходит своей строкой."""
    held = live = 0
    release = sitemap_parse._Reader.release

    def spy(reader: sitemap_parse._Reader) -> None:
        nonlocal held, live
        held, live = reader.held, tracemalloc.get_traced_memory()[0]
        release(reader)

    monkeypatch.setattr(sitemap_parse._Reader, "release", spy)
    body = f"{HEAD}<url><loc>{REFERENCE * 100_000}".encode()
    tracemalloc.start()
    try:
        parse(body, limit=C, cut=True)
    finally:
        tracemalloc.stop()
    assert live <= held <= 2 * live, (live, held)


def test_short_dtd_and_broken_map_are_read_as_before() -> None:
    """Сверх примеров: внутренний DTD в 200 КиБ — карта без признаков; битая карта с тысячами имён
    до ошибки — записи поиском все, «обрезан» нет: память имён до поиска отпущена."""
    dtd = f"<!DOCTYPE urlset [{filled('<!ELEMENT d{} ANY>', 200 * KIB)}]>"
    expected = SitemapFile(Kind.MAP, (Entry(at("/after")),))
    assert parse(f"{dtd}{HEAD}{AFTER}{TAIL}".encode(), limit=C) == expected
    records = ASTRAL_RECORDS[: len(ASTRAL_RECORDS) // 2]
    broken = (HEAD + filled("<a{}/>", 250 * KIB) + BROKEN + records + TAIL).encode()
    result = parse(broken, limit=C)
    assert (len(result.entries), result.truncated, len(result.signs)) == (1000, False, 1)


@body_watched
def test_a1527_names_of_skipped_entities_are_not_kept() -> None:
    """A1527: сотни тысяч ссылок на необъявленные сущности при внешнем DTD — имена не остаются:
    разбор с телом не выше четырёх потолков, запись с ними — в отсев."""
    links = "".join(f"&a{i:x};" for i in range(400_000))
    body = f'<!DOCTYPE urlset SYSTEM "x">{HEAD}<url><loc>/p{links}</loc></url>{TAIL}'.encode()
    result, peak = parsed_with_peak(body)
    assert result == SitemapFile(Kind.MAP, dropped={Drop.ENTITY: 1})
    assert peak + len(body) <= 4 * C, round((peak + len(body)) / C, 2)


def test_a1528_attribute_declarations_are_refused() -> None:
    """A1528: объявления атрибутов в DTD — «объявление атрибутов в DTD — не читается», сотни записей
    — поиском; умолчания не множатся на теги."""
    declared = "".join(f' a{i} CDATA "v"' for i in range(3000))
    urls = [at(f"/{i}") for i in range(300)]
    body = f"<!DOCTYPE urlset [<!ATTLIST url{declared}>]>".encode() + urlset(*urls)
    expected = SitemapFile(Kind.MAP, tuple(map(Entry, urls)), (ATTRIBUTES,))
    assert parse(body, limit=C) == expected


def test_root_after_refused_attributes_is_searched_from_them() -> None:
    """Сверх примеров: после отказа на объявлении атрибутов корень ищется с его места: тег в
    инструкции до DTD — не корень."""
    body = f'<?x <b>?><!DOCTYPE x [<!ATTLIST x a CDATA "v">]><n:urlset xmlns:n="{NS}">'
    body += f"<n:url><n:loc>{at('/p')}</n:loc></n:url></n:urlset>"
    expected = SitemapFile(Kind.MAP, (Entry(at("/p")),), (ATTRIBUTES,))
    assert parse(body.encode(), limit=C) == expected


def test_long_first_tag_of_another_kind_is_not_a_map() -> None:
    """Сверх примеров: длинный тег корня `rss` после объявления XML — стоп, и вид файла — по нему:
    вложенный `urlset` — не карта."""
    body = f'<?xml version="1.0"?>\n<rss y="{"a" * 200_000}">{HEAD}{AFTER}{TAIL}</rss>'
    assert parse(body.encode(), limit=C) == SitemapFile(Kind.NONE, signs=(LONG_TOKEN,))


def test_long_root_tag_after_a_long_comment_is_the_root() -> None:
    """Сверх примеров: корень карты — длинный тег после комментария больше 64 КиБ: вид и записи — по
    нему, окно поиска корня идёт с самого тега."""
    root = f'<n:urlset xmlns:n="{NS}" y="{"a" * 200_000}">'
    body = (
        f'<?xml version="1.0"?><!--{"c" * 70_000}-->{root}<n:url><n:loc>{at("/p")}</n:loc></n:url>'
    )
    expected = SitemapFile(Kind.MAP, (Entry(at("/p")),), (LONG_TOKEN,))
    assert parse(f"{body}</n:urlset>".encode(), limit=C) == expected


def test_element_declarations_are_still_read() -> None:
    """Сверх примеров: объявление элемента в DTD ничего не множит — карта читается без признаков."""
    body = b"<!DOCTYPE urlset [<!ELEMENT urlset ANY>]>" + urlset(at("/p"))
    assert parse(body, limit=C) == SitemapFile(Kind.MAP, (Entry(at("/p")),))


TAG_ENDS = {
    "корень с нулевого байта, 100 КиБ": (0, 100 * KIB, ()),
    "с конца куска до конца следующего": (64 * KIB - 1, 64 * KIB + 1, ()),
    "на байт длиннее": (64 * KIB - 1, 64 * KIB + 2, (LONG_TOKEN,)),
}


@pytest.mark.parametrize(("start", "length", "signs"), TAG_ENDS.values(), ids=TAG_ENDS.keys())
def test_tag_waiting_for_its_end_over_64_kib(
    start: int, length: int, signs: tuple[str, ...]
) -> None:
    """Сверх примеров: стоп — когда после куска в 64 КиБ тег ждёт конца дольше 64 КиБ; тег, что
    кончился в следующем куске, читается."""
    if start:
        tag = f'<x y="{"a" * (length - 9)}"/>'
        body = HEAD + " " * (start - len(HEAD)) + tag + AFTER + TAIL
    else:
        tag = f'<urlset xmlns="{NS}" y="{"a" * (length - len(HEAD) - 5)}">'
        body = tag + AFTER + TAIL
    assert (len(tag), body.index(tag)) == (length, start)
    expected = SitemapFile(Kind.MAP, (Entry(at("/after")),), signs)
    assert parse(body.encode(), limit=C) == expected


SILENT = {
    "комментарий": (HEAD + f"<!--{'c' * 200_000}-->" + AFTER + TAIL).encode(),
    "инструкция": (HEAD + f"<?x {'c' * 200_000}?>" + AFTER + TAIL).encode(),
    "комментарий первым, метка UTF-8": (
        f"\ufeff<!--{'c' * 200_000}-->" + HEAD + AFTER + TAIL
    ).encode(),
    "комментарий первым, UTF-16": (f"<!--{'c' * 200_000}-->" + HEAD + AFTER + TAIL).encode(
        "utf-16"
    ),
    "комментарий первым, UTF-16 BE": (f"\ufeff<!--{'c' * 200_000}-->" + HEAD + AFTER + TAIL).encode(
        "utf-16-be"
    ),
}


@pytest.mark.parametrize("body", SILENT.values(), ids=SILENT.keys())
def test_long_comment_is_not_a_long_tag(body: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    """Сверх примеров: комментарий и инструкция длиннее 64 КиБ — не стоп: строк из них нет."""
    monkeypatch.setattr(sitemap_parse, "TEXT_PROBE", 4 * KIB)
    assert parse(body, limit=C) == SitemapFile(Kind.MAP, (Entry(at("/after")),))


def test_giant_entity_reference_stops_the_parse() -> None:
    """Сверх примеров: ссылка на сущность с именем длиннее 128 КиБ — тот же стоп, что у тега."""
    body = HEAD + f"<url><loc>&{'a' * 200_000};</loc></url>" + AFTER + TAIL
    assert parse(body.encode(), limit=C).signs == (LONG_TOKEN,)


@pytest.mark.parametrize(("length", "signs"), [(2048, ()), (2049, (LONG_NAME,))])
def test_element_name_over_2048(length: int, signs: tuple[str, ...]) -> None:
    """Сверх примеров: имя элемента из 2048 знаков — обычный тег, из 2049 — стоп с признаком, запись
    после него найдена поиском."""
    body = HEAD + f"<{'a' * length}/>" + AFTER + TAIL
    expected = SitemapFile(Kind.MAP, (Entry(at("/after")),), signs)
    assert parse(body.encode(), limit=C) == expected


@pytest.mark.parametrize("attrs", [' zz:k="v"', ' k="v" zz:k="v"'])
def test_unbound_attribute_prefix_is_an_error_as_before(attrs: str) -> None:
    """Сверх примеров: приставка атрибута без объявления — «unbound prefix» с местом тега, запись до
    него и после — на месте; объявленная и `xml:` — без признаков."""
    record = f"<url><loc>{at('/a')}</loc></url>\n  "
    body = HEAD + "\n" + record + f"<x{attrs}/>" + AFTER + TAIL
    expected = (Entry(at("/a")), Entry(at("/after")))
    sign = "XML не разобран: строка 3, столбец 3 — unbound prefix"
    assert parse(body.encode(), limit=C) == SitemapFile(Kind.MAP, expected, (sign,))
    bound = body.replace(f"<x{attrs}", f'<x xmlns:zz="urn:z" xml:lang="ru"{attrs}')
    assert parse(bound.encode(), limit=C) == SitemapFile(Kind.MAP, expected)


BAD_TAGS = [
    '<:x k="1"/>',
    "<x:/>",
    "<b:b:x/>",
    "<b:1/>",
    '<x :k="1"/>',
    '<x xmlns:="u"/>',
    '<x b:k:="1"/>',
]


@pytest.mark.parametrize("tag", BAD_TAGS)
def test_name_with_a_stray_colon_is_an_error_as_before(tag: str) -> None:
    """Сверх примеров: имя тега или атрибута с лишним двоеточием — прежний признак «not well-formed»
    с местом тега; записи до него и после — на месте."""
    record = f"<url><loc>{at('/a')}</loc></url>"
    body = HEAD.replace(">", ' xmlns:b="urn:b">') + "\n" + record + "\n" + tag + AFTER + TAIL
    sign = "XML не разобран: строка 3, столбец 1 — not well-formed (invalid token)"
    expected = SitemapFile(Kind.MAP, (Entry(at("/a")), Entry(at("/after"))), (sign,))
    assert parse(body.encode(), limit=C) == expected


def test_unbound_prefix_of_the_root_keeps_the_records() -> None:
    """Сверх примеров: приставка корня без объявления — признак, вид и приставка — по первому тегу
    тела, записи — поиском."""
    body = f"<m:urlset><m:url><m:loc>{at('/p')}</m:loc></m:url></m:urlset>".encode()
    sign = "XML не разобран: строка 1, столбец 1 — unbound prefix"
    assert parse(body, limit=C) == SitemapFile(Kind.MAP, (Entry(at("/p")),), (sign,))


def test_namespaces_by_scope() -> None:
    """Сверх примеров: объявление тега — поверх прежнего и только до его конца; приставка `xml` — не
    пространство имён корня без объявления; атрибут `xmlnsk` — не объявление."""
    inner = f'<url xmlns="urn:x"><loc>{at("/чужой")}</loc></url>'
    other = f'<m:url xmlns:m="{NS}"><m:loc>{at("/a")}</m:loc></m:url>'
    body = HEAD + inner + other + AFTER + TAIL
    expected = SitemapFile(Kind.MAP, (Entry(at("/a")), Entry(at("/after"))))
    assert parse(body.encode(), limit=C) == expected
    bare = f"<urlset><url><xml:loc>{at('/p')}</xml:loc></url></urlset>".encode()
    assert parse(bare, limit=C) == SitemapFile(Kind.MAP)
    plain = HEAD + AFTER.replace("<url>", '<url xmlnsk="urn:x">') + TAIL
    assert parse(plain.encode(), limit=C) == SitemapFile(Kind.MAP, (Entry(at("/after")),))


def test_names_are_counted_once_and_scopes_until_the_end() -> None:
    """Сверх примеров: имя — в счёте один раз и навсегда, объявление — со своим адресом и пока тег
    открыт; в счёт бюджета — только сверх бесплатной доли."""
    names = Names()
    attrs = ["xmlns", "urn:d", "xmlns:p", "urn:p", "p:k", "v"]
    assert names.open("p:a", attrs) == ("urn:p", "a", "p")
    opened = names.held
    assert (names.open("b", []), names.held > opened) == (("urn:d", "b", ""), True)
    names.close()
    names.close()
    seen = names.held
    assert 0 < seen < opened + 400
    assert (names.open("p:a", []), names.open("p:a", attrs)) == (UNBOUND, ("urn:p", "a", "p"))
    names.close()
    assert (names.held, names.charged()) == (seen, 0)
    names.open("p:a", ["xmlns:p", "u" * 10_000])
    assert names.held > seen + 10_000
    names.held = NAMES_FREE + 7
    assert names.charged() == 7


@body_watched
def test_name_cost_is_not_below_the_memory() -> None:
    """Сверх примеров: счёт нового имени — не ниже живой памяти на него и на короткие, и на длинные
    имена, и на имена из знаков в три байта; выше — не больше чем вдвое."""
    for count, tail in ((21_846, ""), (3000, "b" * 1500), (2000, "\u0e01" * 600)):
        tags = "".join(f"<a{i:x}{tail}/>" for i in range(count))
        held = live = 0
        release = sitemap_parse._Reader.release

        def spy(reader: sitemap_parse._Reader) -> None:
            nonlocal held, live
            held, live = reader.names.held, tracemalloc.get_traced_memory()[0]
            release(reader)  # noqa: B023 -- зовётся внутри того же шага цикла

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(sitemap_parse._Reader, "release", spy)
            patch.setattr(sitemap_names, "NAMES_FREE", 10**9)
            parsed_with_peak((HEAD + tags + TAIL).encode())
        assert live <= held <= 2 * live, (count, live, held)
