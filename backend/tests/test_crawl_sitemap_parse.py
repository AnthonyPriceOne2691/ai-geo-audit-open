"""Разбор одного файла карты (A570–A574): вид по корню, записи с раскрытыми сущностями, CDATA и
приставкой корня; объявленные сущности — отказ, битая разметка — поиск после ошибки за миллисекунды;
сжатие — по сигнатуре, с пределом и членами подряд; пределы записей и обрезанное тело. Сверх
примеров спеки — края порогов: 50 000 записей, `<` на 512-м и 513-м знаке, распаковка ровно до
предела, нули после члена, вложенность 32 и 33, запись в записи; поиск после ошибки — CDATA и
ссылки, текст с `<`, негодные числовые ссылки, края Char XML 1.0 и правила Name, CDATA с текстом,
U+00A0, незакрытый комментарий и ошибка в нём, разметка в разметке; сторожа памяти поиска и
вложенности; корень от начала тела и до его конца, окно корня от места отказа на DTD; память и
U+00A0 текстовой карты; член gzip с неверной суммой и оборванный не первым, обрыв внутри адреса;
внешняя сущность после отказа на DTD; обрезанное тело с битым сжатием. Каждый тест — под сторожем
`WATCH` с, сторожа памяти — `BODY_WATCH` с."""

from __future__ import annotations

import gzip
import random
import socket
import time
import tracemalloc
import zlib
from collections.abc import Iterator

import mutation_db
import pytest
from hang_guard import body_watched, no_hang, watch_of

from ai_geo_audit.crawl.sitemap_parse import Drop, Entry, Kind, SitemapFile, parse

NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
IMAGE = "http://www.google.com/schemas/sitemap-image/1.1"
LIMIT = 10 * 1024 * 1024
MIB = 1024 * 1024
TOO_MANY = "больше 50 000 адресов — взяты первые 50 000"
REFUSED = "объявление сущностей в DTD — не читается"
JUNK = "после сжатых данных — не gzip: остаток не читается"
TORN = "сжатый файл (gzip) оборван"
THREE = (
    "<url><loc>https://site.example/a</loc></url>"
    "<url>\n  <loc>\n https://site.example/b \n</loc>\n<lastmod>2026-11-30</lastmod></url>"
    "<url><loc><![CDATA[https://site.example/c?x=1&y=2]]></loc></url>"
)
THREE_ENTRIES = (
    Entry("https://site.example/a"),
    Entry("https://site.example/b", "2026-11-30"),
    Entry("https://site.example/c?x=1&y=2"),
)


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест модуля — под сторожем `WATCH` с, сторож памяти (`body_watched`) — `BODY_WATCH` с:
    порча условия выхода из цикла разбора падает своей причиной, а не уходит в срок порчи (CI №79,
    порчи 31 и 32 `_member`)."""
    with no_hang(watch_of(request.function)):
        yield


def urlset(records: str, attrs: str = f' xmlns="{NS}"') -> bytes:
    """Карта: записи внутри `<urlset>` с пространством имён протокола, если не сказано иное."""
    return f"<urlset{attrs}>{records}</urlset>".encode()


def read(body: bytes, *, limit: int = LIMIT, cut: bool = False) -> SitemapFile:
    """Разбор с пределом распаковки 10 МиБ, если не сказано иное."""
    return parse(body, limit=limit, cut=cut)


def urls(result: SitemapFile) -> list[str]:
    """Адреса записей по порядку."""
    return [entry.url for entry in result.entries]


def kinds(result: SitemapFile) -> list[str]:
    """Признаки без подробностей — текст до первого двоеточия."""
    return [sign.split(":")[0] for sign in result.signs]


def timed(body: bytes) -> tuple[SitemapFile, float]:
    """Разбор и его время по часам процесса."""
    started = time.perf_counter()
    result = read(body)
    return result, time.perf_counter() - started


def traced(body: bytes) -> tuple[SitemapFile, int]:
    """Разбор и пик памяти (`tracemalloc`) за него, байт: тело создано до начала слежения."""
    tracemalloc.start()
    try:
        return read(body), tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


PREFIXED = THREE.replace("<url>", "<ns0:url>").replace("</url>", "</ns0:url>")
FORMS = {
    "пространство имён протокола": urlset(THREE),
    "приставка ns0": f'<ns0:urlset xmlns:ns0="{NS}">'.encode()
    + PREFIXED.replace("loc>", "ns0:loc>").replace("lastmod>", "ns0:lastmod>").encode()
    + b"</ns0:urlset>",
    "без пространства имён": urlset(THREE, ""),
}


@pytest.mark.parametrize("body", list(FORMS.values()), ids=list(FORMS))
def test_a570_three_records_with_spaces_lastmod_and_cdata(body: bytes) -> None:
    """A570: карта из трёх записей — с пробелами и переводами строки вокруг адреса, с `lastmod`
    у своей записи, CDATA; с приставкой `ns0:` и без пространства имён — те же записи."""
    assert read(body) == SitemapFile(Kind.MAP, THREE_ENTRIES)


def test_a570_entities_in_the_address_are_expanded() -> None:
    """A570: `&amp;`, `&#38;` и `&#x26;` в адресе — знак `&`, признаков нет."""
    body = urlset("<url><loc>https://site.example/q?a=1&amp;b=2&#38;c=3&#x26;d=4</loc></url>")
    result = read(body)
    assert (urls(result), result.signs) == (["https://site.example/q?a=1&b=2&c=3&d=4"], ())


#: Адрес `https://site.example/n` с U+00A0 по краям: U+00A0 — не пробел XML.
NBSP_URL = "\xa0https://site.example/n\xa0"


def test_a570_only_xml_spaces_are_stripped() -> None:
    """A570: запись, чей `loc` — `https://site.example/n` с U+00A0 по краям, — U+00A0 в адресе: по
    краям снимаются только пробелы XML (пробел и перевод строки вокруг сняты); признаков нет."""
    body = urlset(f"<url><loc> {NBSP_URL}\n</loc></url>")
    assert read(body) == SitemapFile(Kind.MAP, (Entry(NBSP_URL),))


def test_a570_image_loc_is_not_a_record() -> None:
    """A570: `image:loc` внутри записи — не адрес страницы, свой `loc` — запись."""
    body = urlset(
        "<url><loc>https://site.example/own</loc><image:loc>https://site.example/d.png</image:loc>"
        "<image:image><image:loc>https://site.example/i.png</image:loc></image:image></url>",
        f' xmlns="{NS}" xmlns:image="{IMAGE}"',
    )
    assert read(body) == SitemapFile(Kind.MAP, (Entry("https://site.example/own"),))


def test_a571_index_records_with_lastmod() -> None:
    """A571: индекс из двух `<sitemap>` — вид «индекс», два адреса со своим `lastmod`."""
    body = (
        f'<sitemapindex xmlns="{NS}"><sitemap><loc>https://site.example/s1.xml</loc>'
        "<lastmod>2026-11-01</lastmod></sitemap><sitemap><loc>https://site.example/s2.xml</loc>"
        "<lastmod>2026-11-02</lastmod></sitemap></sitemapindex>"
    ).encode()
    assert read(body) == SitemapFile(
        Kind.INDEX,
        (
            Entry("https://site.example/s1.xml", "2026-11-01"),
            Entry("https://site.example/s2.xml", "2026-11-02"),
        ),
    )


def test_a571_text_map_lines_split_only_by_newline() -> None:
    """A571: текстовая карта — три адреса через `\\r\\n`, пустая строка, `not a url` и адрес с
    U+2028 в пути: четыре записи, U+2028 строку не режет (L305), отсев «не адрес» — 1."""
    body = (
        "https://site.example/1\r\nhttps://site.example/2\r\nhttps://site.example/3\r\n\r\n"
        "not a url\r\nhttps://site.example/a b\r\n"
    ).encode()
    result = read(body)
    assert (result.kind, urls(result), result.dropped) == (
        Kind.TEXT,
        [*(f"https://site.example/{n}" for n in (1, 2, 3)), "https://site.example/a b"],
        {"не адрес": 1},
    )


HTML = (
    "<!DOCTYPE html>\n<html><head><title>x</title></head><body>"
    + "".join(f'<a href="/p{n}">p{n}</a>' for n in range(10))
    + "\nhttps://site.example/x\n</body></html>"
).encode()
NOT_MAPS = {
    "HTML с голым адресом в строке": HTML,
    "пустое тело": b"",
    "корень rss": b'<?xml version="1.0"?><rss version="2.0"><channel></channel></rss>',
}


@pytest.mark.parametrize("body", list(NOT_MAPS.values()), ids=list(NOT_MAPS))
def test_a571_html_empty_and_rss_are_not_maps(body: bytes) -> None:
    """A571: страница HTML, пустое тело и корень `<rss>` — «не карта», записей нет: HTML с `<` в
    первых 512 знаках текстовой картой не читается."""
    result = read(body)
    assert (result.kind, result.entries) == (Kind.NONE, ())


@pytest.mark.parametrize(("before", "kind"), [(511, Kind.NONE), (512, Kind.TEXT)])
def test_less_than_sign_within_the_first_512_characters_means_xml(before: int, kind: Kind) -> None:
    """Край правила: `<` 512-м знаком — XML, и строка адреса записью не становится; 513-м —
    текстовая карта с этой строкой."""
    line = "https://site.example/" + "a" * (before - 22)
    result = read(f"{line}\n<b>\n".encode())
    assert (result.kind, urls(result)) == (kind, [line] if kind is Kind.TEXT else [])


LAUGHS = "".join(
    f'<!ENTITY lol{n} "{("&lol" + str(n - 1) + ";") * 10}">' if n else '<!ENTITY lol0 "lol">'
    for n in range(10)
)


def test_a572_entity_declarations_are_refused() -> None:
    """A572: DTD с `lol0`–`lol9` — признак «объявление сущностей в DTD — не читается», запись
    `&lol9;` — отсев «сущность вне встроенных», `…/ok` — запись, ни одной строки длиннее тела."""
    body = (
        f'<?xml version="1.0"?>\n<!DOCTYPE urlset [{LAUGHS}]>\n<urlset xmlns="{NS}">'
        "<url><loc>&lol9;</loc></url><url><loc>https://site.example/ok</loc></url></urlset>"
    ).encode()
    result = read(body)
    assert (urls(result), result.signs, result.dropped) == (
        ["https://site.example/ok"],
        (REFUSED,),
        {"сущность вне встроенных": 1},
    )
    assert max(len(text) for text in (*urls(result), *result.signs)) <= len(body)


EXTERNAL = (
    '<?xml version="1.0"?>\n<!DOCTYPE urlset [<!ENTITY ext SYSTEM "http://inner.test/x">]>\n'
    f'<urlset xmlns="{NS}"><url><loc>&ext;</loc></url></urlset>'
).encode()


def test_a572_external_entity_is_not_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """A572: внешняя сущность `SYSTEM "http://inner.test/x"` в записи — тот же признак, к
    `inner.test` ни одного запроса: распознаватель имён и соединение сокета записывают вызовы."""
    asked: list[object] = []
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **_: asked.append(args))
    monkeypatch.setattr(socket.socket, "connect", lambda _sock, address: asked.append(address))
    assert (read(EXTERNAL).signs, asked) == ((REFUSED,), [])


def test_record_with_an_external_entity_is_dropped() -> None:
    """Сверх примеров: запись с внешней сущностью после отказа на DTD — отсев «сущность вне
    встроенных», записей нет."""
    result = read(EXTERNAL)
    assert (result.entries, result.dropped) == ((), {"сущность вне встроенных": 1})


def test_a572_root_prefix_after_the_refused_dtd() -> None:
    """A572: DTD с объявлением сущности и корень `<ns0:urlset>` — признак отказа; приставка — из
    тега корня после места отказа, а не из первого тега после него (`<b>` в значении сущности):
    запись `ns0:loc` — адрес, `loc` без приставки — нет."""
    body = (
        f'<?xml version="1.0"?>\n<!DOCTYPE x [<!ENTITY a "<b>">]>\n<ns0:urlset xmlns:ns0="{NS}">'
        "<ns0:url><ns0:loc>https://site.example/p</ns0:loc></ns0:url>"
        "<url><loc>https://site.example/bare</loc></url></ns0:urlset>"
    ).encode()
    result = read(body)
    assert (urls(result), result.signs) == (["https://site.example/p"], (REFUSED,))


EXTERNAL_DTD = '<?xml version="1.0"?>\n<!DOCTYPE urlset SYSTEM "http://inner.test/dtd">\n'


def test_a572_undeclared_entity_with_an_external_dtd_drops_the_record() -> None:
    """A572: внешний DTD без объявлений и `&nbsp;` в записи — отсев «сущность вне встроенных», а не
    адрес без куска; соседняя запись — адрес, признаков нет."""
    body = (
        EXTERNAL_DTD + f'<urlset xmlns="{NS}"><url><loc>https://site.example/a&nbsp;b</loc></url>'
        "<url><loc>https://site.example/ok</loc></url></urlset>"
    ).encode()
    result = read(body)
    assert (urls(result), result.signs, result.dropped) == (
        ["https://site.example/ok"],
        (),
        {"сущность вне встроенных": 1},
    )


def test_a572_skipped_entity_alone_in_loc_is_dropped() -> None:
    """A572: тот же внешний DTD и запись `<loc>&ext;</loc>` — `&ext;` — отсев «сущность вне
    встроенных», а не пропажа записи."""
    body = (EXTERNAL_DTD + f'<urlset xmlns="{NS}"><url><loc>&ext;</loc></url></urlset>').encode()
    assert read(body) == SitemapFile(Kind.MAP, dropped={Drop.ENTITY: 1})


def test_a572_bare_ampersand_keeps_the_address() -> None:
    """A572: голый `&` — признак «XML не разобран: строка …», запись `…/?a=1&b=2`."""
    result = read(urlset("\n<url><loc>https://site.example/?a=1&b=2</loc></url>\n"))
    assert urls(result) == ["https://site.example/?a=1&b=2"]
    assert result.signs[0].startswith("XML не разобран: строка 2, столбец ")


def test_a572_unbound_prefix_keeps_records_before_and_after() -> None:
    """A572: приставка `image` без объявления — признак «XML не разобран: …», записи `…/a` и
    `…/b`, `image:loc` — не запись."""
    result = read(
        urlset(
            "<url><loc>https://site.example/a</loc><image:image><image:loc>https://site.example/i.png"
            "</image:loc></image:image></url><url><loc>https://site.example/b</loc></url>"
        )
    )
    assert urls(result) == ["https://site.example/a", "https://site.example/b"]
    assert kinds(result) == ["XML не разобран"]


def test_a572_record_without_its_closing_tag_is_not_taken() -> None:
    """A572: после голого `&` — `<loc>https://site.example/x` без закрывающего и сразу
    `<loc>https://site.example/y</loc>`: записи — `…/?a=1&b=2` и `…/y`; `…/x` — не запись и не
    отсев."""
    result = read(
        urlset(
            "\n<url><loc>https://site.example/?a=1&b=2</loc></url>"
            "<url><loc>https://site.example/x<loc>https://site.example/y</loc></url>"
        )
    )
    assert (urls(result), result.dropped) == (
        ["https://site.example/?a=1&b=2", "https://site.example/y"],
        {},
    )


AFTER_ERROR = "\n<url><loc>https://site.example/?a=1&b=2</loc></url>"
AFTER_ERROR_SIGN = "XML не разобран: строка 2, столбец 38 — not well-formed (invalid token)"


def test_search_after_an_error_takes_cdata_and_references() -> None:
    """Сверх примеров: после ошибки разбора CDATA — как есть, `&amp;`, `&#38;` и `&#x26;` — знак
    `&`, пустая запись — не запись и не отсев."""
    result = read(
        urlset(
            AFTER_ERROR + "<url><loc><![CDATA[https://site.example/c?x=1&y=2]]></loc></url>"
            "<url><loc>https://site.example/q?a=1&amp;b=2&#38;c=3&#x26;d=4</loc></url>"
            "<url><loc> </loc></url>"
        )
    )
    assert (urls(result), result.dropped) == (
        [
            "https://site.example/?a=1&b=2",
            "https://site.example/c?x=1&y=2",
            "https://site.example/q?a=1&b=2&c=3&d=4",
        ],
        {},
    )


def test_search_after_an_error_skips_text_with_less_than_sign() -> None:
    """Сверх примеров: после ошибки разбора текст с `<` между `<loc>` и `</loc>` — не адрес и не
    отсев; следующая запись — адрес."""
    result = read(
        urlset(
            AFTER_ERROR + "<url><loc>https://site.example/x<b>y</loc></url>"
            "<url><loc>https://site.example/z</loc></url>"
        )
    )
    assert (urls(result), result.dropped) == (
        ["https://site.example/?a=1&b=2", "https://site.example/z"],
        {},
    )


def test_search_after_an_error_drops_bad_numeric_references() -> None:
    """Сверх примеров: после ошибки разбора числовая ссылка не числом, вне знаков Юникода, вне
    машинного целого, без цифр (`&#x;`) и длиннее 4300 цифр (`int` отказывает) — отсев «сущность
    вне встроенных», а не адрес без куска и не исключение."""
    bad = ("&#xZZ;", "&#1114112;", "&#" + "9" * 20 + ";", "&#x;", "&#" + "9" * 4301 + ";")
    records = "".join(f"<url><loc>https://site.example/a{ref}b</loc></url>" for ref in bad)
    result = read(urlset(AFTER_ERROR + records))
    assert (urls(result), result.dropped) == (
        ["https://site.example/?a=1&b=2"],
        {"сущность вне встроенных": 5},
    )


#: Края Char XML 1.0 (#x9, #xA, #xD, #x20–#xD7FF, #xE000–#xFFFD, #x10000–#x10FFFF): знак ли.
CHAR_EDGES = {
    **dict.fromkeys((0x9, 0x20, 0xD7FF, 0xE000, 0xFFFD, 0x10000, 0x10FFFF), True),
    **dict.fromkeys((0x8, 0x1F, 0xD800, 0xDFFF, 0xFFFE, 0x110000), False),
}


@pytest.mark.parametrize("code", list(CHAR_EDGES), ids=[f"{code:#x}" for code in CHAR_EDGES])
def test_search_after_an_error_takes_only_xml_chars(code: int) -> None:
    """Сверх примеров: края Char XML 1.0 после ошибки — знак внутри диапазонов — знак адреса, вне —
    отсев «сущность вне встроенных», суррогат не уходит в адрес; шестнадцатеричная и десятичная
    запись — одинаково."""
    refs = (f"&#x{code:X};", f"&#{code};")
    records = "".join(f"<url><loc>https://site.example/a{ref}b</loc></url>" for ref in refs)
    result = read(urlset(AFTER_ERROR + records))
    taken = [f"https://site.example/a{chr(code)}b"] * 2 if CHAR_EDGES[code] else []
    dropped = {} if CHAR_EDGES[code] else {"сущность вне встроенных": 2}
    assert (urls(result)[1:], result.dropped) == (taken, dropped)


@pytest.mark.parametrize("ref", ["&#xD800;", "&#55296;", "&#0;"])
def test_a572_reference_outside_xml_chars_is_dropped(ref: str) -> None:
    """A572: запись `https://site.example/a&#xD800;`, она же с `&#55296;` и с `&#0;` — ссылки вне
    знаков XML 1.0 (Char) — отсев «сущность вне встроенных», в адресе их нет."""
    sign = "XML не разобран: строка 1, столбец 93 — reference to invalid character number"
    result = read(urlset(f"<url><loc>https://site.example/a{ref}</loc></url>"))
    assert result == SitemapFile(Kind.MAP, signs=(sign,), dropped={Drop.ENTITY: 1})


@pytest.mark.parametrize("name", ["&a_b;", "&a-b;", "&a.b;"])
def test_a572_entity_name_follows_the_name_rule(name: str) -> None:
    """A572: запись `https://site.example/x&a_b;y`, она же с `&a-b;` и с `&a.b;` — отсев «сущность
    вне встроенных»: имя — по правилу Name XML."""
    sign = "XML не разобран: строка 1, столбец 93 — undefined entity"
    result = read(urlset(f"<url><loc>https://site.example/x{name}y</loc></url>"))
    assert result == SitemapFile(Kind.MAP, signs=(sign,), dropped={Drop.ENTITY: 1})


def test_a572_comment_is_not_a_record_and_cdata_sections_join() -> None:
    """A572: после голого `&` — `<!-- <url><loc>https://site.example/hidden</loc></url> -->` и
    запись `<![CDATA[https://site.example/c]]><![CDATA[d]]>` — комментарий — не запись, `…/hidden`
    нет; CDATA подряд — запись `…/cd`."""
    hidden = "<!-- <url><loc>https://site.example/hidden</loc></url> -->"
    joined = "<url><loc><![CDATA[https://site.example/c]]><![CDATA[d]]></loc></url>"
    entries = (Entry("https://site.example/?a=1&b=2"), Entry("https://site.example/cd"))
    result = read(urlset(AFTER_ERROR + hidden + joined))
    assert result == SitemapFile(Kind.MAP, entries, (AFTER_ERROR_SIGN,))


#: Адреса поиска без первого (`AFTER_ERROR`) и отсев.
Found = tuple[list[str], dict[Drop, int]]
#: Отсев «сущность вне встроенных» в таблицах записей поиска.
DROP = "отсев"


def found(inner: str) -> Found:
    """Запись `<loc>` после ошибки разбора → адреса поиска без первого (`AFTER_ERROR`) и отсев."""
    result = read(urlset(AFTER_ERROR + f"<url><loc>{inner}</loc></url>"))
    return urls(result)[1:], result.dropped


def outcome(taken: str | None) -> Found:
    """Ожидание записи поиска: адрес; `DROP` — отсев «сущность вне встроенных»; `None` — ничего."""
    if taken == DROP:
        return [], {Drop.ENTITY: 1}
    return [taken] if taken else [], {}


#: Запись ровно в 64 КиБ — предел длины записи поиска: адрес → его отсев. Запись в 64 КиБ проходит
#: предел поиска и уходит в отсев по границе адреса Ч4.1б, длиннее — «длиннее 64 КиБ».
LONG = "https://site.example/" + "a" * (64 * 1024 - 21)
LONG_RECORDS = {"ровно 64 КиБ": (LONG, Drop.TOO_LONG), "64 КиБ и байт": (LONG + "a", Drop.LONG)}


@pytest.mark.parametrize(("inner", "drop"), list(LONG_RECORDS.values()), ids=list(LONG_RECORDS))
def test_a572_record_longer_than_64_kib_is_dropped(inner: str, drop: Drop) -> None:
    """A572: после голого `&` — запись ровно в 64 КиБ и в 64 КиБ и байт — запись в 64 КиБ проходит
    предел поиска: отсев «2048 знаков и длиннее» (граница адреса, Ч4.1б); длиннее — отсев «длиннее
    64 КиБ»."""
    assert found(inner) == ([], {drop: 1})


CDATA_MIXED = {
    "CDATA и текст с сущностью": (
        "<![CDATA[https://site.example/c?]]>x=1&amp;y=2",
        "https://site.example/c?x=1&y=2",
    ),
    "текст с < после CDATA": ("<![CDATA[https://site.example/d]]><b/>", None),
    "CDATA без конца": ("<![CDATA[https://site.example/e", None),
}


@pytest.mark.parametrize(("inner", "taken"), list(CDATA_MIXED.values()), ids=list(CDATA_MIXED))
def test_search_after_an_error_joins_cdata_with_text(inner: str, taken: str | None) -> None:
    """Сверх примеров: после ошибки CDATA и текст со сущностью за ней — один адрес; текст с `<`
    после CDATA и CDATA без конца — не адрес и не отсев."""
    assert found(inner) == outcome(taken)


NAME_EDGES = {
    "&a:b;": DROP,
    **{name: f"https://site.example/{name}" for name in ("&1a;", "&-a;", "&.a;")},
}


@pytest.mark.parametrize(("name", "taken"), list(NAME_EDGES.items()), ids=list(NAME_EDGES))
def test_search_after_an_error_follows_the_name_rule(name: str, taken: str) -> None:
    """Сверх примеров: после ошибки `&a:b;` — отсев «сущность вне встроенных»: `:` — знак имени;
    `&` без годного имени (первый знак — цифра, `-`, `.`) — знак как есть."""
    assert found(f"https://site.example/{name}") == outcome(taken)


NBSP_FOUND = {
    "NBSP по краям": ("\xa0https://site.example/n\xa0", "\xa0https://site.example/n\xa0"),
    "NBSP в CDATA": ("<![CDATA[\xa0https://site.example/m ]]>", "\xa0https://site.example/m"),
}


@pytest.mark.parametrize(("inner", "taken"), list(NBSP_FOUND.values()), ids=list(NBSP_FOUND))
def test_search_after_an_error_strips_only_xml_spaces(inner: str, taken: str) -> None:
    """Сверх примеров: запись поиска после ошибки — с краёв срезаны только пробелы XML, U+00A0
    остаётся и в тексте, и в CDATA."""
    assert found(inner) == outcome(taken)


COMMENTED = {
    "незакрытый — до конца тела": (
        AFTER_ERROR + "<!-- <url><loc>https://site.example/c</loc></url>"
        "<url><loc>https://site.example/d</loc></url>",
        ["https://site.example/?a=1&b=2"],
        AFTER_ERROR_SIGN,
    ),
    "ошибка — `--` в комментарии": (
        "<url><loc>https://site.example/a</loc></url><!-- x -- <url><loc>https://site.example/c"
        "</loc></url> --><url><loc>https://site.example/d</loc></url>",
        ["https://site.example/a", "https://site.example/d"],
        "XML не разобран: строка 1, столбец 114 — not well-formed (invalid token)",
    ),
}


@pytest.mark.parametrize(
    ("records", "taken", "sign"), list(COMMENTED.values()), ids=list(COMMENTED)
)
def test_search_after_an_error_skips_comments(records: str, taken: list[str], sign: str) -> None:
    """Сверх примеров: после ошибки незакрытый комментарий — до конца тела; ошибка в самом
    комментарии — поиск с места ошибки знает, что он внутри комментария."""
    result = read(urlset(records))
    assert (urls(result), result.signs) == (taken, (sign,))


#: Разметка в разметке после ошибки → адреса поиска между `…/?a=1&b=2` и `…/after`.
NESTED_MARKUP = {
    "`<!--` в CDATA": (
        "<url><loc><![CDATA[https://site.example/x<!--]]></loc></url>",
        ["https://site.example/x<!--"],
    ),
    "`<![CDATA[` в комментарии": ("<!-- <![CDATA[ -->", []),
    "`<!-->` не закрывает": ("<!--><url><loc>https://site.example/hidden</loc></url>-->", []),
}


@pytest.mark.parametrize(("markup", "taken"), list(NESTED_MARKUP.values()), ids=list(NESTED_MARKUP))
def test_search_after_an_error_opens_no_markup_inside_markup(markup: str, taken: list[str]) -> None:
    """Сверх примеров. Спека: «запись внутри комментария `<!-- … -->` — не запись, незакрытый
    комментарий — до конца тела»; CDATA — по правилам XML: внутри одной разметки другая не
    открывается — `<!--` в CDATA и `<![CDATA[` в комментарии — текст; конец комментария — `-->` за
    `<!--`, и `<!-->` его не закрывает: `…/hidden` нет. Запись `…/after` за ними — запись."""
    after = "<url><loc>https://site.example/after</loc></url>"
    expected = ["https://site.example/?a=1&b=2", *taken, "https://site.example/after"]
    result = read(urlset(AFTER_ERROR + markup + after))
    assert result == SitemapFile(Kind.MAP, tuple(map(Entry, expected)), (AFTER_ERROR_SIGN,))


#: Плотная разметка после ошибки в первой записи — единица до 2 МиБ (формы третьей 2026-12-08 и
#: свои); с записями — до потолка 10 МиБ: 50 000 записей — 6,7 МиБ при любом теле.
DENSE = {
    "открытые <loc>": ("<loc>", 2),
    "записи": ("<loc>https://site.example/p</loc>", 10),
    "не адреса": ("<loc>not a url</loc>", 10),
    "CDATA": ("<loc><![CDATA[https://site.example/c]]></loc>", 10),
    "сущности": ("<loc>https://site.example/&amp;&lt;&#38;</loc>", 10),
    "чужая сущность": ("<loc>https://site.example/&e;</loc>", 2),
    "комментарии": ("<!---->", 2),
    "записи в комментариях": ("<!--<loc>https://site.example/x</loc>-->", 2),
    "голые <": ("<", 2),
    "теги": ("<a>", 2),
    "открытые CDATA в <loc>": ("<loc><![CDATA[", 2),
    "пустые записи": ("<loc></loc>", 2),
    "комментарии с текстом": ("<!--a-->", 2),
    "<!ab": ("<!ab", 2),
    "<!": ("<!", 2),
    "CDATA подряд": ("<![CDATA[a]]>", 2),
}


@pytest.mark.parametrize(("unit", "mib"), list(DENSE.values()), ids=list(DENSE))
@body_watched
def test_search_after_an_error_stays_within_four_bodies(unit: str, mib: int) -> None:
    """Сверх примеров, сторож памяти. Спека: «Память на файл — до четырёх потолков тела: тело или
    распакованное, хвост с места ошибки, его куски и записи». После ошибки в первой записи —
    единица разметки до конца тела: пик (`tracemalloc`) сверх тела — меньше трёх его длин, с
    телом — меньше четырёх (до правки: `<loc><![CDATA[` — 4,74 длины, `<loc>not a url</loc>` —
    3,95; `<!--a-->` и `<!ab` по `<!` пачками — 3,6)."""
    head = f'<urlset xmlns="{NS}">{AFTER_ERROR}'
    body = (head + unit * ((mib * MIB - len(head)) // len(unit))).encode()
    result, peak = traced(body)
    assert (result.signs[:1], peak < 3 * len(body)) == ((AFTER_ERROR_SIGN,), True)


BROKEN = {
    "мегабайт пробелов без закрытия": f'<urlset xmlns="{NS}"><url><loc>'.encode() + b" " * 2**20,
    "100 000 открытых loc": f'<urlset xmlns="{NS}">'.encode() + b"<loc>" * 100_000,
}


#: Рамка A572, с: 1 — обещание спеки о коде без приборов, его судит `tests`. Под mutmut каждый
#: вызов обработчика expat идёт через батут, и рамка 10 с: ниже срока порчи — стенных
#: (оценка + 1) × 15 ≥ 15 с, — так медленная порча падает на рамке, а не уходит в срок.
FRAME = 10 if mutation_db.under_mutmut() else 1


@pytest.mark.parametrize("body", list(BROKEN.values()), ids=list(BROKEN))
def test_a572_broken_markup_is_searched_within_a_second(body: bytes) -> None:
    """A572: `<loc>` и мегабайт пробелов без закрытия, 100 000 открытых `<loc>` — записей нет,
    признак «XML не разобран: …», не дольше 1 с (сторож: ожидаемое — миллисекунды, проба 2);
    под mutmut — 10 с (`FRAME`)."""
    result, seconds = timed(body)
    assert (result.entries, kinds(result)) == ((), ["XML не разобран"])
    assert seconds < FRAME


MAP_RECORDS = (
    "<url><loc>https://site.example/a</loc></url><url><loc>https://site.example/b</loc></url>"
)
MAP = urlset(MAP_RECORDS)
MAP_ENTRIES = (Entry("https://site.example/a"), Entry("https://site.example/b"))


def deep_record(depth: int) -> bytes:
    """Карта: запись `…/deep` — `url` в обёртках `<a>`, её `loc` — на глубине `depth`; счёт — как у
    `MAX_DEPTH`: корень — 1, `url` — на `depth - 1`."""
    wrap = "<a>" * (depth - 3), "</a>" * (depth - 3)
    return urlset(wrap[0] + "<url><loc>https://site.example/deep</loc></url>" + wrap[1])


@pytest.mark.parametrize(
    ("depth", "signs"), [(32, ()), (33, ("XML не разобран: вложенность глубже 32",))]
)
def test_record_at_the_nesting_limit(depth: int, signs: tuple[str, ...]) -> None:
    """Сверх примеров, край вложенности. Спека: «запись — `loc` внутри `url` или `sitemap`»;
    «вложенность глубже 32 — разбор прерывается с признаком «XML не разобран: вложенность глубже
    32», дальше — поиск, как после ошибки». Глубина — как у `MAX_DEPTH`, корень — 1: `loc` записи
    на глубине 32 — запись разбором, признака нет; на 33 — признак, запись берёт поиск."""
    entries = (Entry("https://site.example/deep"),)
    assert read(deep_record(depth)) == SitemapFile(Kind.MAP, entries, signs)


def test_record_inside_an_open_record_is_not_a_record() -> None:
    """Сверх примеров. Спека: «запись — `loc` внутри `url` или `sitemap`»: `url` внутри открытой
    записи — не новая запись, `loc` вложенного `url` — не её поле; `loc` прямо в записи — адрес."""
    body = urlset(
        "<url><url><loc>https://site.example/in</loc></url>"
        "<loc>https://site.example/out</loc></url>"
    )
    assert read(body) == SitemapFile(Kind.MAP, (Entry("https://site.example/out"),))


@pytest.mark.parametrize("depth", [40, 400_000])
def test_a572_nesting_deeper_than_32_is_searched(depth: int) -> None:
    """A572: `<urlset>`, 40 вложенных `<a>` и в них запись `https://site.example/deep`, то же с
    400 000 вложенных — признак «XML не разобран: вложенность глубже 32», `…/deep` — запись
    поиском."""
    deep = "<url><loc>https://site.example/deep</loc></url>"
    body = urlset("<a>" * depth + deep + "</a>" * depth)
    sign = "XML не разобран: вложенность глубже 32"
    assert read(body) == SitemapFile(Kind.MAP, (Entry("https://site.example/deep"),), (sign,))


def test_deep_nesting_does_not_grow_memory() -> None:
    """Сверх примеров, сторож памяти: `<a>` × 400 000 (1,14 МиБ) — признак «XML не разобран:
    вложенность глубже 32», пик памяти (`tracemalloc`) ниже 5 МиБ, замер — 2,2 МиБ (до правки —
    52,9 МиБ: стопка открытых тегов expat)."""
    result, peak = traced(urlset("<a>" * 400_000))
    assert (result.signs, peak < 5 * MIB) == (("XML не разобран: вложенность глубже 32",), True)


#: Ошибка в теге корня: атрибуты корня без пространства имён → столбец и текст expat.
ROOT_ERRORS = {
    'a="1" a="2"': (15, "duplicate attribute"),
    'a="1&2"': (14, "not well-formed (invalid token)"),
    'a="<"': (12, "not well-formed (invalid token)"),
}


@pytest.mark.parametrize("attrs", list(ROOT_ERRORS))
def test_a572_error_in_the_root_tag_keeps_the_records(attrs: str) -> None:
    """A572: корень `<urlset a="1" a="2">` и записи `https://site.example/a` и
    `https://site.example/b`, то же с `a="1&2"` и `a="<"` — ошибка в теге корня — признак «XML не
    разобран: …», вид «карта», записи `…/a` и `…/b` — поиском: вид и приставка — по первому тегу
    тела."""
    column, message = ROOT_ERRORS[attrs]
    sign = f"XML не разобран: строка 1, столбец {column} — {message}"
    result = read(urlset(MAP_RECORDS, f" {attrs}"))
    assert result == SitemapFile(Kind.MAP, MAP_ENTRIES, (sign,))


FIRST_TAGS = {
    "приставка ns0": (
        f'<ns0:urlset xmlns:ns0="{NS}" a="1" a="2"><ns0:url><ns0:loc>https://site.example/p'
        "</ns0:loc></ns0:url><url><loc>https://site.example/bare</loc></url></ns0:urlset>",
        SitemapFile(
            Kind.MAP,
            (Entry("https://site.example/p"),),
            ("XML не разобран: строка 1, столбец 75 — duplicate attribute",),
        ),
    ),
    "первый тег — rss": (
        f"<rss a=1>{MAP.decode()}</rss>",
        SitemapFile(
            Kind.NONE,
            signs=("XML не разобран: строка 1, столбец 8 — not well-formed (invalid token)",),
        ),
    ),
    "тег в комментарии до корня": (
        f'<!-- <b> --><urlset xmlns="{NS}" a=1>{MAP_RECORDS}</urlset>',
        SitemapFile(
            Kind.MAP,
            MAP_ENTRIES,
            ("XML не разобран: строка 1, столбец 75 — not well-formed (invalid token)",),
        ),
    ),
}


@pytest.mark.parametrize(("body", "expected"), list(FIRST_TAGS.values()), ids=list(FIRST_TAGS))
def test_root_from_the_start_of_the_body(body: str, expected: SitemapFile) -> None:
    """Сверх примеров: ошибка в теге корня — корень от начала тела, первый тег-элемент вне
    комментария: его приставка `ns0:` — приставка записей; первый тег `<rss>` — «не карта», хоть
    `<urlset>` и есть дальше."""
    assert read(body.encode()) == expected


NO_ROOT = {
    "от начала тела тегов-элементов нет": (
        b'<?xml version="1.0"?>\nhello',
        "XML не разобран: строка 2, столбец 1 — syntax error",
    ),
    "после отказа на DTD корень rss": (b'<!DOCTYPE x [<!ENTITY a "b">]><rss></rss>', REFUSED),
}


@pytest.mark.parametrize(("body", "sign"), list(NO_ROOT.values()), ids=list(NO_ROOT))
def test_root_search_to_the_end_finds_no_map(body: bytes, sign: str) -> None:
    """Сверх примеров: ошибка до корня, и поиск корня прошёл тело до конца — от начала тела ни
    одного тега-элемента, после отказа на DTD — только `<rss>`: «не карта», признак разбора."""
    assert read(body) == SitemapFile(Kind.NONE, signs=(sign,))


@pytest.mark.parametrize(
    ("filler", "kind"), [(64 * 1024 - 14, Kind.MAP), (64 * 1024 - 13, Kind.NONE)]
)
def test_a572_root_is_searched_within_64_kib(filler: int, kind: Kind) -> None:
    """A572: комментарий, за ним корень с ошибкой в теге и записи — `<urlset` кончается 65 536-м
    байтом тела и байтом дальше — корень в первых 64 КиБ — карта с записями, байтом дальше — «не
    карта»."""
    body = b"<!--" + b"a" * filler + b"-->" + urlset(MAP_RECORDS, f' xmlns="{NS}" a=1')
    sign = f"XML не разобран: строка 1, столбец {filler + 70} — not well-formed (invalid token)"
    entries = MAP_ENTRIES if kind is Kind.MAP else ()
    assert read(body) == SitemapFile(kind, entries, (sign,))


#: Тело до места отказа R: комментарий в 4 КиБ и DTD до значения объявления — на нём expat зовёт
#: обработчик объявления (`CurrentByteIndex`), этим местом `_HaltError` и метит отказ.
BEFORE_REFUSAL = "<!--" + "p" * 4096 + "--><!DOCTYPE urlset [<!ENTITY a "


@pytest.mark.parametrize(("end", "kind"), [(64 * 1024, Kind.MAP), (64 * 1024 + 1, Kind.NONE)])
def test_root_window_after_the_refusal_counts_from_the_refusal(end: int, kind: Kind) -> None:
    """Сверх примеров. Спека: «корень после ошибки ищется не дальше 64 КиБ от начала тела или места
    отказа, дальше — «не карта»». Место отказа R — начало значения `"b"` в `<!ENTITY a "b">` после
    комментария в 4 КиБ; за DTD — комментарий, и `<urlset` кончается 65 536-м байтом от R — карта,
    записи поиском; байтом дальше — «не карта»: окно — от R, а не от начала тела."""
    rest = '"b">]>'
    gap = end - len(rest) - len("<!---->") - len("<urlset")
    body = (BEFORE_REFUSAL + rest + "<!--" + "x" * gap + "-->").encode() + MAP
    entries = MAP_ENTRIES if kind is Kind.MAP else ()
    assert read(body) == SitemapFile(kind, entries, (REFUSED,))


ENCODINGS = {
    "Shift_JIS": "multi-byte encodings are not supported",
    "no-such": "unknown encoding: no-such",
}


@pytest.mark.parametrize(("name", "reason"), list(ENCODINGS.items()), ids=list(ENCODINGS))
def test_a572_declared_encoding_expat_cannot_read(name: str, reason: str) -> None:
    """A572: карта из записи `https://site.example/a` с `encoding="Shift_JIS"` в объявлении XML и
    она же с `encoding="no-such"` — признак «XML не разобран: объявленная кодировка не читается —
    …», запись `…/a` — поиском с начала тела."""
    body = f'<?xml version="1.0" encoding="{name}"?>'.encode()
    body += urlset("<url><loc>https://site.example/a</loc></url>")
    sign = f"XML не разобран: объявленная кодировка не читается — {reason}"
    assert read(body) == SitemapFile(Kind.MAP, (Entry("https://site.example/a"),), (sign,))


def test_a573_gzip_by_signature() -> None:
    """A573: карта, сжатая `gzip.compress(…, mtime=0)`, — записи карты, признаков нет."""
    assert read(gzip.compress(MAP, mtime=0)) == SitemapFile(Kind.MAP, MAP_ENTRIES)


def zeros_after(head: bytes, tail: bytes) -> bytes:
    """Сжатые 8 МиБ нулей между `head` и `tail`."""
    packer = zlib.compressobj(9, zlib.DEFLATED, zlib.MAX_WBITS | 16)
    parts = [packer.compress(head), *(packer.compress(bytes(2**20)) for _ in range(8))]
    return b"".join([*parts, packer.compress(tail), packer.flush()])


def test_a573_bomb_is_inflated_up_to_the_limit() -> None:
    """A573: при пределе 65 536 — 8 МиБ нулей после записи `…/a` и запись `…/z` за ними: распаковано
    не больше предела — `…/z` нет, отметка «обрезан», запись `…/a`; нули — признак «XML не
    разобран: …»."""
    head = f'<urlset xmlns="{NS}"><url><loc>https://site.example/a</loc></url>'.encode()
    body = zeros_after(head, b"<url><loc>https://site.example/z</loc></url></urlset>")
    result = read(body, limit=65_536)
    assert (urls(result), result.truncated, kinds(result)) == (
        ["https://site.example/a"],
        True,
        ["XML не разобран"],
    )


def test_a573_signature_and_junk_is_not_a_map() -> None:
    """A573: сигнатура `1f 8b` и мусор — «не карта», признак «сжатый файл (gzip) не
    распаковывается: …»."""
    result = read(b"\x1f\x8b" + bytes(range(3, 60)))
    assert (result.kind, result.entries, kinds(result)) == (
        Kind.NONE,
        (),
        ["сжатый файл (gzip) не распаковывается"],
    )


def test_broken_gzip_of_a_cut_body_is_truncated() -> None:
    """Сверх примеров: битое сжатие тела, которое обрезал потолок ответа, — «не карта» с отметкой
    «обрезан»."""
    result = read(b"\x1f\x8b" + bytes(range(3, 60)), cut=True)
    assert (result.kind, result.truncated) == (Kind.NONE, True)


def test_a573_members_in_a_row_are_read_whole() -> None:
    """A573: карта, разрезанная на два члена gzip подряд, — записи карты целиком, признаков нет."""
    half = len(MAP) // 2
    body = gzip.compress(MAP[:half], mtime=0) + gzip.compress(MAP[half:], mtime=0)
    assert read(body) == SitemapFile(Kind.MAP, MAP_ENTRIES)


def test_a573_members_share_the_limit() -> None:
    """A573: два члена gzip по 1500 строк текстовой карты (по 42 000 байт) при пределе 65 536 —
    распаковано 65 536 байт: 2340 целых строк по 28 байт, «обрезан»; предел — на сумму членов."""
    lines = [b"https://site.example/p%05d\n" % n for n in range(3000)]
    body = b"".join(gzip.compress(b"".join(lines[at : at + 1500]), mtime=0) for at in (0, 1500))
    result = read(body, limit=65536)
    assert (len(result.entries), result.truncated) == (65536 // 28, True)


def test_a573_junk_after_the_member_keeps_the_records() -> None:
    """A573: сжатая карта и `junk` после неё — записи карты, признак «после сжатых данных — не
    gzip: остаток не читается»."""
    assert read(gzip.compress(MAP, mtime=0) + b"junk") == SitemapFile(
        Kind.MAP, MAP_ENTRIES, (JUNK,)
    )


def corrupt_crc(member: bytes) -> bytes:
    """Член gzip с неверной суммой CRC32: zlib отказывает в конце члена, когда выдача уже есть."""
    return member[:-8] + bytes(byte ^ 0xFF for byte in member[-8:-4]) + member[-4:]


def test_a573_broken_member_after_a_whole_one_keeps_its_records() -> None:
    """A573: член gzip карты, затем `1f 8b` и 40 байт мусора — у `parse` — битый член не первым — у
    `parse` записи карты и признак «после сжатых данных — не gzip: остаток не читается»."""
    body = gzip.compress(MAP, mtime=0) + b"\x1f\x8b" + bytes(range(3, 43))
    assert read(body) == SitemapFile(Kind.MAP, MAP_ENTRIES, (JUNK,))


def test_member_with_a_bad_sum_after_a_whole_one_is_dropped() -> None:
    """Сверх примеров: за целым членом gzip — член с неверной суммой: его выдача (`…/z`) отброшена,
    записи целого члена, признак «после сжатых данных — не gzip: остаток не читается»."""
    broken = corrupt_crc(gzip.compress(b"<url><loc>https://site.example/z</loc></url>", mtime=0))
    assert read(gzip.compress(MAP, mtime=0) + broken) == SitemapFile(Kind.MAP, MAP_ENTRIES, (JUNK,))


def test_second_member_torn_in_the_middle_of_its_data() -> None:
    """Сверх примеров: второй член gzip (без сжатия) оборван посреди данных, на адресе `…/b`, —
    «обрезан», признак «сжатый файл (gzip) оборван», запись `…/a` из выдачи оборванного члена:
    оборванный — не битый, его выдача остаётся; разрезанной записи нет."""
    at = MAP.index(b"<url>")
    rest = gzip.compress(MAP[at:], compresslevel=0, mtime=0)
    body = gzip.compress(MAP[:at], mtime=0) + rest[: rest.index(b"example/b")]
    assert read(body) == SitemapFile(Kind.MAP, MAP_ENTRIES[:1], (TORN,), truncated=True)


def test_zeros_after_the_member_are_not_junk() -> None:
    """Сверх примеров: нули после члена — не мусор, признаков нет."""
    assert read(gzip.compress(MAP, mtime=0) + bytes(4)) == SitemapFile(Kind.MAP, MAP_ENTRIES)


@pytest.mark.parametrize(("limit", "truncated"), [(len(MAP), False), (len(MAP) - 1, True)])
def test_inflate_limit_edge(limit: int, truncated: bool) -> None:
    """Край предела распаковки: ровно предел — целиком, без отметки; на байт больше — «обрезан»."""
    assert read(gzip.compress(MAP, mtime=0), limit=limit).truncated is truncated


def records(count: int) -> bytes:
    """Карта из `count` записей `…/0`, `…/1`, …"""
    return urlset("".join(f"<url><loc>https://site.example/{n}</loc></url>" for n in range(count)))


@body_watched
def test_a574_more_than_50000_records() -> None:
    """A574: карта из 50 001 записи — первые 50 000, признак «больше 50 000 адресов — взяты первые
    50 000»."""
    result = read(records(50_001))
    assert (len(result.entries), result.entries[-1].url, result.signs) == (
        50_000,
        "https://site.example/49999",
        (TOO_MANY,),
    )


@body_watched
def test_50000_records_have_no_sign() -> None:
    """Край предела: ровно 50 000 записей — все, без признака."""
    result = read(records(50_000))
    assert (len(result.entries), result.signs) == (50_000, ())


@body_watched
def test_a574_text_map_lines_that_are_not_urls_count_toward_the_limit() -> None:
    """A574: текстовая карта из 50 001 непустой строки: 10 000 строк `not a url`, затем 40 001 адрес
    — записей 40 000, отсев «не адрес» — 10 000, признак «больше 50 000 адресов — взяты первые
    50 000»: в счёт идёт каждая непустая строка, отсеянная тоже."""
    lines = ["not a url"] * 10_000 + [f"https://site.example/{n}" for n in range(40_001)]
    result = read("\n".join(lines).encode())
    assert (len(result.entries), result.entries[-1].url, result.dropped, result.signs) == (
        40_000,
        "https://site.example/39999",
        {"не адрес": 10_000},
        (TOO_MANY,),
    )


def test_text_map_is_read_line_by_line() -> None:
    """Сверх примеров: 10 МиБ строк из пробелов по 4 КиБ и адрес последней строкой — запись, пик
    памяти (`tracemalloc`) ниже 2 МиБ, замер — 0,013 МиБ: строки — по одной (до правки — 20 МиБ).
    Пробелы срезаются до пустой строки и `clean_url` не зовут: тест — миллисекунды."""
    body = (b" " * 4095 + b"\n") * (LIMIT // 4096 - 1) + b"https://site.example/last\n"
    result, peak = traced(body)
    assert (result, peak < 2 * MIB) == (
        SitemapFile(Kind.TEXT, (Entry("https://site.example/last"),)),
        True,
    )


@body_watched
def test_text_map_peak_stays_within_four_bodies() -> None:
    """Сверх примеров, сторож памяти. Спека: «строки — по одной, без списка всех строк (проба
    2026-12-08: `split` строил все сразу — 600 000 строк `ab`, 1,72 МиБ, давали пик 31,4 МиБ — в 18
    раз больше тела, выше четырёх потолков при 10 МиБ)». Те же 600 000 строк `ab` — не адреса:
    50 000 — отсев «не адрес», на 50 001-й — признак предела; пик (`tracemalloc`) сверх тела —
    меньше трёх его длин, с телом — меньше четырёх («Память на файл — до четырёх потолков тела»)."""
    body = b"ab\n" * 600_000
    result, peak = traced(body)
    assert (result, peak < 3 * len(body)) == (
        SitemapFile(Kind.NONE, signs=(TOO_MANY,), dropped={Drop.NOT_URL: 50_000}),
        True,
    )


def test_text_map_strips_only_xml_spaces() -> None:
    """Сверх примеров: строка текстовой карты с NBSP по краям — отсев «не адрес», следующая строка —
    запись."""
    result = read(f"{NBSP_URL}\nhttps://site.example/u\n".encode())
    assert (urls(result), result.dropped) == (["https://site.example/u"], {"не адрес": 1})


def test_a574_record_cut_by_the_guard_is_not_taken() -> None:
    """A574: `guard_truncated` режет последний `loc` посередине — «обрезан», разрезанной записи
    нет, признака «XML не разобран» нет."""
    body = urlset("<url><loc>https://site.example/a</loc></url><url><loc>https://site.example/bbbb")
    assert read(body[: body.index(b"bbbb") + 2], cut=True) == SitemapFile(
        Kind.MAP, (Entry("https://site.example/a"),), truncated=True
    )


def test_a574_text_map_cut_drops_the_last_line() -> None:
    """A574: текстовая карта, обрезанная посередине последней строки, — «обрезан», без неё."""
    result = read(b"https://site.example/1\nhttps://site.example/2\nhttps://site.exa", cut=True)
    assert (urls(result), result.truncated) == (
        ["https://site.example/1", "https://site.example/2"],
        True,
    )


#: Путь последней записи сжатой карты — несжимаемый: 64 случайных байта в hex от сида 4574.
LAST = random.Random(4574).randbytes(64).hex()
GZIP_URLS = [*(f"https://site.example/{n}" for n in range(399)), f"https://site.example/{LAST}"]


def gzip_map_without(tail: int) -> SitemapFile:
    """Сжатая карта из 400 записей `GZIP_URLS` без последних `tail` байт сжатого потока."""
    body = urlset("".join(f"<url><loc>{url}</loc></url>" for url in GZIP_URLS))
    return read(gzip.compress(body, mtime=0)[:-tail])


def test_a574_gzip_stream_without_its_end() -> None:
    """A574: сжатая карта без последних 12 байт — «обрезан», признак «сжатый файл (gzip) оборван»,
    записи до обрыва: 12 байт — 8 байт конца члена и 4 байта сжатого закрывающего тега корня, все
    400 записей целы, и последняя, несжимаемая, — целиком."""
    result = gzip_map_without(12)
    assert (urls(result), result.truncated, result.signs) == (GZIP_URLS, True, (TORN,))


def test_gzip_stream_torn_inside_the_last_address() -> None:
    """Сверх примеров: та же карта без последних 44 байт — обрыв внутри несжимаемого адреса
    последней записи: записей 399, разрезанной нет, «обрезан», признак обрыва."""
    result = gzip_map_without(44)
    assert (urls(result), result.truncated, result.signs) == (GZIP_URLS[:-1], True, (TORN,))
