"""Запуск аудита по HTTP (Ч3.9в1): повтор, все причины отказа разом и создание.

Порядок: ключ запроса — первым, чтобы повтор после обрыва ответил созданным аудитом, даже если
набор или настройка с тех пор изменились; затем поля, параметры обхода по роли и набор — причины
одним отказом `LaunchRefusedError`; затем `create_audit`, который под замком судит заново. Проверки
полей — функции `params`, по одной: `check_params` остановилась бы на первой. Чтения до создания —
одной короткой транзакцией, её закрывает `launch`. Поля судятся после неё и в потоке: тело до 1 МБ
считается секунды, и ни цикл событий, ни соединение с базой их не ждут.

Ключ настроек не задан — сбой сервиса: `AuditUnsetError` уходит наверх, а не в причины человеку.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from functools import partial
from typing import Final, NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.rights import Role
from ai_geo_audit.audits import create, params, rules
from ai_geo_audit.audits.create import Created
from ai_geo_audit.audits.domain import AuditRefusedError, normalize_domain
from ai_geo_audit.audits.request_keys import KeyTakenError, Launch
from ai_geo_audit.sets.models import CheckSet, CheckSetVersion, VersionStatus

SET: Final = "set_id"
NO_SET: Final = "набора № {} нет — перечитайте наборы и выберите набор снова"
NOT_ACTIVE: Final = "набор «{}» сейчас не действует — выберите другой набор"
NO_ROBOTS: Final = "Отключать robots.txt могут только Руководитель и Админ"
NO_LIMIT: Final = "Предел страниц не по умолчанию ставят только Руководитель и Админ"


class Reason(NamedTuple):
    """Причина отказа: поле ввода (`None` — не поле) и слова."""

    field: str | None
    text: str


class LaunchRefusedError(Exception):
    """Аудит не создан: причины по порядку полей ввода, затем без поля, затем набор."""

    def __init__(self, reasons: list[Reason]) -> None:
        super().__init__("; ".join(reason.text for reason in reasons))
        self.reasons = reasons


async def launch(
    session: AsyncSession, raw: Mapping[str, object], set_id: int, role: Role, request: Launch
) -> Created:
    """Исход создания или свой повтор; отказ ввода — `LaunchRefusedError`, ключ другого запроса —
    `KeyTakenError`, замок занят — `AuditBusyError`. Сессия — без транзакции до и после."""
    try:
        before = await create.replayed(session, request)
        if before is not None:
            return before
        pairs = await rules.pairs(session)
        version_id, refusal = await _active_version(session, set_id)
    finally:
        await session.rollback()
    reasons = await asyncio.to_thread(field_reasons, raw, create._limits(), role, pairs)
    if refusal is not None:
        reasons.append(Reason(SET, refusal))
    if reasons:
        raise LaunchRefusedError(reasons)
    try:
        return await create.create_audit(session, raw, set_version_id=version_id, launch=request)
    except (create.AuditBusyError, create.AuditUnsetError, KeyTakenError):
        raise
    except AuditRefusedError as refused:
        field = SET if isinstance(refused, create.AuditSetError) else None
        lines = str(refused).split("\n")
        raise LaunchRefusedError([Reason(field, line) for line in lines]) from None


def field_reasons(
    raw: Mapping[str, object], limits: params.Limits, role: Role, pairs: list[list[str]] | None
) -> list[Reason]:
    """Причины всех негодных полей по порядку `KEYS`, у поля — одна; затем — причина списка стран и
    языков без поля: его поправит Админ, а не тот, кто создаёт."""
    found: dict[str, str] = {}

    def value[T](field: str, check: Callable[[], T]) -> T | None:
        try:
            return check()
        except AuditRefusedError as refused:
            found[field] = str(refused)
            return None

    domain = value("domain", partial(normalize_domain, raw.get("domain")))
    canon = None if domain is None else domain.canon
    value("priority_pages", partial(params.pages, raw.get("priority_pages", []), canon, limits))
    queries = (raw.get("queries", []), params.QUERIES, str, params.QUERIES_MOST)
    value("queries", partial(params.texts, *queries))
    rivals = (raw.get("competitors", []), params.COMPETITORS, str.casefold, limits.competitors_max)
    value("competitors", partial(params.texts, *rivals))
    language = value("language", partial(params.code, raw.get("language"), params.LANGUAGE))
    country = value("country", partial(params.code, raw.get("country"), params.COUNTRY))
    value("mode", partial(params.mode, raw.get("mode")))
    standard = limits.page_limit_default
    pages = value("page_limit", partial(params.limit, raw.get("page_limit", standard), limits))
    bare = value("ignore_robots", partial(params.flag, raw.get("ignore_robots", False)))
    sitemap, video = raw.get("sc_sitemap_submitted"), raw.get("sc_video_indexed")
    value("sc_sitemap_submitted", partial(params.mark, sitemap, params.SITEMAP))
    value("sc_video_indexed", partial(params.mark, video, params.VIDEO))
    value("logs_ai_bots", partial(params.bots, raw.get("logs_ai_bots")))
    if not rules.can_crawl(role):
        if pages not in (None, standard):
            found["page_limit"] = NO_LIMIT
        if bare:
            found["ignore_robots"] = NO_ROBOTS
    if pairs:
        found |= _pair_reason(language, country, pairs)
    reasons = [Reason(field, found[field]) for field in params.KEYS if field in found]
    if not pairs:
        reasons.append(Reason(None, create.BAD_LOCALES if pairs is None else params.NO_LOCALES))
    return reasons


def _pair_reason(
    language: str | None, country: str | None, pairs: list[list[str]]
) -> dict[str, str]:
    """Пара против списка настройки — словами `check_locale`. Страна судится и без годного языка,
    язык — только при годной стране из списка: иначе сказать о нём нечего."""
    if country is None:
        return {}
    languages = [pair[1] for pair in pairs if pair[0] == country.upper()]
    if not languages:
        return {"country": params.NO_COUNTRY}
    if language is None or language.lower() in languages:
        return {}
    return {"language": params.NO_LANGUAGE}


async def _active_version(session: AsyncSession, set_id: int) -> tuple[int | None, str | None]:
    """Активная версия набора `set_id` или слова отказа."""
    active = (CheckSetVersion.set_id == CheckSet.id) & (
        CheckSetVersion.status == VersionStatus.ACTIVE
    )
    query = (
        select(CheckSet.name, CheckSetVersion.id)
        .outerjoin(CheckSetVersion, active)
        .where(CheckSet.id == set_id)
    )
    found = (await session.execute(query)).one_or_none()
    if found is None:
        return None, NO_SET.format(set_id)
    name, version_id = found
    return version_id, NOT_ACTIVE.format(name) if version_id is None else None
