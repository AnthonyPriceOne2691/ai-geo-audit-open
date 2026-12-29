"""Захват аудита задачей (Ч3.3а; A516, A517 (1), A518–A523): своя транзакция под замком
`AUDIT_CLAIM`, N из настройки `audits_parallel`, счёт «в работе», охрана номера задачи, порядок
очереди; исход значением `Claimed`. Номер задачи — строка по образцу `ring-…`: rq и воркера здесь
нет. Аудиты ставят сырые вставки с фиксацией: свои набор, версия и редакция — с id 10, домен у
каждого свой (индекс «такого же»), время создания — явно. Каждое ожидание гонки — под
`asyncio.wait_for`: зависшая гонка краснеет, а не вешает прогон."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import asyncpg
import dbtools
import params_sample
import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_listing import read
from test_audits_models import AUDIT, BASE, insert_committed, insert_rows
from test_sets_models import connect

from ai_geo_audit.audits.card import read_card
from ai_geo_audit.audits.claim import Claimed, claim
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.ordering import View
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.settings import registry, values
from ai_geo_audit.settings.values import SettingInvalid
from ai_geo_audit.storage import locks

T0 = datetime(2026, 12, 9, 9, tzinfo=UTC)
ROWS = "SELECT id, domain, status, job_id, stage, started_at FROM audits ORDER BY id"
NO_SLOTS = "слотов нет: в работе {} из {}"
NO_WAITING = "в очереди нет ждущих аудитов"
BUSY = "захват занят дольше 5 с"
#: N — умолчание аудитов одновременно первого набора условных значений (автоприменение).
N = params_sample.ONE.parallel_default


def job(n: int) -> str:
    """Номер задачи по образцу: `ring-` и 32 строчных шестнадцатеричных знака."""
    return f"ring-{n:032x}"


def taken(number: int, running: int, limit: int) -> Claimed:
    return Claimed(number, running, limit, f"взят аудит № {number}: в работе {running} из {limit}")


def audit(name: str, *, urgent: bool = False, minute: int = 0, **extra: Any) -> tuple[str, dict]:
    """Аудит со своим доменом `<name>.example.org` и временем создания `T0 + minute`; статус по
    умолчанию — «в очереди»."""
    mode = "urgent" if urgent else "economy"
    created = T0 + timedelta(minutes=minute)
    return (
        "audits",
        AUDIT | {"domain": f"{name}.example.org", "mode": mode, "created_at": created} | extra,
    )


async def state() -> dict[str, tuple[Any, ...]]:
    """Аудиты по имени: номер, статус, номер задачи, этап, время первого захвата."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        found = await conn.fetch(ROWS)
    finally:
        await conn.close()
    return {
        r["domain"].split(".")[0]: (r["id"], r["status"], r["job_id"], r["stage"], r["started_at"])
        for r in found
    }


async def take(engine: AsyncEngine, job_id: str, first: str | None = "a") -> Claimed:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        return await claim(session, job_id, first)


async def parallel(engine: AsyncEngine, limit: int) -> None:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        await values.put_setting(session, "audits_parallel", limit)
        await session.commit()


async def test_a516_slots_go_urgent_first_then_by_creation(committed: AsyncEngine) -> None:
    """A516: настройки нет (N — умолчание набора); ждут э1 (экономный, создан первым), э2, с1
    (срочный), э3, с2 (срочный, последним); пять захватов разными номерами — первые N берут аудиты
    в порядке с1, с2, э1, э2, э3: «в работе», номер задачи, время первого захвата и этап «a»
    записаны; остальные захваты — «слотов нет: в работе N из N», записи нет, остальные аудиты
    «в очереди»."""
    order = ["c1", "c2", "e1", "e2", "e3"]
    assert 1 <= N < len(order), "условие набора: хотя бы один аудит взят и хотя бы одному места нет"
    await insert_committed(
        *BASE,
        audit("e1", minute=0),
        audit("e2", minute=1),
        audit("c1", urgent=True, minute=2),
        audit("e3", minute=3),
        audit("c2", urgent=True, minute=4),
    )
    said = [await take(committed, job(n)) for n in range(1, len(order) + 1)]
    found = await state()
    took, left = order[:N], order[N:]
    full = Claimed(None, N, N, NO_SLOTS.format(N, N))
    assert said == [
        *(taken(found[name][0], k, N) for k, name in enumerate(took, 1)),
        *[full] * len(left),
    ]
    claims = {name: found[name][1:4] for name in took}
    assert claims == {name: ("running", job(k), "a") for k, name in enumerate(took, 1)}
    assert [found[name][4] is not None for name in took] == [True] * N
    queued = ("queued", None, None, None)
    assert {name: found[name][1:] for name in left} == dict.fromkeys(left, queued)


