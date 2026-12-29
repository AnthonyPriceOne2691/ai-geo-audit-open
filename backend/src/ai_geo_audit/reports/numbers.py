"""Сверка чисел собранной книги (Ч5.6б): книга читается обратно и сверяется с данными и базой.

Сверяются оценка сайта, «проверено» и «всего», счёт по статусам и блоки «Сводки»; код, статус и
счёт страниц каждой строки «Проверок», число и порядок строк «Страниц». Код, путь и статус
каждой страницы сверяются с потоком данных. Независимый пересчёт по базе (`Recount`) проверяет
числа сводки, счёт страниц и количество строк по коду и статусу. Ожидаемое считается здесь
из полей данных, а не строками листов писателя: ошибка раскладки в сверке не повторится. Элемент
формулы в любой ячейке — «не выпущен» прежде чисел. Листы читаются своим разбором архива, как у
проверки собранного; «Страницы» — потоком, без памяти о строках. Причина — первая найденная, место
через тире, без текста ячейки: сперва ячейки «Сводки» и «Проверок» — против данных, затем против
пересчёта, — потом строки «Страниц» в том же порядке. Счёт страниц итога, разошедшийся с его
выводами в базе, так называет ячейка «Проверок» против базы, а не строка «Страниц» против данных.
"""

from __future__ import annotations

import re
import string
import zipfile
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import IO, Final

from ai_geo_audit.reports import sheets
from ai_geo_audit.reports.data import (
    PAGE_DIGEST_SIZE,
    Counts,
    ReportData,
    Score,
    Summary,
    page_digest,
)
from ai_geo_audit.reports.readback import (
    UNREADABLE,
    UNREADABLE_ERRORS,
    Verdict,
    opened,
    parser,
    place,
)
from ai_geo_audit.reports.readback import sheet_parts as listed

DATA: Final = "числа файла не сошлись с данными"
BASE: Final = "числа файла не сошлись с базой"
FORMULA: Final = "формула в файле"
_MAIN: Final = "http://schemas.openxmlformats.org/spreadsheetml/2006/main "
_CELL: Final = _MAIN + "c"
_FORMULA: Final = _MAIN + "f"
_TEXTS: Final = frozenset((_MAIN + "v", _MAIN + "t"))
_REF: Final = re.compile("([A-Z]+)([0-9]+)")
_XSTRING: Final = re.compile("_x([0-9A-Fa-f]{4})_")
_CHUNK: Final = 1 << 16
#: Статусы строк «Страниц»: выводы без замечаний туда не пишутся.
_PAGE_ROWS: Final = ("error", "attention", "no_data")

Cell = str | Decimal | None
Expected = str | int | None


@dataclass(frozen=True, slots=True)
class Recount:
    """Пересчёт по строкам базы мимо сводки: сводка и счёт выводов страниц по коду проверки."""

    summary: Summary
    pages: Mapping[str, Counts]


def verify(
    body: bytes,
    data: ReportData,
    *,
    recount: Recount | None = None,
    before_read: Callable[[], None] | None = None,
) -> Verdict:
    """Сверить книгу с контрольными значениями сборки или свежим потоком страниц.

    После сборки повторное обращение к источнику страниц не требуется.
    """
    try:
        with opened(body, before_read) as book:
            reason = _first_off(book, data, recount)
    except UNREADABLE_ERRORS:
        return Verdict(ok=False, reason=UNREADABLE)
    return Verdict(ok=reason is None, reason=reason)


@dataclass(frozen=True, slots=True)
class _Expect:
    """Ожидаемое книги по одному источнику: причина, ячейки двух листов, строки «Страниц»."""

    reason: str
    summary: tuple[tuple[str, Expected], ...]
    checks: tuple[tuple[str, Expected], ...]
    rows: Counter[tuple[str, str]]


def _first_off(book: zipfile.ZipFile, data: ReportData, recount: Recount | None) -> str | None:
    expects = [_expect(DATA, data, data.summary, _pages(data), words=True)]
    if recount is not None:
        expects.append(_expect(BASE, data, recount.summary, recount.pages, words=False))
    order = data.page_order.expected(data.pages, data.words)
    read, tally, formula = _read_all(book, expects, order)
    if formula is not None:
        return FORMULA + formula
    return _cell_off(expects, read) or _rows_off(expects, tally)


def _read_all(
    book: zipfile.ZipFile, expects: list[_Expect], order: Iterator[bytes]
) -> tuple[dict[str, dict[str, Cell]], _Tally, str | None]:
    """Все листы в порядке книги: ячейки по имени листа, счёт строк «Страниц», первая формула."""
    read: dict[str, dict[str, Cell]] = {}
    tally, formula = _Tally(expects, order), None
    for part, name in listed(book).items():
        if _is_pages(name):
            with book.open(part) as stream:
                formula = tally.sheet(name, _cells(stream), formula)
        else:
            read[name], formula = _read(book, part, name, formula)
    return read, tally, formula


