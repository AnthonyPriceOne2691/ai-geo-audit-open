"""Журнал смен статуса `audit_transitions` (Ч3.9б; A964, A965, случай L255) на настоящих
фиксациях: строку пишет триггер базы при любом пути записи статуса, журнал только дописывается,
откат ревизии — только на пустом журнале. № 1 по П создаёт `create_audit` (`first` тестов
статуса); учётка `m` — сырая вставка. Ожидания — под `asyncio.wait_for`: зависшая гонка краснеет,
а не вешает прогон. Тексты — литералами (L36)."""

from __future__ import annotations

import asyncio
from datetime import datetime

import asyncpg
import dbtools
import pytest
from dbtools import public_tables, version
from sqlalchemy import Connection, event, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import job, parallel, take
from test_audits_models import fetchval, insert_committed
from test_audits_status import M, first
from test_sets_models import connect, fetch

from ai_geo_audit.audits.models import Audit
from ai_geo_audit.audits.status import change_status

JOURNAL = (
    "SELECT audit_id, from_status, to_status, at, author_id FROM audit_transitions ORDER BY id"
)
APPEND_ONLY = "журнал смен статуса только дописывается — строку не правят и не удаляют"
#: Ревизия до журнала смен — явным номером: шаг `-1` снял бы ревизию, что легла выше.
BEFORE = "0015"
NOT_EMPTY = "журнал смен статуса не пуст — откат стёр бы историю: схему меняет ревизия вперёд"
SEQUENCE = "pg_get_serial_sequence('audit_transitions', 'id')::regclass"


async def test_a964_every_way_of_writing_the_status_leaves_its_row(committed: AsyncEngine) -> None:
    """A964: создание `create_audit` — «— → в очереди», захват — «в очереди → в работе», сырой
    `UPDATE audits SET status` — «в работе → на паузе». Все три без автора.
    Время каждого перехода сверяем с `now()` соответствующей транзакции до фиксации.
    После A759 `created_at` отражает момент вставки аудита.
    """
    moments: list[datetime] = []

    def remember_transaction(connection: Connection) -> None:
        moments.append(connection.execute(text("SELECT now()")).scalar_one())

    event.listen(committed.sync_engine, "commit", remember_transaction)
    try:
        await first(committed)
        # Последняя фиксация first — создание аудита после подготовки набора.
        creation_at = moments[-1]
        await parallel(committed, 1)
        moments.clear()
        claimed = await take(committed, job(1))
    finally:
        event.remove(committed.sync_engine, "commit", remember_transaction)
    assert claimed.number == 1
    [claim_at] = moments
    conn = await connect()
    try:
        async with conn.transaction():
            raw_at = await conn.fetchval("SELECT now()")
            await conn.execute("UPDATE audits SET status = 'paused' WHERE id = 1")
        created, started = await conn.fetchrow("SELECT created_at, started_at FROM audits")
    finally:
        await conn.close()
    assert creation_at <= created <= claim_at < started <= raw_at
    assert await fetch(JOURNAL) == [
        (1, None, "queued", creation_at, None),
        (1, "queued", "running", claim_at, None),
        (1, "running", "paused", raw_at, None),
    ]


async def direct_insert() -> str:
    """Строка журнала на № 1 прямой вставкой при `lock_timeout` 1 с, затем откат."""
    conn = await connect()
    try:
        transaction = conn.transaction()
        await transaction.start()
        try:
            await conn.execute("SET LOCAL lock_timeout = '1s'")
            return await conn.execute(
                "INSERT INTO audit_transitions (audit_id, from_status, to_status, at)"
                " VALUES (1, 'queued', 'paused', now())"
            )
        finally:
            await transaction.rollback()
    finally:
        await conn.close()


