"""Порядок списка аудитов и место в очереди (Ч3.9а) — выражения без запросов к базе; запросы строит
`audits/listing.py`.

`current` — группы «в работе», «в очереди», «на паузе», «ждёт подтверждения», «остановлен сбоем»;
внутри: «в работе» — по времени взятия, «в очереди» — порядком захвата `QUEUE_ORDER` (тот же
объект, что у захвата, своей копии нет), прочие — по времени создания; последним — номер, меньший
выше. `finished` — по времени окончания, новые выше, без времени — после всех; равные и без
времени — номер, больший выше. Ключ группы, которого у строки нет, — NULL: строки разных групп
разводит номер группы, и NULL с NULL сравниваются только внутри одной группы.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final

from sqlalchemy import ColumnElement, Subquery, case, func, select

from ai_geo_audit.audits.claim import QUEUE_ORDER
from ai_geo_audit.audits.models import Audit, AuditStatus


class View(StrEnum):
    CURRENT = "current"
    FINISHED = "finished"


#: Статусы вида; у `current` — в порядке групп.
STATUSES: Final[Mapping[View, tuple[AuditStatus, ...]]] = {
    View.CURRENT: (
        AuditStatus.RUNNING,
        AuditStatus.QUEUED,
        AuditStatus.PAUSED,
        AuditStatus.REVIEW,
        AuditStatus.FAILED,
    ),
    View.FINISHED: (AuditStatus.DONE, AuditStatus.CANCELLED),
}


def keys(view: View, finished_at: ColumnElement[Any]) -> tuple[ColumnElement[Any], ...]:
    """Ключи порядка вида; `finished_at` — колонка времени окончания (заготовка `timeline`)."""
    if view is View.FINISHED:
        return (finished_at.desc().nulls_last(), Audit.id.desc())
    groups = enumerate(STATUSES[View.CURRENT])
    queued = Audit.status == AuditStatus.QUEUED
    return (
        case(*((Audit.status == status, number) for number, status in groups)),
        case((Audit.status == AuditStatus.RUNNING, Audit.started_at)),
        *(case((queued, member)) for member in QUEUE_ORDER),
        case((Audit.status != AuditStatus.RUNNING, Audit.created_at)),
        Audit.id.expression,
    )


def places() -> Subquery:
    """Место каждого «в очереди» среди всех «в очереди» порядком захвата, от 1; фильтры списка
    сюда не входят."""
    place = func.row_number().over(order_by=QUEUE_ORDER).label("place")
    waiting = select(Audit.id, place).where(Audit.status == AuditStatus.QUEUED)
    return waiting.subquery("places")
