"""Кому из ждущих пора и кого ждут остальные (Ч3.4): одни выражения для захвата, звонка в конце
задачи, сторожа и договора API; порядок очереди — здесь же.

Пора тому, кто «в очереди», чей срок `resume_at` наступил и чей сайт свободен. Сайт занят, если
другой аудит того же домена «в работе» или сам ждёт срока после сбоя этапа: иначе за эту паузу
сайт взял бы второй, и первый ждал бы уже весь чужой аудит. «На паузе» и «ждёт подтверждения»
сайт не держат. Взаимного ожидания нет: срок наступает сам.

Часы — `statement_timestamp()`: одни на весь запрос. С часами на каждую строку первый в миг своего
срока был бы ещё не готов, а второй того же сайта — уже готов.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import ColumnElement, and_, case, exists, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, aliased

from ai_geo_audit.audits.models import Audit, AuditMode, AuditStatus


def queue_order(of: type[Audit]) -> tuple[ColumnElement[Any] | InstrumentedAttribute[Any], ...]:
    """Порядок очереди по строкам `of`: продолженный (`started_at` есть) раньше нового, срочный
    раньше экономного, затем время создания и номер; по возрастанию «ложь» раньше «истины»."""
    return (of.started_at.is_(None), of.mode != AuditMode.URGENT, of.created_at, of.id)


def _holders(other: type[Audit]) -> ColumnElement[bool]:
    """Строки `other`, что держат сайт строки `Audit` внешнего запроса."""
    later = and_(other.status == AuditStatus.QUEUED, other.resume_at > func.statement_timestamp())
    holds = or_(other.status == AuditStatus.RUNNING, later)
    return and_(other.domain == Audit.domain, other.id != Audit.id, holds)


def site_taken() -> ColumnElement[bool]:
    """Сайт аудита держит другой аудит — условие к строке `Audit` внешнего запроса."""
    return exists().where(_holders(aliased(Audit))).correlate(Audit)


def waits_for() -> ColumnElement[int | None]:
    """Номер аудита, чьего конца ждёт аудит «в очереди», — к строке `Audit` внешнего запроса; сайт
    свободен или аудит не ждёт — NULL. Держат двое — тот, кто «в работе», иначе первый по
    очереди."""
    other = aliased(Audit)
    holder = (
        select(other.id)
        .where(_holders(other))
        .order_by(other.status != AuditStatus.RUNNING, *queue_order(other))
        .limit(1)
        .correlate(Audit)
    )
    return case((Audit.status == AuditStatus.QUEUED, holder.scalar_subquery()))


def ready() -> ColumnElement[bool]:
    """Аудит ждёт, и ему пора."""
    due = or_(Audit.resume_at.is_(None), Audit.resume_at <= func.statement_timestamp())
    return and_(Audit.status == AuditStatus.QUEUED, due, ~site_taken())
