"""Проверка собранного (Ч5.6а): книга читается обратно своим чтением архива, без структур писателя.

Сперва имена частей архива, затем их состав: ровно те, что объявлены в `[Content_Types].xml`, по
одному разу и только видов, что пишет писатель, — иначе «файл не читается». Листы — по
`workbook.xml` и его связям, текст ячейки — с адресом `r`; текст листа вне ячеек и значения
атрибутов всех его элементов, ячеек тоже, — пачкой, место — часть; прочие части — текст и значения
атрибутов (имена листов — атрибуты `workbook.xml`). Разбор — `xml.parsers.expat` потоком: объявление
DTD, комментарий и инструкция обработки — «файл не читается», сущностей он не раскрывает. Текст
судится как записан и как его покажет таблица — коды знаков `_xHHHH_` раскрыты (ECMA-376,
ST_Xstring); формы адреса — проценты, `+` как пробел, домен в обоих видах — судит стоп-лист. Причина
— первая найденная, в листе ячейка раньше части, без текста ячейки и записи; место — через тире:
экран ставит причину за «Файл не выпущен:». Место с записью — имя листа или адрес — не печатается:
причина называет часть; имя части с записью — «имя части архива».
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
import zlib
from collections.abc import Callable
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
_OVERRIDE: Final = "http://schemas.openxmlformats.org/package/2006/content-types Override"
_TYPES: Final = "[Content_Types].xml"
#: Части без своего объявления: сами типы и две связи — их вид задан расширением `rels`.
_UNDECLARED: Final = frozenset((_TYPES, "_rels/.rels", "xl/_rels/workbook.xml.rels"))
#: Виды частей книги по «Виду файла»: макросов, внешних связей, рисунков и гиперссылок нет.
_KINDS: Final = frozenset(
    (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml",
        "application/vnd.openxmlformats-officedocument.extended-properties+xml",
        "application/vnd.openxmlformats-package.core-properties+xml",
    )
)
_XSTRING: Final = re.compile("_x([0-9A-Fa-f]{4})_")
#: Сколько кусков пачки вне ячеек копится до суда: суд по одному — в разы дольше на большом листе.
_BATCH: Final = 4096


class _ForeignError(ValueError):
    """В книге то, чего писатель не пишет: DTD, комментарий, инструкция обработки, чужая часть."""


#: Сбои чтения, при которых книга — «файл не читается»; их же ловит сверка чисел Ч5.6б.
UNREADABLE_ERRORS: Final = (
    zipfile.BadZipFile,
    zlib.error,
    expat.ExpatError,
    _ForeignError,
    KeyError,
)


def place(sheet: str, ref: str) -> str:
    """Место в причине: лист книги и ячейка — через тире после текста причины."""
    return f" — лист книги «{sheet}», ячейка {ref}"


@dataclass(frozen=True, slots=True)
class Verdict:
    """«Годен» — `ok`; «не выпущен» — причина."""

    ok: bool
    reason: str | None = None


class _Asking(io.BytesIO):
    """Тело книги, чьё чтение перед каждым куском спрашивает `before_read`."""

    def __init__(self, body: bytes, before_read: Callable[[], None]) -> None:
        super().__init__(body)
        self._before_read = before_read

    def read(self, size: int | None = -1, /) -> bytes:
        self._before_read()
        return super().read(size)


def opened(body: bytes, before_read: Callable[[], None] | None) -> zipfile.ZipFile:
    """Архив книги на чтение; исключение `before_read` прерывает его на ближайшем куске."""
    return zipfile.ZipFile(io.BytesIO(body) if before_read is None else _Asking(body, before_read))


def inspect(
    body: bytes, stoplist: StopList, *, before_read: Callable[[], None] | None = None
) -> Verdict:
    """«Годен» или «не выпущен» с первой найденной записью; `before_read` — перед каждым куском
    архива: его исключение кончает проверку и выходит наружу."""
    try:
        with opened(body, before_read) as book:
            reason = _first_found(book, stoplist)
    except UNREADABLE_ERRORS:
        return Verdict(ok=False, reason=UNREADABLE)
    return Verdict(ok=reason is None, reason=reason)


def _first_found(book: zipfile.ZipFile, stoplist: StopList) -> str | None:
    if _found("\n".join(book.namelist()), stoplist):
        return NAMED
    _refuse_foreign_parts(book)
    listed = sheet_parts(book)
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


def _refuse_foreign_parts(book: zipfile.ZipFile) -> None:
    """Состав архива — не тот, что объявлен, имя дважды или вид части чужой: отказ."""
    with book.open(_TYPES) as stream:
        declared = {
            part.get("PartName", "").removeprefix("/"): part.get("ContentType")
            for part in _elements(stream, _OVERRIDE)
        }
    if sorted(book.namelist()) != sorted(_UNDECLARED | declared.keys()):
        raise _ForeignError(UNREADABLE)
    if not _KINDS.issuperset(declared.values()):
        raise _ForeignError(UNREADABLE)


def sheet_parts(book: zipfile.ZipFile) -> dict[str, str]:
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


def parser() -> expat.XMLParserType:
    """Разбор части книги потоком: имена с пространством через пробел; DTD, комментарий и
    инструкция обработки — отказ."""
    reader = expat.ParserCreate(namespace_separator=" ")
    reader.StartDoctypeDeclHandler = _refuse
    reader.CommentHandler = _refuse
    reader.ProcessingInstructionHandler = _refuse
    return reader


def _refuse(*_: object) -> None:
    raise _ForeignError(UNREADABLE)


def _elements(stream: IO[bytes], tag: str) -> list[dict[str, str]]:
    """Атрибуты элементов с именем `tag` по порядку."""
    found: list[dict[str, str]] = []

    def start(name: str, attrs: dict[str, str]) -> None:
        if name == tag:
            found.append(attrs)

    reader = parser()
    reader.StartElementHandler = start
    reader.ParseFile(stream)
    return found


def _sheet_found(stream: IO[bytes], stoplist: StopList) -> tuple[str | None, bool]:
    """Адрес первой ячейки листа с записью и запись вне текста ячеек; лист читается потоком."""
    sheet = _Sheet(stoplist)
    reader = parser()
    reader.StartElementHandler = sheet.start
    reader.EndElementHandler = sheet.end
    reader.CharacterDataHandler = sheet.chars
    reader.ParseFile(stream)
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

    reader = parser()
    reader.StartElementHandler = start
    reader.EndElementHandler = lambda _: flush()
    reader.CharacterDataHandler = text.append
    reader.ParseFile(stream)
    return found
