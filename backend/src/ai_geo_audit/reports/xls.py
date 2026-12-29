"""Книга XLSX своим потоковым писателем (Ч5.6а): части — прямо в архив со сжатием, строки листа — по
мере потока. Промежуточного XML листа, общих строк и временных файлов нет.

Лист страниц, упёршийся в `row_limit` (строки листа вместе с шапкой), продолжается на «Страницы 2» и
дальше с той же шапкой; шапка каждого из них закреплена, фильтр — на всех его строках. Ширины
колонок задаются у каждого листа. Список листов известен после потока: `workbook.xml`, его связи
и типы частей пишутся последними. «Сводка» пишется в архив после страниц — число скрытых ячеек
известно только после потока; порядок листов в книге задаёт `workbook.xml`, а не архив.

Файл больше предела не выпускается: архив растёт в памяти, и сборка останавливается на записи,
что перешла предел, — поток страниц дальше не читается.
"""

from __future__ import annotations

import io
import itertools
import zipfile
from collections.abc import Buffer, Iterable, Iterator
from dataclasses import replace
from typing import Final
from xml.sax.saxutils import quoteattr

from ai_geo_audit.reports import cells, sheets
from ai_geo_audit.reports.data import ReportData
from ai_geo_audit.reports.sheets import Line

#: Предел строк листа таблицы — вместе с шапкой.
ROWS: Final = 1_048_576
#: Предел размера файла, байт. Число — по пробе: база процесса этапа, тело книги и две его копии,
#: что делает `asyncpg` при записи одним значением, — не выше половины предела памяти копии worker.
#: Проба — verify-report поставки Ч5.6а, «Предел размера файла».
SIZE_LIMIT: Final = 12 * 2**20
TOO_LARGE: Final = "размер больше допустимого — слишком много строк о страницах сайта"
AUTHOR: Final = "AI GEO Audit"

_DECL: Final = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_MAIN: Final = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_DOC_REL: Final = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL: Final = "http://schemas.openxmlformats.org/package/2006/relationships"
_TYPES: Final = "http://schemas.openxmlformats.org/package/2006/content-types"
_OFFICE: Final = "application/vnd.openxmlformats-officedocument"
_SHEET_OPEN: Final = f'{_DECL}<worksheet xmlns="{_MAIN}">'
_FROZEN: Final = (
    '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
    'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
)
_STYLES: Final = (
    f'{_DECL}<styleSheet xmlns="{_MAIN}">'
    '<numFmts count="1"><numFmt numFmtId="164" formatCode="dd.mm.yyyy hh:mm:ss"/></numFmts>'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" quotePrefix="1"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    "</cellXfs>"
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    "</styleSheet>"
)
_ROOT_RELS: Final = (
    f'{_DECL}<Relationships xmlns="{_PKG_REL}">'
    f'<Relationship Id="rId1" Type="{_DOC_REL}/officeDocument" Target="xl/workbook.xml"/>'
    f'<Relationship Id="rId2" Type="{_PKG_REL}/metadata/core-properties"'
    ' Target="docProps/core.xml"/>'
    f'<Relationship Id="rId3" Type="{_DOC_REL}/extended-properties" Target="docProps/app.xml"/>'
    "</Relationships>"
)
_CORE: Final = (
    f'{_DECL}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/'
    'core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
    f"<dc:creator>{AUTHOR}</dc:creator>"
    "</cp:coreProperties>"
)
_APP: Final = (
    f'{_DECL}<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
    'extended-properties">'
    f"<Application>{AUTHOR}</Application></Properties>"
)


class TooLargeError(ValueError):
    """Файл больше предела: книги нет, текст — причина «не выпущен» для экрана."""

    def __init__(self) -> None:
        super().__init__(TOO_LARGE)


class _Bounded(io.BytesIO):
    """Архив в памяти не больше `limit` байт: запись, что перешла бы предел, — отказ."""

    def __init__(self, limit: int) -> None:
        super().__init__()
        self._limit = limit

    def write(self, buffer: Buffer, /) -> int:
        if self.tell() + memoryview(buffer).nbytes > self._limit:
            raise TooLargeError
        return super().write(buffer)