async def test_a517_a_continued_audit_goes_first_and_keeps_start_and_stage(
    committed: AsyncEngine,
) -> None:
    """A517 (1): аудит э0 был взят — время первого захвата есть, этап «b», — и вернулся «в работе →
    в очереди»; ждёт и срочный с3; захват — взят э0: время первого захвата и этап «b» прежние."""
    started = T0 - timedelta(hours=1)
    await insert_committed(
        *BASE,
        audit("e0", minute=5, started_at=started, stage="b", job_id=job(7)),
        audit("c3", urgent=True, minute=0),
    )
    said = await take(committed, job(8), "a")
    found = await state()
    assert said == taken(found["e0"][0], 1, N)
    assert (found["e0"][1:], found["c3"][1:]) == (
        ("running", job(8), "b", started),
        ("queued", None, None, None),
    )


async def test_a517_a_review_audit_returns_through_the_queue_and_goes_first(
    committed: AsyncEngine,
) -> None:
    """A517 (2): аудит э4 «ждёт подтверждения» (был взят, этап «b»); `change_status(э4, «в
    работе»)` — отказ до запроса к базе; `change_status(э4, «в очереди»)` — «статус сменён»; ждёт
    срочный с3; захват берёт э4 раньше с3, время первого захвата и этап «b» прежние."""
    started = T0 - timedelta(hours=1)
    await insert_committed(
        *BASE,
        audit("e4", minute=5, status="review", started_at=started, stage="b", job_id=job(7)),
        audit("c3", urgent=True, minute=0),
    )
    number = (await state())["e4"][0]
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    async with AsyncSession(committed, expire_on_commit=False) as session:
        e4 = await session.get_one(Audit, number)
        event.listen(committed.sync_engine, "before_cursor_execute", listener)
        try:
            with pytest.raises(AuditRefusedError) as refused:
                await change_status(session, e4, AuditStatus.RUNNING)
        finally:
            event.remove(committed.sync_engine, "before_cursor_execute", listener)
        changed = await change_status(session, e4, AuditStatus.QUEUED)
        await session.commit()
    said = await take(committed, job(8), "a")
    found = await state()
    assert (str(refused.value), sent) == (
        "переход «ждёт подтверждения» → «в работе» не разрешён: из «ждёт подтверждения» —"
        " «в очереди», «отменён»",
        [],
    )
    assert changed.words == f"статус сменён: аудит № {number} — «в очереди»"
    assert said == taken(number, 1, N)
    assert (found["e4"][1:], found["c3"][1:]) == (
        ("running", job(8), "b", started),
        ("queued", None, None, None),
    )


