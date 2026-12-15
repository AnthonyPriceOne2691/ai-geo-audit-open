"""Отмена очереди (Ч3.5а; A1767–A1769): ждущие и на паузе до номера из подтверждения, не больше
подтверждённого числа; идущие и прочие не трогаются; одна запись журнала; права — проверкой роли.

Аудиты и учётки — сырые вставки с фиксацией, как в `test_audits_actions.py`."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import asyncpg
import dbtools
import passtools
import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_actions import ACTORS, AT, do, entries, world
from test_audits_claim import T0, audit, job, state

from ai_geo_audit.audits.actions import Action, ActionRefusedError, Refused, cancel_queue
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit

password_hash = passtools.password_hash

QUEUE_ROLE = "Отменять очередь могут только Руководитель и Админ"
#: Слова отказа о поле подтверждения — по спеке: число и номер — целые в пределах базы.
WORDS = {
    "expected": "число аудитов в подтверждении — целое от 1",
    "max_id": "наибольший номер в подтверждении — целое от 1 до 9223372036854775807",
}


async def cancel(engine: AsyncEngine, who: str, expected: object, max_id: object) -> int:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        found = await cancel_queue(session, ACTORS[who], expected=expected, max_id=max_id, at=AT)
        await session.commit()
    return found


async def refused(engine: AsyncEngine, who: str, expected: int, max_id: int) -> tuple[str, str]:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        with pytest.raises(ActionRefusedError) as caught:
            await cancel_queue(session, ACTORS[who], expected=expected, max_id=max_id, at=AT)
        await session.rollback()
    return caught.value.kind, caught.value.words


def statuses(found: dict[str, tuple[object, ...]]) -> dict[str, object]:
    return {name: row[1] for name, row in found.items()}


#: Очередь A1767: ждут «a»–«c», на паузе «d», «e»; «в работе» «f», «ждёт подтверждения» «g»,
#: «остановлен сбоем» «h»; «i» — «в очереди», создан после подтверждения (номер больше).
QUEUE = (
    audit("a"),
    audit("b", minute=1),
    audit("c", minute=2),
    audit("d", minute=3, status="paused"),
    audit("e", minute=4, status="paused"),
    audit("f", minute=5, status="running", job_id=job(1), stage="a", started_at=T0),
    audit("g", minute=6, status="review"),
    audit("h", minute=7, status="failed"),
    audit("i", minute=8),
)


async def test_a1767_cancels_waiting_and_paused_up_to_max_id(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1767: `m`, `expected` 5, `max_id` — номер «e»: отменены ровно «a»–«e»; «f»–«i» не
    тронуты; исход 5; одна запись «отмена очереди» с номерами и `max_id`; звонка нет."""
    numbers = await world(password_hash, *QUEUE)
    found = await cancel(committed, "m", 5, numbers["e"])
    after = statuses(await state())
    log = await entries()
    assert found == 5
    assert after == dict.fromkeys("abcde", "cancelled") | {
        "f": "running",
        "g": "review",
        "h": "failed",
        "i": "queued",
    }
    assert [(e[0], e[1], e[2]) for e in log] == [("user:3", "queue_cancelled", None)]
    assert json.loads(log[0][3]) == {
        "role": "manager",
        "max_id": numbers["e"],
        "numbers": [numbers[n] for n in "abcde"],
    }


