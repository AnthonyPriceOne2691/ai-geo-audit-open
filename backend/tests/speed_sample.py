"""Аудит, шаги и строки замеров для тестов Ч4.8б: аудит «в работе» с номером захвата — сырой
вставкой с фиксацией, чтение — отдельным соединением: видно только зафиксированное."""

from __future__ import annotations

from typing import Any

import asyncpg
import dbtools
from test_audits_claim import job
from test_audits_models import AUDIT, BASE, insert_committed

#: Номер захвата аудита тестов и чужой номер.
JOB, OTHER_JOB = job(1), job(2)
DOMAIN = "site.example"
ROWS = (
    "SELECT path, strategy, outcome, kind, reason, key_source FROM audit_speed"
    " WHERE audit_id = $1 ORDER BY id"
)
STEPS = (
    "SELECT target, attempt, status, coalesce(error, '') AS error FROM audit_steps"
    " WHERE audit_id = $1 AND kind = 'speed' ORDER BY id"
)


async def fetch(query: str, *args: object) -> list[tuple[Any, ...]]:
    """Зафиксированные строки запроса."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return [tuple(row) for row in await conn.fetch(query, *args)]
    finally:
        await conn.close()


async def execute(query: str, *args: object) -> None:
    """Сырая команда своей фиксацией."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await conn.execute(query, *args)
    finally:
        await conn.close()


async def started(number: int = 10, domain: str = DOMAIN, **changes: Any) -> int:
    """Аудит «в работе» с номером захвата `JOB` и этим номером; набор и редакция — раз на тест."""
    base = BASE if not await fetch("SELECT 1 FROM check_sets WHERE id = 10") else ()
    row = AUDIT | {"id": number, "domain": domain, "status": "running", "job_id": JOB} | changes
    await insert_committed(*base, ("audits", row))
    return number


async def rows(audit_id: int) -> list[tuple[Any, ...]]:
    """Строки замеров аудита по порядку записи."""
    return await fetch(ROWS, audit_id)


async def steps(audit_id: int) -> list[tuple[Any, ...]]:
    """Попытки замеров аудита по порядку взятия."""
    return await fetch(STEPS, audit_id)
