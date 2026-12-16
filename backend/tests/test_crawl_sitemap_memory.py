"""Память чтения карт (Ч4.1б): граница адреса — 2048 знаков у записи любого вида и у строки
текстовой карты, и после очистки адреса с процент-кодированием (A1513, A1514); тексты записи
чтения — не длиннее 512 знаков (A1515, A1516); конечный адрес и перенаправление длиннее границы
(A1517, A1518); разбор файла с записями — не выше четырёх потолков, поиск после ошибки — без копий
тела (A1519, A1520): пик `tracemalloc` разбора плюс тело, потолок — 4 МиБ. Сайт — подмена
внутреннего транспорта клиента защиты Ч4.1а, адрес без своих ответов — 404; запись robots.txt —
разбором тела, без сети. Тексты — строками спеки, целиком.
Каждый тест — под сторожем `WATCH` с.

Сверх примеров — без номера: граница у индекса при разборе; строка текстовой карты в отсеве идёт в
счёт предела записей; строка, которая не адрес, из 2048 знаков — отсев по границе; строка из знаков
вне BMP — по границе после кодирования; признак кодировки разбора — тоже до 512 знаков; текст из 512
знаков — целиком; 404 по адресу длиннее границы — конечный адрес пустой с признаком; длинная строка
`Sitemap` после другого файла — запрошена; строка текстовой карты во весь потолок — без копии;
огромное поле записи и лексема expat — в счёт бюджета разбора."""

from __future__ import annotations

import gzip
import sys
import tracemalloc
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Callable, Iterator
from typing import cast

import httpx
import pytest
from deploy_fakes import compose_file
from hang_guard import body_watched, no_hang, watch_of
from robots_fakes import Reply, RobotsSite, crawl_env, install_site, moved
from test_crawl_sitemap_read import (
    GUESSED,
    NS,
    S_XML,
    at,
    index,
    lines,
    own,
    read,
    requested,
    robots_file,
    serve,
    urlset,
)

from ai_geo_audit.config._base import RESPONSE_CAP_MAX, SITEMAP_FILES_MAX
from ai_geo_audit.crawl import robots, sitemap_read
from ai_geo_audit.crawl.sitemap_bounds import ADDRESS_MAX, PAGES_MIB
from ai_geo_audit.crawl.sitemap_bounds import cut as bounds_cut
from ai_geo_audit.crawl.sitemap_inflate import inflate
from ai_geo_audit.crawl.sitemap_parse import MAX_ENTRIES, Drop, Entry, Kind, SitemapFile, parse
from ai_geo_audit.crawl.sitemap_queue import FAMILY_BYTES, Families
from ai_geo_audit.crawl.sitemap_read import BAD_LINE, FOREIGN_MAP, Source
from ai_geo_audit.crawl.sitemap_record import Outcome, Page

