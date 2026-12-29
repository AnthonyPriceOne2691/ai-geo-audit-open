"""Кодировка страницы (Ч5.2а1): BOM → `charset` из `Content-Type` → `<meta charset>` или
`http-equiv="Content-Type"` в первых 1024 байтах → UTF-8.

Метку проверяют `codecs.lookup` и список стандарта WHATWG Encoding: незнакомая Python и чужая
стандарту (`punycode`, `utf-7`, `unicode_escape`, `base64`) — следующий источник. Разбор таких
кодеков на чужом теле бывает квадратичным или бросает. Байт, что не читается, — U+FFFD
(`errors="replace"`); NUL снят. Тело читается кусками до предела знаков: текст в памяти бывает
вчетверо тяжелее тела, а за пределом он разбору не нужен.
"""

from __future__ import annotations

import codecs
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

#: BOM и кодировка по нему: UTF-8 и двухбайтный юникод в обоих порядках.
BOMS: Final = (
    (codecs.BOM_UTF8, "utf-8"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)
#: `<meta>` с кодировкой ищется в первых байтах тела.
META_BYTES: Final = 1024
#: Байт тела в куске.
PIECE: Final = 64 * 1024
#: Кодировки стандарта WHATWG Encoding — именами `codecs`, без псевдонимов ниже.
WHATWG: Final = frozenset(
    {
        "utf-8",
        "utf-16-le",
        "utf-16-be",
        "cp866",
        "koi8-r",
        "koi8-u",
        "mac-roman",
        "cp874",
        "iso8859-2",
        "iso8859-3",
        "iso8859-4",
        "iso8859-5",
        "iso8859-6",
        "iso8859-7",
        "iso8859-8",
        "iso8859-10",
        "iso8859-13",
        "iso8859-14",
        "iso8859-15",
        "iso8859-16",
        "cp1250",
        "cp1251",
        "cp1252",
        "cp1253",
        "cp1254",
        "cp1255",
        "cp1256",
        "cp1257",
        "cp1258",
        "gbk",
        "gb18030",
        "big5",
        "euc_jp",
        "iso2022_jp",
        "shift_jis",
        "euc_kr",
    }
)
#: Метки, что браузер по стандарту читает другой его кодировкой: ASCII и Latin-1 — windows-1252,
#: Latin-5 — windows-1254, TIS-620 — windows-874, GB2312 — GBK, UTF-16 без порядка — UTF-16LE.
AS_BROWSER: Final = {
    "ascii": "cp1252",
    "iso8859-1": "cp1252",
    "iso8859-9": "cp1254",
    "iso8859-11": "cp874",
    "tis-620": "cp874",
    "gb2312": "gbk",
    "utf-16": "utf-16-le",
}
#: Отдельное имя параметра или атрибута, включая charset внутри значения content.
_HEADER: Final = re.compile(r"(?:^|[;,\s])charset\s*=\s*[\"']?([^\"';,\s]+)", re.IGNORECASE)
_META: Final = re.compile(
    rb"<meta\s[^>]*?(?<=[\s;\"'])charset\s*=\s*[\"']?\s*([-\w.:]+)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Decoded:
    """Текст страницы, кодировка (имя `codecs`) и её источник: `bom`, `header`, `meta`,
    `default`."""

    text: str
    charset: str
    charset_from: str


def decode(body: bytes, headers: list[tuple[str, str]], limit: int) -> Decoded:
    """Текст тела по первому годному источнику кодировки: весь или с началом длиннее `limit`
    знаков — до конца куска, на котором предел перейдён."""
    for bom, codec in BOMS:
        if body.startswith(bom):
            return Decoded(_text(body, len(bom), codec, limit), codec, "bom")
    for source, label in _labels(body, headers):
        name = _codec(label)
        if name is not None:
            return Decoded(_text(body, 0, name, limit), name, source)
    return Decoded(_text(body, 0, "utf-8", limit), "utf-8", "default")


def _text(body: bytes, start: int, codec: str, limit: int) -> str:
    """Текст тела с байта `start` без NUL, кусками, пока знаков не больше `limit`. Декодер по кускам
    бросает на незакрытой последовательности ISO-2022-JP у стыка — тогда тело читается целиком."""
    reader = codecs.getincrementaldecoder(codec)("replace")
    parts: list[str] = []
    size = 0
    try:
        for at in range(start, len(body), PIECE):
            end = at + PIECE
            parts.append(reader.decode(body[at:end], final=end >= len(body)).replace("\x00", ""))
            size += len(parts[-1])
            if size > limit:
                break
    except UnicodeError:
        return body[start:].decode(codec, errors="replace").replace("\x00", "")
    return "".join(parts)


def _labels(body: bytes, headers: list[tuple[str, str]]) -> Iterator[tuple[str, str]]:
    """Метки по порядку источников: заголовки `Content-Type`, затем `<meta>`."""
    for name, value in headers:
        if name.lower() == "content-type" and (found := _HEADER.search(value)):
            yield "header", found.group(1)
    if meta := _META.search(body[:META_BYTES]):
        yield "meta", meta.group(1).decode("ascii")


def _codec(label: str) -> str | None:
    """Имя кодировки стандарта по метке, как её читает браузер; незнакомая Python (и с NUL —
    `ValueError`) и чужая стандарту — `None`."""
    try:
        name = codecs.lookup(label).name
    except (LookupError, ValueError):
        return None
    return AS_BROWSER.get(name, name if name in WHATWG else None)