async def reason(number: int) -> str | None:
    """Причина остановки аудита в базе — новым соединением."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        found: str | None = await conn.fetchval("SELECT reason FROM audits WHERE id = $1", number)
        return found
    finally:
        await conn.close()


async def test_a517_a_retried_failed_audit_loses_start_and_reason_and_keeps_its_stage(
    committed: AsyncEngine,
) -> None:
    """A517 (3): аудит э5 «остановлен сбоем» — время первого захвата есть, этап «b», причина «этап
    b: сбой ValueError»; ждёт срочный с3; `change_status(э5, «в очереди»)` — время первого захвата
    и причина пусты, этап «b», и в базе, и в объекте сессии; два захвата — первый берёт с3, второй
    — э5 с этапом «b»."""
    started = T0 - timedelta(hours=1)
    failed: dict[str, Any] = {
        "status": "failed",
        "started_at": started,
        "stage": "b",
        "job_id": job(7),
    }
    await insert_committed(
        *BASE,
        audit("e5", minute=0, reason="этап b: сбой ValueError", **failed),
        audit("c3", urgent=True, minute=5),
    )
    number = (await state())["e5"][0]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        retry = await session.get_one(Audit, number)
        changed = await change_status(session, retry, AuditStatus.QUEUED)
        kept = (retry.status, retry.started_at, retry.reason, retry.stage)
        await session.commit()
    retried = ((await state())["e5"][1:], await reason(number))
    said = [await take(committed, job(n), "a") for n in (8, 9)]
    found = await state()
    assert changed.words == f"статус сменён: аудит № {number} — «в очереди»"
    assert kept == (AuditStatus.QUEUED, None, None, "b")
    assert retried == (("queued", job(7), "b", None), None)
    assert said == [taken(found["c3"][0], 1, N), taken(number, 2, N)]
    assert found["e5"][1:4] == ("running", job(9), "b")
    assert found["e5"][4] > started


async def test_a_running_audit_returned_to_the_queue_keeps_its_claim_columns(
    committed: AsyncEngine,
) -> None:
    """Страж без номера (чтение второй T1–T3): `change_status(э6, «в очереди»)` из «в работе»
    оставляет время первого захвата, этап «b» и номер задачи — и в базе, и в объекте сессии; сброс
    `RESETS` времени захвата — только у повтора упавшего. Тест продолженного аудита ставит его
    сырой вставкой: правку этой пары он не видит."""
    started = T0 - timedelta(hours=1)
    await insert_committed(
        *BASE,
        audit("e6", status="running", started_at=started, stage="b", job_id=job(7)),
    )
    number = (await state())["e6"][0]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        back = await session.get_one(Audit, number)
        changed = await change_status(session, back, AuditStatus.QUEUED)
        kept = (back.status, back.started_at, back.stage, back.job_id)
        await session.commit()
    assert changed.words == f"статус сменён: аудит № {number} — «в очереди»"
    assert kept == (AuditStatus.QUEUED, started, "b", job(7))
    assert (await state())["e6"][1:] == ("queued", job(7), "b", started)


async def race(engine: AsyncEngine, jobs: tuple[str, str]) -> list[Claimed]:
    """Два захвата на своих соединениях разом: встреча на барьере, затем `claim`."""
    barrier = asyncio.Barrier(2)

    async def one(job_id: str) -> Claimed:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await dbtools.meet(barrier)
            return await claim(session, job_id, "a")

    return list(await asyncio.wait_for(asyncio.gather(*map(one, jobs)), timeout=30))


async def test_a518_two_claims_at_once_take_one_waiting_audit_once(committed: AsyncEngine) -> None:
    """A518: два соединения; ждёт один аудит; N — умолчание; два захвата разом (барьер) —
    «в работе» один раз, номер — одной из задач; второй — «в очереди нет ждущих аудитов»."""
    await insert_committed(*BASE, audit("e1"))
    said = await race(committed, (job(1), job(2)))
    [(number, status, holder, _, _)] = (await state()).values()
    won = [job(n) for n, s in zip((1, 2), said, strict=True) if s.number is not None]
    assert (status, [holder], sorted(said, key=lambda s: s.number is None)) == (
        "running",
        won,
        [taken(number, 1, N), Claimed(None, 1, N, NO_WAITING)],
    )


async def test_a519_two_claims_at_once_respect_one_slot(committed: AsyncEngine) -> None:
    """A519: N = 1; ждут два аудита; два захвата разом — «в работе» ровно один; второй захват —
    «слотов нет: в работе 1 из 1»."""
    await insert_committed(*BASE, audit("e1"), audit("e2", minute=1))
    await parallel(committed, 1)
    said = await race(committed, (job(1), job(2)))
    found = await state()
    assert [row[1] for row in found.values()] == ["running", "queued"]
    assert sorted(said, key=lambda s: s.number is None) == [
        taken(found["e1"][0], 1, 1),
        Claimed(None, 1, 1, NO_SLOTS.format(1, 1)),
    ]


async def test_a520_a_new_limit_works_from_the_next_claim(committed: AsyncEngine) -> None:
    """A520: N = 1 — один в работе, один ждёт; захват — «слотов нет: в работе 1 из 1»; после
    `put_setting(audits_parallel, 2)` захват берёт ждущего; затем N = 1 при двух в работе — оба «в
    работе» не тронуты, захват третьего — «слотов нет: в работе 2 из 1»."""
    await insert_committed(
        *BASE, audit("r1", status="running", job_id=job(9), started_at=T0), audit("e1", minute=1)
    )
    await parallel(committed, 1)
    first = await take(committed, job(1))
    await parallel(committed, 2)
    second = await take(committed, job(2))
    await insert_committed(audit("e2", minute=2))
    await parallel(committed, 1)
    third = await take(committed, job(3))
    found = await state()
    assert (first, second, third) == (
        Claimed(None, 1, 1, NO_SLOTS.format(1, 1)),
        taken(found["e1"][0], 2, 2),
        Claimed(None, 2, 1, NO_SLOTS.format(2, 1)),
    )
    assert {name: row[1:3] for name, row in found.items()} == {
        "r1": ("running", job(9)),
        "e1": ("running", job(2)),
        "e2": ("queued", None),
    }


@contextlib.asynccontextmanager
async def holding_claim() -> AsyncIterator[None]:
    """Соединение теста держит замок `AUDIT_CLAIM` в своей транзакции; на выходе — снимает."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        lock = conn.transaction()
        await lock.start()
        await conn.execute("SELECT pg_advisory_xact_lock($1)", locks.AUDIT_CLAIM)
        try:
            yield
        finally:
            await lock.rollback()
    finally:
        await conn.close()