async def test_a1768_more_than_expected_is_a_conflict(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1768: шесть кандидатов при `expected` 5 — `conflict`, ни один не отменён, записи нет;
    четыре при `expected` 5 — отменены четыре."""
    numbers = await world(password_hash, *QUEUE)
    before = statuses(await state())
    kind, _ = await refused(committed, "m", 5, numbers["i"])
    untouched = (statuses(await state()), await entries())
    found = await cancel(committed, "a", 5, numbers["d"])
    after = statuses(await state())
    assert (kind, untouched, found) == (Refused.CONFLICT, (before, []), 4)
    assert (after["d"], after["e"], after["i"]) == ("cancelled", "paused", "queued")


UNFIT = {
    "zero": 0,
    "negative": -1,
    "bool": True,
    "str": "5",
    "above-bigint": 2**63,
    "missing": None,
}


async def unsent(
    engine: AsyncEngine, who: str, error: type[Exception], given: dict[str, object]
) -> tuple[Any, list[str]]:
    """Отказ отмены очереди и команды, ушедшие на сервер (новая сессия, карта пуста — L353)."""
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    event.listen(engine.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(engine) as session:
            with pytest.raises(error) as caught:
                await cancel_queue(session, ACTORS[who], at=AT, **given)  # type: ignore[arg-type]
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", listener)
    return caught.value, sent


@pytest.mark.parametrize("field", ["expected", "max_id"])
@pytest.mark.parametrize("value", [None, *sorted(UNFIT)])
async def test_a1769_a_user_cannot_cancel_the_queue(
    committed: AsyncEngine, password_hash: str, field: str, value: str | None
) -> None:
    """A1769: от `u` — `permission` фразой роли и при годных, и при негодных `expected` и
    `max_id`; ни одной команды на сервер, ничего не отменено, записи нет."""
    numbers = await world(password_hash, *QUEUE)
    before = statuses(await state())
    given: dict[str, object] = {"expected": 5, "max_id": numbers["e"]}
    if value is not None:
        given[field] = UNFIT[value]
    no, sent = await unsent(committed, "u", ActionRefusedError, given)
    assert (no.kind, no.words, sent) == (Refused.PERMISSION, QUEUE_ROLE, [])
    assert (statuses(await state()), await entries()) == (before, [])


@pytest.mark.parametrize("field", ["expected", "max_id"])
@pytest.mark.parametrize("value", sorted(UNFIT))
async def test_a1769_unfit_values_from_a_manager_are_refused_before_the_database(
    committed: AsyncEngine, password_hash: str, field: str, value: str
) -> None:
    """A1769: от `m` — `expected` и `max_id` `0`, `-1`, `True`, `"5"`, `2**63`, `None`: отказ
    словами о поле до базы, ни одной команды на сервер (L353, L387); ничего не отменено."""
    numbers = await world(password_hash, *QUEUE)
    before = statuses(await state())
    given: dict[str, object] = {"expected": 5, "max_id": numbers["e"]} | {field: UNFIT[value]}
    no, sent = await unsent(committed, "m", AuditRefusedError, given)
    assert (sent, statuses(await state()), await entries()) == ([], before, [])
    assert WORDS[field] == no.args[0]


async def test_an_empty_queue_cancels_nothing_and_writes_no_entry(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера: ждущих и на паузе до `max_id` нет — исход 0, записи журнала нет."""
    running = audit("a", status="running", job_id=job(1), stage="a", started_at=T0)
    numbers = await world(password_hash, running, audit("b", minute=1))
    found = await cancel(committed, "m", 5, numbers["a"])
    assert (found, statuses(await state()), await entries()) == (
        0,
        {"a": "running", "b": "queued"},
        [],
    )


async def test_the_queue_is_read_again_under_the_lock_and_listed_by_number(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера (L386): аудит «a» прочитан сессией «в очереди», затем другой поставил
    его на паузу — отменён и он: судится перечитанная строка, а не карта сессии (объект держит
    тест: ссылки карты слабые). Номера в журнале — по возрастанию, хотя правка «a» переставила его
    строку в конец таблицы."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1))
    async with AsyncSession(committed, expire_on_commit=False) as session:
        kept = await session.get_one(Audit, numbers["a"])
        before = kept.status
        await do(committed, "u", numbers["a"], Action.PAUSE)
        found = await cancel_queue(session, ACTORS["m"], expected=2, max_id=numbers["b"], at=AT)
        await session.commit()
    assert (before, found) == ("queued", 2)
    assert statuses(await state()) == {"a": "cancelled", "b": "cancelled"}
    assert json.loads((await entries())[-1][3])["numbers"] == [numbers["a"], numbers["b"]]


async def test_an_audit_claimed_while_the_cancel_waits_is_not_counted(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера (A1775 — «отменено — по базе»): строку «a» берёт в работу другое
    соединение, не фиксируя; отмена очереди ждёт строку и после фиксации отменяет только «b»:
    исход 1, в журнале — один номер."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1))
    claim = "UPDATE audits SET status = 'running', job_id = $1, stage = 'a' WHERE id = $2"
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            await conn.execute(claim, job(1), numbers["a"])
            cancelling = asyncio.create_task(cancel(committed, "m", 2, numbers["b"]))
            waiters = await dbtools.row_waiters()
        found = await asyncio.wait_for(cancelling, timeout=15)
    finally:
        await conn.close()
    assert (waiters, found) == (1, 1)
    assert statuses(await state()) == {"a": "running", "b": "cancelled"}
    assert json.loads((await entries())[0][3])["numbers"] == [numbers["b"]]
