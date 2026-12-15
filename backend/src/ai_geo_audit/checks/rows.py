"""Пороги и состав аудита: строки его редакции для кодов его версии набора (Ч5.1, A741–A742).

Правка редакции после создания аудита его порогов не меняет: строки — из редакции
аудита. Колонки, а не объекты ORM из карты сессии (L246); записи нет, ошибки базы — наружу (L9).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit
from ai_geo_audit.audits.steps import AUDIT_NUMBER, NO_AUDIT, checked_number
from ai_geo_audit.reference.models import (
    Coverage,
    Importance,
    Method,
    ReferenceCheck,
    ReferenceParam,
    Scope,
    Unit,
)
from ai_geo_audit.sets.service import codes_of


class Threshold(NamedTuple):
    """Порог строки: значение и единица."""

    value: Decimal
    unit: Unit


@dataclass(frozen=True, slots=True)
class CheckRow:
    """Строка редакции для движка: код, блок, способ, охват, важность, область, доля, пороги и
    текст рекомендации — его запись итога берёт у «Ошибки» и «Внимания»."""

    code: str
    block: str
    method: Method
    coverage: Coverage
    importance: Importance
    scope: Scope
    share_percent: Decimal | None
    thresholds: Mapping[str, Threshold]
    recommendation: str


async def check_rows(session: AsyncSession, audit_id: object) -> list[CheckRow]:
    """Строки редакции аудита с порогами — для кодов его версии набора, в порядке редакции."""
    number = checked_number(audit_id, AUDIT_NUMBER)
    query = select(Audit.reference_revision_id, Audit.check_set_version_id)
    audit = (await session.execute(query.where(Audit.id == number))).one_or_none()
    if audit is None:
        raise AuditRefusedError(NO_AUDIT.format(number))
    revision = audit.reference_revision_id
    codes = await codes_of(session, audit.check_set_version_id, revision)
    check, param = ReferenceCheck, ReferenceParam
    found = (
        await session.execute(
            select(check.id, check.code, check.block, check.method, check.coverage)
            .add_columns(check.importance, check.scope, check.share_percent, check.recommendation)
            .where(check.revision_id == revision, check.code.in_(codes))
            .order_by(check.position)
        )
    ).all()
    thresholds: dict[int, dict[str, Threshold]] = {item.id: {} for item in found}
    params = await session.execute(
        select(param.check_id, param.name, param.value, param.unit)
        .where(param.check_id.in_(list(thresholds)))
        .order_by(param.id)
    )
    for item in params:
        thresholds[item.check_id][item.name] = Threshold(item.value, item.unit)
    return [
        CheckRow(
            code=item.code,
            block=item.block,
            method=item.method,
            coverage=item.coverage,
            importance=item.importance,
            scope=item.scope,
            share_percent=item.share_percent,
            thresholds=thresholds[item.id],
            recommendation=item.recommendation,
        )
        for item in found
    ]


# проба: файл в диффе, не сливать
