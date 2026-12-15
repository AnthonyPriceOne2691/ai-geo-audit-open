"""Наборы для маршрутов Ч2.3: список с пределом и счётом всех наборов, карточка — версии с кодами
состава и датами.

Чтение — своя транзакция только чтения `REPEATABLE READ`, как у `describe`: в начатой — отказ.
Порядок списка — «Все проверки» первым, дальше по имени без учёта регистра, при равенстве — по id;
регистр сворачивает `casefold`, как у проверки занятого имени (проба 5 шага 0 Ч2.2б, L132): свёртка
базы зависит от её локали. Поэтому имена всех наборов читаются целиком — id, имя и вид, — а версии
только для страницы. Версии карточки — как у `describe`: активная и черновик, у набора в архиве —
последняя архивная; коды — по алфавиту, у «Все проверки» — вся активная редакция и оба каталога.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Final, NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.reference.models import ReferenceCheck
from ai_geo_audit.reference.store import active_or_none
from ai_geo_audit.sets.describe import NOT_FRESH
from ai_geo_audit.sets.models import CheckSet, CheckSetItem, CheckSetVersion, SetKind, VersionStatus
from ai_geo_audit.sets.service import ANSWER_CODES, METRIC_CODES, NoSetError, SetRefusedError
from ai_geo_audit.sets.validation import NO_SET

_SNAPSHOT: Final = {"isolation_level": "REPEATABLE READ", "postgresql_readonly": True}


class Active(NamedTuple):
    version_id: int
    number: int


class Draft(NamedTuple):
    version_id: int
    number: int
    saves: int


class Item(NamedTuple):
    """Строка списка: набор, его вид и статус, активная и черновик."""

    id: int
    name: str
    kind: str
    status: str
    active: Active | None
    draft: Draft | None


class Page(NamedTuple):
    """Страница списка и число всех наборов."""

    items: list[Item]
    total: int


class CardVersion(NamedTuple):
    version_id: int
    number: int
    status: str
    saves: int
    platform_models: str
    codes: list[str]
    published_at: datetime | None
    archived_at: datetime | None


class Card(NamedTuple):
    """Карточка набора: версии по номеру."""

    id: int
    name: str
    description: str
    kind: str
    versions: tuple[CardVersion, ...]


async def page(session: AsyncSession, *, limit: int, offset: int) -> Page:
    """Страница наборов `offset`…`offset + limit` и число всех; за концом — пустая страница."""
    if session.in_transaction():
        raise SetRefusedError(NOT_FRESH)
    await session.connection(execution_options=_SNAPSHOT)
    try:
        heads = (await session.execute(select(CheckSet.id, CheckSet.name, CheckSet.kind))).all()
        ordered = sorted(
            heads, key=lambda h: (h.kind != SetKind.ALL_CHECKS, h.name.casefold(), h.id)
        )
        shown = ordered[offset : offset + limit]
        versions = await _open_versions(session, [head.id for head in shown])
        items = [_item(head.id, head.name, head.kind, versions.get(head.id, [])) for head in shown]
        return Page(items, len(heads))
    finally:
        await session.rollback()


async def _open_versions(
    session: AsyncSession, set_ids: Sequence[int]
) -> dict[int, list[CheckSetVersion]]:
    """Версии наборов страницы по набору: все статусы — статус набора судит и архив."""
    query = select(CheckSetVersion).where(CheckSetVersion.set_id.in_(set_ids))
    found: dict[int, list[CheckSetVersion]] = {}
    for version in (await session.scalars(query.order_by(CheckSetVersion.number))).all():
        found.setdefault(version.set_id, []).append(version)
    return found


def _item(set_id: int, name: str, kind: SetKind, versions: list[CheckSetVersion]) -> Item:
    active = next((v for v in versions if v.status == VersionStatus.ACTIVE), None)
    draft = next((v for v in versions if v.status == VersionStatus.DRAFT), None)
    archived = any(v.status == VersionStatus.ARCHIVED for v in versions)
    status = "active" if active else "archived" if archived else "draft"
    return Item(
        set_id,
        name,
        kind.value,
        status,
        Active(active.id, active.number) if active else None,
        Draft(draft.id, draft.number, draft.saves) if draft else None,
    )


async def card(session: AsyncSession, set_id: int) -> Card:
    """Карточка набора одним снимком; нет набора — `NoSetError`, начатая транзакция — отказ."""
    if session.in_transaction():
        raise SetRefusedError(NOT_FRESH)
    await session.connection(execution_options=_SNAPSHOT)
    try:
        return await _card(session, set_id)
    finally:
        await session.rollback()


async def _card(session: AsyncSession, set_id: int) -> Card:
    owner = await session.get(CheckSet, set_id, populate_existing=True)
    if owner is None:
        raise NoSetError(NO_SET.format(set_id))
    query = select(CheckSetVersion).where(CheckSetVersion.set_id == set_id)
    query = query.execution_options(populate_existing=True).order_by(CheckSetVersion.number)
    versions = (await session.scalars(query)).all()
    open_ = [v for v in versions if v.status != VersionStatus.ARCHIVED]
    archived = [v for v in versions if v.status == VersionStatus.ARCHIVED]
    shown = open_ or archived[-1:]
    builtin = await _builtin_codes(session) if owner.kind == SetKind.ALL_CHECKS else None
    views = []
    for version in shown:
        codes = builtin if builtin is not None else await _codes(session, version.id)
        views.append(
            CardVersion(
                version.id,
                version.number,
                version.status.value,
                version.saves,
                version.platform_models.value,
                codes,
                version.published_at,
                version.archived_at,
            )
        )
    return Card(owner.id, owner.name, owner.description, owner.kind.value, tuple(views))


async def _builtin_codes(session: AsyncSession) -> list[str]:
    """Коды «Все проверки»: вся активная редакция и оба каталога, по алфавиту; без справочника —
    только каталоги."""
    revision = await active_or_none(session)
    checks: list[str] = []
    if revision is not None:
        rows = select(ReferenceCheck.code).where(ReferenceCheck.revision_id == revision.id)
        checks = list((await session.scalars(rows)).all())
    return sorted([*checks, *METRIC_CODES, *ANSWER_CODES])


async def _codes(session: AsyncSession, version_id: int) -> list[str]:
    """Коды состава версии всех видов, по алфавиту."""
    query = select(CheckSetItem.code).where(CheckSetItem.version_id == version_id)
    return sorted((await session.scalars(query)).all())
