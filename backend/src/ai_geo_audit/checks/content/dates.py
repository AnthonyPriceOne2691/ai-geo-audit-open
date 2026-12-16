"""Даты, код 21 (спека Ч5.5, п. 7): запись и порядок дат статьи в разметке и `meta`.

Странице проверка подходит, если в JSON-LD или Microdata есть тип статьи — `Article` или его
подтип по словарю schema.org (`ARTICLES`). Даты — `datePublished` и `dateModified` первого
объекта статьи JSON-LD; `article:published_time` и `article:modified_time` из `meta`. Запись —
`ГГГГ-ММ-ДД`, по желанию «T» или пробел и время, за ним по желанию `Z` или смещение `±чч:мм` или
`±ччмм`; до 40 знаков, цифры ASCII, дата — по календарю, смещение меньше суток; иное — «не
читается», без исключения; пустая строка и `null` — даты нет. Сравнение — моменты, если у обеих
дат есть время и смещение, иначе календарные даты в своём смещении; допуск — сутки. Пары — внутри
JSON-LD и внутри `meta`, не крест-накрест.
"""

from __future__ import annotations

import re
from calendar import monthrange
from collections.abc import Mapping
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Final, NamedTuple

from ai_geo_audit.checks.content.markup import microdata_types, objects
from ai_geo_audit.checks.verdict import Basis, Finding, Status

#: `Article` и его подтипы — словарь schema.org, версия 30.1 (2026-09-16).
ARTICLES: Final = frozenset(
    {
        "Article",
        "AdvertiserContentArticle",
        "NewsArticle",
        "AnalysisNewsArticle",
        "AskPublicNewsArticle",
        "BackgroundNewsArticle",
        "OpinionNewsArticle",
        "ReportageNewsArticle",
        "ReviewNewsArticle",
        "Report",
        "SatiricalArticle",
        "ScholarlyArticle",
        "MedicalScholarlyArticle",
        "SocialMediaPosting",
        "BlogPosting",
        "LiveBlogPosting",
        "DiscussionForumPosting",
        "TechArticle",
        "APIReference",
    }
)
#: Запись длиннее — «не читается», до разбора.
LONGEST: Final = 40
PUBLISHED: Final = "дата публикации не читается"
MODIFIED: Final = "дата обновления не читается"
EARLY: Final = "обновление раньше публикации"
APART: Final = "даты публикации расходятся"
NONE: Final = "дат JSON-LD и meta нет"

#: Запись даты; границы времени и смещения (меньше суток) — здесь, день по календарю — в `_day`.
_RECORD: Final = re.compile(
    r"(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"(?:[T ](?P<hour>[01]\d|2[0-3]):(?P<minute>[0-5]\d)"
    r"(?::(?P<second>[0-5]\d)(?:\.(?P<fraction>\d+))?)?"
    r"(?:Z|(?P<sign>[+-])(?P<off_hour>[01]\d|2[0-3]):?(?P<off_minute>[0-5]\d))?)?",
    re.ASCII,
)
_DAY: Final = timedelta(days=1)
_ORDER: Final = (PUBLISHED, MODIFIED, EARLY, APART)


class _Record(NamedTuple):
    """Дата записи: календарная дата в своём смещении и момент — при времени и смещении."""

    day: date
    moment: datetime | None


class _Read(NamedTuple):
    """Запись источника: есть ли она и прочитанная дата (`None` у записи — «не читается»); без
    полей — записи нет."""

    present: bool = False
    record: _Record | None = None


class _Source(NamedTuple):
    """Даты источника: слово источника, публикация и обновление."""

    word: str
    published: _Read
    modified: _Read


def judge(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Вывод правила 21 над фактами страницы; пороги правило не читает."""
    found = objects(facts, ARTICLES)
    if not found and ARTICLES.isdisjoint(microdata_types(facts)):
        return Finding(Status.NO_DATA, Basis.EMPTY)
    tags = facts.get("meta")
    meta = tags if isinstance(tags, Mapping) else {}
    markup = found[0] if found else {}
    sources = (
        _Source("разметка", _read(markup, "datePublished"), _read(markup, "dateModified")),
        _Source(
            "meta", _read(meta, "article:published_time"), _read(meta, "article:modified_time")
        ),
    )
    reasons = _reasons(sources)
    if reasons:
        return Finding(Status.ERROR, Basis.FINDING, detail="; ".join(reasons))
    return Finding(Status.OK, Basis.FINDING, detail=_present(sources, found=bool(found)))


def _reasons(sources: tuple[_Source, _Source]) -> list[str]:
    reasons: set[str] = set()
    for source in sources:
        published, modified = source.published, source.modified
        if published.present and published.record is None:
            reasons.add(PUBLISHED)
        if modified.present and modified.record is None:
            reasons.add(MODIFIED)
        if published.record and modified.record and _ahead(published.record, modified.record):
            reasons.add(EARLY)
    one, other = (source.published.record for source in sources)
    if one and other and (_ahead(one, other) or _ahead(other, one)):
        reasons.add(APART)
    return [reason for reason in _ORDER if reason in reasons]


def _present(sources: tuple[_Source, _Source], *, found: bool) -> str:
    """Какие даты есть: «публикация — разметка, meta; обновление — нет»."""
    published = [source.word for source in sources if source.published.present]
    modified = [source.word for source in sources if source.modified.present]
    if not (found or published or modified):
        return NONE
    return (
        f"публикация — {', '.join(published) or 'нет'}; обновление — {', '.join(modified) or 'нет'}"
    )


def _ahead(first: _Record, second: _Record) -> bool:
    """`first` позже `second` больше допуска: моменты — на 24 часа, даты — на день."""
    if first.moment is not None and second.moment is not None:
        return first.moment - second.moment > _DAY
    return first.day - second.day > _DAY


def _read(source: Mapping[str, object], key: str) -> _Read:
    """Запись даты: ключа нет, `null` или строка пустая — даты нет; не строка или не по записи
    — «не читается»."""
    value = source.get(key)
    if value is None:
        return _Read()
    text = value.strip() if isinstance(value, str) else None
    if text == "":
        return _Read()
    match = _RECORD.fullmatch(text) if text is not None and len(text) <= LONGEST else None
    return _Read(present=True, record=None if match is None else _record(match))


def _record(match: re.Match[str]) -> _Record | None:
    """Дата записи; дня нет в календаре — `None`. Момент — при времени и смещении."""
    day = _day(int(match["year"]), int(match["month"]), int(match["day"]))
    if day is None:
        return None
    if match["hour"] is None or not (match["sign"] or match[0].endswith("Z")):
        return _Record(day, None)
    size = timedelta(hours=int(match["off_hour"] or 0), minutes=int(match["off_minute"] or 0))
    clock = time(
        int(match["hour"]),
        int(match["minute"]),
        int(match["second"] or 0),
        int((match["fraction"] or "0").ljust(6, "0")[:6]),
        tzinfo=timezone(-size if match["sign"] == "-" else size),
    )
    return _Record(day, datetime.combine(day, clock))


def _day(year: int, month: int, day: int) -> date | None:
    """День по календарю или ничего — без исключения `date`."""
    if year < 1 or not 1 <= month <= 12 or not 1 <= day <= monthrange(year, month)[1]:
        return None
    return date(year, month, day)
