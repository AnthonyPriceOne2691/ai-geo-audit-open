"""Гонки действий с аудитом (Ч3.5а; A1773–A1776, A1789, A1790): настоящая база, два соединения.
Первая сторона держит строку аудита незафиксированной транзакцией; вторая ждёт её — это видно
счётом ждущих строку (`dbtools.row_waiters`); затем первая фиксирует, и исход второй судится по
базе.

Каждое ожидание — под `asyncio.wait_for`: зависшая гонка краснеет, а не вешает прогон."""

from __future__ import annotations

import asyncio
import time

import asyncpg
import dbtools
import passtools
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_actions import (
    ACTORS,
    AT,
    CONFLICT,
    changed,
    do,
    entries,
    fetch,
    paused_columns,
    world,
)
from test_audits_claim import T0, audit, job, state, take

from ai_geo_audit.audits import actions
from ai_geo_audit.audits.actions import (
    Action,
    ActionRefusedError,
    Refused,
    act,
    cancel_queue,
    set_user_pause,
)
from ai_geo_audit.audits.hold import Held, hold, hold_answer
from ai_geo_audit.audits.models import WORDS, Audit, AuditStatus
from ai_geo_audit.audits.status import BUSY, NOT_RETURNED, change_status
from ai_geo_audit.audits.steps import claim_step
from ai_geo_audit.settings import values

password_hash = passtools.password_hash


def running(name: str = "a", **extra: object) -> tuple[str, dict[str, object]]:
    """Аудит «в работе» за задачей J (`job(1)`), этап «a»."""
    return audit(name, status="running", job_id=job(1), stage="a", started_at=T0, **extra)


async def second(engine: AsyncEngine, who: str, number: int, action: Action) -> object:
    """Действие второй стороны: исход или отказ значением; фиксация — при исходе."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        try:
            acted = await act(session, ACTORS[who], number, action, at=AT)
        except ActionRefusedError as refused:
            await session.rollback()
            return refused.kind
        await session.commit()
        return acted.status


async def test_a1773_pause_waits_for_the_batch(committed: AsyncEngine, password_hash: str) -> None:
    """A1773: задача держит пачку (`hold` J, без фиксации); во втором соединении `m` ставит паузу —
    ждёт фиксации пачки; после неё «на паузе». Следующая запись задачи — «потерян» (`hold`), а
    ответ начатой попытки той же задачей держится (`hold_answer`)."""
    number = (await world(password_hash, running()))["a"]
    async with AsyncSession(committed, expire_on_commit=False) as batch:
        held = await hold(batch, number, job(1))
        pausing = asyncio.create_task(second(committed, "m", number, Action.PAUSE))
        waiters = await dbtools.row_waiters()
        before = (pausing.done(), (await state())["a"][1])
        await batch.commit()
        paused = await asyncio.wait_for(pausing, timeout=15)
    async with AsyncSession(committed, expire_on_commit=False) as next_batch:
        lost = await hold(next_batch, number, job(1))
        answer = await hold_answer(next_batch, number)
        await next_batch.rollback()
    assert (held.holds, waiters, before, paused) == (
        True,
        1,
        (False, "running"),
        AuditStatus.PAUSED,
    )
    assert (lost, answer.holds) == (Held(False, f"аудит № {number} сейчас «на паузе»"), True)


async def hold_first(
    engine: AsyncEngine, who: str, action: Action, rival: str, rival_action: Action, number: int
) -> tuple[object, object, int]:
    """Первая сторона держит действие незафиксированным, вторая ждёт строку; затем фиксация
    первой. Исходы обеих и счёт ждущих."""
    async with AsyncSession(engine, expire_on_commit=False) as first:
        acted = await act(first, ACTORS[who], number, action, at=AT)
        other = asyncio.create_task(second(engine, rival, number, rival_action))
        waiters = await dbtools.row_waiters()
        await first.commit()
        return acted.status, await asyncio.wait_for(other, timeout=15), waiters


async def test_a1774_two_pauses_at_once(committed: AsyncEngine, password_hash: str) -> None:
    """A1774 (1): две паузы одного аудита разом — одна записана, вторая `conflict`; запись
    журнала одна."""
    number = (await world(password_hash, audit("a")))["a"]
    found = await hold_first(committed, "m", Action.PAUSE, "a", Action.PAUSE, number)
    log = [e[1] for e in await entries()]
    assert (found, log) == ((AuditStatus.PAUSED, Refused.CONFLICT, 1), ["audit_paused"])


async def test_a1774_user_resume_and_manager_cancel_at_once(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1774 (2): пауза `u`; разом снятие паузы `u2` и отмена `m` — снятие первым, отмена ждёт и
    отменяет уже «в очереди»: записаны оба; наоборот — отмена первой, снятие ждёт и отказывает
    `conflict`: запись одна."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1))
    for name in ("a", "b"):
        await second(committed, "u", numbers[name], Action.PAUSE)
    resume_first = await hold_first(
        committed, "u2", Action.RESUME, "m", Action.CANCEL, numbers["a"]
    )
    cancel_first = await hold_first(
        committed, "m", Action.CANCEL, "u2", Action.RESUME, numbers["b"]
    )
    assert resume_first == (AuditStatus.QUEUED, AuditStatus.CANCELLED, 1)
    assert cancel_first == (AuditStatus.CANCELLED, Refused.CONFLICT, 1)
    log = [(e[1], e[2]) for e in await entries() if e[1] != "audit_paused"]
    assert log == [
        ("audit_resumed", f"audit:{numbers['a']}"),
        ("audit_cancelled", f"audit:{numbers['a']}"),
        ("audit_cancelled", f"audit:{numbers['b']}"),
    ]


async def test_a1774_manager_cancel_and_the_job_done_at_once(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1774 (3): задача держит пачку и пишет «готов»; разом `m` отменяет — ждёт фиксации пачки
    и отказывает `conflict`: «готов» остаётся, записи отмены нет."""
    number = (await world(password_hash, running()))["a"]
    async with AsyncSession(committed, expire_on_commit=False) as batch:
        await hold(batch, number, job(1))
        await change_status(batch, await batch.get_one(Audit, number), AuditStatus.DONE)
        cancelling = asyncio.create_task(second(committed, "m", number, Action.CANCEL))
        waiters = await dbtools.row_waiters()
        await batch.commit()
        cancelled = await asyncio.wait_for(cancelling, timeout=15)
    assert (waiters, cancelled, (await state())["a"][1]) == (1, Refused.CONFLICT, "done")
    assert await entries() == []


