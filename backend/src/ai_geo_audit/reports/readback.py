"""Проверка собранного (Ч5.6а): книга читается обратно своим чтением архива, без структур писателя.

Сперва имена частей архива. Листы — по `workbook.xml` и его связям, текст ячейки — с адресом `r`;
текст листа вне ячеек и значения атрибутов всех его элементов, ячеек тоже, — пачкой, место — часть;
прочие части — текст и значения атрибутов (имена листов — атрибуты `workbook.xml`). Разбор —
`xml.parsers.expat` потоком: объявление DTD — «файл не читается», сущностей он не раскрывает. Текст
судится как записан и как его покажет таблица — коды знаков `_xHHHH_` раскрыты (ECMA-376,
ST_Xstring); формы адреса — проценты, `+` как пробел, домен в обоих видах — судит стоп-лист.
Причина — первая найденная, в листе ячейка раньше части, без текста ячейки и записи; место — через
тире: экран ставит причину за «Файл не выпущен:». Место с записью — имя листа или адрес — не
печатается: причина называет часть; имя части с записью — «имя части архива».
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from dataclasses import dataclass
from typing import IO, Final
from xml.parsers import expat

from ai_geo_audit.reports.stoplist import StopList

FOUND: Final = "в файле запись стоп-листа"
NAMED: Final = f"{FOUND} — имя части архива"
UNREADABLE: Final = "файл не читается"
_SHEET: Final = "http://schemas.openxmlformats.org/spreadsheetml/2006/main sheet"
_CELL: Final = "http://schemas.openxmlformats.org/spreadsheetml/2006/main c"
_REL_ID: Final = "http://schemas.openxmlformats.org/officeDocument/2006/relationships id"
_RELATION: Final = "http://schemas.openxmlformats.org/package/2006/relationships Relationship"
_XSTRING: Final = re.compile("_x([0-9A-Fa-f]{4})_")
#: Сколько кусков пачки вне ячеек копится до суда: суд по одному — в разы дольше на большом листе.
_BATCH: Final = 4096


class _DoctypeError(ValueError):
    """Объявление DTD в части книги: свой писатель его не пишет."""


def place(sheet: str, ref: str) -> str:
    """Место в причине: лист книги и ячейка — через тире после текста причины."""
    return f" — лист книги «{sheet}», ячейка {ref}"


@dataclass(frozen=True, slots=True)
class Verdict:
    """«Годен» — `ok`; «не выпущен» — причина."""

    ok: bool
    reason: str | None = None


def inspect(body: bytes, stoplist: StopList) -> Verdict:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as book:
            reason = _first_found(book, stoplist)
    except (zipfile.BadZipFile, expat.ExpatError, _DoctypeError, KeyError):
        return Verdict(ok=False, reason=UNREADABLE)
    return Verdict(ok=reason is None, reason=reason)


def _first_found(book: zipfile.ZipFile, stoplist: StopList) -> str | None:
    if _found("\n".join(book.namelist()), stoplist):
        return NAMED
    listed = _sheets(book)
    for part, name in listed.items():
        with book.open(part) as stream:
            ref, outside = _sheet_found(stream, stoplist)
        if ref is not None and not _found(f"{name}\n{ref}", stoplist):
            return FOUND + place(name, ref)
        if ref is not None or outside:
            return f"{FOUND} — часть {part}"
    for part in book.namelist():
        if part not in listed:
            with book.open(part) as stream:
                if _part_found(stream, stoplist):
                    return f"{FOUND} — часть {part}"
    return None


def _sheets(book: zipfile.ZipFile) -> dict[str, str]:
    """Часть листа → имя листа, в порядке книги."""
    with book.open("xl/_rels/workbook.xml.rels") as stream:
        rels = _elements(stream, _RELATION)
    target = {
        rel.get("Id"): posixpath.normpath(posixpath.join("xl", rel.get("Target", ""))).lstrip("/")
        for rel in rels
    }
    with book.open("xl/workbook.xml") as stream:
        return {target[sheet[_REL_ID]]: sheet["name"] for sheet in _elements(stream, _SHEET)}


def _found(text: str, stoplist: StopList) -> bool:
    """Запись в тексте как записан или как покажет таблица; формы адреса судит стоп-лист."""
    shown = _XSTRING.sub(lambda code: chr(int(code[1], 16)), text)
    return stoplist.found(text) or (shown != text and stoplist.found(shown))


def _parser() -> expat.XMLParserType:
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartDoctypeDeclHandler = _refuse_doctype
    return parser


def _refuse_doctype(*_: object) -> None:
    raise _DoctypeError(UNREADABLE)


def _elements(stream: IO[bytes], tag: str) -> list[dict[str, str]]:
    """Атрибуты элементов с именем `tag` по порядку."""
    found: list[dict[str, str]] = []

    def start(name: str, attrs: dict[str, str]) -> None:
        if name == tag:
            found.append(attrs)

    parser = _parser()
    parser.StartElementHandler = start
    parser.ParseFile(stream)
    return found


def _sheet_found(stream: IO[bytes], stoplist: StopList) -> tuple[str | None, bool]:
    """Адрес первой ячейки листа с записью и запись вне текста ячеек; лист читается потоком."""
    sheet = _Sheet(stoplist)
    parser = _parser()
    parser.StartElementHandler = sheet.start
    parser.EndElementHandler = sheet.end
    parser.CharacterDataHandler = sheet.chars
    parser.ParseFile(stream)
    sheet.judge()
    return sheet.found, sheet.beyond


class _Sheet:
    """Разбор листа: текст ячейки судится с адресом.

    Текст вне ячеек и значения атрибутов всех элементов копятся пачкой через перевод строки —
    запись стоп-листа его не пересекает, а для границы слова и конца хоста он край — и судятся на
    границе элемента, когда пачка велика, и в конце разбора. Значение, что уже было в пачке, не
    повторяется: у ячеек одни и те же `t`, `s` и `xml:space`; память повторов — до `_BATCH`
    значений на лист.
    """

    __slots__ = ("batch", "beyond", "depth", "found", "ref", "seen", "stoplist", "text")

    def __init__(self, stoplist: StopList) -> None:
        self.stoplist = stoplist
        self.text: list[str] = []
        self.batch: list[str] = []
        self.seen: set[str] = set()
        self.depth = 0
        self.ref: str | None = None
        self.found: str | None = None
        self.beyond = False

    def judge(self) -> None:
        self.beyond = self.beyond or _found("".join(self.batch), self.stoplist)
        self.batch.clear()

    def start(self, name: str, attrs: dict[str, str]) -> None:
        if self.depth:
            self.depth += 1
        else:
            self.batch.append("\n")
            if name == _CELL:
                self.depth = 1
                self.ref = attrs.get("r", "")
                self.text.clear()
        if attrs:
            self._values(attrs)

    def _values(self, attrs: dict[str, str]) -> None:
        seen, batch = self.seen, self.batch
        for value in attrs.values():
            if value not in seen:
                batch.append(value + "\n")
                if len(seen) < _BATCH:
                    seen.add(value)
        if len(batch) > _BATCH:
            self.judge()

    def end(self, _: str) -> None:
        if not self.depth:
            self.batch.append("\n")
            return
        self.depth -= 1
        if not self.depth and self.found is None and _found("".join(self.text), self.stoplist):
            self.found = self.ref

    def chars(self, data: str) -> None:
        (self.text if self.depth else self.batch).append(data)


def _part_found(stream: IO[bytes], stoplist: StopList) -> bool:
    """Запись в тексте или значении атрибута части вне листов."""
    text: list[str] = []
    found = False

    def flush() -> None:
        nonlocal found
        found = found or _found("".join(text), stoplist)
        text.clear()

    def start(_: str, attrs: dict[str, str]) -> None:
        nonlocal found
        flush()
        found = found or any(_found(value, stoplist) for value in attrs.values())

    parser = _parser()
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda _: flush()
    parser.CharacterDataHandler = text.append
    parser.ParseFile(stream)
    return found
