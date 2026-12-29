"""Кодировка страницы (Ч5.2а1): A1131 — BOM, заголовок, `<meta>`, умолчание и нечитаемые байты."""

from __future__ import annotations

import codecs
import random

import pytest
from facts_sample import facts

from ai_geo_audit.facts import decode as decode_mod
from ai_geo_audit.facts.decode import WHATWG

TITLE = "<title>Привет</title>"
CP1251 = TITLE.encode("cp1251")
HTML = "text/html"


@pytest.mark.parametrize(
    ("body", "content_type", "source"),
    [
        (CP1251, HTML + "; charset=windows-1251", "header"),
        (b'<meta charset="windows-1251">' + CP1251, HTML, "meta"),
        (codecs.BOM_UTF8 + TITLE.encode(), HTML + "; charset=windows-1251", "bom"),
    ],
    ids=["header", "meta", "bom"],
)
def test_a1131_title_reads_in_cyrillic(body: bytes, content_type: str, source: str) -> None:
    """A1131: заголовок, `<meta charset>` и BOM — title читается по-русски, источник назван."""
    f = facts(body, [("Content-Type", content_type)])
    assert (f["titles"], f["charset_from"]) == (["Привет"], source)


@pytest.mark.parametrize(
    "meta",
    [
        b'<meta data-charset="utf-8" charset="windows-1251">',
        b'<meta x-charset="utf-8"><meta charset="windows-1251">',
        b'<meta DATA-CHARSET="utf-8" CHARSET = "windows-1251">',
        b'<meta data-charset="utf-8" content="text/html; charset=windows-1251">',
        b'<meta http-equiv="Content-Type" content="text/html;charset=windows-1251">',
        b'<meta content="text/html; x-charset=utf-8; charset=windows-1251">',
    ],
    ids=[
        "data-charset-same-tag",
        "x-charset-before-meta",
        "uppercase-attributes",
        "data-charset-before-content",
        "http-equiv-content",
        "x-charset-inside-content",
    ],
)
def test_a1131_separate_meta_charset_reads_cyrillic(meta: bytes) -> None:
    """Посторонняя пометка перед charset не меняет кодировку страницы."""
    f = facts(meta + CP1251, [("Content-Type", HTML)])
    assert (f["titles"], f["charset"], f["charset_from"]) == (["Привет"], "cp1251", "meta")


@pytest.mark.parametrize("name", ["data-charset", "x-charset"])
@pytest.mark.parametrize("where", ["header", "meta"])
def test_a1131_false_charset_alone_keeps_default(name: str, where: str) -> None:
    """Без настоящей метки действует UTF-8 по умолчанию."""
    body = TITLE.encode()
    content_type = HTML
    if where == "header":
        content_type = f"{HTML}; {name}=windows-1251"
    else:
        body = f'<meta {name}="windows-1251">'.encode() + body
    f = facts(body, [("Content-Type", content_type)])
    assert (f["titles"], f["charset"], f["charset_from"]) == (["Привет"], "utf-8", "default")


@pytest.mark.parametrize(
    ("body", "content_type", "charset", "source"),
    [
        (b'<meta charset="windows-1251">' + CP1251, HTML + "; x-charset=utf-8", "cp1251", "meta"),
        (
            b'<meta charset="utf-8">' + CP1251,
            HTML + "; data-charset=utf-8; charset=windows-1251",
            "cp1251",
            "header",
        ),
        (
            codecs.BOM_UTF8 + b'<meta charset="windows-1251">' + TITLE.encode(),
            HTML + "; charset=windows-1251",
            "utf-8",
            "bom",
        ),
    ],
    ids=["meta-over-false-header", "header-over-meta", "bom-over-header-and-meta"],
)
def test_a1131_only_real_charset_affects_source_priority(
    body: bytes, content_type: str, charset: str, source: str
) -> None:
    """Приоритет источников сохраняется при конфликтующих пометках."""
    f = facts(body, [("Content-Type", content_type)])
    assert (f["titles"], f["charset"], f["charset_from"]) == (["Привет"], charset, source)


def test_a1131_unknown_label_falls_to_meta() -> None:
    """A1131: метки, которую Python не знает, нет — следующий источник, `<meta>`."""
    body = b'<meta charset="koi8-r">' + TITLE.encode("koi8-r")
    f = facts(body, [("Content-Type", HTML + "; charset=x-unknown")])
    assert (f["charset"], f["charset_from"], f["titles"]) == ("koi8-r", "meta", ["Привет"])