async def test_claim_starts_after_creation_during_four_seconds_of_waiting(
    committed: AsyncEngine,
) -> None:
    """№2503, п. 2. Пока захват ждёт, держатель замка создаёт и фиксирует аудит.
    Журнал хранит начало транзакции захвата, карточка — время фактического старта.
    """
    await insert_committed(*BASE)
    holder = await connect()
    try:
        await holder.execute("SELECT pg_advisory_lock($1)", locks.AUDIT_CLAIM)
        async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
            pending = tasks.create_task(take(committed, job(1)))
            waiting = (
                "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory'"
                " AND objid = $1 AND NOT granted"
                " AND pg_backend_pid() = ANY(pg_blocking_pids(pid))"
            )
            waiters = await asyncio.wait_for(dbtools.lock_waiters(locks.AUDIT_CLAIM), timeout=3)
            assert waiters == 1
            assert await holder.fetchval(waiting, locks.AUDIT_CLAIM) == 1
            observed = await holder.fetchval("SELECT clock_timestamp()")
            await holder.execute("SELECT pg_sleep(3)")
            async with holder.transaction():
                await insert_rows(holder, ("audits", AUDIT | {"id": 1}))
            created = await holder.fetchval("SELECT created_at FROM audits WHERE id = 1")
            await holder.execute("SELECT pg_sleep(1)")
            assert await holder.fetchval(waiting, locks.AUDIT_CLAIM) == 1
            before_release = await holder.fetchval("SELECT clock_timestamp()")
            assert await holder.fetchval("SELECT pg_advisory_unlock($1)", locks.AUDIT_CLAIM)
        assert pending.result() == taken(1, 1, N)
        after_claim = await holder.fetchval("SELECT clock_timestamp()")
        entered = await holder.fetchval(
            "SELECT at FROM audit_transitions WHERE audit_id = 1 AND to_status = 'running'"
        )
        assert entered <= observed < created < before_release
        assert before_release - observed >= timedelta(seconds=4)
    finally:
        await holder.close()

    async with AsyncSession(committed) as session:
        running = await session.get_one(Audit, 1)
        started = running.started_at
        assert running.status is AuditStatus.RUNNING
        assert started is not None
        assert created <= before_release <= started <= after_claim
        finished = (await session.execute(text("SELECT now()"))).scalar_one()
        changed = await change_status(session, running, AuditStatus.DONE)
        assert changed.written
        await session.commit()
        card = await read_card(session, 1)
    assert card is not None
    [item] = (await read(committed, View.FINISHED)).items
    assert item == card.item
    assert (item.id, item.status) == (1, AuditStatus.DONE)
    assert (item.created_at, card.started_at, item.finished_at) == (created, started, finished)
    assert item.created_at <= card.started_at <= item.finished_at
    assert item.fact == int((finished - entered).total_seconds())