async def test_a1774_manager_cancel_first_and_the_job_loses_its_done(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1774 (3), наоборот: отмена `m` держит строку незафиксированной, задача J идёт писать
    «готов» — ждёт и после фиксации аудита не держит: «отменён» остаётся, запись отмены одна."""
    number = (await world(password_hash, running()))["a"]

    async def job_holds() -> Held:
        async with AsyncSession(committed, expire_on_commit=False) as batch:
            held = await hold(batch, number, job(1))
            await batch.rollback()
            return held

    async with AsyncSession(committed, expire_on_commit=False) as session:
        acted = await act(session, ACTORS["m"], number, Action.CANCEL, at=AT)
        writing = asyncio.create_task(job_holds())
        waiters = await dbtools.row_waiters()
        await session.commit()
        held = await asyncio.wait_for(writing, timeout=15)
    assert (acted.status, acted.ring, waiters) == (AuditStatus.CANCELLED, True, 1)
    assert held == Held(False, f"аудит № {number} сейчас «отменён»")
    assert [e[1] for e in await entries()] == ["audit_cancelled"]


CLAIMED = (
    "UPDATE audits SET status = 'running', job_id = $1, stage = 'a', started_at = now()"
    " WHERE id = $2"
)


async def test_a1774_a_claim_first_and_the_manager_pause_waits_for_it(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1774 (4): захват J держит ждущего незафиксированным; пауза `m` ждёт и после фиксации
    ставит на паузу уже «в работе» — с номером задачи J и звонком: слот свободен."""
    number = (await world(password_hash, audit("a")))["a"]
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            await conn.execute(CLAIMED, job(1), number)
            pausing = asyncio.create_task(do(committed, "m", number, Action.PAUSE))
            waiters = await dbtools.row_waiters()
        acted = await asyncio.wait_for(pausing, timeout=15)
    finally:
        await conn.close()
    assert (waiters, acted) == (1, changed(number, AuditStatus.PAUSED, ring=True))
    assert (await state())["a"][1:4] == ("paused", job(1), "a")
    assert await paused_columns(number) == ("person", ACTORS["m"].user_id, "manager")


async def test_a1775_queue_cancel_holds_and_a_claim_waits(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1775 (1): отмена очереди держит строки незафиксированной; захват ждёт строку и после
    фиксации отмены аудита не берёт: ни один не «в работе» и «отменён» сразу."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1))
    async with AsyncSession(committed, expire_on_commit=False) as session:
        found = await cancel_queue(session, ACTORS["m"], expected=2, max_id=numbers["b"], at=AT)
        claiming = asyncio.create_task(take(committed, job(2)))
        waiters = await dbtools.row_waiters()
        await session.commit()
        claimed = await asyncio.wait_for(claiming, timeout=15)
    after = {name: row[1] for name, row in (await state()).items()}
    assert (found, waiters, claimed.number) == (2, 1, None)
    assert after == {"a": "cancelled", "b": "cancelled"}


async def test_a1775_a_claim_first_leaves_fewer_to_cancel(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1775 (2): захват успел первым — отмена очереди отменяет оставшихся, не больше
    `expected`; взятый остаётся «в работе»."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1))
    claimed = await take(committed, job(2))
    async with AsyncSession(committed, expire_on_commit=False) as session:
        found = await cancel_queue(session, ACTORS["m"], expected=2, max_id=numbers["b"], at=AT)
        await session.commit()
    after = {name: row[1] for name, row in (await state()).items()}
    assert (claimed.number, found) == (numbers["a"], 1)
    assert after == {"a": "running", "b": "cancelled"}


async def test_a1775_queue_cancel_and_a_claim_at_once(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1775: отмена очереди и захват разом, без заданного порядка: взятый захватом — «в работе»,
    прочие «отменён»; отменено столько, сколько сказал исход, не больше `expected`."""
    names = ("a", "b", "c")
    numbers = await world(password_hash, *(audit(n, minute=i) for i, n in enumerate(names)))

    async def cancel() -> int:
        async with AsyncSession(committed, expire_on_commit=False) as session:
            found = await cancel_queue(session, ACTORS["m"], expected=3, max_id=numbers["c"], at=AT)
            await session.commit()
            return found

    found, claimed = await asyncio.wait_for(
        asyncio.gather(cancel(), take(committed, job(2))), timeout=15
    )
    after = {row[0]: row[1] for row in (await state()).values()}
    taken = [] if claimed.number is None else [claimed.number]
    assert [n for n, status in after.items() if status == "running"] == taken
    assert list(after.values()).count("cancelled") == found == 3 - len(taken)


@pytest.mark.parametrize("holder", ["act", "queue"])
async def test_an_attempt_is_inserted_past_an_uncommitted_action(
    committed: AsyncEngine, password_hash: str, holder: str
) -> None:
    """Без номера примера (L255): действие и отмена очереди держат строку `FOR NO KEY UPDATE` —
    вставка попытки со ссылкой на аудит в другом соединении их не ждёт."""
    number = (await world(password_hash, audit("a")))["a"]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        if holder == "act":
            await act(session, ACTORS["m"], number, Action.PAUSE, at=AT)
        else:
            await cancel_queue(session, ACTORS["m"], expected=1, max_id=number, at=AT)
        async with AsyncSession(committed, expire_on_commit=False) as other:
            step = await asyncio.wait_for(claim_step(other, number, "answer", "q1"), timeout=3)
            await other.rollback()
        await session.rollback()
    assert (step.attempt, step.written) == (1, True)


async def test_a1776_row_held_longer_than_the_limit(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1776: строку аудита держат дольше 5 с — отказ `busy` через 5 с, транзакцию откатывает
    вызывающий; записи нет."""
    number = (await world(password_hash, audit("a")))["a"]
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            await conn.execute("SELECT 1 FROM audits WHERE id = $1 FOR UPDATE", number)
            started = time.monotonic()
            kind = await asyncio.wait_for(second(committed, "m", number, Action.PAUSE), 15)
            waited = time.monotonic() - started
    finally:
        await conn.close()
    assert (kind, (await state())["a"][1], await entries()) == (Refused.BUSY, "queued", [])
    assert 4.5 <= waited < 10, waited


@pytest.mark.parametrize("action", [Action.CANCEL, Action.RESUME])
async def test_the_loser_reads_the_row_again_under_the_lock(
    committed: AsyncEngine, password_hash: str, action: Action
) -> None:
    """Без номера примера (L386): проигравший судит перечитанную под замком строку, а не карту
    сессии: объект прочитан «на паузе», другой отменил и зафиксировал — отказ `conflict`. Объект
    держит сам тест: карта сессии хранит слабые ссылки, без него строка читалась бы заново."""
    number = (await world(password_hash, audit("a", status="paused")))["a"]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        kept = await session.get_one(Audit, number)
        before = kept.status
        await second(committed, "a", number, Action.CANCEL)
        with pytest.raises(ActionRefusedError) as caught:
            await act(session, ACTORS["m"], number, action, at=AT)
        after = kept.status
        await session.rollback()
    assert (before, after) == (AuditStatus.PAUSED, AuditStatus.CANCELLED)
    assert caught.value.kind == Refused.CONFLICT


async def test_a1774_manager_pause_holds_and_a_claim_of_the_same_waits(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1774 (4): пауза `m` держит строку ждущего незафиксированной; захват ждёт строку и после
    фиксации паузы его не берёт: «на паузе» без задачи, колонки паузы — у «на паузе»."""
    number = (await world(password_hash, audit("a")))["a"]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        acted = await act(session, ACTORS["m"], number, Action.PAUSE, at=AT)
        claiming = asyncio.create_task(take(committed, job(2)))
        waiters = await dbtools.row_waiters()
        await session.commit()
        claimed = await asyncio.wait_for(claiming, timeout=15)
    assert (acted.status, waiters, claimed.number) == (AuditStatus.PAUSED, 1, None)
    assert (await state())["a"][1:3] == ("paused", None)
    assert await paused_columns(number) == ("person", ACTORS["m"].user_id, "manager")


async def test_a1774_manager_pause_and_a_claim_at_once_end_in_an_allowed_state(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1774 (4): пауза `m` и захват одного ждущего разом — либо «на паузе» и захват его не взял,
    либо «в работе» за J, затем «на паузе» с J; `conflict` нет, колонки паузы — у «на паузе»."""
    number = (await world(password_hash, audit("a")))["a"]
    paused, claimed = await asyncio.wait_for(
        asyncio.gather(second(committed, "m", number, Action.PAUSE), take(committed, job(2))),
        timeout=15,
    )
    _, status, job_id, _, started = (await state())["a"]
    assert (paused, status) == (AuditStatus.PAUSED, "paused")
    assert (claimed.number, job_id, started is None) in {
        (None, None, True),
        (number, job(2), False),
    }
    assert await paused_columns(number) == ("person", ACTORS["m"].user_id, "manager")


async def user_pause(engine: AsyncEngine) -> bool:
    async with AsyncSession(engine) as session:
        return (await values.current(session, "user_pause")).value is True


async def test_a1789_the_switch_is_read_from_the_base_in_the_action(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1789: `m` выключил выключатель и зафиксировал — сразу во втором соединении пауза `u` —
    `pause-off`; `m` выключает, не фиксируя, — пауза `u` записана, после фиксации `m` — «выкл.»:
    исход равен последовательному порядку «сначала `u`, затем `m`»."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1))
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await set_user_pause(session, ACTORS["m"], False, at=AT)
        await session.commit()
    off = await second(committed, "u", numbers["a"], Action.PAUSE)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await set_user_pause(session, ACTORS["a"], True, at=AT)
        await session.commit()
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await set_user_pause(session, ACTORS["m"], False, at=AT)
        paused = await asyncio.wait_for(second(committed, "u", numbers["b"], Action.PAUSE), 15)
        await session.commit()
    assert (off, paused, await user_pause(committed)) == (
        Refused.PAUSE_OFF,
        AuditStatus.PAUSED,
        False,
    )
    assert {name: row[1] for name, row in (await state()).items()} == {
        "a": "queued",
        "b": "paused",
    }


FAILED = {"status": "failed", "job_id": job(1), "stage": "b", "started_at": T0, "reason": "R"}
SAME_ROW = (
    "INSERT INTO audits (domain, language, country, mode, priority_pages, check_set_version_id,"
    " reference_revision_id, page_limit, status) SELECT domain, language, country, mode,"
    " priority_pages, check_set_version_id, reference_revision_id, page_limit, 'queued'"
    " FROM audits WHERE id = $1 RETURNING id"
)


async def test_a1790_a_retry_against_an_uncommitted_same_audit_is_same_audit_in_words(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1790: такой же аудит вставлен другим соединением без замка `AUDIT_START` и не
    зафиксирован; повтор `u` ждёт его (индекс `uq_audits_active_target`) и после фиксации
    вставки — `same-audit` словами `NOT_RETURNED`, не сбой базы; повтор не записан, журнала нет."""
    number = (await world(password_hash, audit("a", **FAILED)))["a"]
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            other = await conn.fetchval(SAME_ROW, number)
            retrying = asyncio.create_task(refusal(committed, "u", number, Action.RETRY))
            waiters = await dbtools.row_waiters()
        kind, words = await asyncio.wait_for(retrying, timeout=15)
    finally:
        await conn.close()
    same = NOT_RETURNED.format(number, other, WORDS[AuditStatus.QUEUED], "a.example.org")
    assert (waiters, kind, words) == (1, Refused.SAME_AUDIT, same)
    assert (
        (await fetch("SELECT status FROM audits WHERE id = $1", number))[0],
        await entries(),
    ) == (
        ("failed",),
        [],
    )


async def refusal(engine: AsyncEngine, who: str, number: int, action: Action) -> tuple[str, str]:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        with pytest.raises(ActionRefusedError) as caught:
            await act(session, ACTORS[who], number, action, at=AT)
        await session.rollback()
    return caught.value.kind, caught.value.words


async def test_a1790_two_retries_of_the_same_target_at_once(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1790: два упавших одной тройки; повтор первого держит замок `AUDIT_START`
    незафиксированным — повтор второго разом — `busy` словами `BUSY`; после фиксации первого —
    `same-audit`. Один «в очереди», запись журнала одна."""
    first = (await world(password_hash, audit("a", **FAILED)))["a"]
    second_number = await fetch(SAME_ROW.replace("'queued'", "'failed'"), first)
    other = second_number[0][0]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        acted = await act(session, ACTORS["u"], first, Action.RETRY, at=AT)
        busy = await asyncio.wait_for(refusal(committed, "u2", other, Action.RETRY), 15)
        await session.commit()
    after = await refusal(committed, "u2", other, Action.RETRY)
    same = NOT_RETURNED.format(other, first, WORDS[AuditStatus.QUEUED], "a.example.org")
    assert (acted.status, busy, after) == (
        AuditStatus.QUEUED,
        (Refused.BUSY, BUSY),
        (Refused.SAME_AUDIT, same),
    )
    assert [e[1] for e in await entries()] == ["audit_retried"]


#: Версия выключателя мимо действия — сырой вставкой.
SWITCHED = "INSERT INTO setting_versions (name, version, value) VALUES ('user_pause', 1, 'false')"


async def test_the_queue_cancel_and_the_switch_are_busy_past_the_limit(
    committed: AsyncEngine, password_hash: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера примера (A1776 — у действия): предел ожидания держит и отмену очереди, и
    выключатель — `busy` словами `BUSY`, ничего не записано. Предел теста — 1 с."""
    monkeypatch.setattr(actions, "LOCK_WAIT_SECONDS", 1)
    number = (await world(password_hash, audit("a")))["a"]
    calls = (
        lambda session: cancel_queue(session, ACTORS["m"], expected=1, max_id=number, at=AT),
        lambda session: set_user_pause(session, ACTORS["m"], False, at=AT),
    )
    found = []
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    held = conn.transaction()
    try:
        await held.start()
        await conn.execute("SELECT 1 FROM audits WHERE id = $1 FOR UPDATE", number)
        await conn.execute(SWITCHED)
        for call in calls:
            async with AsyncSession(committed, expire_on_commit=False) as session:
                with pytest.raises(ActionRefusedError) as caught:
                    await asyncio.wait_for(call(session), timeout=10)
                await session.rollback()
            found.append((caught.value.kind, caught.value.words))
        await held.rollback()
    finally:
        await conn.close()
    assert found == [(Refused.BUSY, BUSY)] * 2
    assert ((await state())["a"][1], await user_pause(committed), await entries()) == (
        "queued",
        True,
        [],
    )


async def test_a_switch_changed_at_the_same_moment_is_a_conflict(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера (решение 5): другой пишет версию 1 выключателя, не фиксируя; `m`
    выключает от прочитанной версии 0 — ждёт и после фиксации — `conflict`, записи нет."""
    await world(password_hash)

    async def off() -> tuple[str, str]:
        async with AsyncSession(committed, expire_on_commit=False) as session:
            with pytest.raises(ActionRefusedError) as caught:
                await set_user_pause(session, ACTORS["m"], False, at=AT)
            await session.rollback()
        return caught.value.kind, caught.value.words

    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            await conn.execute(SWITCHED)
            switching = asyncio.create_task(off())
            waiters = await dbtools.row_waiters()
        found = await asyncio.wait_for(switching, timeout=15)
    finally:
        await conn.close()
    assert (waiters, found, await entries()) == (1, (Refused.CONFLICT, CONFLICT), [])
