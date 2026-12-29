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
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import created, execute, run
from test_checks_summary import NEW_RULE, OLD_RULE, save_rule, score_history, summed
from test_reports_source import (
    BY_CODE,
    CODES,
    RESULT,
    RESULTS,
    SPEED,
    audit_r,
    insert_results,
    result,
)
from test_sets_create import ids_of
from test_sets_models import NAME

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
from ai_geo_audit.storage import locks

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
    """Пересчёт читает строки редакции и правило на момент создания аудита, как сводка.
    Ровно один запрос сверх них получает итоги с выводами страниц. Сводку и колонки счёта
    страниц пересчёт не читает."""
    number = await audit_r(committed)
    with statements(committed) as known:
        async with AsyncSession(committed) as session:
            await check_rows(session, number)
            await values.score_rule_for_audit(session, number)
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


async def test_a759_book_keeps_historical_scores(committed: AsyncEngine) -> None:
    """№2455, A759, A1024. Сверка готовой книги с независимым пересчётом после двух смен.

    Умолчание — 15,5 из 28. Первая версия — 16,2 из 28. Вторая — 18,125 из 34.
    Проверяются также оценки блоков скорости и содержания и фактические выводы страниц.
    """
    initial, old, new = await score_history(committed)
    expected = [
        (initial, 55, 64, 17),
        (old, 58, 64, 24),
        (new, 53, 53, 26),
    ]
    for number, site, speed, content in expected:
        data, found, reason = await judged(committed, number)
        assert reason is None
        assert found == Recount(data.summary, PAGES)
        assert found.summary.score.value == site
        assert (found.summary.score.checked, found.summary.score.total) == (5, 13)
        assert [block.score.value for block in found.summary.blocks] == [speed, content, None, 100]


async def test_a759_late_rule_write_in_an_earlier_transaction(committed: AsyncEngine) -> None:
    """№2455. Транзакция правки открыта раньше аудита, само правило записано позже.

    До правки карточка даёт 58. После фиксации прежний аудит сохраняет 58,
    следующий получает 53. Для обоих проверяются книга и независимый пересчёт.
    """
    await save_rule(committed, OLD_RULE, 1)
    async with AsyncSession(committed) as writer:
        await writer.execute(text("SELECT 1"))
        old = await audit_r(committed)
        before = await summed(committed, old)
        assert before.site == Score(58, 5, 13)
        stored = await values.put_setting(writer, "score_rule", NEW_RULE, expected=1)
        assert stored.version == 2
        await writer.commit()

    assert await summed(committed, old) == before
    version_id = (await ids_of(NAME))[1][0]
    said, _, _ = await run(committed, version_id, country="PL")
    assert said == created(2)
    await insert_results(2, RESULTS)
    for number, expected in [(old, 58), (2, 53)]:
        card = await summed(committed, number)
        data, found, reason = await judged(committed, number)
        assert card.site == Score(expected, 5, 13)
        assert data.summary.score.value == expected
        assert found.summary.score.value == expected
        assert (reason, found) == (None, Recount(data.summary, PAGES))


async def test_a759_creation_waiting_for_a_rule_change(committed: AsyncEngine) -> None:
    """№2455. Создание началось до смены правила и ждёт AUDIT_START.

    Правило меняется после подтверждённой блокировки. Вставка аудита выполняется
    после фиксации правки. Прежняя оценка остаётся 58, новая равна 53.
    """
    await save_rule(committed, OLD_RULE, 1)
    old = await audit_r(committed)
    assert (await summed(committed, old)).site == Score(58, 5, 13)
    version_id = (await ids_of(NAME))[1][0]
    waiting = text(
        "SELECT EXISTS (SELECT 1 FROM pg_locks"
        " WHERE locktype = 'advisory' AND NOT granted"
        " AND database = (SELECT oid FROM pg_database WHERE datname = current_database())"
        " AND classid = 0 AND objid = :key AND objsubid = 1"
        " AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))"
    )
    async with asyncio.TaskGroup() as group:
        async with AsyncSession(committed) as writer:
            await writer.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": locks.AUDIT_START}
            )
            pending = group.create_task(run(committed, version_id, country="PL"))
            async with asyncio.timeout(5):
                while not await writer.scalar(waiting, {"key": locks.AUDIT_START}):
                    done, _ = await asyncio.wait({pending}, timeout=0.01)
                    assert not done, "создание завершилось до подтверждения блокировки"
            assert not pending.done()
            stored = await values.put_setting(writer, "score_rule", NEW_RULE, expected=1)
            assert stored.version == 2
            await writer.commit()
    assert pending.result() == (created(2), False, 0)
    await insert_results(2, RESULTS)
    async with AsyncSession(committed) as session:
        previous = await values.score_rule_for_audit(session, old)
        latest = await values.score_rule_for_audit(session, 2)
    assert previous == values.Versioned(OLD_RULE, 1)
    assert latest == values.Versioned(NEW_RULE, 2)
    for number, expected in [(old, 58), (2, 53)]:
        card = await summed(committed, number)
        data, found, reason = await judged(committed, number)
        assert card.site == Score(expected, 5, 13)
        assert data.summary.score.value == expected
        assert found.summary.score.value == expected
        assert (reason, found) == (None, Recount(data.summary, PAGES))


async def test_a759_late_first_rule_keeps_the_default(committed: AsyncEngine) -> None:
    """№2455. Первую версию записали после аудита из ранее открытой транзакции.

    Прежний аудит сохраняет умолчание 55, следующий получает 58 по первой версии.
    """
    async with AsyncSession(committed) as writer:
        await writer.execute(text("SELECT 1"))
        initial = await audit_r(committed)
        before = await summed(committed, initial)
        assert before.site == Score(55, 5, 13)
        stored = await values.put_setting(writer, "score_rule", OLD_RULE, expected=0)
        assert stored.version == 1
        await writer.commit()

    assert await summed(committed, initial) == before
    version_id = (await ids_of(NAME))[1][0]
    said, _, _ = await run(committed, version_id, country="PL")
    assert said == created(2)
    await insert_results(2, RESULTS)
    async with AsyncSession(committed) as session:
        default = await values.score_rule_for_audit(session, initial)
        first = await values.score_rule_for_audit(session, 2)
    assert (default.version, first.version) == (0, 1)
    assert first.value == OLD_RULE
    for number, expected in [(initial, 55), (2, 58)]:
        card = await summed(committed, number)
        data, found, reason = await judged(committed, number)
        assert card.site == Score(expected, 5, 13)
        assert data.summary.score.value == expected
        assert found.summary.score.value == expected
        assert (reason, found) == (None, Recount(data.summary, PAGES))
