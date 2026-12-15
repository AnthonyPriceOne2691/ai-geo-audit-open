"""Даты, код 21 (A1477, A1478): правило боевого реестра над фактами страницы со статьёй JSON-LD,
Microdata и `meta`. Даты — условные; причины — литералами спеки, п. 7."""

from __future__ import annotations

from typing import Any

import pytest
from content_sample import article, judged, ld

from ai_geo_audit.checks.verdict import Basis, Finding, Status

BOTH = "публикация — разметка; обновление — разметка"
EARLY = "обновление раньше публикации"
APART = "даты публикации расходятся"
PUBLISHED = "дата публикации не читается"
MODIFIED = "дата обновления не читается"


def dates(*items: object, **facts: Any) -> Finding:
    return judged("21", ld(*items, **facts))


def ok(detail: str) -> Finding:
    return Finding(Status.OK, Basis.FINDING, detail=detail)


def error(*reasons: str) -> Finding:
    return Finding(Status.ERROR, Basis.FINDING, detail="; ".join(reasons))


def test_a1477_article_dates() -> None:
    """A1477: без типа статьи — «Нет данных», `empty`; публикация 2026-03-01, обновление
    2026-02-01 — «Ошибка», «обновление раньше публикации»; обновление 2026-03-01 — «ОК», обе даты
    в разметке; статья только по Microdata, без дат — «ОК», «дат JSON-LD и meta нет»."""
    assert dates({"@type": "WebPage", "datePublished": "2026-03-01"}) == Finding(
        Status.NO_DATA, Basis.EMPTY
    )
    early = article(datePublished="2026-03-01", dateModified="2026-02-01")
    assert dates(early) == error(EARLY)
    assert dates(article(datePublished="2026-03-01", dateModified="2026-03-01")) == ok(BOTH)
    micro = {"microdata": [{"type": "https://schema.org/BlogPosting", "props": ["headline"]}]}
    assert judged("21", micro) == ok("дат JSON-LD и meta нет")


LONG = "2026-03-01T10:00:00." + "5" * 280


@pytest.mark.parametrize(
    ("published", "modified", "expected"),
    [
        ("вчера", None, error(PUBLISHED)),
        ("2026-03-01", 20260301, error(MODIFIED)),
        ({"@value": "2026-03-01"}, None, error(PUBLISHED)),
        (LONG, None, error(PUBLISHED)),
        ("2026-W09-7", None, error(PUBLISHED)),
        ("20260301", None, error(PUBLISHED)),
        ("2026-02-30", None, error(PUBLISHED)),
        ("2026-03-01T10:00:00+25:00", None, error(PUBLISHED)),
        ("٢٠٢٦-03-01", None, error(PUBLISHED)),
        ("2026-03-01 10:00:00", " 2026-03-01T10:00:00.5Z ", ok(BOTH)),
        ("", None, ok("публикация — нет; обновление — нет")),
        ("2026-03-02", "2026-03-01T23:30:00-05:00", ok(BOTH)),
        ("2026-03-02T01:00:00+02:00", "2026-03-01T23:30:00Z", ok(BOTH)),
        ("2026-03-02T10:00:00+02:00", "2026-03-01T09:00:00+02:00", error(EARLY)),
        ("2026-03-03", "2026-03-01", error(EARLY)),
        ("2026-03-02", "2026-03-01", ok(BOTH)),
        ("2026-03-02T10:00:00-0330", "2026-03-01T13:00:00Z", error(EARLY)),
    ],
    ids=[
        "1_word",
        "2_number",
        "3_object",
        "4_300_signs",
        "5_week",
        "5_basic",
        "5_no_such_day",
        "5_offset_of_a_day",
        "5_digits_not_ascii",
        "6_space_and_fraction",
        "7_empty",
        "9_within_a_day",
        "10_moments",
        "11_25_hours",
        "12_two_days",
        "13_one_day",
        "15_offset_without_colon",
    ],
)
def test_a1478_date_records(published: object, modified: object, expected: Finding) -> None:
    """A1478 (1)–(7), (9)–(13), (15): запись даты статьи JSON-LD — не читается: слово, число,
    объект, строка в 300 знаков, неделя, базовая запись, 30 февраля, смещение в сутки, цифры не
    ASCII; читается: пробел вместо «T», доли секунды, края, смещение без двоеточия; пустая — даты
    нет. Сравнение: моменты — при времени и смещении у обеих, иначе календарь; допуск — сутки."""
    props = {"datePublished": published}
    if modified is not None:
        props["dateModified"] = modified
    assert dates(article(**props)) == expected