async def test_claim_keeps_first_start_and_moscow_day_on_resume(committed: AsyncEngine) -> None:
    """№2503, п. 2. Соседние даты по Москве и первый старт продолженного аудита.
    В списке проверяется дата создания, в карточке — также дата первого захвата.
    """
    moscow = timezone(timedelta(hours=3))
    midnight = datetime(2026, 12, 9, 21, tzinfo=UTC)
    previous = midnight - timedelta(seconds=2)
    created = midnight + timedelta(seconds=1)
    started = midnight + timedelta(seconds=2)
    await insert_committed(
        *BASE,
        audit("previous", id=1, created_at=previous),
        audit("resume", id=2, created_at=created, started_at=started, stage="b", job_id=job(7)),
    )
    assert await take(committed, job(8)) == taken(2, 1, N)
    async with AsyncSession(committed) as session:
        card = await read_card(session, 2)
    assert card is not None
    assert (card.started_at, card.item.stage) == (started, "b")
    assert card.started_at.astimezone(moscow).date() == date(2026, 12, 10)
    resumed, earlier = (await read(committed)).items
    assert (resumed.id, resumed.created_at, earlier.id, earlier.created_at) == (
        2,
        created,
        1,
        previous,
    )
    assert resumed.created_at == card.item.created_at
    assert resumed.created_at.astimezone(moscow).date() == date(2026, 12, 10)
    assert earlier.created_at.astimezone(moscow).date() == date(2026, 12, 9)
    assert (await state())["resume"] == (2, "running", job(8), "b", started)


async def test_a521_a_held_claim_lock_waits_five_seconds_then_rolls_back(
    committed: AsyncEngine,
) -> None:
    """A521: другое соединение держит замок захвата; захват ждёт 5 с — исход «захват занят дольше
    5 с», записи нет; затем замок отпущен — захват той же сессией проходит: транзакция первого
    откачена."""
    await insert_committed(*BASE, audit("e1"))
    async with AsyncSession(committed, expire_on_commit=False) as session:
        async with holding_claim():
            started = time.monotonic()
            pending = asyncio.create_task(claim(session, job(1), "a"))
            waiters = await dbtools.lock_waiters(locks.AUDIT_CLAIM)
            busy = await asyncio.wait_for(pending, timeout=15)
            waited = time.monotonic() - started
            before = await state()
        after = await asyncio.wait_for(claim(session, job(2), "a"), timeout=15)
    found = await state()
    assert (waiters, busy, 5 <= waited < 7) == (1, Claimed(None, None, None, BUSY), True)
    assert (before["e1"][1:], after) == (("queued", None, None, None), taken(found["e1"][0], 1, N))
    assert found["e1"][1:3] == ("running", job(2))


async def test_a522_an_unfit_limit_in_the_base_is_refused_in_words(committed: AsyncEngine) -> None:
    """A522: строка `audits_parallel` со значением выше предела обоих наборов вставлена в базу
    напрямую; захват — отказ словами `SettingInvalid` Ч1.12а, аудиты «в очереди», записи нет."""
    await insert_committed(
        *BASE,
        audit("e1"),
        ("setting_versions", {"name": "audits_parallel", "version": 1, "value": "50"}),
    )
    with pytest.raises(SettingInvalid) as refused:
        await take(committed, job(1))
    high = params_sample.ONE.parallel_max
    low = registry.PARALLEL_MIN
    assert str(refused.value) == f"Аудитов одновременно: в базе 50 — вне {low}–{high}"
    assert (await state())["e1"][1:] == ("queued", None, None, None)


