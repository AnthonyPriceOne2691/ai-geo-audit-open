"""Маршруты аудитов (Ч3.9а, Ч3.9б): `GET /api/audits` — список вида `current` или `finished`,
`GET /api/audits/{id}` — карточка; оба под `working_user`.

Схема параметров — класс на уровне модуля (L43) с `extra="forbid"`: незнакомый параметр — 422
`extra_forbidden`. Края чисел — до базы: номера — от 1 до 2^63−1, `limit` — от 1 до 100, смещение
`(page − 1) × limit` — в тех же границах; статус фильтра — только из вида. Повтор одиночного
параметра — последнее значение, как у FastAPI. Наружу у 422 — только `loc` и `type` (обработчик
договора). `ready_at` — у идущих и ждущих, `duration.forecast` — у всех (Ч3.7). `actions` и
`queue.actions` — что вошедшему можно сейчас: та же таблица `audits.actions`, что судит действие
(Ч3.5б), затем `repeat`; выключатель паузы Юзерам — из того же чтения. `after_hang` — аудит вернулся
после зависания и ещё не закончен, `waits_for` — чьего конца он ждёт на своём сайте (Ч3.4).
`queue.limit` — сколько аудитов пойдёт разом на деле: меньшее из N и числа живых копий по последнему
проходу сторожа; копий нет — `null`, сторож не знает — N. Карточка — поля элемента и свои: набор с
версией, параметры ввода как в базе, время взятия и причина словами; `launched_by` — `null` до
Ч3.9в2. Номер в адресе — та же схема на уровне модуля: от 1 до 2^63−1, иначе 422; номера нет — 404
`not-found`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Final, Literal, Self

from fastapi import APIRouter, Depends, Path, Query, Request, Security
from pydantic import BaseModel, Field, PlainSerializer, model_validator
from pydantic_core import PydanticCustomError

from ai_geo_audit.access.rights import Actor
from ai_geo_audit.api import access
from ai_geo_audit.api.access import Visitor
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.audits.actions import Action, allowed, can_cancel
from ai_geo_audit.audits.card import Card, read_card
from ai_geo_audit.audits.domain import display
from ai_geo_audit.audits.listing import Item, Listing, ListRequest, read_list
from ai_geo_audit.audits.models import AuditMode, AuditStatus, LogsAiBots
from ai_geo_audit.audits.ordering import STATUSES, View
from ai_geo_audit.audits.stage_names import TITLES
from ai_geo_audit.storage.session import session_scope
from ai_geo_audit.watch.loop import Watcher

#: Наибольшее целое `bigint`: край номеров и смещения.
BIGINT_MAX: Final = 2**63 - 1
LIMIT_MAX: Final = 100

router = APIRouter(prefix="/api/audits", dependencies=[Security(access.working_user)])
Working = Annotated[Visitor, Security(access.working_user)]
QueueAction = Literal["cancel-queue", "user-pause"]
#: Действия над очередью — Руководителю и Админу, проверкой роли (Ч3.5а, вопрос владельца 1).
QUEUE_ACTIONS: Final[tuple[QueueAction, ...]] = ("cancel-queue", "user-pause")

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
    after_hang: bool
    waits_for: int | None
    pause_reason: Literal["person"] | None
    actions: list[Action | Literal["repeat"]]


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
    user_pause: bool
    actions: list[QueueAction]


class AuditList(BaseModel):
    """Ровно пять ключей договора."""

    items: list[FinishedItem] | list[ListItem]
    total: int
    page: int
    limit: int
    queue: Queue


def _item(item: Item, view: View, actor: Actor, user_pause: bool) -> ListItem:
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
        after_hang=item.after_hang,
        waits_for=item.waits_for,
        pause_reason="person" if item.status is AuditStatus.PAUSED else None,
        actions=[*allowed(actor, item.seen, user_pause), *(["repeat"] if item.repeat else [])],
    )


def living_copies(request: Request) -> int | None:
    """Живых копий воркера по последнему проходу сторожа — из памяти процесса, Redis здесь не
    спрашивают; `None` — сторож ещё не прошёл, сорван или не запущен."""
    watcher: Watcher | None = request.app.state.watcher
    return None if watcher is None else watcher.copies


def _at_once(parallel: int | None, copies: int | None) -> int | None:
    """Сколько аудитов пойдёт разом: меньшее из N и живых копий; копий нет — `None`."""
    if parallel is None or copies is None:
        return parallel
    return min(parallel, copies) or None


def _answer(found: Listing, query: ListQuery, actor: Actor, copies: int | None) -> AuditList:
    user_pause = found.queue.user_pause
    return AuditList(
        items=[_item(item, query.view, actor, user_pause) for item in found.items],
        total=found.total,
        page=query.page,
        limit=query.limit,
        queue=Queue(
            limit=_at_once(found.queue.limit, copies),
            counts=found.queue.counts,
            waiting_max_id=found.queue.waiting_max_id,
            user_pause=user_pause,
            actions=list(QUEUE_ACTIONS) if can_cancel(actor) else [],
        ),
    )


async def listed(query: ListQuery, visitor: Visitor, copies: int | None) -> AuditList:
    """Тело маршрута списка без декоратора — его видят порчи."""
    request = ListRequest(
        query.view, query.page, query.limit, tuple(query.status), query.mode, query.set
    )
    async with session_scope() as session:
        found = await read_list(session, request)
    return _answer(found, query, visitor.actor, copies)


@router.get("")
async def list_audits(
    query: Annotated[ListQuery, Query()],
    visitor: Working,
    copies: Annotated[int | None, Depends(living_copies)],
) -> AuditList:
    """Страница вида с очередью; `no-store` ставит прослойка входа."""
    return await listed(query, visitor, copies)


def _card(found: Card, actor: Actor) -> AuditCard:
    """Карточка из чтения: поля элемента — как в списке, вид `current` (без `results`)."""
    return AuditCard(
        **dict(_item(found.item, View.CURRENT, actor, found.user_pause)),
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


async def opened(number: int, visitor: Visitor) -> AuditCard:
    """Тело маршрута карточки без декоратора — его видят порчи."""
    async with session_scope() as session:
        found = await read_card(session, number)
    if found is None:
        raise Refusal("not-found")
    return _card(found, visitor.actor)


@router.get("/{id}")
async def read_audit(id: AuditNumber, visitor: Working) -> AuditCard:
    """Карточка аудита; номера нет — 404 `not-found`."""
    return await opened(id, visitor)
