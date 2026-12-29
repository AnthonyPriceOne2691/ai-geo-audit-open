"""Маршруты аудитов (Ч3.9а, Ч3.9б): `GET /api/audits` — список вида `current` или `finished`,
`GET /api/audits/{id}` — карточка, `GET /api/audits/{id}/xls` — книга отчёта.
`POST /api/audits` — создание с обязательным ключом повтора и ответом 201.
Все маршруты защищены `working_user`. Повтор читает актуальную карточку исходного аудита.
После фиксации создания звонит очередь. Повтор для ждущего аудита восстанавливает звонок,
если Redis не принял его при создании.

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

import asyncio
import re
from datetime import UTC, datetime
from typing import Annotated, Final, Literal, Self, TypedDict
from uuid import UUID

from fastapi import APIRouter, Header, Path, Query, Response, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, PlainSerializer, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit import config
from ai_geo_audit.api import access
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.audits import create, request_keys
from ai_geo_audit.audits.card import Card, card_snapshot
from ai_geo_audit.audits.domain import AuditRefusedError, display
from ai_geo_audit.audits.listing import Item, Listing, ListRequest, read_list
from ai_geo_audit.audits.models import WORDS, AuditMode, AuditStatus, LogsAiBots
from ai_geo_audit.audits.ordering import STATUSES, View
from ai_geo_audit.audits.sitemap_summary import SitemapSummary
from ai_geo_audit.audits.stage_names import TITLES
from ai_geo_audit.checks.models import CheckResult, CheckResultPage
from ai_geo_audit.checks.summary import summary
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.queue import ring
from ai_geo_audit.reports.source import PAGE_ORDER
from ai_geo_audit.reports.state import State, file_state, read_xls
from ai_geo_audit.storage.engine import get_engine
from ai_geo_audit.storage.session import session_scope

#: Наибольшее целое `bigint`: край номеров и смещения.
BIGINT_MAX: Final = 2**63 - 1
LIMIT_MAX: Final = 100
KEY_HEADER: Final = "Idempotency-Key"
CREATE_ROUTE: Final = "POST /api/audits"
Working = Annotated[access.Visitor, Security(access.working_user)]
RequestKey = Annotated[UUID, Header(alias=KEY_HEADER)]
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


class CreateBody(RequestModel):
    """Номер набора проверяет схема. Типы и значения полей ввода проверяет ядро Ч3.1а."""

    domain: object = None
    priority_pages: object = None
    queries: object = None
    competitors: object = None
    language: object = None
    country: object = None
    mode: object = None
    page_limit: object = None
    ignore_robots: object = None
    sc_sitemap_submitted: object = None
    sc_video_indexed: object = None
    logs_ai_bots: object = None
    set_id: Annotated[int, Field(strict=True, ge=1, le=BIGINT_MAX)]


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


class CardResults(BaseModel):
    """Редакция аудита, сводка сайта и сохранённые статусы по кодам проверок."""

    edition: int
    score: int | None
    checked: int
    total: int
    counts: dict[Status, int]
    statuses: dict[str, Status]
    #: Выводы проверок на листе «Страницы» без строки заголовков.
    page_rows: int
    sitemap: SitemapSummary | None = Field(default=None, exclude_if=lambda value: value is None)


class AuditCard(ListItem):
    """Карточка с параметрами ввода. Поле `results` есть только у готового аудита."""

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
    #: Состояние книги без сведений о версии и причине удержания.
    file_state: State
    results: CardResults | None = Field(default=None, exclude_if=lambda value: value is None)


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


async def _results(session: AsyncSession, found: Card) -> CardResults | None:
    """Сводка и статусы читаются до закрытия снимка карточки."""
    if found.item.status is not AuditStatus.DONE:
        return None
    number = found.item.id
    query = select(CheckResult.code, CheckResult.status).where(CheckResult.audit_id == number)
    statuses = {code: Status(status) for code, status in await session.execute(query)}
    pages = (
        select(func.count())
        .select_from(CheckResultPage)
        .join(CheckResult, CheckResult.id == CheckResultPage.result_id)
        .where(
            CheckResult.audit_id == number,
            CheckResult.pages_ok.is_not(None),
            CheckResultPage.status.in_(PAGE_ORDER),
        )
    )
    page_rows = (await session.execute(pages)).scalar_one()
    total = await summary(session, number)
    return CardResults(
        edition=found.edition,
        score=total.site.value,
        checked=total.site.checked,
        total=total.site.total,
        counts=dict(total.counts),
        statuses=statuses,
        page_rows=page_rows,
        sitemap=found.sitemap,
    )


def _card(found: Card, state: State, results: CardResults | None = None) -> AuditCard:
    """Общие поля карточки собираются тем же способом, что у элемента списка."""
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
        file_state=state,
        results=results,
    )


async def opened(number: int) -> AuditCard:
    """Тело маршрута карточки без декоратора — его видят порчи."""
    async with session_scope() as session, card_snapshot(session, number) as found:
        if found is None:
            raise Refusal("not-found")
        state = (await file_state(session, number)).state
        results = await _results(session, found)
    return _card(found, state, results)


@router.get("/{id}")
async def read_audit(id: AuditNumber) -> AuditCard:
    """Карточка аудита; номера нет — 404 `not-found`."""
    return await opened(id)


class _RefusalReason(TypedDict):
    field: str | None
    text: str


def _refused(refused: AuditRefusedError) -> JSONResponse:
    reasons: list[_RefusalReason]
    if isinstance(refused, create.FormError):
        reasons = [{"field": k, "text": v} for k, v in refused.reasons.items()]
    else:
        reasons = [{"field": None, "text": line} for line in str(refused).splitlines()]
    return JSONResponse(
        status_code=400,
        content={
            "kind": "audit-refused",
            "retry": False,
            "detail": "; ".join(str(reason["text"]) for reason in reasons),
            "reasons": reasons,
        },
    )


def _same(done: create.Created, card: AuditCard) -> JSONResponse:
    words = WORDS[done.status]
    detail = f"Такой же аудит уже идёт — № {done.number}, «{words}», {card.domain}"
    return JSONResponse(
        status_code=409,
        content={
            "kind": "same-audit",
            "retry": False,
            "detail": detail + "; дождитесь его конца",
            "audit": {"id": done.number, "status": done.status, "domain": card.domain},
        },
    )


async def posted(body: CreateBody, key: UUID, visitor: access.Visitor) -> AuditCard | JSONResponse:
    """Отпечаток включает set_id и только действительно переданные поля формы."""
    given = body.model_dump(exclude_unset=True)
    try:
        digest = request_keys.fingerprint(given)
    except (ValueError, RecursionError):
        raise RequestValidationError([{"loc": ("body",), "type": "json_invalid"}]) from None
    launch = request_keys.Launch(visitor.actor, key, CREATE_ROUTE, digest, body.set_id)
    del given["set_id"]
    try:
        async with AsyncSession(get_engine("api"), expire_on_commit=False) as session:
            done = await create.create_audit(session, given, launch=launch)
    except request_keys.KeyTakenError:
        error = {"loc": ("header", KEY_HEADER), "type": "key_reused"}
        raise RequestValidationError([error]) from None
    except create.AuditBusyError:
        raise Refusal("busy") from None
    except (create.AuditWriteError, create.AuditCommitError, create.AuditUnsetError):
        raise Refusal("internal") from None
    except AuditRefusedError as refused:
        return _refused(refused)
    if not done.written and not isinstance(done, create.Replayed):
        return _same(done, await opened(done.number))
    # Создание уже зафиксировано, а повтор прочитал сохранённый ключ под AUDIT_START.
    # Синхронный клиент RQ работает вне цикла API и вне транзакции PostgreSQL.
    if done.status is AuditStatus.QUEUED:
        await asyncio.to_thread(
            ring.after_creation,
            config.storage.redis_url.get_secret_value(),
            done.number,
            request_keys.LIFETIME,
        )
    return await opened(done.number)


@router.post("", status_code=201, response_model=AuditCard)
async def post_audit(
    body: CreateBody, key: RequestKey, visitor: Working
) -> AuditCard | JSONResponse:
    """Создание и повтор возвращают карточку тем же путём, что GET."""
    return await posted(body, key, visitor)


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
