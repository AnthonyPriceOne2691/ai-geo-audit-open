"""Записи стоп-листа в данных сайта Ч5.6б — ячейка целиком «[скрыто]», счёт на «Сводке» (A1710).

Данные сайта — путь страницы и деталь на «Проверках» и «Страницах», а с деталью — и «Основание»,
построенное из неё. Наши тексты замене не подлежат: запись в рекомендации или в одном «Основании»
по-прежнему не выпускает файл.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from urllib.parse import quote

import pytest
import reports_sample as sample

from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.reports.data import CheckRow, PageRow, ReportData
from ai_geo_audit.reports.hide import hide
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.reports.xls import build

#: Слово спеки, не модуля: его видит клиент в файле.
HIDDEN = "[скрыто]"
PLANTED = "есть zzканарейка тут"
LABEL = "Скрыто ячеек"


def _check(field: str) -> Callable[[ReportData], ReportData]:
    def plant(data: ReportData) -> ReportData:
        checks, row = list(data.checks), data.checks[1]
        detail = field == "detail"
        checks[1] = replace(row, detail=PLANTED) if detail else replace(row, recommendation=PLANTED)
        return replace(data, checks=tuple(checks))

    return plant


def _page(field: str) -> Callable[[ReportData], ReportData]:
    def plant(data: ReportData) -> ReportData:
        rows = list(data.pages)
        path = field == "path"
        rows[0] = replace(rows[0], path=f"/{PLANTED}") if path else replace(rows[0], detail=PLANTED)
        return replace(data, pages=iter(rows))

    return plant


#: Место — правка данных, лист, строка листа с шапкой (с нуля), колонка (с нуля).
PLACES = {
    "деталь проверки": (_check("detail"), "Проверки", 2, 14),
    "путь страницы": (_page("path"), "Страницы", 1, 2),
    "деталь страницы": (_page("detail"), "Страницы", 1, 7),
}


def _hidden(lines: list[list[sample.Value | None]]) -> object:
    return next(line[1] for line in lines if line and line[0] == LABEL)


@pytest.mark.parametrize("place", PLACES)
def test_a1710_site_cell_with_entry_hidden_whole(place: str) -> None:
    plant, sheet, row, column = PLACES[place]
    stoplist = parse(sample.STOPLIST)
    body = build(hide(plant(sample.full()), stoplist))
    found, clean = sample.table(body), sample.table(build(sample.full()))
    assert found[sheet][row][column] == HIDDEN
    assert _hidden(found["Сводка"]) == 1
    found[sheet][row][column] = clean[sheet][row][column]
    summary = found["Сводка"]
    summary[[line[:1] for line in summary].index([LABEL])][1] = 0
    assert found == clean
    assert inspect(body, stoplist).ok


def _based[Row: (CheckRow, PageRow)](row: Row, basis: Basis, detail: str) -> Row:
    """Строка, чьё «Основание» построено из детали `describe` — как его строит поставщик."""
    finding = Finding(Status(row.status), basis, detail=detail)
    return replace(row, detail=detail, basis_text=describe(finding))


def _based_check(index: int, basis: Basis, detail: str) -> Callable[[ReportData], ReportData]:
    def plant(data: ReportData) -> ReportData:
        checks = list(data.checks)
        checks[index] = _based(checks[index], basis, detail)
        return replace(data, checks=tuple(checks))

    return plant


def _based_page(data: ReportData) -> ReportData:
    rows = list(data.pages)
    rows[0] = _based(rows[0], Basis.FINDING, PLANTED)
    return replace(data, pages=iter(rows))


#: Место — правка данных, лист, строка листа с шапкой (с нуля).
BASED = {
    "найденное у проверки": (_based_check(2, Basis.FINDING, PLANTED), "Проверки", 3),
    "отметка у проверки": (_based_check(2, Basis.MARK, PLANTED), "Проверки", 3),
    "ключевая страница": (_based_check(1, Basis.KEY_PAGE, f"/{PLANTED}"), "Проверки", 2),
    "найденное у страницы": (_based_page, "Страницы", 1),
}


@pytest.mark.parametrize("place", BASED)
def test_a1710_basis_built_from_the_detail_is_hidden_with_it(place: str) -> None:
    plant, sheet, row = BASED[place]
    stoplist = parse(sample.STOPLIST)
    body = build(hide(plant(sample.full()), stoplist))
    found, clean = sample.table(body), sample.table(build(sample.full()))
    head = found[sheet][0]
    for name in ("Основание", "Деталь"):
        column = head.index(name)
        assert found[sheet][row][column] == HIDDEN
        found[sheet][row][column] = clean[sheet][row][column]
    assert _hidden(found["Сводка"]) == 2
    assert found[sheet] == clean[sheet]
    assert inspect(body, stoplist).ok


@pytest.mark.parametrize("sheet", ["Проверки", "Страницы"])
def test_entry_in_the_basis_alone_is_our_text_and_withholds(sheet: str) -> None:
    # Деталь чистая: запись пришла не с сайта, а из нашего текста.
    data = sample.full()
    if sheet == "Проверки":
        row = replace(data.checks[2], basis_text=PLANTED)
        data = replace(data, checks=(*data.checks[:2], row, *data.checks[3:]))
    else:
        rows = list(data.pages)
        data = replace(data, pages=iter([replace(rows[0], basis_text=PLANTED), *rows[1:]]))
    stoplist = parse(sample.STOPLIST)
    body = build(hide(data, stoplist))
    assert _hidden(sample.table(body)["Сводка"]) == 0
    verdict = inspect(body, stoplist)
    assert not verdict.ok
    assert (verdict.reason or "").startswith(f"в файле запись стоп-листа — лист книги «{sheet}»")


ACE = "xn--zz-8kc0bzbi"  # «zzсайт» в виде для адреса
ADDRESSES = {
    "проценты": (sample.STOPLIST, "/" + quote(PLANTED)),
    "проценты дважды": (sample.STOPLIST, "/" + quote(quote(PLANTED))),
    "плюс в запросе": ("zzиван zzпетров\n", "/поиск?q=zzиван+zzпетров"),
    "домен буквами, в пути xn--": (".zzсайт\n", f"/go/www.{ACE}/"),
    "домен xn--, в пути буквами": (f".{ACE}\n", "/go/www.zzсайт/"),
}


@pytest.mark.parametrize("form", ADDRESSES)
def test_a1710_entry_in_address_form_of_path_hidden(form: str) -> None:
    # Путь лежит в базе как адрес: запись в любой его форме скрывается, как и буквами.
    text, path = ADDRESSES[form]
    data = sample.full()
    rows = list(data.pages)
    rows[0] = replace(rows[0], path=path)
    stoplist = parse(text)
    body = build(hide(replace(data, pages=iter(rows)), stoplist))
    found = sample.table(body)
    assert found["Страницы"][1][2] == HIDDEN
    assert _hidden(found["Сводка"]) == 1
    assert inspect(body, stoplist).ok


def test_a1710_without_entries_nothing_hidden() -> None:
    body = build(hide(sample.full(), parse(sample.STOPLIST)))
    assert sample.table(body) == sample.table(build(sample.full()))
    assert _hidden(sample.table(body)["Сводка"]) == 0


def test_a1710_entry_in_our_text_still_withholds() -> None:
    stoplist = parse(sample.STOPLIST)
    body = build(hide(_check("recommendation")(sample.full()), stoplist))
    verdict = inspect(body, stoplist)
    assert (verdict.ok, verdict.reason) == (
        False,
        "в файле запись стоп-листа — лист книги «Проверки», ячейка P3",
    )


def test_a1710_pages_stay_a_stream() -> None:
    taken: list[PageRow] = []

    def rows() -> Iterator[PageRow]:
        for row in sample.page_rows():
            taken.append(row)
            yield row

    data = hide(replace(sample.full(), pages=rows()), parse(sample.STOPLIST))
    assert taken == []
    build(data)
    assert len(taken) == sum(1 for _ in sample.page_rows())
