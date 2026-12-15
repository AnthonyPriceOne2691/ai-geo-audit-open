"""Справочник для маршрутов Ч2.3: активная редакция строками — без текстов норм, ошибок и
рекомендаций — и карточка проверки с текстами. Порог — значение, единица и пределы, что легли в
редакцию при записи. Чтение — своя транзакция только чтения, в начатой — отказ; справочник не
загружен — пустое чтение, а не отказ: смотреть нечего, это не ошибка.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Final, NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.reference.models import ReferenceCheck, ReferenceParam
from ai_geo_audit.reference.store import active_or_none

NOT_FRESH: Final = "чтение справочника — с новой транзакции: закройте начатую и повторите"
_SNAPSHOT: Final = {"isolation_level": "REPEATABLE READ", "postgresql_readonly": True}


class Param(NamedTuple):
    name: str
    value: Decimal
    unit: str
    low: Decimal
    high: Decimal


class Row(NamedTuple):
    """Строка редакции без текстов: поля перечислений — кодами."""

    code: str
    position: int
    block: str
    name: str
    method: str
    coverage: str
    importance: str
    scope: str
    share_percent: Decimal | None
    params: tuple[Param, ...]


class Card(NamedTuple):
    """Строка редакции и её тексты."""

    row: Row
    norm: str
    error: str
    recommendation: str


class Revision(NamedTuple):
    number: int
    source: str
    created_at: datetime
    source_date: date | None


class View(NamedTuple):
    """Активная редакция и её строки по месту; не загружен — `revision` пуст, строк нет."""

    revision: Revision | None
    rows: list[Row]


async def active_view(session: AsyncSession) -> View:
    """Активная редакция и строки по месту одним снимком."""
    await _snapshot(session)
    try:
        active = await active_or_none(session)
        if active is None:
            return View(None, [])
        query = select(ReferenceCheck).where(ReferenceCheck.revision_id == active.id)
        checks = (await session.scalars(query.order_by(ReferenceCheck.position))).all()
        params = await _params(session, [check.id for check in checks])
        revision = Revision(
            active.number, active.source.value, active.created_at, active.source_date
        )
        return View(revision, [_row(check, params.get(check.id, ())) for check in checks])
    finally:
        await session.rollback()


async def check_card(session: AsyncSession, code: str) -> Card | None:
    """Карточка проверки `code` активной редакции; нет справочника или кода — None."""
    await _snapshot(session)
    try:
        active = await active_or_none(session)
        if active is None:
            return None
        query = select(ReferenceCheck).where(
            ReferenceCheck.revision_id == active.id, ReferenceCheck.code == code
        )
        found = await session.scalar(query)
        if found is None:
            return None
        params = await _params(session, [found.id])
        row = _row(found, params.get(found.id, ()))
        return Card(row, found.norm, found.error, found.recommendation)
    finally:
        await session.rollback()


async def _snapshot(session: AsyncSession) -> None:
    if session.in_transaction():
        raise RuntimeError(NOT_FRESH)
    await session.connection(execution_options=_SNAPSHOT)


async def _params(session: AsyncSession, check_ids: Sequence[int]) -> dict[int, tuple[Param, ...]]:
    """Пороги строк по строке, в порядке редакции."""
    query = select(ReferenceParam).where(ReferenceParam.check_id.in_(check_ids))
    found: dict[int, list[Param]] = {}
    for p in (await session.scalars(query.order_by(ReferenceParam.id))).all():
        param = Param(p.name, p.value, p.unit.value, p.min_value, p.max_value)
        found.setdefault(p.check_id, []).append(param)
    return {check_id: tuple(params) for check_id, params in found.items()}


def _row(check: ReferenceCheck, params: tuple[Param, ...]) -> Row:
    return Row(
        check.code,
        check.position,
        check.block,
        check.name,
        check.method.value,
        check.coverage.value,
        check.importance.value,
        check.scope.value,
        check.share_percent,
        params,
    )
