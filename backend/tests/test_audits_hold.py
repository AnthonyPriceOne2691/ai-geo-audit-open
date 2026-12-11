"""Сверка номера задачи при записи пачки (Ч3.3а; A524): строка аудита `FOR NO KEY UPDATE` с
перечитыванием в транзакции вызывающего, исход значением `Held`. Номер задачи — строка по образцу
`ring-…`: rq и воркера здесь нет. Аудиты ставят сырые вставки с фиксацией, как в тестах захвата;
второе соединение — своя сессия или asyncpg. Каждое ожидание — под `asyncio.wait_for`: зависшая
гонка краснеет, а не вешает прогон."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import dbtools
import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import T0, audit, job, state
from test_audits_models import BASE, insert_committed

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.hold import Held, hold
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.status import change_status

BAD_AUDIT = "номер аудита не целое число"
BAD_JOB = "номер задачи не по образцу: ring- и 32 знака 0–9, a–f"


async def running(**extra: Any) -> int:
    """Аудит «a» «в работе» с номером задачи J (`job(1)`), этапом и временем первого захвата; его
    номер в базе."""
    columns = {"status": "running", "job_id": job(1), "started_at": T0, "stage": "a"} | extra
    await insert_committed(*BASE, audit("a", **columns))
    return (await state())["a"][0]


async def test_a524_1_a_pause_waits_for_the_batch_of_the_holding_job(
    committed: AsyncEngine,
) -> None:
    """A524 (1): аудит «в работе» с номером J; `hold(J)` — держит; во втором соединении «в работе →
    на паузе» ждёт фиксации пачки, затем аудит «на паузе»."""
    number = await running()
    async with (
        AsyncSession(committed, expire_on_commit=False) as batch,
        AsyncSession(committed, expire_on_commit=False) as other,
    ):
        held = await hold(batch, number, job(1))
        target = await other.get_one(Audit, number)
        pausing = asyncio.create_task(change_status(other, target, AuditStatus.PAUSED))
        waiters = await dbtools.row_waiters()
        before = (pausing.done(), (await state())["a"][1])
        await batch.commit()
        paused = await asyncio.wait_for(pausing, timeout=15)
        await other.commit()
    after = (await state())["a"][1]
    assert (held, waiters, before) == (
        Held(True, f"аудит № {number} держит эта задача"),
        1,
        (False, "running"),
    )
    assert (paused.written, after) == (True, "paused")


async def test_a524_2_another_job_holds_nothing_and_writes_nothing(committed: AsyncEngine) -> None:
    """A524 (2): аудит «в работе» с номером J; `hold(K)` — «аудит № … держит другая задача», без
    записи: аудит — как был."""
    number = await running()
    before = await state()
    async with AsyncSession(committed, expire_on_commit=False) as batch:
        held = await hold(batch, number, job(2))
        await batch.commit()
    assert (held, await state()) == (Held(False, f"аудит № {number} держит другая задача"), before)


async def test_a524_3_the_row_is_read_again_under_the_lock(committed: AsyncEngine) -> None:
    """A524 (3): объект аудита прочитан этой сессией «в работе»; во втором соединении «в работе →
    на паузе», фиксация; `hold(J)` этой сессией — «аудит № … сейчас «на паузе»»: строка перечитана
    под замком, а не взята из карты сессии."""
    number = await running()
    async with AsyncSession(committed, expire_on_commit=False) as batch:
        seen = await batch.get_one(Audit, number)
        was = seen.status
        async with AsyncSession(committed, expire_on_commit=False) as other:
            await change_status(other, await other.get_one(Audit, number), AuditStatus.PAUSED)
            await other.commit()
        held = await hold(batch, number, job(1))
        now = seen.status
    assert (was, held, now) == (
        "running",
        Held(False, f"аудит № {number} сейчас «на паузе»"),
        "paused",
    )


UNFIT: dict[str, tuple[object, object, str]] = {
    "audit-text": ("1", job(1), BAD_AUDIT),
    "audit-float": (1.0, job(1), BAD_AUDIT),
    "audit-bool": (True, job(1), BAD_AUDIT),
    "audit-none": (None, job(1), BAD_AUDIT),
    "job-dash-1": (1, "job-1", BAD_JOB),
    "job-upper": (1, "ring-" + "AB" * 16, BAD_JOB),
    "job-31": (1, job(1)[:-1], BAD_JOB),
    "job-none": (1, None, BAD_JOB),
}


@pytest.mark.parametrize(("audit_id", "job_id", "words"), list(UNFIT.values()), ids=list(UNFIT))
async def test_a524_4_an_unfit_audit_or_job_is_refused_before_the_base(
    committed: AsyncEngine, audit_id: object, job_id: object, words: str
) -> None:
    """A524 (4): номер аудита не `int` (и `bool` — не он), номер задачи не по образцу — отказ
    словами, запросов к базе ни одного; сессия — без объекта аудита в карте (L353)."""
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    event.listen(committed.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(committed) as session:
            with pytest.raises(AuditRefusedError) as refused:
                await hold(session, audit_id, job_id)
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", listener)
    assert (str(refused.value), sent) == (words, [])


@contextlib.asynccontextmanager
async def referring_table() -> AsyncIterator[str]:
    """Таблица пробы со ссылкой на аудит: вставка в неё берёт `FOR KEY SHARE` строки аудита, как
    вставка шага. На выходе снята — иначе `TRUNCATE audits` фикстуры откажет."""
    name = f"{dbtools.PROBE_SCHEMA}.audit_ref"
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await conn.execute(
            f"CREATE TABLE {name} (audit_id bigint NOT NULL REFERENCES public.audits)"
        )
        try:
            yield name
        finally:
            await conn.execute(f"DROP TABLE {name}")
    finally:
        await conn.close()


async def test_a524_5_an_insert_referring_to_the_audit_does_not_wait_for_the_batch(
    committed: AsyncEngine,
) -> None:
    """A524 (5): `hold(J)` держит; во втором соединении — вставка строки со ссылкой на аудит
    проходит, не дожидаясь фиксации пачки. Предел ожидания замка второго соединения — 2 с: под
    `FOR UPDATE` вставка ждала бы пачку и кончилась бы 55P03."""
    number = await running()
    async with referring_table() as table, AsyncSession(committed, expire_on_commit=False) as batch:
        held = await hold(batch, number, job(1))
        conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
        try:
            await conn.execute("SET lock_timeout = '2s'")
            insert = conn.execute(f"INSERT INTO {table} VALUES ($1)", number)
            inserted = await asyncio.wait_for(insert, timeout=15)
        finally:
            await conn.close()
        await batch.commit()
    assert (held.holds, inserted) == (True, "INSERT 0 1")


# --- Сверх строки примера (без номера): решения T3 — аудита нет; не «в работе» при другом номере.


async def test_hold_of_a_missing_audit_holds_nothing(committed: AsyncEngine) -> None:
    """Без номера примера (decisions, «T3»): аудита с таким номером нет, другой есть — исход без
    записи «аудита № … нет», а не исключение: задача кончается без записи, как при паузе."""
    number = await running()
    async with AsyncSession(committed, expire_on_commit=False) as batch:
        held = await hold(batch, number + 1, job(1))
    assert held == Held(False, f"аудита № {number + 1} нет")


async def test_hold_of_an_audit_not_running_names_its_status_whatever_the_job(
    committed: AsyncEngine,
) -> None:
    """Без номера примера (decisions, «T3»): аудит «на паузе» с номером J; `hold(K)` — «аудит № …
    сейчас «на паузе»», а не «держит другая задача»: задача держит аудит только «в работе»."""
    number = await running(status="paused")
    async with AsyncSession(committed, expire_on_commit=False) as batch:
        held = await hold(batch, number, job(2))
    assert held == Held(False, f"аудит № {number} сейчас «на паузе»")


# --- Сверх строки примера (без номера): T4а — номер аудита за краями `bigint`.


@pytest.mark.parametrize("audit_id", [2**63, -(2**63) - 1], ids=["above", "below"])
async def test_hold_of_a_number_outside_bigint_is_refused_before_the_base(
    committed: AsyncEngine, audit_id: int
) -> None:
    """Без номера примера (decisions, «T4а»): номер аудита за краями `bigint` — отказ словами до
    запроса, как у не-`int`, а не ошибка драйвера после запроса (чтение второй T1–T3, находка 2)."""
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    event.listen(committed.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(committed) as session:
            with pytest.raises(AuditRefusedError) as refused:
                await hold(session, audit_id, job(1))
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", listener)
    assert (str(refused.value), sent) == (BAD_AUDIT, [])


async def test_hold_of_a_bigint_edge_says_there_is_no_such_audit(committed: AsyncEngine) -> None:
    """Без номера примера (decisions, «T4а»): края `bigint` — годные номера: `2**63 - 1` и
    `-(2**63)` при одном аудите в базе — «аудита № … нет», без исключения."""
    await running()
    edges = (2**63 - 1, -(2**63))
    async with AsyncSession(committed, expire_on_commit=False) as batch:
        held = [await hold(batch, edge, job(1)) for edge in edges]
    assert held == [Held(False, f"аудита № {edge} нет") for edge in edges]
