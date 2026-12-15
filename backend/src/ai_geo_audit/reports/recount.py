"""Пересчёт чисел отчёта по строкам базы мимо сводки (Ч5.6б): сверка файла с базой.

Одним запросом — итоги аудита и счёт их выводов страниц по статусу; сводку Ч5.1б, колонки счёта
страниц итога и `report_data` пересчёт не читает. Счёт итогов по статусам — по итогам проверок
набора; оценки сайта и блоков — `score` слоя проверок над статусами строк (`scored`) и важностью
редакции, правилом оценки реестра настроек, как у сводки; проверка набора без итога — «Нет данных».
Счёт выводов страниц — у итога со счётом страниц или с выводами; у прочих его нет. Строки редакции
— `check_rows`, как у сводки.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.steps import AUDIT_NUMBER, checked_number
from ai_geo_audit.checks.models import CheckResult, CheckResultPage
from ai_geo_audit.checks.rows import check_rows
from ai_geo_audit.checks.score import Score as CheckScore
from ai_geo_audit.checks.score import ScoreRule, score, scored
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reference.models import Importance
from ai_geo_audit.reports.data import Block, Counts, Score, Summary
from ai_geo_audit.reports.numbers import Recount
from ai_geo_audit.settings import values


def counts_of(tally: Mapping[Status, int]) -> Counts:
    """Счёт по статусам в виде данных отчёта; статуса нет — ноль."""
    return Counts(
        ok=tally.get(Status.OK, 0),
        attention=tally.get(Status.ATTENTION, 0),
        error=tally.get(Status.ERROR, 0),
        no_data=tally.get(Status.NO_DATA, 0),
    )


def score_of(found: CheckScore) -> Score:
    """Оценка Ч5.1 в виде данных отчёта."""
    return Score(value=found.value, checked=found.checked, total=found.total)


async def recount(session: AsyncSession, audit_id: object) -> Recount:
    """Пересчёт аудита в сессии вызывающего: сводка и счёт выводов страниц по коду проверки."""
    rows = await check_rows(session, audit_id)
    number = checked_number(audit_id, AUDIT_NUMBER)
    pages = CheckResultPage
    found = await session.execute(
        select(CheckResult.code, CheckResult.status, CheckResult.pages_ok.is_not(None))
        .add_columns(pages.status, func.count(pages.page))
        .outerjoin(pages, pages.result_id == CheckResult.id)
        .where(CheckResult.audit_id == number)
        .group_by(CheckResult.id, pages.status)
    )
    codes = {row.code for row in rows}
    statuses: dict[str, Status] = {}
    tallies: dict[str, Counter[Status]] = {}
    for code, status, counted, page_status, count in found.all():
        if code not in codes:
            continue
        statuses[code] = status
        if counted or page_status is not None:
            tally = tallies.setdefault(code, Counter())
            if page_status is not None:
                tally[page_status] += count
    setting = await values.current(session, "score_rule")
    rule = ScoreRule.of(cast("Mapping[str, object]", setting.value))
    blocks: dict[str, list[tuple[Importance, Status]]] = {}
    for row in rows:
        blocks.setdefault(row.block, []).append(
            (row.importance, scored(row.method, statuses.get(row.code, Status.NO_DATA)))
        )
    site = [pair for pairs in blocks.values() for pair in pairs]
    total = Summary(
        score=score_of(score(site, rule)),
        counts=counts_of(Counter(statuses.values())),
        blocks=tuple(Block(name, score_of(score(pairs, rule))) for name, pairs in blocks.items()),
    )
    return Recount(total, {code: counts_of(tally) for code, tally in tallies.items()})
