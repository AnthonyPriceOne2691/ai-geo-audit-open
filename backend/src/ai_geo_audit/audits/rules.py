"""Правила создания аудита, общие для формы (Ч3.11а) и создания по HTTP (Ч3.9в): кто ставит
параметры обхода и пары страны и языка из настройки `audit_locales`.

Право на параметры обхода — одна функция `can_crawl`: форма показывает по ней поля обхода, создание
по ней же судит «без robots.txt» и предел страниц не по умолчанию. Пары читаются в транзакции
вызывающего: форма берёт их в своём снимке вместе с наборами и ролью, создание — короткой
транзакцией до замка.
"""

from __future__ import annotations

from typing import Final, cast

from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.rights import Role
from ai_geo_audit.settings import values

#: Роли, что ставят параметры обхода (решение владельца 2026-12-11: проверка роли).
CRAWL_ROLES: Final = frozenset({Role.manager, Role.admin})


def can_crawl(role: Role) -> bool:
    """«Без robots.txt» и предел страниц не по умолчанию ставят Руководитель и Админ."""
    return role in CRAWL_ROLES


async def pairs(session: AsyncSession) -> list[list[str]] | None:
    """Пары «страна, язык» настройки в транзакции вызывающего; негодное значение — `None`, запись
    журнала без значения делает реестр настроек (A235)."""
    try:
        found = await values.current(session, "audit_locales")
    except values.SettingInvalid:
        return None
    # значение проверил реестр настроек: список пар «страна, язык»
    return cast("list[list[str]]", found.value)