async def pause(engine: AsyncEngine, by: int | None) -> bool | str:
    """№ 1 «в очереди → на паузе» с `by` при `lock_timeout` 1 с: записан ли, иначе код сбоя."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        await session.execute(text("SET LOCAL lock_timeout = '1s'"))
        audit = await session.get_one(Audit, 1)
        try:
            done = await change_status(session, audit, "paused", by=by)
        except DBAPIError as failure:
            return str(getattr(failure.orig, "sqlstate", failure))
        await session.commit()
        return done.written


async def test_l255_the_journal_row_takes_only_a_key_share_lock(committed: AsyncEngine) -> None:
    """Случай L255 (план, T1): строку № 1 держит другое соединение `FOR NO KEY UPDATE`, как
    `hold`, — прямая вставка строки журнала на № 1 не ждёт, смена статуса — 55P03 за 1 с. Строку
    учётки `m` держат так же — смена с `by` = `m` не ждёт: внешние ключи журнала берут
    `FOR KEY SHARE`."""
    await first(committed)
    await insert_committed(M)
    holder = await connect()
    try:
        async with holder.transaction():
            await holder.execute("SELECT 1 FROM audits WHERE id = 1 FOR NO KEY UPDATE")
            inserted = await asyncio.wait_for(direct_insert(), timeout=15)
            blocked = await asyncio.wait_for(pause(committed, None), timeout=15)
        async with holder.transaction():
            await holder.execute("SELECT 1 FROM users WHERE id = 1 FOR NO KEY UPDATE")
            written = await asyncio.wait_for(pause(committed, 1), timeout=15)
    finally:
        await holder.close()
    assert (inserted, blocked, written) == ("INSERT 0 1", "55P03", True)
    assert [row[1:3] + row[4:] for row in await fetch(JOURNAL)] == [
        (None, "queued", None),
        ("queued", "paused", 1),
    ]


async def test_the_journal_numbers_are_taken_one_at_a_time() -> None:
    """Условие порядка по `id` (decisions, ведущая 2026-12-11): кэш последовательности номеров
    журнала — 1: сессии не берут номера пачками, и порядок `id` — порядок записи."""
    found = await fetchval(f"SELECT seqcache FROM pg_sequence WHERE seqrelid = {SEQUENCE}")
    assert found == 1


@pytest.mark.parametrize(
    "query", ["UPDATE audit_transitions SET author_id = NULL", "DELETE FROM audit_transitions"]
)
async def test_a965_the_journal_is_only_appended(committed: AsyncEngine, query: str) -> None:
    """A965: правка и удаление строки журнала — отказ триггера словами; журнал прежний."""
    await first(committed)
    before = await fetch(JOURNAL)
    conn = await connect()
    try:
        with pytest.raises(asyncpg.RaiseError) as refused:
            await conn.execute(query)
    finally:
        await conn.close()
    assert (str(refused.value), await fetch(JOURNAL)) == (APPEND_ONLY, before)


async def test_a965_the_revision_goes_back_only_over_an_empty_journal(
    committed: AsyncEngine,
) -> None:
    """A965: `alembic check` — код 0; откат ревизии журнала при строках — отказ словами, голова и
    журнал прежние; уборка тестов `dbtools.truncate` проходит, журнал пуст; тогда откат проходит
    и снимает таблицу, снова `upgrade head` — код 0, таблица на месте. В `finally` база — на
    голове."""
    await first(committed)
    before = await fetch(JOURNAL)
    try:
        check = dbtools.alembic("check")
        refused = dbtools.alembic("downgrade", BEFORE)
        kept = (await version(), await fetch(JOURNAL))
        await dbtools.truncate(committed)
        emptied = await fetch(JOURNAL)
        down = dbtools.alembic("downgrade", BEFORE)
        gone = "audit_transitions" not in await public_tables()
        again = dbtools.alembic("upgrade", "head")
        back = "audit_transitions" in await public_tables()
    finally:
        await dbtools.prepare()
    assert (check.returncode, refused.returncode, NOT_EMPTY in refused.stderr) == (0, 1, True)
    assert kept == (dbtools.HEAD, before)
    assert (emptied, down.returncode, gone, again.returncode, back) == ([], 0, True, 0, True)