def test_a1131_unreadable_bytes_replaced() -> None:
    """A1131: байты `0xFF 0xFE` внутри UTF-8 — U+FFFD на их месте, источник — умолчание."""
    f = facts(b"<title>a\xff\xfeb</title>", [("Content-Type", HTML)])
    assert (f["titles"], f["charset_from"]) == (["a\ufffd\ufffdb"], "default")


@pytest.mark.parametrize("label", ["base64", "undefined"])
def test_non_text_label_falls_to_default(label: str) -> None:
    """Метка не текстовой кодировки и кодек, что всегда бросает, — следующий источник."""
    f = facts(TITLE.encode(), [("Content-Type", f"{HTML}; charset={label}")])
    assert (f["charset_from"], f["titles"]) == ("default", ["Привет"])


@pytest.mark.parametrize("label", ["punycode", "utf-7", "unicode_escape", "raw_unicode_escape"])
@pytest.mark.parametrize("where", ["header", "meta"])
def test_python_only_codec_falls_to_default(label: str, where: str) -> None:
    """Кодек Python вне стандарта WHATWG Encoding — следующий источник, без исключения.

    `punycode` на чужом теле квадратичен и бросает на знаке вне ASCII после «-»; тело здесь —
    такое.
    """
    body = b"<title>a-\xff</title>"
    headers = [("Content-Type", HTML)]
    if where == "header":
        headers = [("Content-Type", f"{HTML}; charset={label}")]
    else:
        body = f'<meta charset="{label}">'.encode() + body
    f = facts(body, headers)
    assert (f["charset"], f["charset_from"], f["titles"]) == ("utf-8", "default", ["a-�"])


@pytest.mark.parametrize("name", sorted(WHATWG))
def test_whatwg_codec_reads_from_header(name: str) -> None:
    """Каждая кодировка списка WHATWG по своему имени `codecs` — источник `header`."""
    f = facts(b"<title>a</title>", [("Content-Type", f"{HTML}; charset={name}")])
    assert (f["charset"], f["charset_from"]) == (name, "header")


@pytest.mark.parametrize(
    ("label", "charset"),
    [
        ("us-ascii", "cp1252"),
        ("latin1", "cp1252"),
        ("iso-8859-9", "cp1254"),
        ("iso-8859-11", "cp874"),
        ("tis-620", "cp874"),
        ("gb2312", "gbk"),
        ("utf-16", "utf-16-le"),
    ],
)
def test_label_reads_as_browser(label: str, charset: str) -> None:
    """Метки, что браузер читает другой кодировкой стандарта, — той же, что браузер."""
    f = facts(b"<title>a</title>", [("Content-Type", f"{HTML}; charset={label}")])
    assert (f["charset"], f["charset_from"]) == (charset, "header")


def test_latin1_label_reads_euro() -> None:
    """`iso-8859-1` — как windows-1252: байт `0x80` — знак евро, а не управляющий знак."""
    f = facts(b"<title>\x80 5</title>", [("Content-Type", f"{HTML}; charset=iso-8859-1")])
    assert (f["charset"], f["titles"]) == ("cp1252", ["€ 5"])


@pytest.mark.parametrize("codec", sorted(WHATWG))
def test_pieces_read_as_whole(codec: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Сверх примеров: тело кусками читается, как целиком, — знак на стыке кусков, битые байты и
    обрыв в конце; NUL снят. Предел — начало того же текста длиннее предела, не больше куска."""
    body = random.Random(codec).randbytes(3000) + "Главная é 漢字\x00".encode()
    headers = [("Content-Type", f"text/html; charset={codec}")]
    whole = body.decode(codec, errors="replace").replace("\x00", "")
    monkeypatch.setattr(decode_mod, "PIECE", 7)
    assert decode_mod.decode(body, headers, len(whole)).text == whole
    start = decode_mod.decode(body, headers, 100).text
    assert whole.startswith(start) and 100 < len(start) <= 100 + 2 * 7


def test_open_escape_before_the_seam_reads_as_whole() -> None:
    """Сверх примеров: ISO-2022-JP, кусок кончается незакрытым `ESC $` и девятью обычными байтами —
    декодер по кускам здесь бросает, хотя целиком то же тело читается. Текст — как у целого."""
    body = b"a" * (decode_mod.PIECE - 11) + b"\x1b$" + b"a" * 9 + b"b" * 100
    headers = [("Content-Type", "text/html; charset=iso-2022-jp")]
    found = decode_mod.decode(body, headers, 2 * decode_mod.PIECE)
    assert (found.text, found.charset) == (body.decode("iso2022_jp", "replace"), "iso2022_jp")
