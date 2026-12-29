"""Чтение карточки аудита (Ч3.9б; Р7) одной короткой транзакцией REPEATABLE READ READ ONLY, как
список (`SNAPSHOT`): строка аудита с набором, версией, местом, временем окончания и фактом
(`timeline.attach`) и `repeat`; затем цели и сделанные по номеру — второй запрос; у идущего и
ждущего затем N и снимок очереди для даты готовности (Ч3.7) — те же, что у списка. Нет аудита —
`None` после первого запроса. Причина — словами (`reasons`). Из `listing.py` — `Item` и его сборка
`item_of` (общая со списком), `SNAPSHOT` и `REPEATABLE`; `repeat` — то же условие, что у списка:
активная версия набора аудита у «готов», «отменён» и «остановлен сбоем».
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Select, case, exists, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from ai_geo_audit.audits import forecast, reasons, timeline
from ai_geo_audit.audits.listing import REPEATABLE, SNAPSHOT, Item, item_of
from ai_geo_audit.audits.models import Audit, AuditStep, LogsAiBots, StepStatus
from ai_geo_audit.audits.ordering import places
from ai_geo_audit.audits.sitemap_summary import SitemapSummary, saved_sitemap, sitemap_summary
from ai_geo_audit.reference.models import ReferenceRevision
from ai_geo_audit.sets.models import CheckSet, CheckSetVersion, VersionStatus

#: Колонки аудита карточки сверх элемента списка — по именам договора.
OWN = (
    Audit.page_limit,
    Audit.queries,
    Audit.competitors,
    Audit.priority_pages,
    Audit.ignore_robots,
    Audit.sc_sitemap_submitted,
    Audit.sc_video_indexed,
    Audit.logs_ai_bots,
    Audit.started_at,
    Audit.reason,
)


@dataclass(frozen=True, slots=True)
class Card:
    """Элемент списка и поля карточки; `reason` — уже словами."""

    item: Item
    set_id: int
    set_name: str
    version: int
    edition: int
    page_limit: int
    queries: list[str]
    competitors: list[str]
    priority_pages: list[str]
    ignore_robots: bool
    sc_sitemap_submitted: bool | None
    sc_video_indexed: bool | None
    logs_ai_bots: LogsAiBots | None
    started_at: datetime | None
    reason: str | None
    sitemap: SitemapSummary | None = None


def _row(number: int) -> Select[Any]:
    """Запрос строки аудита с набором, версией, местом, окончанием, фактом и `repeat`."""
    own, other = aliased(CheckSetVersion), aliased(CheckSetVersion)
    active = exists().where(other.set_id == own.set_id, other.status == VersionStatus.ACTIVE)
    repeat = case((Audit.status.in_(REPEATABLE), active), else_=False).label("repeat")
    place = places()
    columns = (Audit.domain, Audit.language, Audit.country, Audit.mode, Audit.status, Audit.stage)
    query, finished_at, fact = timeline.attach(select(Audit.id).where(Audit.id == number))
    return (
        query.add_columns(*columns, Audit.created_at, finished_at, fact, repeat, *OWN)
        .add_columns(Audit.forecast_seconds)
        .add_columns(place.c.place, CheckSet.id.label("set_id"), CheckSet.name.label("set_name"))
        .add_columns(own.number.label("version"), ReferenceRevision.number.label("edition"))
        .join(own, own.id == Audit.check_set_version_id)
        .join(CheckSet, CheckSet.id == own.set_id)
        .join(ReferenceRevision, ReferenceRevision.id == Audit.reference_revision_id)
        .outerjoin(place, place.c.id == Audit.id)
    )


async def read_card(session: AsyncSession, number: int) -> Card | None:
    """Карточка аудита `number` или `None`. До и после чтения транзакции нет."""
    async with card_snapshot(session, number) as found:
        return found


@asynccontextmanager
async def card_snapshot(session: AsyncSession, number: int) -> AsyncIterator[Card | None]:
    """Держит снимок открытым для чтения итогов в той же сессии, в том числе при POST."""
    await session.connection(execution_options=SNAPSHOT)
    try:
        r = (await session.execute(_row(number))).one_or_none()
        if r is None:
            yield None
            return
        pair = tuple_(AuditStep.kind, AuditStep.target)
        done = func.count(pair.distinct()).filter(AuditStep.status == StepStatus.DONE)
        counting = select(func.count(pair.distinct()), done).where(AuditStep.audit_id == number)
        query = counting.add_columns(saved_sitemap(number))
        targets, made, saved = (await session.execute(query)).one()
        dates = {}
        if r.status in forecast.DATED:
            dates = await forecast.dates(session, await forecast.current_parallel(session))
        item = item_of(r, made, targets, dates)
        own = {column.key: getattr(r, column.key) for column in OWN}
        own["reason"] = reasons.in_words(r.status, r.reason)
        own["sitemap"] = await sitemap_summary(session, number, saved)
        yield Card(item, r.set_id, r.set_name, r.version, r.edition, **own)
    finally:
        await session.rollback()
