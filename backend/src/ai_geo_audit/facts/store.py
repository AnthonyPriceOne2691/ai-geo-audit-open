"""Запись и чтение фактов страниц (Ч5.2а2) — в транзакции вызывающего, без своих фиксаций и
откатов (как запись страниц Ч4.4).

`write_facts` пишет строку вида нынешней версии набора: прежняя строка той же или более старой
версии заменяется, более новой — остаётся. Вход, который база не примет, — отказ словами до запроса
к базе; аудита нет — отказ после чтения, транзакция вызывающего жива. `read_facts` — поток пар
«путь — факты» нынешней версии по порядку путей в байтах, все или по списку путей; строка сбоя —
«путь — ничего».
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator, Collection
from typing import Any, Final, cast

from sqlalchemy import Table, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit
from ai_geo_audit.audits.page_store import PATH
from ai_geo_audit.audits.steps import AUDIT_NUMBER, NO_AUDIT, checked_number, is_clean
from ai_geo_audit.facts.models import FactsView, PageFacts
from ai_geo_audit.facts.page import FACTS_VERSION

VIEW: Final = "вид фактов — raw или rendered"
ONE_OF: Final = "нужно ровно одно: факты или причина сбоя"
UNFIT: Final = (
    "факты — словарь, что ложится в jsonb: без NUL, одиночных суррогатов, NaN и бесконечностей"
)
FAILURE: Final = "причина сбоя — строка от 1 до 1000 знаков без знака NUL"
FAILURE_MAX: Final = 1000
#: Порядок путей — по байтам UTF-8, как `sorted` строк Python, при любой сортировке базы.
_BYTE_ORDER: Final = "C"
#: NUL в тексте JSON — `\u0000` после чётного числа обратных черт: `jsonb` его не примет.
_NUL: Final = re.compile(r"(?<!\\)(?:\\\\)*\\u0000")
_ROWS: Final = cast(Table, PageFacts.__table__)
_NEW: Final = insert(_ROWS)
#: Запрос один и без значений, они идут доводом: кеш запросов SQLAlchemy держит первый запрос вместе
#: с его значениями, и факты первой страницы жили бы столько же, сколько движок.
_REPLACE: Final = _NEW.on_conflict_do_update(
    index_elements=["audit_id", "path", "view"],
    set_={
        "version": _NEW.excluded.version,
        "facts": _NEW.excluded.facts,
        "failure": _NEW.excluded.failure,
        "written_at": _NEW.excluded.written_at,
    },
    where=_ROWS.c.version <= _NEW.excluded.version,
).returning(_ROWS.c.id)


async def write_facts(
    session: AsyncSession,
    audit_id: object,
    path: object,
    facts: object,
    *,
    view: object,
    failure: object = None,
) -> bool:
    """Строка вида нынешней версии: записана или заменила прежнюю — да; строка более новой
    версии осталась — нет. Ровно одно из двух: факты-словарь или причина сбоя словами."""
    values = _checked(audit_id, path, facts, view, failure)
    audit = values["audit_id"]
    if (await session.execute(select(Audit.id).where(Audit.id == audit))).first() is None:
        raise AuditRefusedError(NO_AUDIT.format(audit))
    return (await session.execute(_REPLACE, values)).first() is not None


async def read_facts(
    session: AsyncSession, audit_id: object, *, view: object, paths: Collection[str] | None = None
) -> AsyncIterator[tuple[str, dict[str, Any] | None]]:
    """Пары «путь — факты» вида нынешней версии по порядку путей; строка сбоя — «ничего»;
    `paths` — только эти пути (пачка поставщика)."""
    audit = checked_number(audit_id, AUDIT_NUMBER)
    kind = _view(view)
    query = (
        select(PageFacts.path, PageFacts.facts)
        .where(
            PageFacts.audit_id == audit,
            PageFacts.view == kind,
            PageFacts.version == FACTS_VERSION,
        )
        .order_by(PageFacts.path.collate(_BYTE_ORDER))
    )
    if paths is not None:
        query = query.where(PageFacts.path.in_(list(paths)))
    async for path, facts in await session.stream(query):
        yield path, facts


def _checked(
    audit_id: object, path: object, facts: object, view: object, failure: object
) -> dict[str, Any]:
    """Значения строки, которые база примет, — или отказ словами по порядку входа."""
    audit = checked_number(audit_id, AUDIT_NUMBER)
    if not (isinstance(path, str) and is_clean(path) and 1 <= len(path.encode()) <= 2048):
        raise AuditRefusedError(PATH)
    kind = _view(view)
    if (facts is None) == (failure is None):
        raise AuditRefusedError(ONE_OF)
    if facts is not None and not _fits_jsonb(facts):
        raise AuditRefusedError(UNFIT)
    if failure is not None and not (
        isinstance(failure, str) and is_clean(failure) and 1 <= len(failure) <= FAILURE_MAX
    ):
        raise AuditRefusedError(FAILURE)
    return {
        "audit_id": audit,
        "path": path,
        "view": kind,
        "version": FACTS_VERSION,
        "facts": facts,
        "failure": failure,
    }


def _view(view: object) -> FactsView:
    """Вид — значение `FactsView`, иначе отказ."""
    if not (isinstance(view, str) and view in FactsView):
        raise AuditRefusedError(VIEW)
    return FactsView(view)


def _fits_jsonb(facts: object) -> bool:
    """Словарь, что JSON пишет без NaN и бесконечностей, а `jsonb` принимает: без NUL и одиночных
    суррогатов в строках — ключах и значениях."""
    if not isinstance(facts, dict):
        return False
    try:
        text = json.dumps(facts, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        return False
    return is_clean(text) and _NUL.search(text) is None
