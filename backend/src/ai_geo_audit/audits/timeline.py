"""Время окончания и факт работы аудита (Ч3.9а — заготовка, Ч3.9б — тело): `attach` отдаёт запрос
и две колонки — `finished_at` (время с часовым поясом) и `fact` (целые секунды «в работе»).

Тело — левое соединение `LATERAL` на строку аудита с агрегатом его строк журнала смен статуса
(проба 3 шага 0 Ч3.9б): у карточки — один аудит, у списка число запросов не растёт. Строки одного
аудита — по номеру, это порядок записи (Р5): `at` — начало транзакции и у транзакции, ждавшей
замка строки, встаёт раньше прошлой строки. `finished_at` — `at` последней по номеру строки «в»
«готов» или «отменён». `fact` — сумма промежутков от строки «→ в работе» до следующей строки
аудита, у идущего — до времени чтения; каждый промежуток — не меньше нуля (Р6): время чтения —
начало читающей транзакции, а её снимок берёт первый запрос, так что вход, зафиксированный между
ними, виден позже времени чтения. Сумма — целые секунды вниз; нет строки создания или аудит ни разу
не брали — `NULL`: ноль значит «взят и вышел в ту же секунду». `attach_worked` отдаёт ту же сумму
без округления — её берёт прогноз срока (Ч3.7): дата идущего аудита от двух округлений прыгала бы
на секунду между чтениями.
`ordering.py` не меняется; в `listing.py` от Ч3.9б — только общая со списком сборка `item_of`.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Final

from sqlalchemy import (
    ColumnElement,
    Integer,
    Label,
    Select,
    case,
    cast,
    func,
    literal,
    select,
    true,
)
from sqlalchemy.sql.selectable import LateralFromClause

from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.transitions import AuditTransition

#: Время чтения — `now()` читающей транзакции; тест A967 подменяет его своим.
READ_AT: ColumnElement[datetime] = func.now()
#: Статусы окончания: время входа в них — `finished_at`.
FINAL: Final = (AuditStatus.DONE, AuditStatus.CANCELLED)
_NOTHING: Final = literal(timedelta(0))


def _journal() -> LateralFromClause:
    """Журнал аудита одной строкой: `finished_at` и `worked` — время «в работе» интервалом."""
    row = AuditTransition
    steps = (
        select(
            row.id,
            row.from_status,
            row.to_status,
            row.at,
            func.lead(row.at).over(order_by=row.id).label("until"),
            func.max(row.id).filter(row.to_status.in_(FINAL)).over().label("last_final"),
        )
        .where(row.audit_id == Audit.id)
        .correlate(Audit)
        .subquery("steps")
    )
    span = func.greatest(func.coalesce(steps.c.until, READ_AT) - steps.c.at, _NOTHING)
    worked = func.sum(span).filter(steps.c.to_status == AuditStatus.RUNNING)
    created = func.bool_or(steps.c.from_status.is_(None))
    return select(
        func.max(steps.c.at).filter(steps.c.id == steps.c.last_final).label("finished_at"),
        case((created, worked)).label("worked"),
    ).lateral("journal")


def attach(
    query: Select[Any],
) -> tuple[Select[Any], Label[datetime], Label[int]]:
    """Запрос с левым `LATERAL` журнала аудита и колонки `finished_at` и `fact` к нему."""
    journal = _journal()
    fact = cast(func.floor(func.extract("epoch", journal.c.worked)), Integer)
    # Левая сторона — `audits` явно: колонки, добавленные к запросу позже, иначе спорят за неё.
    joined = query.outerjoin_from(Audit, journal, true())
    return joined, journal.c.finished_at.label("finished_at"), fact.label("fact")


def attach_worked(query: Select[Any]) -> tuple[Select[Any], Label[timedelta]]:
    """Запрос с тем же журналом и колонка `worked` — факт без округления; нет строки создания или
    аудит ни разу не брали — `NULL`."""
    journal = _journal()
    return query.outerjoin_from(Audit, journal, true()), journal.c.worked.label("worked")