LIMIT = 10 * 1024 * 1024
LONG = "2048 знаков и длиннее"
FINAL = "конечный адрес — 2048 знаков и длиннее"
REDIRECT = "не прочитан: адрес перенаправления — 2048 знаков и длиннее"
ENCODING = "XML не разобран: объявленная кодировка не читается — "


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест модуля — под сторожем: порча цикла разбора или чтения падает своей причиной, а не
    уходит в срок порчи mutmut. Срок — `watch_of`: тестам памяти с их `tracemalloc` — `BODY_WATCH`
    (под `--cov` в CI «карты с записями» A1524 идёт дольше 10 с: прогон 49638253290)."""
    with no_hang(watch_of(request.function)):
        yield


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> RobotsSite:
    """Сайт: адрес без своих ответов — 404, и типичные адреса тоже."""
    fake = install_site(monkeypatch)
    fake.routes = defaultdict(lambda: [Reply(404)])
    return fake


def address(length: int, path: str = "/p/") -> str:
    """Адрес своего сайта ровно из `length` знаков ASCII. Не из `a`: секрет подписи в тестах
    старта — 64 таких знака, и страж журналов узнал бы его в строке httpx о запросе."""
    head = at(path)
    return head + "q" * (length - len(head))


def cut(text: str) -> str:
    """Текст записи чтения длиннее 512 знаков: первые 511 и «…»."""
    return text[:511] + "…"


def dropped(result: SitemapFile) -> dict[str, int]:
    """Отсев разбора по тексту причины."""
    return {drop.value: count for drop, count in result.dropped.items()}


@pytest.mark.parametrize("wrap", [urlset, index], ids=["карта", "индекс"])
def test_a1513_address_2048_in_a_record_of_any_kind(wrap: Callable[..., bytes]) -> None:
    """A1513: запись с адресом из 2047 знаков — запись, из 2048 — отсев «2048 знаков и длиннее»;
    у индекса — так же."""
    short, long = address(2047), address(2048)
    result = parse(wrap(short, long), limit=LIMIT)
    assert (result.entries, dropped(result)) == ((Entry(short),), {LONG: 1})


def test_a1513_text_map_line_2048() -> None:
    """A1513: строка текстовой карты из 2048 знаков — отсев «2048 знаков и длиннее», из 2047 —
    запись."""
    short, long = address(2047), address(2048)
    result = parse(f"{long}\n{short}\n".encode(), limit=LIMIT)
    assert (result.kind, result.entries, dropped(result)) == (Kind.TEXT, (Entry(short),), {LONG: 1})


async def test_a1513_address_2048_in_reading(site: RobotsSite) -> None:
    """A1513: при чтении карты адрес из 2047 знаков — страница, из 2048 — в отсеве записи чтения."""
    short, long = address(2047), address(2048)
    serve(site, {"s.xml": urlset(short, long)})
    record = await read(lines(S_XML))
    assert ([page.url for page in record.pages], record.dropped) == ([short], {LONG: 1})


async def test_a1514_page_long_after_percent_encoding(site: RobotsSite) -> None:
    """A1514: адрес страницы из 2043 знаков, после процент-кодирования — ровно 2048 (`é` —
    `%C3%A9`): отсев «2048 знаков и длиннее»; на знак короче — страница, и после отсева."""
    fits, over = address(2041) + "é", address(2042) + "é"
    serve(site, {"s.xml": urlset(over, fits)})
    record = await read(lines(S_XML))
    assert ([page.url for page in record.pages], record.dropped) == ([fits], {LONG: 1})


async def test_a1514_index_file_long_after_percent_encoding(site: RobotsSite) -> None:
    """A1514: адрес файла индекса из 2043 знаков, после процент-кодирования — ровно 2048: отсев
    «2048 знаков и длиннее», файл не запрошен; на знак короче — запрошен."""
    fits, over = address(2041, "/i/") + "é", address(2042, "/i/") + "é"
    serve(site, {"s.xml": index(over, fits)})
    record = await read(lines(S_XML))
    assert ([file.url for file in record.files], record.dropped) == ([S_XML, fits], {LONG: 1})


def test_a1514_text_line_long_after_cleaning() -> None:
    """A1514: строка текстовой карты из 2046 знаков с управляющим знаком в пути — после очистки
    (`%01`) — ровно 2048: отсев «2048 знаков и длиннее»; из 2045 — после очистки 2047, запись."""
    fits, over = address(2045, "/p/\x01"), address(2046, "/p/\x01")
    result = parse(f"{over}\n{fits}\n".encode(), limit=LIMIT)
    assert (result.entries, dropped(result)) == ((Entry(fits),), {LONG: 1})


def test_text_line_of_2048_that_is_not_an_address() -> None:
    """Строка текстовой карты из 2048 знаков, которая не адрес, — отсев «2048 знаков и длиннее» до
    проверки адреса; из 2047 — «не адрес»."""
    long, short = "нет-адреса-" + "x" * 2037, "нет-адреса-" + "x" * 2036
    result = parse(f"{long}\n{short}\n".encode(), limit=LIMIT)
    assert dropped(result) == {LONG: 1, Drop.NOT_URL.value: 1}


def test_text_line_of_astral_signs_long_after_encoding() -> None:
    """Строка из 185 знаков — 170 знаков вне BMP (12 знаков на знак после кодирования): после
    кодирования 2055 — отсев «2048 знаков и длиннее»; из 169 таких знаков — 2043, запись."""
    over, fits = "https://a.test/" + "\U0001f600" * 170, "https://a.test/" + "\U0001f600" * 169
    result = parse(f"{over}\n{fits}\n".encode(), limit=LIMIT)
    assert (result.entries, dropped(result)) == ((Entry(fits),), {LONG: 1})


def test_long_text_line_counts_toward_the_entries_limit() -> None:
    """Строка текстовой карты в отсеве «2048 знаков и длиннее» идёт в счёт предела записей, как
    прежде: длинная и 50 000 годных — 49 999 записей и признак предела."""
    body = "\n".join([address(2048), *(at(f"/{n}") for n in range(50_000))]).encode()
    result = parse(body, limit=LIMIT)
    assert (len(result.entries), dropped(result), result.signs) == (
        49_999,
        {LONG: 1},
        ("больше 50 000 адресов — взяты первые 50 000",),
    )


def declared(encoding: str) -> bytes:
    """Карта с объявленной кодировкой, которую разбор не читает."""
    return f'<?xml version="1.0" encoding="{encoding}"?><urlset/>'.encode()


def test_encoding_sign_of_the_parse_is_512_at_most() -> None:
    """Признак кодировки разбора с текстом ошибки — не длиннее 512 знаков: первые 511 и «…»."""
    (sign,) = parse(declared("x" * 600), limit=LIMIT).signs
    assert (len(sign), sign.startswith(ENCODING), sign[-1]) == (512, True, "…")


def test_text_of_512_stays_whole() -> None:
    """Текст записи чтения из 512 знаков — целиком, из 513 — первые 511 и «…»."""
    assert (bounds_cut("x" * 512), bounds_cut("x" * 513)) == ("x" * 512, cut("x" * 513))


async def test_a1515_reason_signs_and_lines_are_512_at_most(site: RobotsSite) -> None:
    """A1515: причина «не прочитан» с текстом ошибки, признак кодировки и строка записи чтения
    длиннее 512 знаков — первые 511 и «…»."""
    failed, bad = at("/failed.xml"), "x" * 600
    site.serve("site.example/failed.xml", httpx.ConnectError("сбой " + "y" * 600))
    serve(site, {"s.xml": declared("z" * 600)})
    record = await read(lines(failed, S_XML, bad))
    reasons = [file.reason for file in record.files]
    (sign,) = record.files[1].signs
    assert reasons[0] == cut("не прочитан: " + "сбой " + "y" * 600)
    assert (len(sign), sign.startswith(ENCODING), sign[-1]) == (512, True, "…")
    assert record.lines == (failed, S_XML, cut(bad))


async def test_a1516_sitemap_line_of_513_and_more(site: RobotsSite) -> None:
    """A1516: строка `Sitemap` в 513+ знаков с годным адресом читается по полному адресу, в строках
    записи — срез с «…»; негодная строка в 513+ знаков — адрес записи срезан."""
    good, bad = at("/s.xml?") + "q" * 600, "нет-адреса-" + "x" * 600
    serve(site, {"s.xml": urlset(at("/1"))})
    record = await read(lines(good, bad))
    files = [(file.url, file.outcome, file.reason) for file in record.files]
    assert requested(site) == [good]
    assert record.lines == (cut(good), cut(bad))
    assert files == [(good, Outcome.READ, ""), (cut(bad), Outcome.NOT_READ, BAD_LINE)]


@pytest.mark.parametrize(
    "query",
    ["q" * (2048 - len(at("/s.xml?"))), "q" * 2100, "é" * 400],
    ids=["ровно 2048", "длиннее границы", "короче 2048 байт, после кодирования длиннее"],
)
async def test_a1517_final_url_over_the_bound(site: RobotsSite, query: str) -> None:
    """A1517: ответ, чей конечный адрес длиннее границы, и конечный адрес, сырой — короче 2048 байт,
    после процент-кодирования — 2048 знаков и длиннее: `final_url` пустой, признак «конечный адрес —
    2048 знаков и длиннее»; файл прочитан."""
    url = at("/s.xml?") + query
    serve(site, {"s.xml": urlset(at("/1"))})
    record = await read(lines(url))
    (file,) = record.files
    assert (file.outcome, file.final_url, file.signs) == (Outcome.READ, "", (FINAL,))
    assert [page.path for page in record.pages] == ["/1"]


async def test_absent_file_with_final_url_over_the_bound(site: RobotsSite) -> None:
    """404 по адресу длиннее границы: «нет», `final_url` пустой, признак конечного адреса; карты
    нет — дальше типичные адреса."""
    record = await read(lines(at("/gone.xml?") + "q" * 2100))
    file = record.files[0]
    assert (file.outcome, file.status, file.final_url, file.signs) == (
        Outcome.ABSENT,
        404,
        "",
        (FINAL,),
    )


async def test_long_line_after_another_file_is_read(site: RobotsSite) -> None:
    """Строка `Sitemap` длиннее границы после другого файла — запрошена: шаги перенаправления
    каждого файла считаются заново."""
    url = at("/s.xml?") + "q" * 2100
    serve(site, {"s.xml": urlset(at("/1"))})
    record = await read(lines(at("/none.xml"), url))
    assert [(file.outcome, file.signs) for file in record.files] == [
        (Outcome.ABSENT, ()),
        (Outcome.READ, (FINAL,)),
    ]


#: `Location` байтами latin-1: сырой — 427 байт, после процент-кодирования — 2427 знаков.
LATIN1 = b"https://site.example/t.xml?" + b"\xe9" * 400
A1518 = {
    "ровно 2048": moved(at("/t.xml?") + "q" * (2048 - len(at("/t.xml?")))),
    "длиннее границы": moved(at("/t.xml?") + "q" * 2100),
    "latin-1 короче 2048 байт": Reply(301, headers={"Location": cast(str, LATIN1)}),
}


@pytest.mark.parametrize("reply", A1518.values(), ids=A1518.keys())
async def test_a1518_redirect_over_the_bound(site: RobotsSite, reply: Reply) -> None:
    """A1518: перенаправление на адрес длиннее границы и `Location` с байтами latin-1, сырой короче
    2048 байт, после процент-кодирования — 2048 знаков и длиннее: «не прочитан: адрес
    перенаправления — 2048 знаков и длиннее», по длинному адресу запроса нет; карты нет — дальше
    типичные адреса."""
    serve(site, {"s.xml": reply})
    record = await read(lines(S_XML))
    assert (record.files[0].reason, requested(site)) == (REDIRECT, [S_XML, *GUESSED])


MIB = 1024 * 1024
#: Потолок ответа в тестах бюджета разбора: формула бюджета здесь выше его нижней границы.
C = 4 * MIB
#: Знак вне BMP: строка с ним — 4 байта на каждый свой знак.
ASTRAL = "\U0001f600"
#: Запись в ~2000 знаков со знаком вне BMP: в памяти вчетверо больше, чем в теле.
ASTRAL_RECORD = f"<url><loc>{at('/p/')}{ASTRAL}{'a' * 2000}</loc></url>"
#: Запись ASCII в ~200 знаков.
ASCII_RECORD = f"<url><loc>{at('/p/')}{'a' * 180}</loc></url>"
#: Первая запись с сущностью вне встроенных: ошибка разбора — поиск с её `<loc>`.
BROKEN = f"<url><loc>{at('/x')}&bad;</loc></url>"


def map_at_ceiling(record: str, first: str = "") -> bytes:
    """Карта у потолка `C`: `first`, затем записи `record` подряд, пока тело с концом корня не
    больше `C`."""
    head, tail = f'<urlset xmlns="{NS}">{first}'.encode(), b"</urlset>"
    one = record.encode()
    return head + one * ((C - len(head) - len(tail)) // len(one)) + tail


def parsed_with_peak(body: bytes) -> tuple[SitemapFile, int]:
    """Разбор с потолком `C` и пик `tracemalloc` сверх тела: тело создано до замера."""
    tracemalloc.start()
    try:
        result = parse(body, limit=C)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return result, peak


def kept(result: SitemapFile) -> int:
    """Память записей по `getsizeof`: запись, адрес, место в списке."""
    return sum(sys.getsizeof(entry) + sys.getsizeof(entry.url) + 8 for entry in result.entries)


#: Запись с коротким адресом и `lastmod` в ~2000 знаков со знаком вне BMP: память — у `lastmod`.
ASTRAL_LASTMOD = f"<url><loc>{at('/p/')}</loc><lastmod>{ASTRAL}{'1' * 2000}</lastmod></url>"


#: Строки текстовой карты по ~2000 знаков со знаком вне BMP — до потолка.
ASTRAL_TEXT = (f"{at('/p/')}{ASTRAL}{'a' * 2000}\n" * (C // 2040)).encode()
A1519 = {
    "как есть": (map_at_ceiling(ASTRAL_RECORD), False),
    "gzip": (map_at_ceiling(ASTRAL_RECORD), True),
    "lastmod": (map_at_ceiling(ASTRAL_LASTMOD), False),
    "поиск после ошибки": (map_at_ceiling(ASTRAL_RECORD, BROKEN), False),
    "текстовая карта": (ASTRAL_TEXT, False),
}


@pytest.mark.parametrize(("plain", "packed"), A1519.values(), ids=A1519.keys())
@body_watched
def test_a1519_astral_records_within_four_ceilings(plain: bytes, packed: bool) -> None:
    """A1519: карта у потолка из записей со знаком вне BMP — записи в памяти вчетверо больше тела:
    тело, разбор и записи — не выше четырёх потолков, сверх бюджета — «обрезан», записи до него
    есть; так же сжатая, с памятью у `lastmod`, поиском после ошибки и текстовой картой. Без
    границы — пик записей больше четырёх потолков сверх тела."""
    body = gzip.compress(plain, mtime=0) if packed else plain
    result, peak = parsed_with_peak(body)
    assert (peak + len(body) <= 4 * C, result.truncated, bool(result.entries)) == (True, True, True)


@pytest.mark.parametrize("first", ["", BROKEN], ids=["без ошибки", "ошибка в первой записи"])
@body_watched
def test_a1520_ascii_map_both_paths_without_body_copies(first: str) -> None:
    """A1520: ASCII-карта у потолка без ошибки и с ошибкой в первой записи (поиск после ошибки):
    тело, разбор и записи — не выше четырёх потолков; сверх записей — меньше половины потолка:
    копии тела или его хвоста нет; файл не «обрезан»."""
    result, peak = parsed_with_peak(map_at_ceiling(ASCII_RECORD, first))
    copies = peak - kept(result)
    assert (peak + C <= 4 * C, copies < C // 2, result.truncated) == (True, True, False)


def test_records_within_the_budget_are_not_truncated() -> None:
    """Записи со знаком вне BMP на 0,6 потолка — в памяти ≈2,4 потолка, в бюджете (четыре потолка
    без тела и запаса) и выше его нижней границы: файл не «обрезан», записи все."""
    head, one = f'<urlset xmlns="{NS}">'.encode(), ASTRAL_RECORD.encode()
    count = C * 6 // 10 // len(one)
    result = parse(head + one * count + b"</urlset>", limit=C)
    assert (result.truncated, len(result.entries)) == (False, count)


WHOLE = at("/p/") + ASTRAL + "a" * (C - 64)
SPACES = " " * (C - 64)
TEXT_LINES = {
    "строка во весь потолок": (WHOLE, {LONG: 1}, ()),
    "пробелы после адреса": (at("/a") + SPACES, {}, (Entry(at("/a")),)),
    "пробелы до адреса": (SPACES + at("/a"), {}, (Entry(at("/a")),)),
}


@pytest.mark.parametrize(("line", "drops", "entries"), TEXT_LINES.values(), ids=TEXT_LINES.keys())
@body_watched
def test_text_map_line_of_the_whole_body_is_not_copied(
    line: str, drops: dict[str, int], entries: tuple[Entry, ...]
) -> None:
    """Текстовая карта из одной строки во весь потолок — без копии строки и без её раскладки:
    со знаком вне BMP — отсев «2048 знаков и длиннее»; адрес с пробелами до или после во весь
    потолок — запись; сверх тела — меньше половины потолка."""
    result, peak = parsed_with_peak(line.encode())
    assert (dropped(result), result.entries, peak < C // 2) == (drops, entries, True)


@pytest.mark.parametrize(
    ("signs", "drop"),
    [(2047, Drop.NOT_URL.value), (2048, LONG), (2049, LONG)],
    ids=["2047 знаков, 8188 байт", "2048 знаков, 8192 байта", "2049 знаков"],
)
def test_text_line_long_by_bytes_is_long_by_signs(signs: int, drop: str) -> None:
    """Строка текстовой карты не адрес из знаков вне BMP (4 байта на знак): 2047 знаков — «не
    адрес», 2048 и длиннее — «2048 знаков и длиннее»: граница байт без раскладки — четыре байта на
    знак."""
    assert dropped(parse((ASTRAL * signs).encode(), limit=LIMIT)) == {drop: 1}


@pytest.mark.parametrize(
    "record",
    [
        f"<url><loc>{ASTRAL}{'a' * (C - 200)}</loc></url>",
        f"<url><loc>{at('/a')}</loc><lastmod>{ASTRAL}{'a' * (C - 200)}</lastmod></url>",
    ],
    ids=["loc", "lastmod"],
)
@body_watched
def test_giant_field_is_charged_to_the_budget(record: str) -> None:
    """Поле записи во весь потолок со знаком вне BMP — текст поля в счёт бюджета разбора: сверх —
    «обрезан»; тело, разбор и записи — не выше четырёх потолков."""
    body = f'<urlset xmlns="{NS}">{record}</urlset>'.encode()
    result, peak = parsed_with_peak(body)
    assert (peak + len(body) <= 4 * C, result.truncated) == (True, True)


@body_watched
def test_giant_token_is_charged_to_the_budget() -> None:
    """Записи со знаком вне BMP на 0,6 потолка, за ними комментарий во весь остаток — лексема в
    буфере expat (до четырёх её длин на росте) в счёт бюджета разбора: сверх — «обрезан»; тело,
    разбор и записи — не выше четырёх потолков."""
    head, one = f'<urlset xmlns="{NS}">'.encode(), ASTRAL_RECORD.encode()
    records = one * (C * 6 // 10 // len(one))
    token = b"<!--" + b"a" * (C - len(head) - len(records) - 64) + b"--></urlset>"
    body = head + records + token
    result, peak = parsed_with_peak(body)
    assert (peak + len(body) <= 4 * C, result.truncated) == (True, True)


@pytest.mark.parametrize(
    ("size", "truncated"),
    [(2 * MIB + 64 * 1024, True), (2 * MIB + 60, False)],
    ids=["несъеденного на кусок больше 2 МиБ", "несъеденного ровно 2 МиБ"],
)
def test_expat_buffer_is_charged_four_times_the_token(size: int, truncated: bool) -> None:
    """Лексема в буфере expat — в счёт бюджета вчетверо (рост буфера, замер Ч4.1б), несъеденное —
    от её начала (байт 60) до конца последнего куска: при бюджете на нижней границе 8 МиБ тело,
    где несъеденного 2 МиБ и кусок, — «обрезано», где ровно 2 МиБ (вчетверо — ровно бюджет) —
    нет."""
    head, tail = f'<urlset xmlns="{NS}"><!--'.encode(), b"--></urlset>"
    body = head + b"a" * (size - len(head) - len(tail)) + tail
    assert (len(body), parse(body, limit=len(body)).truncated) == (size, truncated)


def test_long_comment_inside_the_map_is_not_charged() -> None:
    """Комментарий в 256 КиБ посреди ASCII-карты у потолка: пока expat его копит, места разобранного
    нет (-1) — несъеденное считается от последнего известного места, а не от начала: файл не
    «обрезан», записи все."""
    one = ASCII_RECORD.encode()
    half = one * (C // 2 // len(one))
    comment = b"<!--" + b"c" * (256 * 1024) + b"-->"
    head, tail = f'<urlset xmlns="{NS}">'.encode(), b"</urlset>"
    result = parse(head + half + comment + half + tail, limit=C)
    assert (result.truncated, len(result.entries)) == (False, 2 * (C // 2 // len(one)))


def test_inflated_over_the_ceiling_is_exactly_the_ceiling() -> None:
    """Распаковка сверх потолка — ровно потолок байт и «обрезан»: выдача шагами переходит предел на
    шаг, лишнее до разбора и бюджета не доходит."""
    plain = bytes(range(256)) * 1200
    inflated = inflate(gzip.compress(plain, mtime=0), 100_000)
    assert (inflated.data, inflated.cut) == (plain[:100_000], True)


def nested(name: str, count: int = 50_000) -> bytes:
    """Индекс из `count` своих файлов индекса `/<name>/<номер>😀.xml`: знак вне BMP в каждом."""
    return index(*(at(f"/{name}/{number:05d}{ASTRAL}.xml") for number in range(count)))


async def test_a1511_index_queue_bounded(site: RobotsSite, monkeypatch: pytest.MonkeyPatch) -> None:
    """A1511: индекс индексов — в каждом файле 50 000 своих адресов со знаком вне BMP, файлов
    больше предела 4: очередь — не длиннее 3, виденных — 4 (не больше предела), четыре запроса,
    «не дочитан: файлов больше 4»."""
    sizes: list[tuple[int, int]] = []

    class Watched(sitemap_read._Reading):
        def _enqueue(self, url: str, source: sitemap_read.Source) -> None:
            super()._enqueue(url, source)
            sizes.append((len(self.queue), len(self.seen)))

    monkeypatch.setattr(sitemap_read, "_Reading", Watched)
    inner = {f"a/{number:05d}{ASTRAL}.xml": nested(f"b{number}") for number in range(3)}
    serve(site, {"s.xml": nested("a"), **inner})
    record = await read(lines(S_XML), files=4)
    assert (max(size[0] for size in sizes), max(size[1] for size in sizes)) == (3, 4)
    assert requested(site) == [S_XML, *(str(httpx.URL(at(f"/{name}"))) for name in inner)]
    assert record.end == "не дочитан: файлов больше 4"


async def test_a1512_two_passes_families(site: RobotsSite) -> None:
    """A1512: индекс — чужие и длинные адреса вперемешку с годными и в конце, за срезом; повтор
    `p-1` дважды подряд: отсев посчитан по всему файлу (два чужих, два длинных), годные — по кругу
    семей `p-`, `q-`, `r-` до остатка 4, повтор — один раз и круга не занимает (`p-2`, а не
    `q-2`)."""
    own_files = ("p-1", "q-1", "r-1", "p-2", "q-2", "p-3")
    entries = [
        at("/p-1.xml"),
        "https://other.example/x-1.xml",
        address(2048, "/l/"),
        at("/p-1.xml"),
        at("/p-1.xml"),
        *(at(f"/{name}.xml") for name in own_files[1:]),
        "https://other.example/x-2.xml",
        address(2049, "/l/"),
    ]
    serve(site, {"s.xml": index(*entries)})
    record = await read(lines(S_XML), files=5)
    assert requested(site) == [S_XML, *(at(f"/{name}.xml") for name in own_files[:4])]
    assert record.dropped == {FOREIGN_MAP: 2, LONG: 2}
    assert record.end == "не дочитан: файлов больше 5"


async def test_index_of_exactly_the_rest_is_read_whole(site: RobotsSite) -> None:
    """Без номера: в индексе годных ровно на остаток предела 4 и повтор в конце — среза нет: три
    файла запрошены, чтение не «не дочитан»."""
    names = ("p-1", "q-1", "r-1")
    serve(site, {"s.xml": index(*(at(f"/{name}.xml") for name in (*names, "q-1")))})
    record = await read(lines(S_XML), files=4)
    assert (requested(site), record.end) == ([S_XML, *(at(f"/{name}.xml") for name in names)], "")


async def test_seen_address_gives_its_family_no_turn(site: RobotsSite) -> None:
    """Без номера: `p-1.xml` уже в очереди из robots.txt, индекс перечисляет его первым, затем
    `q-1.xml` и `p-2.xml`: виденный в семьи не идёт, и первой ходит семья `q-` — как прежде."""
    serve(site, {"s.xml": index(at("/p-1.xml"), at("/q-1.xml"), at("/p-2.xml"))})
    await read(lines(S_XML, at("/p-1.xml")))
    assert requested(site) == [S_XML, *(at(f"/{name}.xml") for name in ("p-1", "q-1", "p-2"))]


async def test_url_limit_end_stays_after_a_cut_index(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: индекс трёх карт при пределе файлов 3 срезан на третьей, а предел адресов 1100
    кончает чтение на второй карте: причина конца — «адресов больше 1100», срез её не
    переписывает."""
    crawl_env(monkeypatch, SITEMAP_MAX_URLS="1100")
    pages = {f"{name}.xml": urlset(*(at(f"/{name}/{n}") for n in range(800))) for name in "abc"}
    serve(site, {"s.xml": index(*(at(f"/{name}") for name in pages)), **pages})
    record = await read(lines(S_XML), files=3)
    assert (len(record.pages), record.end) == (1100, "не дочитан: адресов больше 1100")


