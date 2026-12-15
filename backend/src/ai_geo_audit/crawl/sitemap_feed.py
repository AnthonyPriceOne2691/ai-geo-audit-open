"""Тело карты — expat кусками, и счёт памяти, которую он при этом держит (Ч4.1б, К12): буфер
длинной лексемы, строки одного тега, DTD. Счёт — до разбора куска: внутри него память уже занята.
Множители — замеры `tracemalloc` на expat 2.8.1 (decisions Ч4.1б)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Final
from xml.parsers import expat

from ai_geo_audit.crawl.sitemap_names import Names

#: Кусок тела для expat: буфер expat — кусок, а не 1 МиБ, которым режет pyexpat (замер: 3 МиБ
#: против 200 КиБ на карте в 4 МиБ).
FEED: Final = 64 * 1024
#: Тег или ссылка, чьё начало уже в буфере expat на столько байт, а конца нет, — стоп: атрибут в
#: 11 МиБ со знаком вне BMP держал шесть потолков, 164 тысячи атрибутов одного тега — восемь.
TOKEN_MAX: Final = 64 * 1024
#: Буфер expat — до двух длин лексемы, на росте — ещё две; после неё не сжимается.
_BUFFER: Final = 2
#: Строки тега, что ждёт конца, — на байт, ждавший прошлого куска: тег не длиннее двух кусков, на
#: нём — до 15 байт на байт тега (однобайтная кодировка, знак — три байта UTF-8), после — до 4.
_STRINGS: Final = 24
_STRINGS_KEPT: Final = 8
#: Память атрибута одного тега, байт: строки, списки и таблицы expat и наши, замер — до 425. Тег
#: занимает её до вызова обработчика — счёт по знакам `=`.
_ATTRIBUTE: Final = 512
#: Внутренний DTD — на байт: имена из `<!ATTLIST имя>` без атрибутов — до 8, перечень значений в
#: однобайтной кодировке — до 15; обработчиков, что их увидели бы, у expat нет.
_DTD: Final = 16
#: Комментарий, инструкция и объявление: строк Python из них нет, длинные — только в счёт буфера.
_SILENT: Final = (b"<!", b"<?")


class LongTokenError(Exception):
    """Тег или ссылка длиннее `TOKEN_MAX` — место её начала."""


class _Dtd:
    """Длина внутреннего DTD: открытого — с его начала, закрытого — целиком и до конца разбора. У
    объявления без внутренней части начало и конец — одно место."""

    def __init__(self, parser: expat.XMLParserType) -> None:
        self._parser, self._at, self._length = parser, -1, 0
        parser.StartDoctypeDeclHandler = self._opened
        parser.EndDoctypeDeclHandler = self._closed

    def _opened(self, *_args: object) -> None:
        self._at = self._parser.CurrentByteIndex

    def _closed(self) -> None:
        self._length, self._at = self.length(self._parser.CurrentByteIndex), -1

    def length(self, end: int) -> int:
        """Байт внутреннего DTD до места `end`."""
        return self._length if self._at < 0 else end - self._at


def feed(
    parser: expat.XMLParserType,
    names: Names,
    data: bytes,
    *,
    cut: bool,
    charge: Callable[[int], None],
) -> None:
    """Тело — кусками `FEED` через `memoryview`, без копий. `charge` судит бюджет до куска: что
    останется до конца разбора — в `names.kept`, что займёт сам кусок — аргументом. Место expat
    между вызовами, пока лексема ждёт, бывает −1 — несъеденное тогда от последнего известного
    места. Тег или ссылка, что ждёт конца дольше `TOKEN_MAX`, — `LongTokenError`. Обрезанное — без
    конца документа."""
    view, dtd = memoryview(data), _Dtd(parser)
    eaten = longest = waited = 0
    for at in range(0, len(view), FEED):
        end = min(at + FEED, len(view))
        token, waits = end - eaten, 0 if _silent(data, eaten) else at - eaten
        longest, waited = max(longest, token), max(waited, waits)
        names.kept = _BUFFER * longest + _STRINGS_KEPT * waited + _DTD * dtd.length(end)
        signs = data.count(b"=", max(eaten, at - TOKEN_MAX), end)
        charge(_BUFFER * token + _STRINGS * waits + _ATTRIBUTE * signs)
        parser.Parse(view[at:end], False)
        eaten = max(eaten, parser.CurrentByteIndex)
        if end - eaten > TOKEN_MAX and not _silent(data, eaten):
            raise LongTokenError(eaten)
    if not cut:
        parser.Parse(b"", True)


def _silent(data: bytes, at: int) -> bool:
    """Лексема с места `at` — комментарий, объявление или инструкция, в UTF-8 или UTF-16."""
    return data[at : at + 4].replace(b"\0", b"").startswith(_SILENT)
