"""Пересчёт по строкам базы мимо сводки (A1024): `recount` над аудитом R из `test_reports_source`.

Сводка Ч5.1б в базе хранит одно — счёт страниц в строке итога; счёт итогов и оценки она считает
при чтении из тех же строк. Расхождение в базе поэтому ставится так: счёт страниц итога правкой
строки, счёт итогов — итогом проверки вне набора (сводка Ч5.1б считает все итоги аудита). Оценки
сайта и блока в базе разойтись не с чем: их расхождение — ответ `summary`, подменённый в данных.
Каждый раз книга из данных сверяется с пересчётом: «не выпущен» с базой, а пересчёт — числа строк.
Тексты — литералами спеки.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
from collections import Counter
from collections.abc import Iterator
from typing import Any

import params_sample
import pytest
import test_checks_score
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import execute
from test_reports_source import (
    BY_CODE,
    CODES,
    RESULT,
    SPEED,
    audit_r,
    insert_results,
    result,
)

from ai_geo_audit.checks import summary as checks_summary
from ai_geo_audit.checks.rows import check_rows
from ai_geo_audit.checks.score import Score, score
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reference.models import Importance
from ai_geo_audit.reports import source
from ai_geo_audit.reports.data import Counts, ReportData
from ai_geo_audit.reports.numbers import Recount, verify
from ai_geo_audit.reports.recount import recount
from ai_geo_audit.reports.source import report_data
from ai_geo_audit.reports.xls import build
from ai_geo_audit.settings import values

BASE = "числа файла не сошлись с базой — лист книги «{}», ячейка {}"
#: Счёт выводов страниц по строкам `PAGES` образца: у итогов со счётом страниц.
PAGES = {
    "12": Counts(ok=2, attention=1, error=5, no_data=1),
    "13": Counts(ok=1, attention=2, error=0, no_data=0),
    "14": Counts(ok=3, attention=0, error=1, no_data=0),
}


async def recounted(engine: AsyncEngine, number: int) -> Recount:
    async with AsyncSession(engine) as session:
        return await recount(session, number)


async def judged(engine: AsyncEngine, number: int) -> tuple[ReportData, Recount, str | None]:
    """Данные, книга из них в потоке исполнения, пересчёт — в одной сессии; причина сверки книги
    с данными и пересчётом, годна — None."""
    async with AsyncSession(engine) as session:
        data = await report_data(session, number)
        body = await asyncio.to_thread(build, data)
        found = await recount(session, number)
    return data, found, verify(body, data, recount=found).reason


def less(found: Score) -> Score:
    """Оценка на единицу ниже."""
    assert found.value is not None
    return found._replace(value=found.value - 1)


async def test_a1024_without_drift_the_book_is_good_against_the_recount(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1024: без расхождения — «годен»; пересчёт — та же сводка, что у данных, и счёт выводов
    страниц по строкам у итогов со счётом страниц."""
    data, found, reason = await judged(committed, await audit_r(committed))
    assert (reason, found) == (None, Recount(data.summary, PAGES))


