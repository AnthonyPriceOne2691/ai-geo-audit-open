"""Маршруты аудитов (Ч3.9а, Ч3.9б): `GET /api/audits` — список вида `current` или `finished`,
`GET /api/audits/{id}` — карточка, `GET /api/audits/{id}/xls` — книга отчёта.
Все три маршрута защищены `working_user`.

Схема параметров — класс на уровне модуля (L43) с `extra="forbid"`: незнакомый параметр — 422
`extra_forbidden`. Края чисел — до базы: номера — от 1 до 2^63−1, `limit` — от 1 до 100, смещение
`(page − 1) × limit` — в тех же границах; статус фильтра — только из вида. Повтор одиночного
параметра — последнее значение, как у FastAPI. Наружу у 422 — только `loc` и `type` (обработчик
договора). `ready_at` — у идущих и ждущих, `duration.forecast` — у всех (Ч3.7). Поля элемента до
своих сдач: `after_hang` — `false` (Ч3.4), `actions` — только `repeat` (Ч3.9г); у очереди
`actions` пуст, `user_pause` — `true` (Ч3.5). Карточка — поля элемента и свои: набор с версией,
параметры ввода как в базе, время взятия и причина словами; `launched_by` — `null` до Ч3.9в2.
Номер в адресе — та же схема на уровне модуля: от 1 до 2^63−1, иначе 422; номера нет — 404
`not-found`.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Final, Literal, Self

from fastapi import APIRouter, Path, Query, Response, Security
from pydantic import BaseModel, Field, PlainSerializer, model_validator
from pydantic_core import PydanticCustomError

from ai_geo_audit.api import access
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.audits.card import Card, read_card
from ai_geo_audit.audits.domain import display
from ai_geo_audit.audits.listing import Item, Listing, ListRequest, read_list
from ai_geo_audit.audits.models import AuditMode, AuditStatus, LogsAiBots
from ai_geo_audit.audits.ordering import STATUSES, View
from ai_geo_audit.audits.stage_names import TITLES
from ai_geo_audit.reports.state import read_xls
from ai_geo_audit.storage.session import session_scope

#: Наибольшее целое `bigint`: край номеров и смещения.
BIGINT_MAX: Final = 2**63 - 1
LIMIT_MAX: Final = 100
XLSX_MIME: Final = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_SAFE_XLSX_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*\.xlsx")

router = APIRouter(prefix="/api/audits", dependencies=[Security(access.working_user)])

Number = Annotated[int, Field(ge=1, le=BIGINT_MAX)]
#: Номер аудита в адресе карточки (L43).
AuditNumber = Annotated[int, Path(ge=1, le=BIGINT_MAX)]
Moment = Annotated[
    datetime,
    PlainSerializer(lambda v: v.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), return_type=str),
]


class ListQuery(RequestModel):
    """Параметры списка; фильтры — для экрана очереди Ч3.12г."""

    view: View = View.CURRENT
    page: Number = 1
    limit: Annotated[int, Field(ge=1, le=LIMIT_MAX)] = 20
    status: list[AuditStatus] = Field(default_factory=list)
    mode: AuditMode | None = None
    set: Number | None = None

    @model_validator(mode="after")
    def _within(self) -> Self:
        if (self.page - 1) * self.limit > BIGINT_MAX:
            raise PydanticCustomError("offset_too_large", "смещение страницы за краем")
        if not set(self.status) <= set(STATUSES[self.view]):
            raise PydanticCustomError("status_not_in_view", "статус не из этого вида")
        return self


class Stage(BaseModel):
    name: str
    title: str | None


class Duration(BaseModel):
    fact: int | None
    forecast: int


class ListItem(BaseModel):
    id: int
    domain: str
    language: str
    country: str
    mode: AuditMode
    status: AuditStatus
    stage: Stage | None
    place: int | None
    progress: int | None
    ready_at: Moment | None
    created_at: Moment
    finished_at: Moment | None
    duration: Duration
    after_hang: bool = False
    pause_reason: Literal["person"] | None
    actions: list[Literal["repeat"]]


class FinishedItem(ListItem):
    """Элемент вида `finished`: `results` считает и ставит Ч5.7, до неё — `null`."""

    results: None = None


class SetRef(BaseModel):
    id: int
    name: str
    version: int


class AuditCard(ListItem):
    """Карточка: поля элемента и свои; имена параметров ввода — как в базе."""

    set: SetRef
    page_limit: int
    queries: list[str]
    competitors: list[str]
    priority_pages: list[str]
    ignore_robots: bool
    sc_sitemap_submitted: bool | None
    sc_video_indexed: bool | None
    logs_ai_bots: LogsAiBots | None
    launched_by: None = None
    started_at: Moment | None
    reason: str | None


class Queue(BaseModel):
    limit: int | None
    counts: dict[AuditStatus, int]
    waiting_max_id: int | None
    user_pause: bool = True
    actions: list[Literal["cancel-queue", "user-pause"]] = Field(default_factory=list)


class AuditList(BaseModel):
    """Ровно пять ключей договора."""

    items: list[FinishedItem] | list[ListItem]
    total: int
    page: int
    limit: int
    queue: Queue


def _item(item: Item, view: View) -> ListItem:
    model = FinishedItem if view is View.FINISHED else ListItem
    stage = None if item.stage is None else Stage(name=item.stage, title=TITLES.get(item.stage))
    return model(
        id=item.id,
        domain=display(item.domain),
        language=item.language,
        country=item.country,
        mode=item.mode,
        status=item.status,
        stage=stage,
        place=item.place,
        progress=item.progress,
        ready_at=item.ready_at,
        created_at=item.created_at,
        finished_at=item.finished_at,
        duration=Duration(fact=item.fact, forecast=item.forecast),
        pause_reason="person" if item.status is AuditStatus.PAUSED else None,
        actions=["repeat"] if item.repeat else [],
    )


def _answer(found: Listing, query: ListQuery) -> AuditList:
    return AuditList(
        items=[_item(item, query.view) for item in found.items],
        total=found.total,
        page=query.page,
        limit=query.limit,
        queue=Queue(
            limit=found.queue.limit,
            counts=found.queue.counts,
            waiting_max_id=found.queue.waiting_max_id,
        ),
    )


async def listed(query: ListQuery) -> AuditList:
    """Тело маршрута списка без декоратора — его видят порчи."""
    request = ListRequest(
        query.view, query.page, query.limit, tuple(query.status), query.mode, query.set
    )
    async with session_scope() as session:
        found = await read_list(session, request)
    return _answer(found, query)


@router.get("")
async def list_audits(query: Annotated[ListQuery, Query()]) -> AuditList:
    """Страница вида с очередью; `no-store` ставит прослойка входа."""
    return await listed(query)


def _card(found: Card) -> AuditCard:
    """Карточка из чтения: поля элемента — как в списке, вид `current` (без `results`)."""
    return AuditCard(
        **dict(_item(found.item, View.CURRENT)),
        set=SetRef(id=found.set_id, name=found.set_name, version=found.version),
        page_limit=found.page_limit,
        queries=found.queries,
        competitors=found.competitors,
        priority_pages=found.priority_pages,
        ignore_robots=found.ignore_robots,
        sc_sitemap_submitted=found.sc_sitemap_submitted,
        sc_video_indexed=found.sc_video_indexed,
        logs_ai_bots=found.logs_ai_bots,
        started_at=found.started_at,
        reason=found.reason,
    )


async def opened(number: int) -> AuditCard:
    """Тело маршрута карточки без декоратора — его видят порчи."""
    async with session_scope() as session:
        found = await read_card(session, number)
    if found is None:
        raise Refusal("not-found")
    return _card(found)


@router.get("/{id}")
async def read_audit(id: AuditNumber) -> AuditCard:
    """Карточка аудита; номера нет — 404 `not-found`."""
    return await opened(id)


async def downloaded(number: int) -> Response:
    """Выдача сохранённой книги без пересборки. Недоступные файлы дают общий отказ."""
    async with session_scope() as session:
        found = await read_xls(session, number)
    if found is None:
        raise Refusal("not-found")
    name, body = found
    if not _SAFE_XLSX_NAME.fullmatch(name):
        name = f"audit-{number}.xlsx"
    return Response(
        content=body,
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get(
    "/{id}/xls",
    response_class=Response,
    responses={200: {"content": {XLSX_MIME: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def download_xls(id: AuditNumber) -> Response:
    """Книга завершённого аудита. Заголовок `no-store` ставит прослойка входа."""
    return await downloaded(id)
