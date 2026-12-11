"""Запрос PageSpeed Insights: свой клиент поверх транспорта защиты, проверка входа, один GET."""

from __future__ import annotations

import httpx

from ai_geo_audit.speed.psi_parse import SpeedRead

#: Адрес API PageSpeed Insights v5.
API_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"


def psi_client() -> httpx.AsyncClient:
    """Клиент PSI: транспорт защиты со сроком `PSI_SECONDS`, без перенаправлений и окружения."""
    raise NotImplementedError


async def measure(client: httpx.AsyncClient, url: str, *, key: str, strategy: str) -> SpeedRead:
    """Один замер страницы одной стратегией."""
    raise NotImplementedError
