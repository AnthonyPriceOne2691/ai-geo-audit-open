"""Чтение списка аудитов (Ч3.9а) одной короткой транзакцией REPEATABLE READ READ ONLY: страница,
`total`, числа и место — из одного снимка (проба 1 шага 0); замков нет. Запросов — постоянное
число, не по строке страницы: страница со всем нужным одним запросом, `total`, числа по статусам
вместе с `waiting_max_id`, N из настройки, снимок очереди для дат готовности (Ч3.7) — по всей
очереди, а не по странице, — и выключатель «Пауза для Юзеров» (Ч3.5б).

Страница — подзапрос с номером строки по ключам порядка (`ordering.keys`), `LIMIT` и `OFFSET` —
по нему, и внешний запрос сортируется по тому же номеру: соединение с целями порядок не держит
(проба 2). Цели и сделанные — группой по номерам страницы, без подзапроса на строку. Место — по
всей очереди, фильтры его не сужают. Кого ждёт ждущий (`ready.waits_for`, Ч3.4) — подзапросом на
строку страницы. Исход — датаклассы без объектов ORM.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from sqlalchemy import ColumnElement, Row, Select, case, exists, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from ai_geo_audit.access.rights import Role
from ai_geo_audit.audits import forecast, timeline
from ai_geo_audit.audits.actions import Seen, switch_on
from ai_geo_audit.audits.models import (
    Audit,
    AuditMode,
    AuditStatus,
    AuditStep,
    PauseReason,
    StepStatus,
)
from ai_geo_audit.audits.ordering import STATUSES, View, keys, places
from ai_geo_audit.audits.progress import percent
from ai_geo_audit.audits.ready import waits_for
from ai_geo_audit.sets.models import CheckSetVersion, VersionStatus

#: Статусы, у которых есть действие «повторить», если у набора есть активная версия.
REPEATABLE: Final = (AuditStatus.DONE, AuditStatus.CANCELLED, AuditStatus.FAILED)
WAITING: Final = (AuditStatus.QUEUED, AuditStatus.PAUSED)
#: Законченным пометка «вернулся после зависания» не нужна (Ч3.4): они уже ничего не ждут.
ENDED: Final = (AuditStatus.DONE, AuditStatus.CANCELLED)
SNAPSHOT: Final = {"isolation_level": "REPEATABLE READ", "postgresql_readonly": True}


@dataclass(frozen=True, slots=True)
class ListRequest:
    """Вид, страница и фильтры; края чисел проверяет схема API до чтения."""

    view: View
    page: int
    limit: int
    statuses: tuple[AuditStatus, ...] = ()
    mode: AuditMode | None = None
    set_id: int | None = None


@dataclass(frozen=True, slots=True)
class Item:
    id: int
    domain: str
    language: str
    country: str
    mode: AuditMode
    status: AuditStatus
    stage: str | None
    place: int | None
    progress: int | None
    created_at: datetime
    finished_at: datetime | None
    fact: int | None
    forecast: int
    ready_at: datetime | None
    repeat: bool
    after_hang: bool
    waits_for: int | None
    pause_reason: PauseReason | None
    paused_role: Role | None

    @property
    def seen(self) -> Seen:
        """Что судит таблица «кто что может» (`actions.allowed`)."""
        return Seen(self.status, self.pause_reason, self.paused_role)


@dataclass(frozen=True, slots=True)
class QueueState:
    limit: int | None
    counts: dict[AuditStatus, int]
    waiting_max_id: int | None
    user_pause: bool


@dataclass(frozen=True, slots=True)
class Listing:
    items: tuple[Item, ...]
    total: int
    queue: QueueState


def _where(request: ListRequest) -> list[ColumnElement[bool]]:
    """Условия вида и фильтров: статусы — вида или названные; набор — любая его версия."""
    found: list[ColumnElement[bool]] = [
        Audit.status.in_(request.statuses or STATUSES[request.view])
    ]
    if request.mode is not None:
        found.append(Audit.mode == request.mode)
    if request.set_id is not None:
        versions = select(CheckSetVersion.id).where(CheckSetVersion.set_id == request.set_id)
        found.append(Audit.check_set_version_id.in_(versions))
    return found


def _repeat() -> ColumnElement[bool]:
    """У законченных и упавших — есть ли активная версия того же набора; у прочих — нет."""
    own, other = aliased(CheckSetVersion), aliased(CheckSetVersion)
    active = exists().where(
        own.id == Audit.check_set_version_id,
        other.set_id == own.set_id,
        other.status == VersionStatus.ACTIVE,
    )
    return case((Audit.status.in_(REPEATABLE), active), else_=False)


def _page(request: ListRequest) -> Select[Any]:
    """Запрос страницы: номер строки по ключам вида, срез, затем место, цели и `repeat`."""
    query, finished_at, fact = timeline.attach(select(Audit.id).where(*_where(request)))
    order = func.row_number().over(order_by=keys(request.view, finished_at)).label("k")
    offset = (request.page - 1) * request.limit
    sliced = query.add_columns(finished_at, fact, order).order_by(order)
    page = sliced.limit(request.limit).offset(offset).cte("page")
    pair = tuple_(AuditStep.kind, AuditStep.target)
    steps = (
        select(
            AuditStep.audit_id,
            func.count(pair.distinct()).label("targets"),
            func.count(pair.distinct()).filter(AuditStep.status == StepStatus.DONE).label("done"),
        )
        .where(AuditStep.audit_id.in_(select(page.c.id)))
        .group_by(AuditStep.audit_id)
        .subquery("steps")
    )
    place = places()
    columns = (Audit.id, Audit.domain, Audit.language, Audit.country, Audit.mode, Audit.status)
    return (
        select(*columns, Audit.stage, place.c.place, steps.c.targets, steps.c.done)
        .add_columns(
            Audit.page_limit, Audit.forecast_seconds, Audit.pause_reason, Audit.paused_role
        )
        .add_columns(Audit.created_at, page.c.finished_at, page.c.fact, _repeat().label("repeat"))
        .add_columns(Audit.hung, waits_for().label("waits_for"))
        .join(page, page.c.id == Audit.id)
        .outerjoin(place, place.c.id == Audit.id)
        .outerjoin(steps, steps.c.audit_id == Audit.id)
        .order_by(page.c.k)
    )


def item_of(r: Row[Any], made: int, targets: int, dates: Mapping[int, datetime | None]) -> Item:
    """Элемент списка из строки запроса с колонками `Item`; общий у списка и карточки. `dates` —
    даты готовности очереди: у аудита не из очереди даты нет."""
    return Item(
        id=r.id,
        domain=r.domain,
        language=r.language,
        country=r.country,
        mode=r.mode,
        status=r.status,
        stage=r.stage,
        place=r.place,
        progress=percent(made, targets, r.status),
        created_at=r.created_at,
        finished_at=r.finished_at,
        fact=r.fact,
        forecast=forecast.of_audit(r.mode, r.page_limit, r.forecast_seconds),
        ready_at=dates.get(r.id),
        repeat=bool(r.repeat),
        after_hang=r.hung and r.status not in ENDED,
        waits_for=r.waits_for,
        pause_reason=r.pause_reason,
        paused_role=r.paused_role,
    )


async def read_list(session: AsyncSession, request: ListRequest) -> Listing:
    """Страница вида, `total` и состояние очереди из одного снимка; сессия — без транзакции."""
    await session.connection(execution_options=SNAPSHOT)
    try:
        rows = (await session.execute(_page(request))).all()
        counting = select(func.count()).select_from(Audit).where(*_where(request))
        total = (await session.execute(counting)).scalar_one()
        numbers = [func.count().filter(Audit.status == status) for status in AuditStatus]
        waiting = func.max(Audit.id).filter(Audit.status.in_(WAITING))
        *counted, waiting_max_id = (await session.execute(select(*numbers, waiting))).one()
        limit = await forecast.current_parallel(session)
        dates = await forecast.dates(session, limit)
        user_pause = await switch_on(session)
    finally:
        await session.rollback()
    items = tuple(item_of(r, r.done or 0, r.targets or 0, dates) for r in rows)
    counts = dict(zip(AuditStatus, counted, strict=True))
    return Listing(items, total, QueueState(limit, counts, waiting_max_id, user_pause))