def page_bytes(url: str, lastmod: str | None = None) -> int:
    """Память страницы по счёту К7: запись, адрес, путь от `own`, `lastmod`, место 64 байта."""
    path = cast("str", own(url))
    page = Page(url, path, lastmod)
    extra = sys.getsizeof(lastmod) if lastmod is not None else 0
    return sys.getsizeof(page) + sys.getsizeof(url) + sys.getsizeof(path) + extra + 64


def filling(budget: int) -> list[tuple[str, str | None]]:
    """Страницы со знаками вне BMP (160 — ниже границы адреса после кодирования), последняя — с
    `lastmod` такой длины, чтобы память страниц была ровно `budget`."""
    pages = [(at(f"/{n:04d}/" + ASTRAL * 160), None) for n in range(budget // 3000)]
    rest = budget - sum(page_bytes(url) for url, _ in pages)
    signs = max(k for k in range(169) if page_bytes(at("/last/" + ASTRAL * k), "x") <= rest)
    url = at("/last/" + ASTRAL * signs)
    lastmod = "9" * (rest - page_bytes(url, ""))
    return [*pages, (url, lastmod)]


def dated(pages: list[tuple[str, str | None]]) -> bytes:
    """Карта: `loc` и, где дан, `lastmod`."""
    records = "".join(
        f"<url><loc>{url}</loc>" + (f"<lastmod>{lastmod}</lastmod>" if lastmod else "") + "</url>"
        for url, lastmod in pages
    )
    return f'<urlset xmlns="{NS}">{records}</urlset>'.encode()


@pytest.mark.parametrize("more", [0, 1], ids=["ровно бюджет", "страница сверх"])
async def test_a1510_pages_over_the_budget(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch, more: int
) -> None:
    """A1510: бюджет страниц подменён на 1 МиБ; страницы со знаком вне BMP и `lastmod` — ровно
    на бюджет: все в записи, чтение полное; страница сверх — конец «не дочитан: страницы карты
    больше 1 МиБ», она не в записи, запись не полная."""
    monkeypatch.setattr(sitemap_read, "PAGES_MIB", 1)
    pages = filling(1024 * 1024)
    assert sum(page_bytes(url, lastmod) for url, lastmod in pages) == 1024 * 1024
    extra = [(at("/over"), None)] * more
    serve(site, {"s.xml": dated([*pages, *extra])})
    record = await read(lines(S_XML))
    end = "не дочитан: страницы карты больше 1 МиБ" if more else ""
    assert (len(record.pages), record.end, record.complete) == (len(pages), end, not more)


#: Модули процесса worker в группе копии — главный процесс rq и процесс задачи после импорта, МиБ:
#: верх проб К13 (decisions, «Замеры К13»).
MODULES_MIB = 98.2


def traced(make: Callable[[], object]) -> int:
    """Пик `tracemalloc`, пока `make` строит и держит своё, байт."""
    tracemalloc.start()
    try:
        kept = make()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    del kept
    return peak


def index_queue() -> object:
    """Очередь индекса и виденные у верхнего предела файлов: адреса у границы, все знаки вне BMP —
    4 байта на знак."""
    urls = [f"{i:04d}" + ASTRAL * (ADDRESS_MAX - 5) for i in range(SITEMAP_FILES_MAX)]
    return deque((url, Source.INDEX) for url in urls), set(urls)


def letters(number: int) -> str:
    """Число буквами `a`–`j`: семья — имя без цифр, у разных чисел имена разные."""
    return "".join(chr(ord("a") + int(digit)) for digit in str(number))


def all_families() -> object:
    """Оба прохода индекса во весь предел записей: каждая запись — своя семья."""
    families = Families(MAX_ENTRIES)
    for i in range(MAX_ENTRIES):
        families.add(i, at(f"/{letters(i)}.xml"))
    assert sum(1 for _ in families.rounds(lambda _at: True)) == MAX_ENTRIES
    return families


@body_watched
async def test_a1521_upper_settings_fit(site: RobotsSite) -> None:
    """A1521: у верхних настроек — потолок 16 МиБ, предел файлов 1024 — модули процесса (проба
    К13), разбор файла (четыре потолка, К12), бюджет страниц (К7), запас очереди индекса (К8) и
    записи негодных строк `Sitemap` (К10) — не выше трёх четвертей лимита копии worker из
    `docker-compose.prod.yml`. Семьи индекса (К8) — внутри разбора: их место в счёте бюджета К12
    (`FAMILY_BYTES` на запись) не меньше их памяти."""
    raw = compose_file("docker-compose.prod.yml")["services"]["worker"]["mem_limit"]
    assert raw.endswith("m"), raw
    short = "".join(f"Sitemap:x{i:x}\n" for i in range(robots.LIMIT // 10))
    text = short[: short.rindex("\n", 0, robots.LIMIT) + 1]
    families = traced(all_families)
    assert families <= FAMILY_BYTES * MAX_ENTRIES, round(families / MAX_ENTRIES)
    parts = {
        "модули": int(MODULES_MIB * MIB),
        "разбор": 4 * RESPONSE_CAP_MAX,
        "страницы": PAGES_MIB * MIB,
        "очередь": traced(index_queue),
    }
    tracemalloc.start()
    try:
        robots_txt = robots_file(text)
        record = await read(robots_txt)
        parts["строки"] = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert len(record.files) > 30_000
    shown = {name: round(size / MIB, 1) for name, size in parts.items()}
    assert sum(parts.values()) <= int(raw[:-1]) * MIB * 3 // 4, shown


class Fresh(httpx.AsyncByteStream):
    """Тело Сайта кусками по 64 КиБ: клиент собирает своё тело, как из сети, — оно в замере."""

    def __init__(self, body: bytes) -> None:
        self.body = body

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for start in range(0, len(self.body), 64 * 1024):
            yield self.body[start : start + 64 * 1024]


def wide_index() -> bytes:
    """Индекс у потолка `C` во весь предел записей: в каждой записи один знак вне BMP (строка —
    вчетверо больше тела), у каждой своя семья."""
    head, tail = f'<sitemapindex xmlns="{NS}">', "</sitemapindex>"
    room = (C - len(head) - len(tail)) // MAX_ENTRIES
    parts = []
    for i in range(MAX_ENTRIES):
        stem, end = f"<sitemap><loc>{at('/')}{letters(i)}{ASTRAL}", ".xml</loc></sitemap>"
        parts.append(stem + "z" * (room - len(stem.encode()) - len(end)) + end)
    return (head + "".join(parts) + tail).encode()


@body_watched
async def test_index_with_families_within_four_ceilings(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх примеров: индекс у потолка `C` — тело, записи и семьи обоих проходов вместе не выше
    четырёх потолков (К12, К8): место семей — в счёте бюджета записей индекса."""
    crawl_env(monkeypatch, MAX_RESPONSE_BYTES=str(C))
    monkeypatch.setattr(httpx, "ByteStream", Fresh)
    serve(site, {"i.xml": wide_index()})
    tracemalloc.start()
    try:
        record = await read(lines(at("/i.xml")))
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert record.files[0].truncated
    assert peak <= 4 * C, round(peak / C, 2)


def test_families_share_only_at_an_index() -> None:
    """Сверх примеров: место семей в счёте бюджета — только у записей индекса (К13): карта из
    50 000 коротких записей у потолка `C` — целиком, индекс из тех же адресов — «обрезан»."""
    urls = [at(f"/{letters(i)}") for i in range(MAX_ENTRIES)]
    whole, cut = parse(urlset(*urls), limit=C), parse(index(*urls), limit=C)
    assert (len(whole.entries), whole.truncated, cut.truncated) == (MAX_ENTRIES, False, True)
