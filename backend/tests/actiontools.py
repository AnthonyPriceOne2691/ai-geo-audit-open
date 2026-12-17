"""Действия с аудитом и очередью по HTTP (Ч3.5б): клиент примеров с пропусками учёток Ч1.9, засев
аудитов и чтение того, что действие оставило в базе и в очереди звонков.

Приложение — в области запуска (`entrytools.running`): клиента звонка заводит он. Аудиты — сырые
вставки с фиксацией. Ожидания — словами спеки литералом (L317)."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import authtools
import dbtools
import entrytools
import httpx
import pytest
import redistools
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_audits_list import CREATED, row
from test_audits_models import BASE, insert_committed

from ai_geo_audit.access.models import User
from ai_geo_audit.queue.contract import audit_queue

AUDITS = "/api/audits"
QUEUE_CANCEL = "/api/queue/cancel"
USER_PAUSE = "/api/queue/user-pause"
HEADER = "Idempotency-Key"
#: Четыре действия маршрутов `POST /api/audits/{id}/…`.
ACTIONS = ("pause", "resume", "cancel", "retry")
#: Ключ примеров — один и тот же, когда важен повтор.
K = str(uuid.UUID(int=1))
#: Аудит «в работе» и «остановлен сбоем» — со временем взятия и этапом, как после захвата.
RUNNING: dict[str, Any] = {"started_at": CREATED, "stage": "b"}
FAILED: dict[str, Any] = RUNNING | {"reason": "этап b: сбой RuntimeError"}

TRANSITIONS = (
    "SELECT audit_id, from_status, to_status, author_id FROM audit_transitions"
    " WHERE from_status IS NOT NULL ORDER BY id"
)
JOURNAL = (
    "SELECT author, action, subject, details::text FROM audit_log"
    " WHERE action LIKE 'audit\\_%' OR action IN ('queue_cancelled', 'user_pause_changed')"
    " ORDER BY id"
)
KEYS = "SELECT user_id, key::text, audit_id FROM request_keys ORDER BY id"
STATUSES = "SELECT id, status FROM audits ORDER BY id"


async def fetch(query: str, *args: object) -> list[tuple[Any, ...]]:
    """Строки сырым запросом в своём соединении."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return [tuple(found) for found in await conn.fetch(query, *args)]
    finally:
        await conn.close()


async def seed(*audits: tuple[str, dict[str, Any]]) -> None:
    """Набор с активной версией и аудиты — одной фиксацией."""
    await insert_committed(*BASE, *audits)


async def entries() -> list[tuple[Any, ...]]:
    """Записи журнала действий с аудитом и очередью: автор, действие, предмет, подробности."""
    return [(*found[:3], json.loads(found[3])) for found in await fetch(JOURNAL)]


async def statuses() -> dict[int, str]:
    """Статусы аудитов сейчас: номер — код."""
    return dict(await fetch(STATUSES))


def paused(number: int, by: User | None, **extra: Any) -> tuple[str, dict[str, Any]]:
    """Аудит «на паузе» от учётки `by`; без неё — колонки паузы пусты."""
    columns = {}
    if by is not None:
        columns = {"pause_reason": "person", "paused_by": by.id, "paused_role": by.role.value}
    return row(number, "paused", **columns, **extra)


def rings() -> int:
    """Задач в очереди `audits` Redis теста."""
    return len(audit_queue(redistools.client(redistools.session_db())).job_ids)


class Site:
    """Клиент примеров: учётки `u`, `m`, `a`, `n` и запросы действий их пропусками."""

    def __init__(self, app: FastAPI, http: httpx.AsyncClient, people: dict[str, User]) -> None:
        self.app, self.http, self.people = app, http, people

    def headers(self, who: str | None, key: str | None = None) -> dict[str, str]:
        head = {} if who is None else authtools.pass_of(self.people[who])
        return head if key is None else head | {HEADER: key}

    async def act(
        self, who: str | None, number: object, action: str, key: str | None = ""
    ) -> httpx.Response:
        """Действие с аудитом; ключ по умолчанию — новый, `None` — без заголовка."""
        sent = str(uuid.uuid4()) if key == "" else key
        path = f"{AUDITS}/{number}/{action}"
        return await self.http.post(path, headers=self.headers(who, sent))

    async def cancel_queue(
        self, who: str | None, body: object, key: str | None = ""
    ) -> httpx.Response:
        sent = str(uuid.uuid4()) if key == "" else key
        return await self.http.post(QUEUE_CANCEL, json=body, headers=self.headers(who, sent))

    async def switch(self, who: str | None, body: object) -> httpx.Response:
        return await self.http.put(USER_PAUSE, json=body, headers=self.headers(who))

    async def listing(self, who: str, **params: str) -> dict[str, Any]:
        found = await self.http.get(AUDITS, params=params, headers=self.headers(who))
        assert found.status_code == 200, found.text
        body: dict[str, Any] = found.json()
        return body

    async def card(self, who: str, number: int) -> dict[str, Any]:
        found = await self.http.get(f"{AUDITS}/{number}", headers=self.headers(who))
        assert found.status_code == 200, found.text
        body: dict[str, Any] = found.json()
        return body


@pytest.fixture
async def site(
    committed: AsyncEngine,
    accounts: dict[str, User],
    redis_url: str,
) -> AsyncIterator[Site]:
    """Приложение с запуском, без сторожа, и клиент; учётки — в базе теста."""
    app = authtools.app()
    async with entrytools.running(app) as http:
        await entrytools.without_watcher()
        yield Site(app, http, accounts)


def told(response: httpx.Response) -> tuple[int, str, str]:
    """Отказ: код, вид и слова."""
    body = response.json()
    return response.status_code, body["kind"], body["detail"]


def wrong(response: httpx.Response) -> list[dict[str, Any]]:
    """Ошибки 422 `invalid`: только `loc` и `type`."""
    assert (response.status_code, response.json()["kind"]) == (422, "invalid"), response.text
    errors: list[dict[str, Any]] = response.json()["errors"]
    assert all(set(error) == {"loc", "type"} for error in errors)
    return errors