async def test_a1024_page_counts_of_a_result_off_its_page_rows(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1024: счёт «Ошибок» в строке итога `12` на одну больше его выводов — «не выпущен» с базой,
    ячейка «Ошибка» строки `12` на «Проверках»; пересчёт — число строк выводов, а не счёт итога."""
    number = await audit_r(committed)
    await execute("UPDATE check_results SET pages_error = pages_error + 1 WHERE code = '12'")
    data, found, reason = await judged(committed, number)
    pages = next(check.pages for check in data.checks if check.code == "12")
    assert (pages, found.pages) == (dataclasses.replace(PAGES["12"], error=6), PAGES)
    assert reason == BASE.format("Проверки", "K3")


async def test_a1024_a_page_row_of_a_result_without_page_counts_is_named_by_the_base(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1024: у итога `11` счёта страниц нет, а вывод страницы в базе есть — поток его не читает,
    пересчёт считает: «не выпущен» с базой, первая ячейка счёта страниц строки `11` «Проверок»."""
    number = await audit_r(committed)
    await execute(
        "INSERT INTO check_result_pages (result_id, page, status, basis, detail)"
        " SELECT id, '/z', 'error', 'finding', 'лишний вывод' FROM check_results WHERE code = '11'"
    )
    data, found, reason = await judged(committed, number)
    extra = Counts(ok=0, attention=0, error=1, no_data=0)
    assert (data.checks[0].code, data.checks[0].pages) == ("11", None)
    assert found.pages == PAGES | {"11": extra}
    assert reason == BASE.format("Проверки", "K2")


async def test_a1024_status_counts_off_the_set_results(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1024: итог «Ошибка» у проверки `24` вне набора — сводка Ч5.1б считает его, пересчёт —
    только итоги набора: «не выпущен» с базой, ячейка счёта «Ошибок» «Сводки»."""
    number = await audit_r(committed)
    await insert_results(number, [result("24", "error", "finding")])
    data, found, reason = await judged(committed, number)
    assert (data.summary.counts.error, found.summary.counts.error) == (3, 2)
    assert reason == BASE.format("Сводка", "B19")


@pytest.mark.parametrize(
    ("where", "cell"),
    [("site", "B13"), ("block", "B23")],
    ids=["оценка сайта", "оценка блока"],
)
async def test_a1024_scores_of_the_summary_off_the_rows(
    committed: AsyncEngine,
    audit_params: params_sample.Sample,
    monkeypatch: pytest.MonkeyPatch,
    where: str,
    cell: str,
) -> None:
    """A1024: ответ `summary` с оценкой сайта или первого блока на единицу ниже — «не выпущен» с
    базой, ячейка оценки на «Сводке»; пересчёт `summary` не зовёт и даёт оценку строк."""
    number = await audit_r(committed)
    real = checks_summary.summary

    async def lower(session: AsyncSession, audit_id: object) -> checks_summary.Summary:
        total = await real(session, audit_id)
        if where == "site":
            return total._replace(site=less(total.site))
        blocks = dict(total.blocks)
        first = next(iter(blocks))
        blocks[first] = less(blocks[first])
        return total._replace(blocks=blocks)

    monkeypatch.setattr(source, "summary", lower)
    monkeypatch.setattr(checks_summary, "summary", lower)
    _, found, reason = await judged(committed, number)
    async with AsyncSession(committed) as session:
        total = await real(session, number)
    assert (found.summary.score.value, found.summary.blocks[0].score.value) == (
        total.site.value,
        next(iter(total.blocks.values())).value,
    )
    assert reason == BASE.format("Сводка", cell)


@contextlib.contextmanager
def statements(engine: AsyncEngine) -> Iterator[list[str]]:
    """Все запросы движка, пока открыт блок."""
    seen: list[str] = []

    def take(*args: Any) -> None:
        seen.append(args[2])

    event.listen(engine.sync_engine, "before_cursor_execute", take)
    try:
        yield seen
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", take)


async def test_the_recount_reads_results_and_pages_in_one_query(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """Пересчёт — запросы строк редакции (`check_rows`) и правила оценки (`values.current`), как у
    сводки, и ровно один запрос сверх них: итоги с их выводами страниц. Сводку и колонки счёта
    страниц он не читает."""
    number = await audit_r(committed)
    with statements(committed) as known:
        async with AsyncSession(committed) as session:
            await check_rows(session, number)
            await values.current(session, "score_rule")
    with statements(committed) as seen:
        await recounted(committed, number)
    extra = Counter(seen) - Counter(known)
    [query] = list(extra.elements())
    assert (Counter(known) - Counter(seen), "check_result_pages" in query) == (Counter(), True)
    assert ("pages_error" in query, "pages_ok IS NOT NULL" in query) == (False, True)


async def test_an_error_of_rules_and_model_is_counted_and_not_scored(
    committed: AsyncEngine, audit_params: params_sample.Sample, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх примеров: «Ошибка» проверки способа «правила + модель» — в счёте итогов есть, в оценке
    её нет, как у сводки (Ч5.5а): книга с базой сходится."""
    assert RESULT["12"]["status"] == "error"
    monkeypatch.setitem(BY_CODE["12"], "method", "rules_model")
    data, found, reason = await judged(committed, await audit_r(committed))
    assert (reason, found.summary) == (None, data.summary)
    assert (found.summary.score.checked, found.summary.counts.error) == (4, 2)


async def test_the_recount_scores_the_row_statuses_by_the_edition_importance(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """Оценка пересчёта — `score` слоя проверок правилом реестра над важностью строк редакции и
    статусами итогов образца; блок — его строки. Важность в образце не одна: у двух первых
    проверок первого блока, с разным статусом, она разная, и с переставленной важностью ожидание
    сайта и блока другое — тест судит важность, а не только статусы."""
    found = await recounted(committed, await audit_r(committed))
    rule = test_checks_score.rule(audit_params)
    levels = {code: Importance(BY_CODE[code]["importance"]) for code in CODES}
    swapped = levels | {"11": levels["12"], "12": levels["11"]}
    speed = [code for code in CODES if BY_CODE[code]["block"] == SPEED]

    def value(codes: list[str], weights: dict[str, Importance]) -> int | None:
        return score([(weights[c], Status(RESULT[c]["status"])) for c in codes], rule).value

    expected = (value(CODES, levels), value(speed, levels))
    assert (found.summary.score.value, found.summary.blocks[0].score.value) == expected
    assert (speed[:2], levels["11"] != levels["12"]) == (["11", "12"], True)
    assert (value(CODES, swapped), value(speed, swapped)) != expected
    assert found.summary.counts == Counts(ok=2, attention=1, error=2, no_data=8)