def _cell_off(expects: list[_Expect], read: Mapping[str, Mapping[str, Cell]]) -> str | None:
    """Первая ячейка «Сводки» или «Проверок» не с тем значением; листа нет — книга не читается."""
    summary, checks = read[sheets.SUMMARY], read[sheets.CHECKS]
    for expect in expects:
        for name, found, cells in (
            (sheets.SUMMARY, summary, expect.summary),
            (sheets.CHECKS, checks, expect.checks),
        ):
            ref = next((ref for ref, value in cells if found.get(ref) != value), None)
            if ref is not None:
                return expect.reason + place(name, ref)
    return None


def _rows_off(expects: list[_Expect], tally: _Tally) -> str | None:
    """Первое место, где строки «Страниц» разошлись с источником."""
    for expect, off in zip(expects, tally.finish(), strict=True):
        if off is not None:
            return expect.reason + off
    return None


def _pages(data: ReportData) -> dict[str, Counts]:
    return {row.code: row.pages for row in data.checks if row.pages is not None}


def _expect(
    reason: str,
    data: ReportData,
    total: Summary,
    pages: Mapping[str, Counts],
    *,
    words: bool,
) -> _Expect:
    """Ожидаемое: числа — из `total` и `pages`; коды и слова статусов — из данных, когда `words`."""
    cells = tuple(_summary(total))
    if words and data.sitemap is not None:
        cells += tuple(_sitemap(data))
    return _Expect(reason, cells, tuple(_checks(data, pages, words=words)), _rows(data, pages))


def _sitemap(data: ReportData) -> Iterator[tuple[str, Expected]]:
    """Сверить итог чтения и каждую пару код/путь после применения стоп-листа."""
    sitemap = data.sitemap
    assert sitemap is not None
    first = len(sheets.PASSPORT) + 13 + len(data.summary.blocks)
    yield f"B{first}", sitemap.count
    yield f"B{first + 1}", sitemap.reason or "Карта прочитана полностью"
    for number, page in enumerate(sitemap.missing, first + 3):
        yield f"A{number}", page.status
        yield f"B{number}", page.path
    yield f"A{first + 3 + len(sitemap.missing)}", None


def _summary(total: Summary) -> Iterator[tuple[str, Expected]]:
    """«Сводка»: оценка сайта, «проверено», «всего» столбцом B; счёт по статусам; строки блоков."""
    first = len(sheets.PASSPORT) + 2
    yield f"B{first}", _value_of(total.score)
    yield f"B{first + 1}", total.score.checked
    yield f"B{first + 2}", total.score.total
    for number, status in enumerate(sheets.STATUSES, first + 4):
        yield f"B{number}", getattr(total.counts, status)
    for number, block in enumerate(total.blocks, first + 10):
        yield f"A{number}", block.name
        yield f"B{number}", _value_of(block.score)
        yield f"C{number}", block.score.checked
        yield f"D{number}", block.score.total


def _value_of(score: Score) -> Expected:
    return sheets.NO_SCORE if score.value is None else score.value


def _checks(
    data: ReportData, pages: Mapping[str, Counts], *, words: bool
) -> Iterator[tuple[str, Expected]]:
    """«Проверки»: код и слово статуса (когда `words`) и счёт страниц каждой строки по порядку."""
    status, first = _column(sheets.CHECK_HEAD.index("Статус")), len(sheets.CHECK_HEAD)
    for number, row in enumerate(data.checks, 2):
        if words:
            yield f"A{number}", row.code
            yield f"{status}{number}", data.words.status[row.status]
        counts = pages.get(row.code)
        for i, name in enumerate(sheets.PAGE_STATUSES):
            yield f"{_column(first + i)}{number}", None if counts is None else getattr(counts, name)
    if words:
        yield f"A{len(data.checks) + 2}", None


def _rows(data: ReportData, pages: Mapping[str, Counts]) -> Counter[tuple[str, str]]:
    """Строки «Страниц» по коду проверки и слову статуса."""
    rows: Counter[tuple[str, str]] = Counter()
    for code, counts in pages.items():
        for name in _PAGE_ROWS:
            rows[code, data.words.status[name]] += getattr(counts, name)
    return +rows


def _column(index: int) -> str:
    return string.ascii_uppercase[index]


def _is_pages(name: str) -> bool:
    return name == sheets.PAGES or name.startswith(f"{sheets.PAGES} ")


def _read(
    book: zipfile.ZipFile, part: str, name: str, formula: str | None
) -> tuple[dict[str, Cell], str | None]:
    """Ячейки небольшого листа по адресу и первая формула книги до него."""
    read: dict[str, Cell] = {}
    with book.open(part) as stream:
        for ref, value, has_formula in _cells(stream):
            read[ref] = value
            if formula is None and has_formula:
                formula = place(name, ref)
    return read, formula


