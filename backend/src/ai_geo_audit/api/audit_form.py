"""Форма создания аудита (Ч3.11): `GET /api/audit-form` под `working_user` — действующие наборы,
пары страны и языка, пределы полей и право вошедшего на параметры обхода.

Чтение и правила — ядро `audits.form`: одна транзакция REPEATABLE READ READ ONLY на новой сессии.
Наборов больше предела формы — 409 `too-many-sets`; ключ пределов не задан — исключение ядра уходит
наверх, слой входа отвечает `internal`. Негодная настройка пар — `locales: null` и ответ 200.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Security
from pydantic import BaseModel

from ai_geo_audit.api.access import Visitor, working_user
from ai_geo_audit.api.contract import Refusal
from ai_geo_audit.audits import form
from ai_geo_audit.storage.session import session_scope

router = APIRouter(prefix="/api/audit-form")
Working = Annotated[Visitor, Security(working_user)]


class FormSet(BaseModel):
    """Набор с активной версией; `version` — номер версии, пустое описание — `""`."""

    id: int
    name: str
    description: str
    version: int


class Locale(BaseModel):
    country: str
    language: str


class ListLimit(BaseModel):
    """Предел списка: сколько строк и какой длины строка."""

    most: int
    longest: int


class FormLimits(BaseModel):
    page_limits: list[int]
    page_limit: int
    priority_pages: int
    page_length: int
    queries: ListLimit
    competitors: ListLimit


class AuditForm(BaseModel):
    """Ровно четыре ключа договора."""

    sets: list[FormSet]
    locales: list[Locale] | None
    limits: FormLimits
    crawl: bool


async def filled(user_id: int) -> AuditForm:
    """Тело маршрута без декоратора — его видят порчи."""
    async with session_scope() as session:
        try:
            found = await form.read_form(session, user_id)
        except form.TooManySetsError:
            raise Refusal("too-many-sets") from None
    return AuditForm.model_validate(found)


@router.get("")
async def audit_form(visitor: Working) -> AuditForm:
    """Форма вошедшего; `no-store` ставит прослойка входа."""
    return await filled(visitor.actor.user_id)
