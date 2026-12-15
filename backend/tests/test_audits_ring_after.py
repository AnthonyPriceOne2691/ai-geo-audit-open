"""Звонок после фиксации действия (Ч3.5а; A1781, A1782): `after_commit(redis, outcome)` звонит
ровно один раз, когда исход говорит «звонок нужен», и ни разу — когда нет; недоступный Redis —
строка журнала сервиса без адреса и пароля, без исключения.

Исходы — настоящие действия на базе тестов (A1754, A1757, A1762, A1765 и без звонка — A1753,
A1762 у «в очереди»); звонок — в Redis тестов, счёт задач очереди договора."""

from __future__ import annotations

import logging

import passtools
import pytest
import redistools
from redis import Redis
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_actions import do, world
from test_audits_claim import T0, audit, job

from ai_geo_audit.audits.actions import Acted, Action
from ai_geo_audit.queue.contract import audit_queue
from ai_geo_audit.queue.ring import after_commit

password_hash = passtools.password_hash

RUNNING = {"status": "running", "job_id": job(1), "stage": "a", "started_at": T0}
FAILED = {"status": "failed", "job_id": job(1), "stage": "b", "started_at": T0, "reason": "R"}
NOT_SENT = "звонок не ушёл: аудит № {} ждёт следующего события"
#: Метка в настройках клиента Redis: в журнале её быть не должно (A1782).
MARK = "a1782-mark"


async def outcomes(engine: AsyncEngine, password_hash: str) -> dict[str, Acted]:
    """Исходы действий по примерам спеки: четыре со звонком, два без."""
    numbers = await world(
        password_hash,
        audit("a", **RUNNING),
        audit("b", minute=1),
        audit("c", minute=2, **RUNNING | {"job_id": job(2)}),
        audit("d", minute=3, **FAILED),
        audit("e", minute=4),
        audit("f", minute=5),
    )
    found = {"pause-running": await do(engine, "m", numbers["a"], Action.PAUSE)}
    await do(engine, "u", numbers["b"], Action.PAUSE)
    found["resume"] = await do(engine, "u2", numbers["b"], Action.RESUME)
    found["cancel-running"] = await do(engine, "m", numbers["c"], Action.CANCEL)
    found["retry"] = await do(engine, "u", numbers["d"], Action.RETRY)
    found["pause-queued"] = await do(engine, "u", numbers["e"], Action.PAUSE)
    found["cancel-queued"] = await do(engine, "m", numbers["f"], Action.CANCEL)
    return found


RINGS = {
    "pause-running": 1,
    "resume": 1,
    "cancel-running": 1,
    "retry": 1,
    "pause-queued": 0,
    "cancel-queued": 0,
}


@pytest.mark.usefixtures("redis_url")
async def test_a1781_after_commit_rings_once_when_the_outcome_needs_it(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1781: исходы A1754, A1757, A1762 («в работе»), A1765 — ровно один звонок у каждого;
    пауза и отмена ждущего — ни одного."""
    found = await outcomes(committed, password_hash)
    client = redistools.client(redistools.session_db())
    rang = {}
    for name, outcome in found.items():
        before = len(audit_queue(client).job_ids)
        after_commit(client, outcome)
        rang[name] = len(audit_queue(client).job_ids) - before
    assert rang == RINGS
    assert {name: outcome.ring for name, outcome in found.items()} == {
        name: bool(count) for name, count in RINGS.items()
    }


async def test_a1782_an_unreachable_redis_is_a_log_line_without_its_address(
    committed: AsyncEngine, password_hash: str, caplog: pytest.LogCaptureFixture
) -> None:
    """A1782: Redis недоступен — исключения нет; строка журнала сервиса «звонок не ушёл: аудит № N
    ждёт следующего события» — без адреса и пароля Redis."""
    found = await outcomes(committed, password_hash)
    dead = Redis(host="127.0.0.1", port=1, password=MARK, socket_connect_timeout=0.5)
    number = found["pause-running"].number
    with caplog.at_level(logging.INFO):
        after_commit(dead, found["pause-running"])
    lines = [r.getMessage() for r in caplog.records if "звонок" in r.getMessage()]
    assert lines == [NOT_SENT.format(number)]
    assert MARK not in caplog.text
    assert "127.0.0.1:1" not in caplog.text
