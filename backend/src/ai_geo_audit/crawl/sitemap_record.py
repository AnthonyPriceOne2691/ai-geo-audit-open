"""Запись чтения карт сайта (Ч4.3б): источник и исход файла, файл, своя страница, запись чтения и
её полнота. Вынесено из `sitemap_read` (Ч4.1б): файл чтения — у предела длины."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from ai_geo_audit.crawl.sitemap_parse import TOO_MANY, Drop, Kind

#: Место страницы в списке страниц и во множестве путей чтения, байт (с запасом к замеру 51).
_SLOTS: Final = 64

#: Начала признаков разбора, которые гасят полноту записи, сверх предела записей `TOO_MANY`
#: (решения ведущей 2026-12-07 и 2026-12-08).
_XML_BROKEN: Final = "XML не разобран"
_GZIP_BROKEN: Final = "сжатый файл (gzip) не распаковывается"
_JUNK_AFTER: Final = "после сжатых данных — не gzip"
DTD_REFUSALS: Final = (
    "объявление сущностей в DTD — не читается",
    "объявление атрибутов в DTD — не читается",
)
_GAP_SIGNS: Final = (TOO_MANY, _XML_BROKEN, _GZIP_BROKEN, _JUNK_AFTER, *DTD_REFUSALS)


class Source(StrEnum):
    """Откуда взят адрес файла карты."""

    ROBOTS = "robots.txt"
    GUESS = "типичный адрес"
    INDEX = "индекс"


class Outcome(StrEnum):
    """Исход файла карты: 2xx — «прочитан» или «не карта»; 404 и 410 — «нет»; 401 и 403 —
    «закрыт»; иное — «не прочитан» с причиной словами."""

    READ = "прочитан"
    NOT_MAP = "не карта"
    ABSENT = "нет"
    CLOSED = "закрыт"
    NOT_READ = "не прочитан"


#: Источник и исход файла, которые гасят полноту записи (решения ведущей 2026-12-08): файл
#: объявлен сайтом, а его страниц мы не знаем; «не карта» и «закрыт» типичного адреса и «нет»
#: любого её не гасят.
_GAP_OUTCOMES: Final = frozenset(
    {
        (Source.INDEX, Outcome.NOT_MAP),
        (Source.INDEX, Outcome.CLOSED),
        (Source.ROBOTS, Outcome.NOT_MAP),
        (Source.ROBOTS, Outcome.CLOSED),
    }
)


@dataclass(frozen=True, slots=True)
class FileRecord:
    """Файл карты в записи чтения. `url` — адрес файла после `clean_url` (у негодной строки —
    как дана); `reason` — пусто, кроме «не прочитан»: там текст целиком, «не прочитан: …»;
    `status` и `final_url` — у ответа; `kind`, `entries` (записей), `with_lastmod` (записей с
    `lastmod`), `signs`, `truncated` — у разобранного тела 2xx; `cause` — «сертификат»."""

    url: str
    source: Source
    outcome: Outcome
    reason: str = ""
    status: int | None = None
    final_url: str | None = None
    kind: Kind | None = None
    entries: int = 0
    with_lastmod: int = 0
    signs: tuple[str, ...] = ()
    truncated: bool = False
    cause: str | None = None


@dataclass(frozen=True, slots=True)
class Page:
    """Своя страница карты: адрес как в карте, путь от `own`, `lastmod` строкой как дан."""

    url: str
    path: str
    lastmod: str | None = None


def page_cost(page: Page) -> int:
    """Память страницы в записи чтения (К7): сама запись, адрес, путь, `lastmod` по `getsizeof` и
    место в списке страниц и во множестве путей (замер Ч4.1б: 51 байт на 50 000 страниц)."""
    lastmod = sys.getsizeof(page.lastmod) if page.lastmod is not None else 0
    return (
        sys.getsizeof(page) + sys.getsizeof(page.url) + sys.getsizeof(page.path) + lastmod + _SLOTS
    )


@dataclass(frozen=True, slots=True)
class SitemapRecord:
    """Запись чтения: строки `Sitemap` robots.txt как даны, файлы по порядку запросов (и без
    запроса — негодная строка, запрет robots.txt), свои страницы по порядку, отсев по причинам —
    причины `own` по значению члена (`foreign`, `scheme` …), «повтор», «карта чужого сайта» и
    отсев разбора файлов (`Drop`) суммой; причина конца чтения — пусто или «не дочитан: файлов
    больше N», «не дочитан: адресов больше N», «не дочитан: дольше N с» (дробь с запятой),
    `HALTED`; отметка «прервано»."""

    lines: tuple[str, ...] = ()
    files: tuple[FileRecord, ...] = ()
    pages: tuple[Page, ...] = ()
    dropped: dict[str, int] = field(default_factory=dict)
    end: str = ""
    interrupted: bool = False

    @property
    def found(self) -> bool:
        """Найдена — хоть один файл «прочитан»."""
        return any(file.outcome is Outcome.READ for file in self.files)

    @property
    def complete(self) -> bool:
        """Полная — найдена, причины конца чтения нет, и ни один файл её не гасит: «не прочитан»,
        «обрезан», предел записей, «XML не разобран», отказ DTD, отсев сущности, битое сжатие
        или не gzip после сжатого, «не карта» и «закрыт» из индекса или robots.txt. Не гасят:
        «нет», «не карта» и
        «закрыт» типичного адреса; отсев «карта чужого сайта» (спека, In scope; решения ведущей
        2026-12-07 и 2026-12-08)."""
        return _complete(self)


def _complete(record: SitemapRecord) -> bool:
    """Тело `SitemapRecord.complete` — вне `property`: декорированную функцию mutmut 3.8.1 не
    портит (правило ведущей 2026-12-02)."""
    # При внешнем DTD пропущенная сущность может дать только отсев без признака файла.
    return (
        record.found
        and not record.end
        and not record.dropped.get(Drop.ENTITY.value, 0)
        and not any(map(_gap, record.files))
    )


def _gap(file: FileRecord) -> bool:
    """Гасит ли файл полноту: «не прочитан», «обрезан», признак из `_GAP_SIGNS`, исход из
    `_GAP_OUTCOMES` у своего источника."""
    return (
        file.outcome is Outcome.NOT_READ
        or file.truncated
        or (file.source, file.outcome) in _GAP_OUTCOMES
        or any(sign.startswith(_GAP_SIGNS) for sign in file.signs)
    )
