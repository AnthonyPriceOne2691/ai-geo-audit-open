"""Данные отчёта — договор поставщика книги (Ч5.6а): паспорт, сводка, проверки, страницы, слова.

Тексты основания и слова приходят готовыми: книга не знает правил Ч5.1 и таблиц справочника.
Коды статуса, важности и области — ключи `Words`. Страницы — итератор в порядке листа книги
«Страницы» (проверка, статус, путь побайтно); книга читает его один раз и порядок не пересчитывает.
Счёт скрытых ячеек растёт, пока читаются страницы: «Сводка» читает его после потока.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

Number = int | Decimal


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


@dataclass(frozen=True, slots=True)
class ReportData:
    passport: Passport
    summary: Summary
    checks: tuple[CheckRow, ...]
    pages: Iterator[PageRow]
    words: Words
    hidden: Hidden = field(default_factory=Hidden)
