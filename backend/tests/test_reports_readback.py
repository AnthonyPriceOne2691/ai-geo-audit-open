"""Проверка собранного Ч5.6а — запись стоп-листа в любом месте книги (A1009).

Запись подкладывается по одной; причина называет лист и ячейку или часть файла и не несёт ни
текста ячейки, ни записи.
"""

from __future__ import annotations

import io
import random
import re
import struct
import zipfile
import zlib
from collections.abc import Callable, Iterator
from dataclasses import replace
from urllib.parse import quote

import pytest
import reports_sample as sample
from hang_guard import body_watched, no_hang, watch_of

from ai_geo_audit.reports.data import ReportData
from ai_geo_audit.reports.numbers import verify
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.reports.xls import build

PLANTED = "есть zzканарейка тут"
FOUND = "в файле запись стоп-листа"
ACE = "xn--zz-8kc0bzbi"  # «zzсайт» в виде для адреса


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: порча цикла поиска падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


def _at(sheet: str, cell: str) -> str:
    """Причина: место — лист книги и ячейка — через тире после текста."""
    return f"{FOUND} — лист книги «{sheet}», ячейка {cell}"


def _check(field: str) -> Callable[[ReportData], ReportData]:
    def plant(data: ReportData) -> ReportData:
        checks, row = list(data.checks), data.checks[1]
        if field == "detail":
            checks[1] = replace(row, detail=PLANTED)
        elif field == "recommendation":
            checks[1] = replace(row, recommendation=PLANTED)
        else:
            checks[1] = replace(row, name=PLANTED)
        return replace(data, checks=tuple(checks))

    return plant


def _block(data: ReportData) -> ReportData:
    checks = tuple(replace(c, block=PLANTED) if c.block == sample.SPEED else c for c in data.checks)
    blocks = (replace(data.summary.blocks[0], name=PLANTED), *data.summary.blocks[1:])
    return replace(data, checks=checks, summary=replace(data.summary, blocks=blocks))


def _path(data: ReportData) -> ReportData:
    rows = list(data.pages)
    rows[0] = replace(rows[0], path=f"/{PLANTED}")
    return replace(data, pages=iter(rows))


def _passport(data: ReportData) -> ReportData:
    return replace(data, passport=replace(data.passport, site=PLANTED))


PLACES = {
    "деталь": (_check("detail"), "Проверки", "O3"),
    "рекомендация": (_check("recommendation"), "Проверки", "P3"),
    "имя проверки": (_check("name"), "Проверки", "C3"),
    "путь": (_path, "Страницы", "C2"),
    "паспорт": (_passport, "Сводка", "B1"),
}


@pytest.mark.parametrize("place", PLACES)
def test_a1009_planted_entry_names_sheet_and_cell(place: str) -> None:
    """A1009: подложенная запись — «не выпущен», названы лист книги и ячейка."""
    plant, sheet, cell = PLACES[place]
    verdict = inspect(build(plant(sample.full())), parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, _at(sheet, cell))


def test_a1009_planted_block_names_summary_first() -> None:
    """A1009: запись в блоке «Сводки» — названа «Сводка» и её ячейка."""
    verdict = inspect(build(_block(sample.full())), parse(sample.STOPLIST))
    assert verdict.ok is False
    assert re.fullmatch(_at("Сводка", "A[0-9]+"), str(verdict.reason))


