"""Маршрут `GET /api/forecast` (Ч3.7, К16): дата готовности и длительность для формы до запуска —
под `working_user`: видят все, кто создаёт аудит.

Адрес — не под `/api/audits`: там за косой чертой — номер карточки. Схема параметров — класс на
уровне модуля (L43) с `extra="forbid"`; предел — только из вариантов `AUDIT_PAGE_LIMITS`, как у
создания. Вариантов нет в окружении — сбой, а не 422: в бою без них не стартует сам api.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Security
from pydantic import BaseModel, field_validator
from pydantic_core import PydanticCustomError

from ai_geo_audit import config
from ai_geo_audit.api import access
from ai_geo_audit.api.audits import Moment
from ai_geo_audit.api.contract import RequestModel
from ai_geo_audit.audits.models import AuditMode
from ai_geo_audit.audits.prelaunch import read_prelaunch
from ai_geo_audit.storage.session import session_scope

router = APIRouter(prefix="/api/forecast", dependencies=[Security(access.working_user)])


class ForecastQuery(RequestModel):
    """Режим и предел страниц формы; оба обязательны."""

    mode: AuditMode
    page_limit: int

    @field_validator("page_limit")
    @classmethod
    def _from_variants(cls, value: int) -> int:
        if value not in config.need(config.audit, "page_limits"):
            raise PydanticCustomError("page_limit_not_offered", "предел страниц не из вариантов")
        return value


class FormForecast(BaseModel):
    """Ровно два ключа: дата — `null`, если N в настройках негодно."""

    ready_at: Moment | None
    forecast: int


async def foreseen(query: ForecastQuery) -> FormForecast:
    """Тело маршрута без декоратора — его видят порчи."""
    async with session_scope() as session:
        found = await read_prelaunch(session, query.mode, query.page_limit)
    return FormForecast(ready_at=found.ready_at, forecast=found.forecast)


@router.get("")
async def read_forecast(query: Annotated[ForecastQuery, Query()]) -> FormForecast:
    """Прогноз формы; `no-store` ставит прослойка входа."""
    return await foreseen(query)
