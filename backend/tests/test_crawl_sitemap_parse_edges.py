"""Разбор одного файла карты (Ч4.3а) — края, которые показали выжившие порчи D6 (2026-12-09).
Битые байты UTF-8 в пробе головы, в строке текстовой карты и в записи поиска — знак замены, не
исключение; отсев одной причины дважды — счёт 2; второе вхождение разделителя — у `find` и
`partition` первое; BOM текстовой карты и `cut` по умолчанию; поле записи — только прямо в ней;
поиск после вложенности глубже 32 — с места прерывания; числовая ссылка — только за `#` и цифрами
ASCII, имя на `X` — имя; конец комментария сразу за `<loc>` и в `<!-->`; корень до ошибки — в
комментарии из нескольких тегов, без атрибутов и пустой; поиск после корня — с его приставкой;
пространство имён с U+00A0; строка `ftp://`; члены gzip: первый больше шага, заголовок длиннее
окна входа, шаг при малом пределе. Каждый тест — под сторожем `WATCH` с."""

from __future__ import annotations

import gzip
import struct
import tracemalloc
import zlib
from collections.abc import Iterator

import pytest
from hang_guard import no_hang, watch_of

from ai_geo_audit.crawl.sitemap_parse import Drop, Entry, Kind, SitemapFile, parse

NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
LIMIT = 10 * 1024 * 1024
MIB = 1024 * 1024
#: Голый `&` в первой записи — ошибка разбора, записи за ней берёт поиск.
AFTER_ERROR = "\n<url><loc>https://site.example/?a=1&b=2</loc></url>"
AFTER_ERROR_SIGN = "XML не разобран: строка 2, столбец 38 — not well-formed (invalid token)"
FIRST = "https://site.example/?a=1&b=2"
TOO_DEEP = "XML не разобран: вложенность глубже 32"


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест модуля — под сторожем `WATCH` с, как тесты `test_crawl_sitemap_parse.py`."""
    with no_hang(watch_of(request.function)):
        yield


def urlset(records: str, space: str = NS) -> bytes:
    """Карта: записи внутри `<urlset>` с пространством имён `space` (протокола, если не сказано)."""
    return f'<urlset xmlns="{space}">{records}</urlset>'.encode()


def read(body: bytes) -> SitemapFile:
    """Разбор целого тела с пределом распаковки 10 МиБ."""
    return parse(body, limit=LIMIT, cut=False)


def map_of(
    *urls: str, signs: tuple[str, ...] = (), dropped: dict[Drop, int] | None = None
) -> SitemapFile:
    """Ожидание: карта с записями `urls` без `lastmod`, признаками и отсевом."""
    return SitemapFile(Kind.MAP, tuple(map(Entry, urls)), signs, dropped or {})


def searched(*urls: str, dropped: dict[Drop, int] | None = None) -> SitemapFile:
    """Ожидание поиска после `AFTER_ERROR`: её запись, затем `urls`, признак ошибки и отсев."""
    return map_of(FIRST, *urls, signs=(AFTER_ERROR_SIGN,), dropped=dropped)


def text_map(*urls: str, dropped: dict[Drop, int] | None = None) -> SitemapFile:
    """Ожидание: текстовая карта с записями `urls` и отсевом."""
    return SitemapFile(Kind.TEXT, tuple(map(Entry, urls)), dropped=dropped or {})


#: Текстовые карты с байтом `\xff` → записи: в первой строке (её видит проба головы — первые
#: 2048 байт) и в строке за 90 строками по 23 байта (2070 байт — за пробой).
BROKEN_TEXT = {
    "в первой строке": (
        b"https://site.example/a\xffb\nhttps://site.example/c\n",
        ("https://site.example/a�b", "https://site.example/c"),
    ),
    "за пробой головы": (
        b"https://site.example/1\n" * 90 + b"https://site.example/a\xffb\n",
        ("https://site.example/1",) * 90 + ("https://site.example/a�b",),
    ),
}


@pytest.mark.parametrize(("body", "taken"), list(BROKEN_TEXT.values()), ids=list(BROKEN_TEXT))
def test_broken_utf8_in_a_text_map_is_replaced(body: bytes, taken: tuple[str, ...]) -> None:
    """Сверх примеров: байт `\\xff` (не UTF-8) в строке текстовой карты — в первой строке и за
    пробой головы — знак замены U+FFFD в адресе, исключения нет; соседние строки — записи."""
    assert read(body) == text_map(*taken)


def test_broken_utf8_in_a_found_record_is_replaced() -> None:
    """Сверх примеров: байт `\\xff` в `loc` — ошибка разбора на нём, запись берёт поиск: знак
    замены U+FFFD в адресе, исключения нет."""
    body = f'<urlset xmlns="{NS}"><url><loc>https://site.example/a'.encode()
    sign = "XML не разобран: строка 1, столбец 93 — not well-formed (invalid token)"
    expected = map_of("https://site.example/a�b", signs=(sign,))
    assert read(body + b"\xffb</loc></url></urlset>") == expected


#: Запись поиска длиннее 64 КиБ.
LONG = "https://site.example/" + "a" * (64 * 1024)
#: Внешний DTD без объявлений (сущность вне встроенных разборщик пропускает) и две записи с такими
#: сущностями, третья — адрес.
SKIPPED_TWICE = (
    '<?xml version="1.0"?>\n<!DOCTYPE urlset SYSTEM "http://inner.test/dtd">\n'
    f'<urlset xmlns="{NS}"><url><loc>https://site.example/a&nbsp;b</loc></url>'
    "<url><loc>https://site.example/c&ext;</loc></url>"
    "<url><loc>https://site.example/ok</loc></url></urlset>"
).encode()


def test_two_drops_of_one_reason_count_two() -> None:
    """Сверх примеров: отсев — счёт, а не отметка. После ошибки две записи длиннее 64 КиБ —
    «длиннее 64 КиБ» — 2; внешний DTD и две записи с пропущенными сущностями `&nbsp;` и `&ext;` —
    «сущность вне встроенных» — 2, запись `…/ok` — адрес, признаков нет."""
    long = read(urlset(AFTER_ERROR + f"<url><loc>{LONG}</loc></url><url><loc>{LONG}b</loc></url>"))
    skipped = read(SKIPPED_TWICE)
    assert (long, skipped) == (
        searched(dropped={Drop.LONG: 2}),
        map_of("https://site.example/ok", dropped={Drop.ENTITY: 2}),
    )


#: Записи после `AFTER_ERROR` с разделителем дважды → адреса поиска за её записью.
SECOND_SEPARATOR = {
    "`-->` в CDATA за концом комментария": (
        "<!-- <loc>https://site.example/b</loc> --> <![CDATA[ --> <loc>https://site.example/c</loc>"
        " ]]><url><loc>https://site.example/d</loc></url>",
        ("https://site.example/d",),
    ),
    "второй `</loc>` в куске": (
        "<url><loc>https://site.example/a</loc>x</loc></url>",
        ("https://site.example/a",),
    ),
    "`]]>` за концом CDATA": (
        "<url><loc><![CDATA[https://site.example/a]]>p]]>q</loc></url>",
        ("https://site.example/ap]]>q",),
    ),
    "`;` за ссылкой": (
        "<url><loc>https://site.example/?a=1&amp;b=2;c</loc></url>",
        ("https://site.example/?a=1&b=2;c",),
    ),
}


@pytest.mark.parametrize(
    ("records", "taken"), list(SECOND_SEPARATOR.values()), ids=list(SECOND_SEPARATOR)
)
def test_search_ends_at_the_first_separator(records: str, taken: tuple[str, ...]) -> None:
    """Сверх примеров: после ошибки разделитель дважды — конец разметки, записи, CDATA и имени
    ссылки — первый за началом. Комментарий кончается первым `-->`, и `-->` в CDATA за ним — текст
    CDATA: `…/b` и `…/c` — не записи; запись — до первого `</loc>`; CDATA — до первого `]]>`,
    второй — текст адреса; имя ссылки — до первого `;`."""
    assert read(urlset(AFTER_ERROR + records)) == searched(*taken)


def test_text_map_bom_is_not_in_the_first_address() -> None:
    """Сверх примеров: текстовая карта с BOM UTF-8 в начале — первая строка — адрес без BOM."""
    body = b"\xef\xbb\xbfhttps://site.example/a\nhttps://site.example/b\n"
    assert read(body) == text_map("https://site.example/a", "https://site.example/b")


def test_parse_without_cut_reads_a_whole_body() -> None:
    """Сверх примеров: `parse` без `cut` — тело целое: последняя строка без перевода — запись,
    «обрезан» нет."""
    result = parse(b"https://site.example/a\nhttps://site.example/b", limit=LIMIT)
    assert result == text_map("https://site.example/a", "https://site.example/b")


def test_text_map_line_with_another_scheme_is_not_a_url() -> None:
    """Сверх примеров. Спека: «строка, которую `clean_url` не делает адресом `http` или `https`, —
    в отсев «не адрес»»: `ftp://site.example/f` с хостом — отсев, `https://…/h` — запись."""
    result = read(b"ftp://site.example/f\nhttps://site.example/h\n")
    assert result == text_map("https://site.example/h", dropped={Drop.NOT_URL: 1})


#: Карты с `loc` не прямо в записи → записи.
NOT_FIELDS = {
    "`loc` элемента в записи": (
        "<url><loc>https://site.example/real</loc><x><loc>https://site.example/inner</loc></x></url>",
        "https://site.example/real",
    ),
    "`loc` вне записи после записи": (
        "<url><loc>https://site.example/a</loc></url><loc>https://site.example/b</loc>",
        "https://site.example/a",
    ),
}


@pytest.mark.parametrize(("records", "taken"), list(NOT_FIELDS.values()), ids=list(NOT_FIELDS))
def test_loc_not_directly_in_a_record_is_not_a_field(records: str, taken: str) -> None:
    """Сверх примеров. Спека: «запись — `loc` внутри `url` или `sitemap`»: `loc` элемента `<x>` в
    записи после её `loc` — не поле, адрес — свой `loc`; `loc` вне записи после записи — не
    запись; признаков нет."""
    assert read(urlset(records)) == map_of(taken)


def test_namespace_with_nbsp_is_one_name() -> None:
    """Сверх примеров: пространство имён карты с U+00A0 внутри (`http://site.example/ns` U+00A0 `x`)
    — одно имя: имя элемента режется только по пробелу, карта и запись `…/a`."""
    body = urlset("<url><loc>https://site.example/a</loc></url>", "http://site.example/ns x")
    assert read(body) == map_of("https://site.example/a")


def test_search_after_too_deep_nesting_starts_at_the_cut() -> None:
    """Сверх примеров: запись `…/a`, за ней 40 вложенных `<a>` — признак «XML не разобран:
    вложенность глубже 32», поиск — с места прерывания: `…/a` — одна запись, не две."""
    body = urlset("<url><loc>https://site.example/a</loc></url>" + "<a>" * 40 + "</a>" * 40)
    assert read(body) == map_of("https://site.example/a", signs=(TOO_DEEP,))


#: Корень прочитан разбором, ошибка — в первой записи → признак и запись поиска за первой.
PREFIX_FORMS = {
    "приставка ns0": (
        f'<ns0:urlset xmlns:ns0="{NS}"><ns0:url><ns0:loc>{FIRST}</ns0:loc></ns0:url>'
        "<ns0:url><ns0:loc>https://site.example/p</ns0:loc></ns0:url>"
        "<url><loc>https://site.example/bare</loc></url></ns0:urlset>",
        "XML не разобран: строка 1, столбец 114 — not well-formed (invalid token)",
        "https://site.example/p",
    ),
    "без пространства имён": (
        f"<urlset>{AFTER_ERROR}<url><loc>https://site.example/n</loc></url></urlset>",
        AFTER_ERROR_SIGN,
        "https://site.example/n",
    ),
}


@pytest.mark.parametrize(
    ("body", "sign", "taken"), list(PREFIX_FORMS.values()), ids=list(PREFIX_FORMS)
)
def test_search_after_the_root_uses_its_prefix(body: str, sign: str, taken: str) -> None:
    """Сверх примеров: корень прочитан разбором, ошибка — в первой записи: поиск — с приставкой
    корня из разбора: `ns0:loc` — записи, `loc` без приставки — нет; у корня без пространства
    имён — `loc`."""
    assert read(body.encode()) == map_of(FIRST, taken, signs=(sign,))


@pytest.mark.parametrize("ref", ["&a38;", "&#٣٨;", "&Xy;"])
def test_search_drops_names_that_are_not_references(ref: str) -> None:
    """Сверх примеров: после ошибки `&a38;` (цифры без `#`), `&#٣٨;` (цифры не ASCII) и `&Xy;`
    (имя на `X`) — не числовые ссылки, а иные сущности: отсев «сущность вне встроенных»."""
    records = f"<url><loc>https://site.example/x{ref}y</loc></url>"
    assert read(urlset(AFTER_ERROR + records)) == searched(dropped={Drop.ENTITY: 1})


#: Комментарий после `AFTER_ERROR`, его конец — до записи `…/b`.
COMMENT_ENDS = {
    "`-->` сразу за `<loc>`": "<!-- <loc>--> ",
    "`<!-->` в открытом комментарии": "<!-- x <!--> ",
}


@pytest.mark.parametrize("comment", list(COMMENT_ENDS.values()), ids=list(COMMENT_ENDS))
def test_search_sees_the_end_of_a_comment(comment: str) -> None:
    """Сверх примеров: после ошибки комментарий кончается `-->` сразу за `<loc>` в нём и `-->`
    из `<!-->` внутри него (`<!` — текст комментария): запись `…/b` за ним — запись."""
    records = comment + "<url><loc>https://site.example/b</loc></url>"
    assert read(urlset(AFTER_ERROR + records)) == searched("https://site.example/b")


#: Ошибка разбора до корня → вид и записи поиска.
ROOTS_BEFORE = {
    "тег корня в комментарии из нескольких тегов": (
        f'<!-- <a> <urlset> --> &x; <sitemapindex xmlns="{NS}"><sitemap>'
        "<loc>https://site.example/s.xml</loc></sitemap></sitemapindex>",
        SitemapFile(
            Kind.INDEX,
            (Entry("https://site.example/s.xml"),),
            ("XML не разобран: строка 1, столбец 23 — not well-formed (invalid token)",),
        ),
    ),
    "корень без атрибутов": (
        "&x;<urlset><url><loc>https://site.example/a</loc></url></urlset>",
        map_of(
            "https://site.example/a",
            signs=("XML не разобран: строка 1, столбец 1 — not well-formed (invalid token)",),
        ),
    ),
    "пустой корень": (
        "&x;<urlset/>",
        map_of(signs=("XML не разобран: строка 1, столбец 1 — not well-formed (invalid token)",)),
    ),
}


@pytest.mark.parametrize(("body", "expected"), list(ROOTS_BEFORE.values()), ids=list(ROOTS_BEFORE))
def test_root_after_an_error_before_it(body: str, expected: SitemapFile) -> None:
    """Сверх примеров: ошибка до корня — корень — первый тег-элемент вне комментария: `<urlset>`
    в комментарии за другим тегом — текст, корень — `<sitemapindex>`; корень без атрибутов и
    пустой `<urlset/>` — карта."""
    assert read(body.encode()) == expected


#: Два члена gzip подряд: в первом — голова карты, 100 000 пробелов и запись `…/a` (распакованное
#: больше шага 64 КиБ, вход члена дочитывается хвостом), во втором — запись `…/b` и конец корня.
TWO_MEMBERS = gzip.compress(
    f'<urlset xmlns="{NS}">'.encode()
    + b" " * 100_000
    + b"<url><loc>https://site.example/a</loc></url>",
    mtime=0,
) + gzip.compress(b"<url><loc>https://site.example/b</loc></url></urlset>", mtime=0)


def test_member_bigger_than_a_step_ends_where_the_next_begins() -> None:
    """Сверх примеров: два члена gzip, первый распаковывается больше шага 64 КиБ — второй найден
    на своём месте: записи `…/a` и `…/b`, признаков нет."""
    assert read(TWO_MEMBERS) == map_of("https://site.example/a", "https://site.example/b")


def named_member(data: bytes, name: int) -> bytes:
    """Член gzip с именем файла (`FNAME`) из `name` букв в заголовке."""
    deflate = zlib.compressobj(9, zlib.DEFLATED, -15)
    stream = deflate.compress(data) + deflate.flush()
    header = b"\x1f\x8b\x08\x08\0\0\0\0\0\xff" + b"n" * name + b"\0"
    return header + stream + struct.pack("<II", zlib.crc32(data), len(data))


def test_gzip_header_longer_than_the_input_window() -> None:
    """Сверх примеров: член gzip с именем файла в 5000 букв — заголовок длиннее окна входа 4 КиБ,
    первое окно не даёт ни байта, и член читается дальше: запись `…/a`, признаков нет."""
    body = named_member(urlset("<url><loc>https://site.example/a</loc></url>"), 5000)
    assert read(body) == map_of("https://site.example/a")


def test_inflate_step_stops_at_a_small_limit() -> None:
    """Сверх примеров, сторож памяти. Спека: «распаковка — шагами с пределом выдачи». 8 МиБ нулей
    сжатием (8 КиБ; окно входа 4 КиБ — около 4 МиБ выдачи) при пределе 1000 байт — «обрезан», пик
    (`tracemalloc`) ниже 1 МиБ, замер — 46 КиБ: шаг не больше остатка предела."""
    body = gzip.compress(bytes(8 * MIB), mtime=0)
    tracemalloc.start()
    try:
        result = parse(body, limit=1000, cut=False)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert (result.truncated, peak < MIB) == (True, True)
