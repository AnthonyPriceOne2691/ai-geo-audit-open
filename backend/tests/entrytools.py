"""Вход и смена пароля по HTTP (Ч1.9б): приложение примеров с запуском и остановкой, клиент с
адресом соединения, ключи окон в Redis теста и строка учётки.

Учётки `a`, `m`, `u`, `n`, их пропуска и приложение — `authtools`; записи журнала —
`test_api_session.entries`; исходящие и шпионы сверки — `test_login`. Клиента Redis входа заводит
запуск приложения: тесты входят в область `lifespan`, иначе маршрута без клиента нет (L150).
Ожидания — словами спеки литералом (L317).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import api_probes as probes
import asyncpg
import authtools
import dbtools
import httpx
import redistools
from fastapi import FastAPI

LOGIN = "/api/auth/login"
PASSWORD = "/api/auth/password"
ME = "/api/auth/me"
#: Ключи окон входа и смены — префикс ядра Ч1.8б.
KEYS = "ai-geo-audit:login:*"


@asynccontextmanager
async def running(
    app: FastAPI | None = None, address: str = authtools.AD1
) -> AsyncIterator[httpx.AsyncClient]:
    """Приложение примеров в области `lifespan` и ASGI-клиент с адресом соединения `address`."""
    built = app or authtools.app()
    async with built.router.lifespan_context(built), probes.client(built, (address, 40000)) as http:
        yield http


async def sign_in(http: httpx.AsyncClient, email: str, password: str) -> httpx.Response:
    """`POST /api/auth/login` телом JSON."""
    return await http.post(LOGIN, json={"email": email, "password": password})


async def change(
    http: httpx.AsyncClient, token: dict[str, str], current: str, new: str
) -> httpx.Response:
    """`POST /api/auth/password` телом JSON с пропуском `token`."""
    return await http.post(PASSWORD, json={"current": current, "new": new}, headers=token)


def keys() -> list[str]:
    """Ключи окон входа и смены в Redis теста сейчас."""
    found = redistools.client(redistools.session_db()).keys(KEYS)
    return sorted(k.decode() if isinstance(k, bytes) else str(k) for k in found)


async def row(user_id: int) -> dict[str, Any]:
    """Строка учётки сейчас: хеш, неудачи подряд, счётчик сеансов, признак и срок разового."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        found = await conn.fetchrow(
            "SELECT password_hash, failed_in_row, session_epoch, must_change_password,"
            " otp_expires_at FROM users WHERE id = $1",
            user_id,
        )
    finally:
        await conn.close()
    assert found is not None
    return dict(found)
