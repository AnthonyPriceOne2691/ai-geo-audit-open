"""Форма создания аудита (Ч3.11а): наборы с активной версией, пары страны и языка, пределы полей и
право вошедшего на параметры обхода — ответ `form` одной короткой транзакцией REPEATABLE READ READ
ONLY.

Наборы, пары и роль — одного мгновения: снимок берёт первый запрос транзакции — чтение наборов,
пары и роль вошедшего читаются в том же снимке. Наборов больше `FORM_SETS` — `TooManySetsError`
и строка журнала с их числом. Пределы — та же сборка, что у создания (`create._limits`), до базы:
ключ не задан — `FormLimitsError` и строка журнала с именем ключа; отказа создания на чтении
формы нет.
"""

from __future__ import annotations

import logging
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.models import User
from ai_geo_audit.audits import create, rules
from ai_geo_audit.audits.address import PAGE_LIMIT
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.params import COMPETITORS, QUERIES, QUERIES_MOST
from ai_geo_audit.sets.models import CheckSet, CheckSetVersion, VersionStatus

#: Наборов в форме — не больше: верхний предел списка наборов Ч2.3 (`limit` до 200), «Все
#: проверки» — в счёт. Сверх — список выбора не покажет все наборы, что видит список наборов.
FORM_SETS: Final = 200
TOO_MANY_SETS: Final = (
    "Действующих наборов больше {} — форма их не покажет: лишние отправляет в архив "
    "Руководитель или Админ в разделе наборов"
)
NOT_FRESH: Final = "чтение формы — с новой транзакции: закройте начатую и повторите"
_SNAPSHOT: Final = {"isolation_level": "REPEATABLE READ", "postgresql_readonly": True}
_ACTIVE: Final = (CheckSetVersion.set_id == CheckSet.id) & (
    CheckSetVersion.status == VersionStatus.ACTIVE
)

log = logging.getLogger(__name__)


class TooManySetsError(Exception):
    """Действующих наборов больше `FORM_SETS`: текст — для человека, `retry` нет."""


class FormLimitsError(RuntimeError):
    """Ключ пределов не задан: сбой сервиса, а не отказ человеку."""


async def read_form(session: AsyncSession, user_id: int) -> dict[str, object]:
    """Ответ `form` для вошедшего `user_id`; сессия — без начатой транзакции, после чтения — снова
    без неё."""
    limits = form_limits()
    if session.in_transaction():
        raise RuntimeError(NOT_FRESH)
    await session.connection(execution_options=_SNAPSHOT)
    try:
        sets = await _sets(session)
        found = await rules.pairs(session)
        role = await session.scalar(select(User.role).where(User.id == user_id))
    finally:
        await session.rollback()
    return {
        "sets": sets,
        "locales": None if found is None else [_pair(pair) for pair in found],
        "limits": limits,
        "crawl": role is not None and rules.can_crawl(role),
    }


def form_limits() -> dict[str, object]:
    """Пределы полей формы: из настроек — той же сборкой, что у создания; длины — константы."""
    try:
        limits = create._limits()
    except AuditRefusedError as missing:
        log.exception("пределы формы: %s", missing, extra={"event": "form-limits"})
        raise FormLimitsError(str(missing)) from None
    return {
        "page_limits": sorted(limits.page_limits),
        "page_limit": limits.page_limit_default,
        "priority_pages": limits.priority_pages_max,
        "page_length": PAGE_LIMIT,
        "queries": {"most": QUERIES_MOST, "longest": QUERIES.longest},
        "competitors": {"most": limits.competitors_max, "longest": COMPETITORS.longest},
    }


async def _sets(session: AsyncSession) -> list[dict[str, object]]:
    """Наборы с активной версией по имени (оно уникально) — до `FORM_SETS` + 1 строки; сверх —
    отказ с числом."""
    query = (
        select(CheckSet.id, CheckSet.name, CheckSet.description, CheckSetVersion.number)
        .join(CheckSetVersion, _ACTIVE)
        .order_by(CheckSet.name)
        .limit(FORM_SETS + 1)
    )
    rows = (await session.execute(query)).all()
    if len(rows) > FORM_SETS:
        counted = select(func.count()).select_from(CheckSet).join(CheckSetVersion, _ACTIVE)
        total = await session.scalar(counted)
        fields = {"event": "too-many-sets", "sets": total}
        log.warning("действующих наборов %s — больше %s", total, FORM_SETS, extra=fields)
        raise TooManySetsError(TOO_MANY_SETS.format(FORM_SETS))
    return [
        {"id": row.id, "name": row.name, "description": row.description, "version": row.number}
        for row in rows
    ]


def _pair(pair: list[str]) -> dict[str, str]:
    country, language = pair
    return {"country": country, "language": language}