class _Tally:
    """Строки «Страниц» потоком: счёт по коду и статусу против каждого источника ожидаемого."""

    def __init__(self, expects: list[_Expect], order: Iterator[bytes]) -> None:
        self._expects = expects
        self._order = order
        self._seen = [Counter[tuple[str, str]]() for _ in expects]
        self._codes = [Counter[str]() for _ in expects]
        self._limits = [_by_code(expect.rows) for expect in expects]
        self._off: list[str | None] = [None for _ in expects]
        self._last = (sheets.PAGES, 1)

    def sheet(
        self, name: str, cells: Iterator[tuple[str, Cell, bool]], formula: str | None
    ) -> str | None:
        row = 0
        fields: dict[str, Cell] = {}
        for ref, value, has_formula in cells:
            column, number = _split(ref)
            if formula is None and has_formula:
                formula = place(name, ref)
            if number != row:
                self._row(name, row, fields)
                row = number
                fields.clear()
            if column in ("A", "C", "D"):
                fields[column] = value
        self._row(name, row, fields)
        self._last = (name, max(row, 1))
        return formula

    def _row(self, name: str, number: int, fields: Mapping[str, Cell]) -> None:
        if number < 2:
            return
        key = (str(fields.get("A")), str(fields.get("D")))
        for i, expect in enumerate(self._expects):
            self._seen[i][key] += 1
            self._codes[i][key[0]] += 1
            if self._off[i] is not None:
                continue
            if self._codes[i][key[0]] > self._limits[i][key[0]]:
                self._off[i] = place(name, f"A{number}")
            elif self._seen[i][key] > expect.rows[key]:
                self._off[i] = place(name, f"D{number}")
        if self._off[0] is None:
            self._off[0] = self._page_off(name, number, fields)

    def _page_off(self, name: str, number: int, fields: Mapping[str, Cell]) -> str | None:
        """Один общий поток для всех продолжений листа, без повторного чтения шапок."""
        expected = next(self._order, None)
        if expected is None:
            return place(name, f"A{number}")
        for index, column in enumerate(("A", "C", "D")):
            value = fields.get(column)
            start = index * PAGE_DIGEST_SIZE
            wanted = expected[start : start + PAGE_DIGEST_SIZE]
            if not isinstance(value, str) or page_digest(value) != wanted:
                return place(name, f"{column}{number}")
        return None

    def finish(self) -> list[str | None]:
        """Первое место расхождения строк по каждому источнику; недостача — строка за последней."""
        name, row = self._last
        short = place(name, f"A{row + 1}")
        if self._off[0] is None and next(self._order, None) is not None:
            self._off[0] = short
        return [
            off if off is not None or seen == expect.rows else short
            for off, seen, expect in zip(self._off, self._seen, self._expects, strict=True)
        ]


def _by_code(rows: Counter[tuple[str, str]]) -> Counter[str]:
    codes: Counter[str] = Counter()
    for (code, _), count in rows.items():
        codes[code] += count
    return codes


def _split(ref: str) -> tuple[str, int]:
    found = _REF.fullmatch(ref)
    if found is None:
        raise KeyError(ref)
    return found[1], int(found[2])


def _cells(stream: IO[bytes]) -> Iterator[tuple[str, Cell, bool]]:
    """Ячейки листа потоком: адрес, значение и есть ли элемент формулы."""
    cell = _Open()
    reader = parser()
    reader.StartElementHandler = cell.start
    reader.EndElementHandler = cell.end
    reader.CharacterDataHandler = cell.chars
    while chunk := stream.read(_CHUNK):
        reader.Parse(chunk, False)
        yield from cell.found
        cell.found.clear()
    reader.Parse(b"", True)
    yield from cell.found


@dataclass(slots=True)
class _Open:
    """Ячейка, что читается сейчас, и ячейки, прочитанные с прошлой пачки."""

    ref: str = ""
    kind: str = "n"
    formula: bool = False
    inside: bool = False
    text: list[str] = field(default_factory=list)
    found: list[tuple[str, Cell, bool]] = field(default_factory=list)

    def start(self, name: str, attrs: dict[str, str]) -> None:
        if name == _CELL:
            self.ref, self.kind, self.formula = attrs.get("r", ""), attrs.get("t", "n"), False
            self.text.clear()
        elif name == _FORMULA:
            self.formula = True
        elif name in _TEXTS:
            self.inside = True

    def end(self, name: str) -> None:
        if name in _TEXTS:
            self.inside = False
        elif name == _CELL:
            self.found.append((self.ref, _value(self.kind, "".join(self.text)), self.formula))

    def chars(self, data: str) -> None:
        if self.inside:
            self.text.append(data)


def _value(kind: str, text: str) -> Cell:
    """Текст XLSX раскрывается один раз после сборки всех фрагментов ячейки."""
    if kind in ("inlineStr", "str"):
        # Подстановка не обрабатывает свой результат: `_x005F_x0041_` остаётся `_x0041_`.
        return _XSTRING.sub(lambda code: chr(int(code[1], 16)), text)
    if kind != "n":
        return text
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return text
