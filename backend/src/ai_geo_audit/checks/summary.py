"""Сводка аудита: счёт итогов по статусам и оценки блоков и сайта (Ч5.1б, A759).

Числа отчёта и экрана — из одного места: `score` над записанными статусами и важностью строк
редакции аудита. Строка набора без итога входит в «из M» парой с «Нет данных», но не в счёт
итогов; «правила + модель» до Части 6 в оценке — так же, а в счёте итогов — своим статусом
(`scored`).
Отказ номера — у `check_rows`, до чтения итогов; записи нет, ошибки базы — наружу (L9).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import NamedTuple, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.checks.models import CheckResult
from ai_geo_audit.checks.rows import check_rows
from ai_geo_audit.checks.score import Score, ScoreRule, score, scored
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reference.models import Importance
from ai_geo_audit.settings import values


class Summary(NamedTuple):
    """Счёт итогов у каждого статуса, оценка сайта и оценки блоков — в порядке первого места
    строки блока в редакции."""

    counts: Mapping[Status, int]
    site: Score
    blocks: Mapping[str, Score]


async def summary(session: AsyncSession, audit_id: object) -> Summary:
    """Сводка в сессии вызывающего по правилу, действовавшему при создании аудита."""
    rows = await check_rows(session, audit_id)
    found = await session.execute(
        select(CheckResult.code, CheckResult.status).where(CheckResult.audit_id == audit_id)
    )
    statuses: dict[str, Status] = dict(found.all())
    setting = await values.score_rule_for_audit(session, audit_id)
    rule = ScoreRule.of(cast("Mapping[str, object]", setting.value))
    pairs: list[tuple[Importance, Status]] = []
    blocks: dict[str, list[tuple[Importance, Status]]] = {}
    for row in rows:
        pair = (row.importance, scored(row.method, statuses.get(row.code, Status.NO_DATA)))
        pairs.append(pair)
        blocks.setdefault(row.block, []).append(pair)
    tally = Counter(statuses.values())
    return Summary(
        counts={status: tally[status] for status in Status},
        site=score(pairs, rule),
        blocks={block: score(items, rule) for block, items in blocks.items()},
    )
