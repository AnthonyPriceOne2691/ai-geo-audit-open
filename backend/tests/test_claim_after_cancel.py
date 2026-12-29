"""№2503, п. 1. Отмена между выбором ждущего и условной сменой его статуса.

Ч3.3а, Ч3.9. При одном месте захват перечитывает очередь под тем же замком один раз.
Второе соединение фиксирует отмену выбранной строки до UPDATE захвата.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import NO_SLOTS, NO_WAITING, audit, job, parallel, state, take, taken
from test_audits_models import BASE, insert_committed
from test_audits_status import statements
from test_sets_models import connect, fetch

from ai_geo_audit.audits.claim import Claimed
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.status import Changed, change_status
from ai_geo_audit.storage import locks

CANCEL = "UPDATE audits SET status = 'cancelled' WHERE id = $1 AND status = 'queued'"
TRAIL = (
    "SELECT audit_id, from_status, to_status FROM audit_transitions"
    " WHERE from_status IS NOT NULL ORDER BY id"
)


@pytest.mark.parametrize("cancellations", [1, 2], ids=["take-second", "both-cancelled"])
async def test_claim_after_cancel(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, cancellations: int
) -> None:
    """№2503, п. 1. Отмена срочного №1 оставляет место экономному №2 в той же команде.
    При отмене обоих место свободно, третьего чтения очереди нет.
    """
    await insert_committed(
        *BASE,
        audit("urgent", id=1, urgent=True, minute=1),
        audit("economy", id=2, minute=0),
    )
    await parallel(committed, 1)
    attempts: list[int] = []
    rival = await connect()

    async def cancel_before_change(
        session: AsyncSession, chosen: Audit, to: AuditStatus
    ) -> Changed:
        assert chosen.status is AuditStatus.QUEUED
        assert to is AuditStatus.RUNNING
        attempts.append(chosen.id)
        locked = await rival.fetchval("SELECT pg_try_advisory_xact_lock($1)", locks.AUDIT_CLAIM)
        assert locked is False
        if len(attempts) <= cancellations:
            assert await rival.execute(CANCEL, chosen.id) == "UPDATE 1"
        return await change_status(session, chosen, to)

    try:
        with monkeypatch.context() as patch, statements(committed) as sent:
            patch.setattr("ai_geo_audit.audits.claim.change_status", cancel_before_change)
            result = await asyncio.wait_for(take(committed, job(1)), timeout=15)
    finally:
        await rival.close()

    reads = [sql for sql in sent if "FROM audits" in sql and "ORDER BY" in sql]
    assert attempts == [1, 2]
    assert len(reads) == 2
    assert reads[0] == reads[1]
    assert sum("pg_advisory_xact_lock" in sql for sql in sent) == 1
    found = await state()
    assert found["urgent"] == (1, "cancelled", None, None, None)
    second = found["economy"]
    if cancellations == 1:
        assert result == taken(2, 1, 1)
        assert second[:4] == (2, "running", job(1), "a")
        assert second[4] is not None
        expected = Claimed(None, 1, 1, NO_SLOTS.format(1, 1))
        last = "running"
    else:
        words = "статус не сменён: аудит № 2 сейчас «отменён» — перечитайте аудит"
        assert result == Claimed(None, 0, 1, words)
        assert second == (2, "cancelled", None, None, None)
        expected = Claimed(None, 0, 1, NO_WAITING)
        last = "cancelled"

    assert await asyncio.wait_for(take(committed, job(2)), timeout=15) == expected
    assert await state() == found
    assert await fetch(TRAIL) == [(1, "queued", "cancelled"), (2, "queued", last)]
