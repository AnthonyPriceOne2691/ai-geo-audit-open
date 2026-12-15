"""Наборы проверок по HTTP (Ч2.3): список с пределом, каталог для сборки галочками и карточка —
каждому вошедшему; шаги наборов — праву «Основные настройки».

Шаг и чтение получают свежую сессию: функции наборов отказывают сессии в начатой транзакции.
Отказы переводятся по классу, не по тексту: «устарело» — 409 `conflict`, «занято» — 503 `busy`,
«набора нет» — 404, «не загружен» — 400 `rejected` словами маршрута, прочие — 400 `rejected` со
списком причин; предел правок — 429; сбой на фиксации — 503 `unavailable`; сбой записи уходит
наверх — 500 `internal`. Имя и описание с управляющими знаками (кроме перевода строки в описании) —
422 `control_char`; длины и занятость имени судит слой данных. Маршрут каталога стоит до карточки:
`/api/sets/catalog` — каталог, не карточка.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Awaitable, Callable
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Path, Query, Security
from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.models import JournalAction
from ai_geo_audit.access.rights import Right
from ai_geo_audit.api import changes
from ai_geo_audit.api.access import Visitor, needs, working_user
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.api.reference import NOT_LOADED, Text, moment, reasons_of
from ai_geo_audit.reference import view
from ai_geo_audit.sets import catalogs, copies, drafts, listing, publication, service, writes

router = APIRouter(prefix="/api/sets")
Working = Annotated[Visitor, Security(working_user)]
Settings = Annotated[Visitor, Security(needs(Right.settings))]
SetId = Annotated[int, Path(ge=1)]
#: Предел страницы списка и умолчание.
PAGE_LIMIT: Final = 200
PAGE_DEFAULT: Final = 50
#: Кодов состава в теле — не больше.
CODES_LIMIT: Final = 300
Models = Literal["base", "lite"]
Sign = tuple[Annotated[int, Field(strict=True)], Annotated[int, Field(strict=True)]]
Codes = Annotated[list[Text], Field(min_length=1, max_length=CODES_LIMIT)]


def plain(value: str, *, newline: bool) -> str:
    """Строка без управляющих знаков; перевод строки — только где он годен."""
    allowed = {"\n"} if newline else set()
    if any(unicodedata.category(ch) == "Cc" and ch not in allowed for ch in value):
        raise PydanticCustomError("control_char", "управляющий знак в строке")
    return value


class Named(RequestModel):
    """Имя набора — строка без управляющих знаков."""

    name: Text

    @field_validator("name")
    @classmethod
    def _plain_name(cls, value: str) -> str:
        return plain(value, newline=False)


class Described(RequestModel):
    """Описание набора — строка без управляющих знаков, кроме перевода строки."""

    description: Text = ""

    @field_validator("description")
    @classmethod
    def _plain_description(cls, value: str) -> str:
        return plain(value, newline=True)


class CreateBody(Named, Described):
    codes: Codes
    platform_models: Models = "base"


class DraftBody(RequestModel):
    expected: Sign
    codes: Codes
    platform_models: Models | None = None


class SignBody(RequestModel):
    expected: Sign


class ArchiveBody(RequestModel):
    expected_active: Annotated[int, Field(strict=True)]


class CopyBody(Named):
    version_id: Annotated[int, Field(strict=True, ge=1)]


class DescriptionBody(Described):
    description: Text


class ActiveOut(BaseModel):
    version_id: int
    number: int


class DraftOut(BaseModel):
    version_id: int
    number: int
    saves: int


class ItemOut(BaseModel):
    id: int
    name: str
    kind: str
    status: str
    active: ActiveOut | None
    draft: DraftOut | None


class PageOut(BaseModel):
    items: list[ItemOut]
    total: int


class CheckOut(BaseModel):
    code: str
    block: str
    name: str


class MetricOut(BaseModel):
    code: str
    name: str
    in_geo_score: bool


class AnswerOut(BaseModel):
    code: str
    name: str


class CatalogOut(BaseModel):
    revision: int | None
    checks: list[CheckOut]  # unbounded-ok: строк в редакции не больше предела файла справочника
    metrics: list[MetricOut]  # unbounded-ok: каталог метрик — постоянный в коде
    answers: list[AnswerOut]  # unbounded-ok: каталог проверок выдачи — постоянный в коде


class VersionOut(BaseModel):
    version_id: int
    number: int
    status: str
    saves: int
    platform_models: str
    codes: list[str]  # unbounded-ok: состав версии — не больше 300 кодов и каталогов
    published_at: str | None
    archived_at: str | None


class SetOut(BaseModel):
    id: int
    name: str
    description: str
    kind: str
    versions: list[VersionOut]  # unbounded-ok: у набора на виду не больше двух версий


class OutcomeOut(BaseModel):
    set_id: int | None
    version_id: int | None
    number: int | None
    saves: int | None
    words: str
    written: bool


@router.get("")
async def list_sets(
    _visitor: Working,
    limit: Annotated[int, Query(ge=1, le=PAGE_LIMIT)] = PAGE_DEFAULT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PageOut:
    """Страница наборов и число всех."""
    return await page_of(limit, offset)


@router.get("/catalog")
async def read_catalog(_visitor: Working) -> CatalogOut:
    """Проверки активной редакции и оба каталога — для сборки набора галочками."""
    return await catalog_of()


@router.get("/{set_id}")
async def read_set(set_id: SetId, _visitor: Working) -> SetOut:
    """Карточка набора: версии с кодами состава; нет набора — 404."""
    return await card_of(set_id)


@router.post("")
async def create(body: CreateBody, visitor: Settings) -> OutcomeOut:
    """Набор и черновик 1 с составом."""
    return await create_of(body, visitor)


@router.post("/copies")
async def copy(body: CopyBody, visitor: Settings) -> OutcomeOut:
    """Набор из опубликованной версии."""
    return await copy_of(body, visitor)


@router.post("/{set_id}/draft")
async def save(set_id: SetId, body: DraftBody, visitor: Settings) -> OutcomeOut:
    """Черновик целиком по знаку увиденной версии."""
    return await draft_of(set_id, body, visitor)


@router.post("/{set_id}/discard")
async def discard(set_id: SetId, body: SignBody, visitor: Settings) -> OutcomeOut:
    """Черновик удалён по знаку; набор без публикаций — целиком."""
    return await discard_of(set_id, body, visitor)


@router.post("/{set_id}/publish")
async def publish(set_id: SetId, body: SignBody, visitor: Settings) -> OutcomeOut:
    """Черновик — в активные по знаку."""
    return await publish_of(set_id, body, visitor)


@router.post("/{set_id}/archive")
async def archive(set_id: SetId, body: ArchiveBody, visitor: Settings) -> OutcomeOut:
    """Активная — в архив по её номеру."""
    return await archive_of(set_id, body, visitor)


@router.post("/{set_id}/description")
async def describe(set_id: SetId, body: DescriptionBody, visitor: Settings) -> OutcomeOut:
    """Новое описание своего набора."""
    return await description_of(set_id, body, visitor)


async def page_of(limit: int, offset: int) -> PageOut:
    async with changes.fresh_session() as session:
        found = await listing.page(session, limit=limit, offset=offset)
    items = [
        ItemOut(
            id=item.id,
            name=item.name,
            kind=item.kind,
            status=item.status,
            active=None if item.active is None else ActiveOut(**item.active._asdict()),
            draft=None if item.draft is None else DraftOut(**item.draft._asdict()),
        )
        for item in found.items
    ]
    return PageOut(items=items, total=found.total)


async def catalog_of() -> CatalogOut:
    async with changes.fresh_session() as session:
        found = await view.active_view(session)
    return CatalogOut(
        revision=None if found.revision is None else found.revision.number,
        checks=[CheckOut(code=row.code, block=row.block, name=row.name) for row in found.rows],
        metrics=[MetricOut(**metric._asdict()) for metric in catalogs.METRICS],
        answers=[AnswerOut(**answer._asdict()) for answer in catalogs.ANSWERS],
    )


async def card_of(set_id: int) -> SetOut:
    try:
        async with changes.fresh_session() as session:
            found = await listing.card(session, set_id)
    except service.SetRefusedError as refused:
        raise refusal(refused) from refused
    versions = [
        VersionOut(
            version_id=version.version_id,
            number=version.number,
            status=version.status,
            saves=version.saves,
            platform_models=version.platform_models,
            codes=version.codes,
            published_at=moment(version.published_at),
            archived_at=moment(version.archived_at),
        )
        for version in found.versions
    ]
    return SetOut(
        id=found.id,
        name=found.name,
        description=found.description,
        kind=found.kind,
        versions=versions,
    )


def refusal(refused: service.SetRefusedError) -> Refusal:
    """Отказ наборов — видом договора по классу."""
    if isinstance(refused, service.StaleSetError):
        return Refusal("conflict")
    if isinstance(refused, service.SetsBusyError):
        return Refusal("busy")
    if isinstance(refused, service.NoSetError):
        return Refusal("not-found")
    texts = [NOT_LOADED] if isinstance(refused, service.SetsNotLoadedError) else refused.reasons
    return Refusal("rejected", reasons=reasons_of(texts))


Work = Callable[[AsyncSession], Awaitable[writes.Outcome]]


async def stepped(work: Work) -> OutcomeOut:
    """Шаг набора свежей сессией; отказы — по классу."""
    try:
        async with changes.fresh_session() as session:
            done = await work(session)
    except service.SetRefusedError as refused:
        raise refusal(refused) from refused
    except changes.TooManyChangesError as limit:
        headers = {"Retry-After": str(limit.retry_after)}
        raise Refusal("too-many-changes", headers=headers) from limit
    except service.CommitFailedError as failure:
        raise Refusal("unavailable") from failure
    return OutcomeOut(**done._asdict())


def hook(
    visitor: Visitor,
    action: JournalAction,
    *,
    set_id: int | None = None,
    source: int | None = None,
) -> writes.After:
    """Крючок журнала и предела шага от учётки вошедшего."""
    return changes.set_hook(visitor.actor.user_id, action, set_id=set_id, source=source)


async def create_of(body: CreateBody, visitor: Visitor) -> OutcomeOut:
    after = hook(visitor, JournalAction.set_created)
    return await stepped(
        lambda session: drafts.create_set(
            session,
            name=body.name,
            description=body.description,
            codes=body.codes,
            platform_models=body.platform_models,
            after=after,
        )
    )


async def copy_of(body: CopyBody, visitor: Visitor) -> OutcomeOut:
    after = hook(visitor, JournalAction.set_created, source=body.version_id)
    return await stepped(
        lambda session: copies.copy_set(session, body.version_id, name=body.name, after=after)
    )


async def draft_of(set_id: int, body: DraftBody, visitor: Visitor) -> OutcomeOut:
    after = hook(visitor, JournalAction.set_saved)
    return await stepped(
        lambda session: drafts.save_draft(
            session,
            set_id,
            expected=body.expected,
            codes=body.codes,
            platform_models=body.platform_models,
            after=after,
        )
    )


async def discard_of(set_id: int, body: SignBody, visitor: Visitor) -> OutcomeOut:
    after = hook(visitor, JournalAction.set_discarded, set_id=set_id)
    return await stepped(
        lambda session: drafts.discard_draft(session, set_id, expected=body.expected, after=after)
    )


async def publish_of(set_id: int, body: SignBody, visitor: Visitor) -> OutcomeOut:
    after = hook(visitor, JournalAction.set_published)
    return await stepped(
        lambda session: publication.publish(session, set_id, expected=body.expected, after=after)
    )


async def archive_of(set_id: int, body: ArchiveBody, visitor: Visitor) -> OutcomeOut:
    after = hook(visitor, JournalAction.set_archived)
    return await stepped(
        lambda session: publication.archive_set(
            session, set_id, expected_active=body.expected_active, after=after
        )
    )


async def description_of(set_id: int, body: DescriptionBody, visitor: Visitor) -> OutcomeOut:
    after = hook(visitor, JournalAction.set_described)
    return await stepped(
        lambda session: publication.set_description(
            session, set_id, description=body.description, after=after
        )
    )
