"""Записи стоп-листа в данных сайта (Ч5.6б): ячейка целиком — «[скрыто]», число — на «Сводке».

Данные сайта — путь страницы и деталь проверки и страницы, а с деталью — и «Основание»: его текст
строится из неё (`checks.basis.describe`). Ячейка заменяется целиком: после приведения текста место
записи в исходной строке не восстановить, а остаток слова раскрыл бы запись. Наши тексты — имена,
рекомендации, паспорт, «Основание» при чистой детали — не трогаются: запись в них ловит проверка
собранного. Страницы остаются потоком: замена идёт по мере чтения, счёт растёт вместе с ней.
Запись ищется во всех формах адреса, что судит стоп-лист, — проценты, `+` как пробел, домен в обоих
видах, — как и у проверки собранного. Коды знаков `_xHHHH_` данных не раскрываются: писатель пишет
их текстом.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import Final

from ai_geo_audit.reports.data import CheckRow, Hidden, PageRow, ReportData
from ai_geo_audit.reports.stoplist import StopList

HIDDEN: Final = "[скрыто]"


def hide(data: ReportData, stoplist: StopList) -> ReportData:
    """Данные с заменой ячеек сайта, где есть запись; счёт — в `hidden` новых данных."""
    hidden = Hidden()

    def cell(value: str) -> str:
        if not stoplist.found(value):
            return value
        hidden.cells += 1
        return HIDDEN

    def detailed[Row: (CheckRow, PageRow)](row: Row) -> Row:
        if row.detail is None or not stoplist.found(row.detail):
            return row
        return replace(row, detail=cell(row.detail), basis_text=cell(row.basis_text))

    def pages() -> Iterator[PageRow]:
        for row in data.pages:
            yield replace(detailed(row), path=cell(row.path))

    sitemap = data.sitemap
    if sitemap is not None:
        missing = tuple(replace(row, path=cell(row.path)) for row in sitemap.missing)
        sitemap = replace(sitemap, missing=missing)
    return replace(
        data,
        checks=tuple(map(detailed, data.checks)),
        pages=pages(),
        hidden=hidden,
        sitemap=sitemap,
    )
