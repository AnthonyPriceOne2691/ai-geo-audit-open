"""Автор смены статуса у действий человека (Ч3.5а поверх журнала смен Ч3.9б): строку
`audit_transitions` пишет триггер базы, автора — `change_status(…, by=N)`. Без `by` пауза,
снятие, отмена и повтор легли бы в журнал сменой сервиса. Проверка сверх спеки Ч3.5а: `by` пришёл
с Ч3.9б, слитой раньше."""

from __future__ import annotations

from typing import Any

import passtools
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_actions import do, fetch, world
from test_audits_claim import T0, audit, job
from test_audits_queue_cancel import cancel

from ai_geo_audit.audits.actions import Action

password_hash = passtools.password_hash

#: Смены статуса без строки создания: аудит, «из», «в», автор — номер учётки или пусто (сервис).
CHANGES = (
    "SELECT audit_id, from_status, to_status, author_id FROM audit_transitions"
    " WHERE from_status IS NOT NULL ORDER BY id"
)
FAILED: dict[str, Any] = {"status": "failed", "job_id": job(1), "stage": "b", "started_at": T0}


@pytest.mark.parametrize(
    ("given", "who", "action", "change"),
    [
        ({}, "u", Action.PAUSE, ("queued", "paused", 1)),
        ({"status": "paused"}, "m", Action.RESUME, ("paused", "queued", 3)),
        ({}, "a", Action.CANCEL, ("queued", "cancelled", 4)),
        (FAILED, "u2", Action.RETRY, ("failed", "queued", 2)),
    ],
)
async def test_an_action_is_logged_under_the_account_that_made_it(
    committed: AsyncEngine,
    password_hash: str,
    given: dict[str, Any],
    who: str,
    action: Action,
    change: tuple[str, str, int],
) -> None:
    """Действие — одна строка журнала смен: из, в и номер учётки, что действовала."""
    number = (await world(password_hash, audit("a", **given)))["a"]
    await do(committed, who, number, action)
    assert await fetch(CHANGES) == [(number, *change)]


async def test_a_cancelled_queue_is_logged_under_the_manager(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Отмена очереди — по строке журнала смен на каждый аудит, автор у всех — Руководитель."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1, status="paused"))
    assert await cancel(committed, "m", 2, numbers["b"]) == 2
    assert await fetch(CHANGES) == [
        (numbers["a"], "queued", "cancelled", 3),
        (numbers["b"], "paused", "cancelled", 3),
    ]
