"""Данные отчёта — договор поставщика книги (Ч5.6а): паспорт, сводка, проверки, страницы, слова.

Тексты основания и слова приходят готовыми: книга не знает правил Ч5.1 и таблиц справочника.
Коды статуса, важности и области — ключи `Words`. Страницы — итератор в порядке листа книги
«Страницы» (проверка, статус, путь побайтно); книга читает его один раз и порядок не пересчитывает.
Счёт скрытых ячеек растёт, пока читаются страницы: «Сводка» читает его после потока.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Final

from ai_geo_audit.audits.sitemap_summary import SitemapSummary
from ai_geo_audit.reports.cells import clean

Number = int | Decimal
PAGE_DIGEST_SIZE: Final = 16
PAGE_RECORD_SIZE: Final = 3 * PAGE_DIGEST_SIZE


@dataclass(frozen=True, slots=True)
class Passport:
    site: str
    audit_id: int
    check_set: str
    set_version: int
    edition: int
    mode: str
    #: Язык и страна аудита — коды ISO, как в базе; названия — Часть 10.
    language: str
    country: str
    built_at: datetime
    file_version: int


@dataclass(frozen=True, slots=True)
class Score:
    """Оценка по правилу Ч5.1: `value` — `None`, когда проверенных нет."""

    value: int | None
    checked: int
    total: int


@dataclass(frozen=True, slots=True)
class Counts:
    ok: int
    attention: int
    error: int
    no_data: int


@dataclass(frozen=True, slots=True)
class Block:
    name: str
    score: Score


@dataclass(frozen=True, slots=True)
class Summary:
    score: Score
    counts: Counts
    blocks: tuple[Block, ...]


@dataclass(frozen=True, slots=True)
class CheckRow:
    """Итог проверки; `pages` — `None` у области «сайт» и у итога без счёта страниц."""

    code: str
    block: str
    name: str
    importance: str
    scope: str
    status: str
    basis_text: str
    value: Number | None
    threshold: Number | None
    unit: str | None
    pages: Counts | None
    detail: str | None
    recommendation: str | None


@dataclass(frozen=True, slots=True)
class PageRow:
    code: str
    name: str
    path: str
    status: str
    basis_text: str
    value: Number | None
    threshold: Number | None
    detail: str | None


@dataclass(frozen=True, slots=True)
class Words:
    status: Mapping[str, str]
    importance: Mapping[str, str]
    scope: Mapping[str, str]


@dataclass(slots=True)
class Hidden:
    """Ячеек данных сайта, заменённых на «[скрыто]»; без замены — 0."""

    cells: int = 0


def page_digest(value: str) -> bytes:
    """Контрольное значение одного отображаемого поля страницы."""
    encoded = value.encode("utf-8", "surrogatepass")
    return hashlib.blake2b(encoded, digest_size=PAGE_DIGEST_SIZE).digest()


@dataclass(slots=True)
class PageOrder:
    """Контрольные значения полей A, C, D в порядке однократного чтения источника."""

    records: bytearray = field(default_factory=bytearray, repr=False)
    complete: bool = False

    def capture(self, pages: Iterator[PageRow], words: Words) -> Iterator[PageRow]:
        """Запоминать только отображаемые поля, до раскладки строки писателем."""
        if self.complete or self.records:
            raise RuntimeError("поток страниц уже читался")
        for row in pages:
            self._append(row, words)
            yield row
        self.complete = True

    def _append(self, row: PageRow, words: Words) -> None:
        for value in (row.code, row.path, words.status[row.status]):
            self.records.extend(page_digest(clean(value)))

    def expected(self, pages: Iterator[PageRow], words: Words) -> Iterator[bytes]:
        """После сборки читать сохранённое. Свежий источник расходовать по одной строке."""
        offset = 0
        while True:
            if offset == len(self.records):
                if self.complete:
                    return
                row = next(pages, None)
                if row is None:
                    self.complete = True
                    return
                self._append(row, words)
            end = offset + PAGE_RECORD_SIZE
            yield bytes(self.records[offset:end])
            offset = end


@dataclass(frozen=True, slots=True)
class ReportData:
    passport: Passport
    summary: Summary
    checks: tuple[CheckRow, ...]
    pages: Iterator[PageRow]
    words: Words
    hidden: Hidden = field(default_factory=Hidden)
    sitemap: SitemapSummary | None = None
    page_order: PageOrder = field(default_factory=PageOrder, init=False, repr=False, compare=False)