def test_a1478_null_is_no_date() -> None:
    """A1478 (16): `null` в разметке — даты нет, как у пустой строки, а не «не читается»."""
    updated = article(datePublished="2026-03-01", dateModified=None)
    assert dates(updated) == ok("публикация — разметка; обновление — нет")
    assert dates(article(datePublished=None)) == ok("публикация — нет; обновление — нет")


def test_a1478_publication_in_markup_and_meta() -> None:
    """A1478 (8): публикация 2026-03-01 в JSON-LD и `article:published_time`
    2026-03-05T10:00:00+02:00 — «даты публикации расходятся»; (14): публикация в JSON-LD
    2026-03-05, обновление в `meta` 2026-03-01 — «ОК»: крест-накрест не сравнивается."""
    apart = {"meta": {"article:published_time": "2026-03-05T10:00:00+02:00"}}
    assert dates(article(datePublished="2026-03-01"), **apart) == error(APART)
    cross = {"meta": {"article:modified_time": "2026-03-01"}}
    assert dates(article(datePublished="2026-03-05"), **cross) == ok(
        "публикация — разметка; обновление — meta"
    )


@pytest.mark.parametrize(
    ("published", "modified", "expected"),
    [
        ("2026-03-02T10:00Z", "2026-03-01T10:00:00Z", ok(BOTH)),
        ("2026-03-02T10:00:01Z", "2026-03-01T10:00:00Z", error(EARLY)),
        ("2026-03-02T10:00:00.1Z", "2026-03-01T10:00:00.05Z", error(EARLY)),
        ("2026-03-02T10:00:00.1234567Z", "2026-03-01T10:00:00.1234567Z", ok(BOTH)),
        ("2026-03-02T10:00:00+00:00", "2026-03-01T10:00:00Z", ok(BOTH)),
        ("2026-03-02T10:00:00+03:30", "2026-03-01T06:45:00Z", ok(BOTH)),
        ("2026-03-02T10:00:00-03:30", "2026-03-01T13:00:00Z", error(EARLY)),
        ("2026-03-02T10:00:00", "2026-03-01T09:00:00Z", ok(BOTH)),
    ],
    ids=[
        "exactly_24_hours",
        "a_second_over",
        "a_fraction_over",
        "seven_digits_of_fraction",
        "zero_offset_is_z",
        "east_23_45",
        "west_24_30",
        "one_without_offset_by_calendar",
    ],
)
def test_tolerance_of_moments_is_24_hours(published: str, modified: str, expected: Finding) -> None:
    """Сверх примеров, п. 7: моменты сравниваются до доли секунды и в своих смещениях, допуск —
    ровно 24 часа; у одной даты смещения нет — календарь, день в допуске."""
    assert dates(article(datePublished=published, dateModified=modified)) == expected


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (
            "2026-03-01T10:00:00." + "0" * 14 + "+05:30",
            ok("публикация — разметка; обновление — нет"),
        ),
        ("2026-03-01T10:00:00." + "0" * 15 + "+05:30", error(PUBLISHED)),
        ("0001-01-01", ok("публикация — разметка; обновление — нет")),
        ("2026-12-31", ok("публикация — разметка; обновление — нет")),
        ("0000-03-01", error(PUBLISHED)),
        ("2026-00-10", error(PUBLISHED)),
        ("2026-13-01", error(PUBLISHED)),
        ("2026-03-01T10:00:00+2500", error(PUBLISHED)),
        ("2026-03-01T10:00:00+05", error(PUBLISHED)),
    ],
    ids=[
        "40_signs",
        "41_signs",
        "first_day",
        "last_day",
        "year_zero",
        "month_zero",
        "month_13",
        "offset_of_a_day_without_colon",
        "offset_without_minutes",
    ],
)
def test_edges_of_the_record(record: str, expected: Finding) -> None:
    """Сверх примеров, п. 7: запись — до 40 знаков включительно, дата — настоящая по календарю."""
    assert dates(article(datePublished=record)) == expected


def test_detail_names_every_source_and_reason() -> None:
    """Сверх примеров, п. 7: в детали — все источники даты и все причины, по порядку; у статьи
    только по Microdata дата из `meta` названа."""
    days = {"datePublished": "2026-03-01", "dateModified": "2026-03-02"}
    tags = {"article:published_time": "2026-03-01", "article:modified_time": "2026-03-02"}
    assert dates(article(**days), meta=tags) == ok(
        "публикация — разметка, meta; обновление — разметка, meta"
    )
    unread = article(datePublished="вчера", dateModified="сегодня")
    assert dates(unread) == error(PUBLISHED, MODIFIED)
    micro = {"microdata": [{"type": "https://schema.org/BlogPosting", "props": ["headline"]}]}
    published = {"meta": {"article:published_time": "2026-03-01"}}
    assert judged("21", {**micro, **published}) == ok("публикация — meta; обновление — нет")