def build(data: ReportData, *, row_limit: int = ROWS, size_limit: int = SIZE_LIMIT) -> bytes:
    """Книга из данных отчёта; поток страниц читается один раз. Файл больше `size_limit` — отказ
    `TooLargeError`."""
    if row_limit < 2:
        raise ValueError("row_limit — от 2: шапка и строка данных")
    buffer = _Bounded(size_limit)
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as book:
        _sheet(book, 2, sheets.checks(data), sheets.CHECK_WIDTHS, frozen=True)
        recorded = replace(data, pages=data.page_order.capture(data.pages, data.words))
        names = [sheets.SUMMARY, sheets.CHECKS, *_pages(book, sheets.pages(recorded), row_limit)]
        _sheet(book, 1, sheets.summary(data), sheets.SUMMARY_WIDTHS)
        _book_parts(book, names)
    return buffer.getvalue()


def _pages(book: zipfile.ZipFile, lines: Iterator[Line], row_limit: int) -> Iterator[str]:
    head = Line(sheets.PAGE_HEAD, head=True)
    for count in itertools.count(1):
        yield sheets.PAGES if count == 1 else f"{sheets.PAGES} {count}"
        rows = itertools.chain((head,), itertools.islice(lines, row_limit - 1))
        _sheet(book, count + 2, rows, sheets.PAGE_WIDTHS, frozen=True)
        following = next(lines, None)
        if following is None:
            return
        lines = itertools.chain((following,), lines)


def _sheet(
    book: zipfile.ZipFile,
    number: int,
    lines: Iterable[Line],
    widths: tuple[int, ...],
    *,
    frozen: bool = False,
) -> None:
    """Лист потоком; `frozen` — шапка закреплена, на всех строках фильтр."""
    cols = "".join(
        f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>'
        for i, width in enumerate(widths, 1)
    )
    with book.open(f"xl/worksheets/sheet{number}.xml", "w") as part:
        view = _FROZEN if frozen else ""
        part.write(f"{_SHEET_OPEN}{view}<cols>{cols}</cols><sheetData>".encode())
        last = width = 0
        for last, line in enumerate(lines, 1):
            width = max(width, len(line.cells))
            style = cells.HEAD if line.head else cells.PLAIN
            row = "".join(
                cells.cell(f"{cells.column(index)}{last}", value, style=style)
                for index, value in enumerate(line.cells, 1)
            )
            if row:
                part.write(f'<row r="{last}">{row}</row>'.encode())
        filtered = f'<autoFilter ref="A1:{cells.column(width)}{last}"/>' if frozen else ""
        part.write(f"</sheetData>{filtered}</worksheet>".encode())


def _book_parts(book: zipfile.ZipFile, names: list[str]) -> None:
    count = len(names)
    listed = "".join(
        f'<sheet name={quoteattr(name)} sheetId="{i}" r:id="rId{i}"/>'
        for i, name in enumerate(names, 1)
    )
    book.writestr(
        "xl/workbook.xml",
        f'{_DECL}<workbook xmlns="{_MAIN}" xmlns:r="{_DOC_REL}">'
        f"<sheets>{listed}</sheets></workbook>",
    )
    rels = "".join(
        f'<Relationship Id="rId{i}" Type="{_DOC_REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, count + 1)
    )
    styles = f'<Relationship Id="rId{count + 1}" Type="{_DOC_REL}/styles" Target="styles.xml"/>'
    book.writestr(
        "xl/_rels/workbook.xml.rels",
        f'{_DECL}<Relationships xmlns="{_PKG_REL}">{rels}{styles}</Relationships>',
    )
    book.writestr("xl/styles.xml", _STYLES)
    book.writestr("_rels/.rels", _ROOT_RELS)
    book.writestr("docProps/core.xml", _CORE)
    book.writestr("docProps/app.xml", _APP)
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml"'
        f' ContentType="{_OFFICE}.spreadsheetml.worksheet+xml"/>'
        for i in range(1, count + 1)
    )
    book.writestr(
        "[Content_Types].xml",
        f'{_DECL}<Types xmlns="{_TYPES}">'
        '<Default Extension="rels"'
        ' ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml"'
        f' ContentType="{_OFFICE}.spreadsheetml.sheet.main+xml"/>'
        f'<Override PartName="/xl/styles.xml" ContentType="{_OFFICE}.spreadsheetml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" '
        'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        f'<Override PartName="/docProps/app.xml" ContentType="{_OFFICE}.extended-properties+xml"/>'
        f"{overrides}</Types>",
    )