async def test_a523_a_job_holding_a_running_audit_takes_no_second(committed: AsyncEngine) -> None:
    """A523: аудит А «в работе» с номером J; ждёт Б; захват с тем же J — «задача J уже держит аудит
    № А», Б «в очереди»."""
    await insert_committed(
        *BASE, audit("a", status="running", job_id=job(5), started_at=T0), audit("b", minute=1)
    )
    said = await take(committed, job(5))
    found = await state()
    assert said == Claimed(None, 1, N, f"задача {job(5)} уже держит аудит № {found['a'][0]}")
    assert found["b"][1:] == ("queued", None, None, None)


# --- Сверх строк примеров (без номера): шаг 1 и вход «Захвата» спеки, порядок очереди (Р3, L250).

UNFIT: dict[str, tuple[object, object, str]] = {
    "job-dash-1": ("job-1", "a", "номер задачи не по образцу"),
    "job-upper": ("ring-" + "AB" * 16, "a", "номер задачи не по образцу"),
    "job-31": (job(1)[:-1], "a", "номер задачи не по образцу"),
    "job-none": (None, "a", "номер задачи не по образцу"),
    "stage-empty": (job(1), "", "первый этап не по образцу"),
    "stage-upper": (job(1), "Fetch", "первый этап не по образцу"),
    "stage-41": (job(1), "a" * 41, "первый этап не по образцу"),
    "stage-number": (job(1), 5, "первый этап не по образцу"),
}