def test_a1009_planted_entry_in_document_properties_names_part() -> None:
    """A1009: запись в свойствах документа — названа часть файла."""
    end = b"</cp:coreProperties>"
    title = f"<dc:title>{PLANTED}</dc:title>".encode() + end
    body = _rewritten("docProps/core.xml", lambda part: part.replace(end, title))
    verdict = inspect(body, parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть docProps/core.xml")


def test_a1009_planted_entry_in_attribute_names_part() -> None:
    """A1009: запись в атрибуте части — названа часть файла."""
    name, planted = "Страницы".encode(), PLANTED.encode()
    body = _rewritten("xl/workbook.xml", lambda part: part.replace(name, planted, 1))
    verdict = inspect(body, parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть xl/workbook.xml")


def test_a1009_clean_book_is_good() -> None:
    """A1009: чистая книга — «годен»."""
    verdict = inspect(build(sample.full()), parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (True, None)


def _rewritten(name: str, change: Callable[[bytes], bytes]) -> bytes:
    body: bytes = sample.rewritten(build(sample.full()), name, change)
    return body


@pytest.mark.parametrize("coded", ["_x007A__x007A_канарейк", "_x007a__x007a_канарейк"])
def test_a1009_entry_written_in_char_codes_found(coded: str) -> None:
    """A1009: запись, набранная кодами знаков в обход писателя, найдена."""
    # Таблица показывает `_x007A_` и `_x007a_` как «z»: запись кодами знаков в обход писателя видна.
    body = _rewritten("xl/worksheets/sheet2.xml", lambda part: part.replace(
        "Сжать изображения".encode(), coded.encode()
    ))  # fmt: skip
    verdict = inspect(body, parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, _at("Проверки", "P3"))


def test_a1009_char_codes_from_site_stay_text_good() -> None:
    """A1009: коды знаков из данных сайта остаются текстом — «годен»."""
    data = sample.full()
    checks = list(data.checks)
    checks[1] = replace(checks[1], detail="_x007A__x007A_канарейк")
    body = build(replace(data, checks=tuple(checks)))
    assert inspect(body, parse(sample.STOPLIST)).ok


ADDRESSES = {
    "проценты": (sample.STOPLIST, "/" + quote(PLANTED)),
    "проценты дважды": (sample.STOPLIST, "/" + quote(quote(PLANTED))),
    "проценты трижды": (sample.STOPLIST, "/" + quote(quote(quote(PLANTED)))),
    "плюс в запросе": ("zzиван zzпетров\n", "/поиск?q=zzиван+zzпетров"),
    "домен буквами, в пути xn--": (".zzсайт\n", f"/go/www.{ACE}/"),
    "домен xn--, в пути буквами": (f".{ACE}\n", "/go/www.zzсайт/"),
}


@pytest.mark.parametrize("form", ADDRESSES)
def test_a1009_entry_in_address_form_of_path_found(form: str) -> None:
    """A1009: запись в пути в форме адреса найдена — «Страницы», ячейка пути."""
    # Путь лежит в базе как адрес: процентами, с `+` вместо пробела, с доменом в виде `xn--`.
    stoplist, path = ADDRESSES[form]
    data = sample.full()
    rows = list(data.pages)
    rows[0] = replace(rows[0], path=path)
    verdict = inspect(build(replace(data, pages=iter(rows))), parse(stoplist))
    assert (verdict.ok, verdict.reason) == (False, _at("Страницы", "C2"))


def test_unreadable_book_not_released() -> None:
    verdict = inspect(b"not a book", parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, "файл не читается")


@pytest.mark.parametrize("name", ["xl/worksheets/sheet2.xml", "docProps/app.xml"])
def test_doctype_in_any_part_not_released(name: str) -> None:
    doctype = b'<!DOCTYPE x [<!ENTITY e "zz">]>'
    body = _rewritten(name, lambda part: part.replace(b"?>", b"?>" + doctype, 1))
    verdict = inspect(body, parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, "файл не читается")


SHEET = "xl/worksheets/sheet2.xml"
OUTSIDE: dict[str, Callable[[bytes], bytes]] = {
    "текст после ячеек": lambda part: part.replace(
        b"</sheetData>", b"</sheetData>" + PLANTED.encode(), 1
    ),
    "атрибут строки": lambda part: part.replace(b"<row ", f'<row x="{PLANTED}" '.encode(), 1),
    "атрибут вида листа": lambda part: part.replace(
        b"<sheetView ", f'<sheetView x="{PLANTED}" '.encode(), 1
    ),
}


@pytest.mark.parametrize("where", OUTSIDE)
def test_planted_outside_cells_of_sheet_names_part(where: str) -> None:
    verdict = inspect(_rewritten(SHEET, OUTSIDE[where]), parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть {SHEET}")


def _planted_cell(part: bytes) -> bytes:
    """Первая текстовая ячейка листа: запись и в адресе, и в тексте."""
    planted = PLANTED.encode()
    return re.sub(
        rb'<c r="[A-Z]+[0-9]+"( t="inlineStr"[^>]*><is><t xml:space="preserve">)[^<]*',
        lambda cell: b'<c r="' + planted + b'"' + cell[1] + planted,
        part,
        count=1,
    )


CELL: dict[str, Callable[[bytes], bytes]] = {
    "атрибут ячейки": lambda part: part.replace(b"<c ", f'<c x="{PLANTED}" '.encode(), 1),
    "атрибут текста ячейки": lambda part: part.replace(
        b'<t xml:space="preserve">', f'<t xml:space="preserve" x="{PLANTED}">'.encode(), 1
    ),
    "адрес ячейки с записью в тексте": _planted_cell,
}


@pytest.mark.parametrize("where", CELL)
def test_planted_in_cell_attributes_names_part_not_address(where: str) -> None:
    verdict = inspect(_rewritten(SHEET, CELL[where]), parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть {SHEET}")


def _planted_text(part: bytes) -> bytes:
    """Первая текстовая ячейка листа: запись в тексте, адрес как был."""
    return re.sub(
        rb'(<t xml:space="preserve">)[^<]*', lambda cell: cell[1] + PLANTED.encode(), part, count=1
    )


def test_sheet_name_with_entry_not_printed_in_place() -> None:
    named = _rewritten(
        "xl/workbook.xml", lambda part: part.replace("Проверки".encode(), PLANTED.encode(), 1)
    )
    verdict = inspect(sample.rewritten(named, SHEET, _planted_text), parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — часть {SHEET}")


def test_planted_in_part_name_not_printed() -> None:
    body = sample.rewritten(build(sample.full()), f"xl/{PLANTED}.xml", lambda _: b"<x/>")
    verdict = inspect(body, parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, f"{FOUND} — имя части архива")


#: Разметка, которой писатель не пишет: по спеке XML она в части законна, а суд текста её не видит.
FOREIGN = {
    "комментарий": f"<!-- {PLANTED} -->",
    "инструкция обработки": f"<?x {PLANTED}?>",
    "комментарий без записи": "<!-- ! -->",
}


@pytest.mark.parametrize("markup", FOREIGN)
@pytest.mark.parametrize("name", [SHEET, "docProps/app.xml", "[Content_Types].xml"])
def test_foreign_markup_in_any_part_not_released(name: str, markup: str) -> None:
    body = _rewritten(name, lambda part: part + FOREIGN[markup].encode())
    verdict = inspect(body, parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, "файл не читается")


TYPES = "[Content_Types].xml"
MACROS = (
    '<Override PartName="/xl/vbaProject.bin" ContentType="application/vnd.ms-office.vbaProject"/>'
)


def _declared(override: str) -> Callable[[bytes], bytes]:
    return lambda part: part.replace(b"</Types>", override.encode() + b"</Types>")


def _with_part(name: str, override: str = "") -> bytes:
    """Книга с лишней частью `name`; `override` — её объявление в типах частей."""
    body: bytes = sample.rewritten(_rewritten(TYPES, _declared(override)), name, lambda _: b"<x/>")
    return body


def _twice() -> bytes:
    """Книга, где лист записан в архив дважды: читатели вправе взять разные записи."""
    buffer = io.BytesIO(build(sample.full()))
    with zipfile.ZipFile(buffer, "a") as book, pytest.warns(UserWarning, match="Duplicate name"):
        book.writestr(SHEET, book.read(SHEET))
    return buffer.getvalue()


PARTS: dict[str, Callable[[], bytes]] = {
    "часть не объявлена": lambda: _with_part("xl/externalLinks/externalLink1.xml"),
    "связи листа": lambda: _with_part("xl/worksheets/_rels/sheet2.xml.rels"),
    "объявлена частью чужого вида": lambda: _with_part("xl/vbaProject.bin", MACROS),
    "объявлена, а части нет": lambda: _rewritten(
        TYPES, _declared(MACROS.replace("vnd.ms-office.vbaProject", "xml"))
    ),
    "имя части дважды": _twice,
}


@pytest.mark.parametrize("case", PARTS)
def test_parts_off_the_declared_list_not_released(case: str) -> None:
    verdict = inspect(PARTS[case](), parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, "файл не читается")


def test_broken_compression_of_a_part_not_released() -> None:
    """Первый байт сжатых данных листа испорчен: вида блока `11` в deflate нет, и отказ приходит от
    `zlib`, а не от разбора архива."""
    body = bytearray(build(sample.full()))
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        at = book.getinfo(SHEET).header_offset
    name, extra = struct.unpack("<HH", body[at + 26 : at + 30])
    body[at + 30 + name + extra] = 0xFF
    with zipfile.ZipFile(io.BytesIO(body)) as book, pytest.raises(zlib.error):
        book.read(SHEET)
    verdict = inspect(bytes(body), parse(sample.STOPLIST))
    assert (verdict.ok, verdict.reason) == (False, "файл не читается")


@pytest.mark.parametrize("check", ["inspect", "verify"])
@body_watched
def test_a_large_sheet_is_read_by_chunks_and_each_is_asked_about(check: str) -> None:
    """Сверх примеров: `before_read` зовётся перед каждым куском архива — и внутри одного листа:
    не реже раза на 64 КиБ файла."""
    draw = random.Random(7)

    def asked(count: int) -> tuple[int, int]:
        data, calls = sample.full(), []
        [row, *_] = data.pages
        rows = [replace(row, path=f"/{draw.randbytes(1000).hex()}") for _ in range(count)]
        body = build(replace(data, pages=iter(rows)))
        if check == "inspect":
            inspect(body, parse(sample.STOPLIST), before_read=lambda: calls.append(None))
        else:
            verify(body, data, before_read=lambda: calls.append(None))
        return len(body), len(calls)

    (small, few), (large, many) = asked(1), asked(1500)
    assert large - small > 1 << 20
    assert many - few >= (large - small) >> 16
