"""Строки листов книги по «Виду файла» (Ч5.6а): что в какой ячейке и какой ширины, без XML.

Подписи и шапки — постоянные модуля; слова статусов, важности и области — из данных отчёта.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Final, NamedTuple

from ai_geo_audit.reports.data import Counts, ReportData, Score

Value = str | int | Decimal | datetime | None

MOSCOW: Final = timezone(timedelta(hours=3))
SUMMARY: Final = "Сводка"
CHECKS: Final = "Проверки"
PAGES: Final = "Страницы"
NO_SCORE: Final = "—"
NO_SCORE_WORDS: Final = "Оценки нет: все итоги — «Нет данных»"
PASSPORT: Final = (
    "Сайт", "Номер аудита", "Набор проверок", "Версия набора", "Редакция справочника", "Режим",
    "Язык", "Страна", "Файл собран (МСК)", "Версия файла", "Скрыто ячеек",
)  # fmt: skip
BLOCK_HEAD: Final = ("Блок", "Оценка", "Проверено", "Всего", "Примечание")
CHECK_HEAD: Final = (
    "Код", "Блок", "Проверка", "Важность", "Область", "Статус", "Основание", "Значение", "Порог",
    "Единица",
)  # fmt: skip
CHECK_TAIL: Final = ("Деталь", "Рекомендация")
PAGE_HEAD: Final = (
    "Код",
    "Проверка",
    "Страница",
    "Статус",
    "Основание",
    "Значение",
    "Порог",
    "Деталь",
)
#: Статусы «Сводки» по порядку; колонки «Страниц: …» — от «Ошибки» к «ОК».
STATUSES: Final = ("ok", "attention", "error", "no_data")
PAGE_STATUSES: Final = ("error", "attention", "no_data", "ok")
#: Ширины колонок в знаках: текст пошире, коды и числа поуже; колонка слов — не уже самого длинного
#: слова своего списка и шапки, с запасом на жирную шапку. У «Проверок» — по шапке, со счётом
#: страниц по статусам.
SUMMARY_WIDTHS: Final = (28, 40, 14, 12, 40)
CHECK_WIDTHS: Final = (8, 20, 36, 18, 23, 14, 36, 12, 12, 10, 22, 22, 22, 22, 48, 48)
PAGE_WIDTHS: Final = (8, 36, 48, 14, 36, 12, 12, 48)


class Line(NamedTuple):
    """Строка листа; пустая — пропуск строки; `head` — жирная шапка."""

    cells: tuple[Value, ...] = ()
    head: bool = False


def _score(score: Score) -> tuple[Value, ...]:
    if score.value is None:
        return (NO_SCORE,)
    return (score.value,)


def _count(counts: Counts, status: str) -> int:
    return int(getattr(counts, status))


def summary(data: ReportData) -> Iterator[Line]:
    """«Сводка»: паспорт, оценка сайта, счёт по статусам, таблица блоков."""
    passport, total, words = data.passport, data.summary, data.words.status
    # Excel хранит местное время без часового пояса, с точностью паспорта до секунды.
    built = passport.built_at.astimezone(MOSCOW).replace(tzinfo=None, microsecond=0)
    values: tuple[Value, ...] = (
        passport.site, passport.audit_id, passport.check_set, passport.set_version,
        passport.edition, passport.mode, passport.language, passport.country, built,
        passport.file_version, data.hidden.cells,
    )  # fmt: skip
    for label, value in zip(PASSPORT, values, strict=True):
        yield Line((label, value))
    yield Line()
    note = () if total.score.value is not None else (NO_SCORE_WORDS,)
    yield Line(("Оценка сайта", *_score(total.score), *note))
    yield Line(("Проверено", total.score.checked))
    yield Line(("Всего проверок", total.score.total))
    yield Line()
    for status in STATUSES:
        yield Line((words[status], _count(total.counts, status)))
    yield Line()
    yield Line(BLOCK_HEAD, head=True)
    for block in total.blocks:
        score = block.score
        note = () if score.value is not None else (NO_SCORE_WORDS,)
        yield Line((block.name, *_score(score), score.checked, score.total, *note))
    sitemap = data.sitemap
    if sitemap is not None:
        yield Line()
        yield Line(("Адресов из карты сайта", sitemap.count))
        yield Line(("Чтение карты", sitemap.reason or "Карта прочитана полностью"))
        if sitemap.missing:
            yield Line(("Ответ сайта", "Страница из карты"), head=True)
            for page in sitemap.missing:
                yield Line((page.status, page.path))


def checks(data: ReportData) -> Iterator[Line]:
    """«Проверки»: шапка и строка на каждую проверку в порядке данных."""
    words = data.words
    pages = tuple(f"Страниц: {words.status[status]}" for status in PAGE_STATUSES)
    yield Line((*CHECK_HEAD, *pages, *CHECK_TAIL), head=True)
    for row in data.checks:
        counts = row.pages
        found = (None,) * 4 if counts is None else tuple(_count(counts, s) for s in PAGE_STATUSES)
        yield Line((
            row.code, row.block, row.name, words.importance[row.importance], words.scope[row.scope],
            words.status[row.status], row.basis_text, row.value, row.threshold, row.unit, *found,
            row.detail, row.recommendation,
        ))  # fmt: skip


def pages(data: ReportData) -> Iterator[Line]:
    """«Страницы» без шапки: выводы страниц потоком, как пришли."""
    words = data.words.status
    for row in data.pages:
        yield Line((
            row.code, row.name, row.path, words[row.status], row.basis_text, row.value,
            row.threshold, row.detail,
        ))  # fmt: skip