@pytest.mark.parametrize(("job_id", "first", "words"), list(UNFIT.values()), ids=list(UNFIT))
async def test_claim_refuses_an_unfit_job_or_stage_before_the_base(
    committed: AsyncEngine, job_id: object, first: object, words: str
) -> None:
    """Без номера примера (спека Ч3.3а, «Захват», шаг 1): номер задачи не по образцу, первый этап
    не `None` и не по образцу имени этапа — отказ словами, запросов к базе ни одного."""
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    event.listen(committed.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(committed) as session:
            with pytest.raises(AuditRefusedError) as refused:
                await claim(session, job_id, first)  # type: ignore[arg-type]
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", listener)
    assert (str(refused.value).startswith(words), sent) == (True, [])


async def test_claim_in_a_started_transaction_is_refused_before_its_queries(
    committed: AsyncEngine,
) -> None:
    """Без номера примера (спека Ч3.3а, «Захват»: как у создания аудита Ч3.1): в начатой
    транзакции — отказ до запросов захвата; начатую транзакцию захват не трогает."""
    await insert_committed(*BASE, audit("e1"))
    async with AsyncSession(committed) as session:
        await session.execute(text("SELECT 1"))
        with pytest.raises(AuditRefusedError, match="с новой транзакции"):
            await claim(session, job(1), "a")
        still = session.in_transaction()
    assert (still, (await state())["e1"][1:]) == (True, ("queued", None, None, None))


async def test_the_queue_goes_by_creation_time_then_number_not_by_insertion(
    committed: AsyncEngine,
) -> None:
    """Без номера примера (план, Р3; L250 — номер и порядок вставки разведены): из экономных
    ждущих раньше взят созданный раньше, хотя вставлен позже; при равном времени создания —
    меньший номер, хотя вставлен позже. Слотов — предел набора: тест о порядке, а не о слотах."""
    await insert_committed(
        *BASE,
        audit("late", minute=5, id=1),
        audit("tie-a", minute=3, id=20),
        audit("tie-b", minute=3, id=10),
        audit("early", minute=1, id=30),
    )
    await parallel(committed, params_sample.ONE.parallel_max)
    said = [(await take(committed, job(n))).number for n in range(1, 4)]
    assert said == [30, 10, 20]


async def test_claim_failure_under_the_lock_rolls_back_and_goes_out_as_is(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера примера (спека Ч3.3, «Задача»: сбой базы вне этапа — строка журнала с именем
    класса, аудит как был): бросок под замком — откат и тот же бросок наружу; сессия не в
    транзакции и замка не держит — захват другой сессией, пока эта открыта, берёт ждущего."""
    await insert_committed(*BASE, audit("e1"))

    async def broken(*_: object) -> object:
        raise RuntimeError("подмена: сбой под замком")

    async with AsyncSession(committed, expire_on_commit=False) as session:
        with monkeypatch.context() as patch:
            patch.setattr(values, "current", broken)
            with pytest.raises(RuntimeError, match="подмена: сбой под замком"):
                await claim(session, job(1), "a")
        still = session.in_transaction()
        other = await asyncio.wait_for(take(committed, job(2)), timeout=15)
    found = await state()
    assert (still, other) == (False, taken(found["e1"][0], 1, N))


async def test_claim_database_failure_under_the_lock_goes_out_as_is_not_as_busy(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера примера (спека Ч3.3, «Задача»: сбой базы вне этапа — строка журнала с именем
    класса, аудит как был; находка 4 второй проверяющей): под замком — настоящая ошибка базы, не
    55P03 (`SELECT 1/0`, 22012), — откат и тот же `DBAPIError` наружу, а не исход «захват занят»;
    сессия не в транзакции, ждущий «в очереди» — захват другой сессией его берёт."""
    await insert_committed(*BASE, audit("e1"))

    async def divided_by_zero(session: AsyncSession, *_: object) -> object:
        return await session.execute(text("SELECT 1/0"))

    async with AsyncSession(committed, expire_on_commit=False) as session:
        with monkeypatch.context() as patch:
            patch.setattr(values, "current", divided_by_zero)
            with pytest.raises(DBAPIError) as failed:
                await claim(session, job(1), "a")
        still = session.in_transaction()
        other = await asyncio.wait_for(take(committed, job(2)), timeout=15)
    found = await state()
    code = getattr(failed.value.orig, "sqlstate", None)
    assert (code, still, other) == ("22012", False, taken(found["e1"][0], 1, N))


async def test_claim_failure_at_commit_rolls_back_and_goes_out_as_is(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера примера (как у создания аудита Ч3.1: фиксация на сервере прошла, затем бросок
    внутри фиксации сессии — подмена `do_commit` диалекта): тот же бросок наружу, сессия не в
    транзакции; аудит взят — повтор той же задачей той же сессией: «задача … уже держит аудит
    № …»."""
    await insert_committed(*BASE, audit("e1"))
    dialect = committed.sync_engine.dialect
    real = dialect.do_commit

    def committed_then_failed(dbapi_connection: Any) -> None:
        real(dbapi_connection)
        raise RuntimeError("подмена: сбой после фиксации")

    async with AsyncSession(committed, expire_on_commit=False) as session:
        with monkeypatch.context() as patch:
            patch.setattr(dialect, "do_commit", committed_then_failed)
            with pytest.raises(RuntimeError, match="подмена: сбой после фиксации"):
                await claim(session, job(1), "a")
        still = session.in_transaction()
        again = await asyncio.wait_for(claim(session, job(1), "a"), timeout=15)
    number = (await state())["e1"][0]
    holds = Claimed(None, 1, N, f"задача {job(1)} уже держит аудит № {number}")
    assert (still, again) == (False, holds)


@pytest.mark.parametrize("pauses", [1, 2], ids=["take-second", "stop-after-retry"])
async def test_claim_retries_once_when_pause_wins_the_status_change(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, pauses: int
) -> None:
    """Пауза между выбором и сменой статуса допускает один повтор в том же вызове.
    Если и второй аудит поставлен на паузу, третий остаётся в очереди.
    """
    await insert_committed(*BASE, audit("e1"), audit("e2", minute=1), audit("e3", minute=2))
    attempts: list[int] = []

    async def pause_before_change(session: AsyncSession, chosen: Any, to: Any) -> Any:
        attempts.append(chosen.id)
        if len(attempts) <= pauses:
            conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
            try:
                await conn.execute("UPDATE audits SET status = 'paused' WHERE id = $1", chosen.id)
            finally:
                await conn.close()
        return await change_status(session, chosen, to)

    monkeypatch.setattr("ai_geo_audit.audits.claim.change_status", pause_before_change)
    said = await asyncio.wait_for(take(committed, job(1)), timeout=15)
    found = await state()
    first, second = found["e1"], found["e2"]
    assert attempts == [first[0], second[0]]
    assert first[1:] == ("paused", None, None, None)
    assert found["e3"][1:] == ("queued", None, None, None)
    if pauses == 1:
        assert said == taken(second[0], 1, N)
        assert second[1:4] == ("running", job(1), "a")
        assert second[4] is not None
    else:
        words = f"статус не сменён: аудит № {second[0]} сейчас «на паузе» — перечитайте аудит"
        assert said == Claimed(None, 0, N, words)
        assert second[1:] == ("paused", None, None, None)


# --- Сверх строк примеров (без номера): выжившие порчи прогона CI закрытого репозитория 2026-12-10
# на `9663897` (T5).


async def test_claim_busy_after_the_count_answers_with_its_numbers(committed: AsyncEngine) -> None:
    """Без номера примера (решение T2: 55P03 на запросе работы — k и N, взятые до отката): другое
    соединение держит строку ждущего `FOR UPDATE`; смена статуса ждёт её 5 с — исход «захват занят
    дольше 5 с» с «в работе 0 из N», аудит «в очереди». На замке захвата чисел ещё нет: тест замка
    их порчу не видит."""
    await insert_committed(*BASE, audit("e1"))
    number = (await state())["e1"][0]
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        row = conn.transaction()
        await row.start()
        await conn.execute("SELECT 1 FROM audits WHERE id = $1 FOR UPDATE", number)
        try:
            busy = await asyncio.wait_for(take(committed, job(1)), timeout=15)
        finally:
            await row.rollback()
    finally:
        await conn.close()
    assert busy == Claimed(None, 0, N, BUSY)
    assert (await state())["e1"][1:] == ("queued", None, None, None)


async def test_a_job_number_on_an_audit_not_running_holds_nothing(committed: AsyncEngine) -> None:
    """Без номера примера (спека Ч3.3а, «Захват»: охрана — аудит «в работе» с этим номером): аудит
    А «остановлен сбоем» с номером задачи J — повтор задачи с тем же номером; ждёт Б; захват с J
    берёт Б."""
    failed: dict[str, Any] = {"status": "failed", "started_at": T0, "stage": "b", "job_id": job(5)}
    await insert_committed(
        *BASE, audit("a", reason="этап b: сбой ValueError", **failed), audit("b", minute=1)
    )
    said = await take(committed, job(5))
    found = await state()
    assert said == taken(found["b"][0], 1, N)
    assert found["b"][1:3] == ("running", job(5))


async def test_claim_reads_a_stale_object_of_the_waiting_audit_again(
    committed: AsyncEngine,
) -> None:
    """Без номера примера (спека Ч3.3а, «Захват»: первый ждущий — перечитанной строкой): сессия
    держит объект э1, прочитанный «на паузе»; другое соединение вернуло его «в очередь»; захват
    той же сессией берёт э1 — объект перечитан, а не взят из карты сессии устаревшим (иначе отказ
    пары «на паузе → в работе»)."""
    await insert_committed(*BASE, audit("e1", status="paused"))
    number = (await state())["e1"][0]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        stale = await session.get_one(Audit, number)
        await session.commit()
        conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
        try:
            await conn.execute("UPDATE audits SET status = 'queued' WHERE id = $1", number)
        finally:
            await conn.close()
        said = await claim(session, job(1), "a")
    assert (said, stale.status) == (taken(number, 1, N), AuditStatus.RUNNING)
