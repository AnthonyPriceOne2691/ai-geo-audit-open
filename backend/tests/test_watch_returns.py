"""Разбор зависших (Ч3.4; A1818–A1827, A1831, A1836): кого сторож возвращает, кого нет, кому шлёт
команду и сколько раз продолжает. База и Redis настоящие, копии — записями rq, возраст отметки —
записью в базу.

Гонки (A1831, A1836): чтение прохода — `_read`, запись — `_judge_all`; тест ставит чужую фиксацию
между ними. Настоящий воркер процессом (A1820, A1822) — в конце: процесс задачи убит — аудит
кончает следующая задача, шаги не повторяются; процесс крутится в цикле — команда его снимает,
копия жива и берёт следующий звонок."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import subprocess
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path

import masterkeys
import pytest
import watchtools
import worker_jobs
import workertools
from rq.command import handle_stop_job_command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from test_audits_claim import T0, audit, job, take
from test_worker_stages import listed
from watchtools import GONE, World, age, drop_copy, execute, hanging, put_copy, row, rows, seed

from ai_geo_audit.audits.hold import Held, hold
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.audits.steps import ClaimState
from ai_geo_audit.storage import engine as storage_engine
from ai_geo_audit.watch import passage
from ai_geo_audit.watch.loop import Watcher
from ai_geo_audit.worker import service, stage_list, stages
from ai_geo_audit.worker.stages import Ended, Outcome, Work

world = watchtools.world
on_stand = watchtools.on_stand


def gone(world: World) -> None:
    """Копия убита целиком: имя в реестре осталось, записи нет."""
    put_copy(world.client, "w1", job(1))
    drop_copy(world.client, "w1")


def silent(world: World) -> None:
    """Признак жизни копии старше 120 с."""
    put_copy(world.client, "w1", job(1), silent=121)


def leaving(world: World) -> None:
    """Копия снялась сама между чтением списка и её записи: имя ещё в списке, в записи — конец."""
    put_copy(world.client, "w1", job(1))
    world.client.hset("rq:worker:w1", "death", "2026-12-16T09:00:00.000000Z")


def other_job(world: World) -> None:
    """Копия жива, но занята другой задачей."""
    put_copy(world.client, "w1", job(7))


@pytest.mark.parametrize("lost", [gone, silent, leaving, other_job])
async def test_a1818_a_dead_handler_returns_the_audit_to_the_queue(
    world: World, lost: Callable[[World], None]
) -> None:
    """A1818: отметке 181 с, задачи нет ни у одной живой копии — «в очереди», этап и время первого
    захвата прежние, счёт 1, пометка; звонок один; следующий захват берёт его первым и с «b»."""
    lost(world)
    await seed(hanging(minute=5), audit("new", minute=0))
    await age(GONE)
    await world.turn()
    found = await row()
    kept = (found["status"], found["stage"], found["started_at"], found["returns"], found["hung"])
    assert kept == ("queued", "b", T0, 1, True)
    assert (world.rings(), world.commands()) == (1, [])
    claimed = await take(world.engine, job(2), "a")
    again = await row()
    assert (claimed.number, again["stage"], again["job_id"]) == (found["id"], "b", job(2))


async def test_a1819_below_the_thresholds_nothing_is_touched(world: World) -> None:
    """A1819: отметке 179 с, задачи нет ни у кого; отметке 899 с, задача у живой копии, — не
    тронуты: ни возврата, ни команды, ни тревоги."""
    put_copy(world.client, "w2", job(2))
    await seed(hanging("a"), hanging("b", job_id=job(2)))
    await age(GONE - 2, "a")
    await age(899, "b")
    await world.turn()
    found = await rows()
    assert {name: (r["status"], r["returns"]) for name, r in found.items()} == {
        "a": ("running", 0),
        "b": ("running", 0),
    }
    assert (world.commands(), world.alerts()) == ([], [])


async def test_a1821_a_stuck_handler_is_returned_and_its_copy_told_to_stop(world: World) -> None:
    """A1821: задача у живой копии, отметке 901 с — возврат со счётом 1 и команда остановить эту
    задачу — этой копии, а не соседней."""
    put_copy(world.client, "w1", job(1))
    put_copy(world.client, "w2", job(2))
    await seed(hanging())
    await age(901)
    await world.turn()
    found = await row()
    assert (found["status"], found["returns"], found["hung"]) == ("queued", 1, True)
    assert world.commands() == [("w1", job(1))]


async def test_a1821_the_command_goes_only_after_the_return_is_committed(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1821: в миг команды другое соединение уже видит аудит «в очереди»."""
    seen: list[str] = []
    real = passage._stop

    async def noted(*args: object) -> None:
        seen.append((await row())["status"])
        await real(*args)

    monkeypatch.setattr(passage, "_stop", noted)
    put_copy(world.client, "w1", job(1))
    await seed(hanging())
    await age(901)
    await world.turn()
    assert (seen, world.commands()) == (["queued"], [("w1", job(1))])


async def test_a_lost_command_leaves_the_return_in_the_journal(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Redis оборвался на команде копии: возврат записан, тревога ушла, и строка о возврате в
    журнале есть — раньше строки о сбое."""

    async def lost(*args: object) -> None:
        raise ConnectionError

    monkeypatch.setattr(passage, "_stop", lost)
    put_copy(world.client, "w1", job(1))
    await seed(hanging())
    await age(901)
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.watch"):
        await world.turn()
    found = await row()
    said = [r.getMessage() for r in caplog.records if r.name == "ai_geo_audit.watch"]
    assert (found["status"], len(world.alerts())) == ("queued", 1)
    assert said[:2] == [
        f"сторож: аудит № {found['id']} возвращён в очередь",
        f"сторож: аудит № {found['id']} не разобран: ConnectionError",
    ]


async def test_a1821_the_old_job_writes_nothing_but_the_answer_it_paid_for(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1821: после возврата имя этапа, новая попытка и статус от прежней задачи — «потерян», в
    базе ничего; ответ её начатой попытки записан и «в очереди», и «в работе» за новой задачей."""
    await seed(hanging())
    number = (await row())["id"]
    old = Work(world.engine, number, job(1))
    paid = [
        await stages.take(old, "page", target, limit_seconds=60, max_attempts=3)
        for target in ("/one", "/two")
    ]
    assert [claim is not None and claim.state for claim in paid] == [ClaimState.TAKEN] * 2
    await age(GONE)
    await world.turn()

    async def late(work: Work) -> Ended:
        raise AssertionError("этап прежней задачи не начинается")

    listed(monkeypatch, b=late)
    before = without_age(await row())
    assert await stages.execute(old, 0.0, stage_list.STAGES) is Outcome.LOST
    third = await stages.take(old, "page", "/three", limit_seconds=60, max_attempts=3)
    assert (third, without_age(await row())) == (None, before)
    first, second = (claim.number for claim in paid if claim is not None)
    queued = await stages.answer(old, first, {"ok": 1})
    claimed = await take(world.engine, job(2), "a")
    assert claimed.number == number
    running = await stages.answer(old, second, {"ok": 2})
    assert (queued, running) == (True, True)


async def test_a1823_a_busy_row_is_not_waited_for_and_the_second_pass_stops_the_job(
    world: World,
) -> None:
    """A1823: застрявшая задача держит замок строки: первый проход — ни команды, ни возврата, и
    замка он не ждёт; второй — команда; третий, когда замок снят, — возврат словами «застрял»."""
    put_copy(world.client, "w1", job(1))
    await seed(hanging())
    number = (await row())["id"]
    await age(901)
    async with AsyncSession(world.engine) as holder:
        await holder.get(Audit, number, with_for_update=True)
        await world.turn()
        first = ((await row())["status"], world.commands(), world.alerts())
        await world.turn()
        second = ((await row())["status"], world.commands(), world.alerts())
        await holder.rollback()
    put_copy(world.client, "w1")
    await world.turn()
    assert first == ("running", [], [])
    assert second == ("running", [("w1", job(1))], [])
    assert ((await row())["status"], len(world.alerts())) == ("queued", 1)
    assert "обработчик застрял" in world.alerts()[0]


async def test_a1823_a_person_held_the_row_for_one_pass(world: World) -> None:
    """A1823: замок на один проход взял человек и отпустил без смены статуса: команды нет, пока он
    держит; следующий проход возвращает и шлёт команду."""
    put_copy(world.client, "w1", job(1))
    await seed(hanging())
    number = (await row())["id"]
    await age(901)
    async with AsyncSession(world.engine) as holder:
        await holder.get(Audit, number, with_for_update=True)
        await world.turn()
        held = ((await row())["status"], world.commands())
        await holder.rollback()
    await world.turn()
    assert held == ("running", [])
    assert ((await row())["status"], world.commands()) == ("queued", [("w1", job(1))])


async def test_a_new_mark_between_the_passes_starts_the_count_of_a_held_row_again(
    world: World,
) -> None:
    """Строка занята два прохода подряд, но между ними задача отметилась: она идёт — команда только
    со следующего прохода при той же отметке."""
    put_copy(world.client, "w1", job(1))
    await seed(hanging())
    number = (await row())["id"]
    seen = []
    for marked in (True, True, False):
        if marked:
            await age(901)
        async with AsyncSession(world.engine) as holder:
            await holder.get(Audit, number, with_for_update=True)
            await world.turn()
            await holder.rollback()
        seen.append(world.commands())
    assert seen == [[], [], [("w1", job(1))]]


async def test_a_held_row_without_a_live_copy_is_told_as_lost_not_stuck(world: World) -> None:
    """Обработчик умер, а строку два прохода держал человек: команды слать некому, и сообщение о
    возврате говорит «пропал», а не «застрял»."""
    await seed(hanging())
    number = (await row())["id"]
    await age(901)
    async with AsyncSession(world.engine) as holder:
        await holder.get(Audit, number, with_for_update=True)
        await world.turn(2)
        await holder.rollback()
    await world.turn()
    [alert] = world.alerts()
    assert ("обработчик пропал" in alert, "застрял" in alert, world.commands()) == (True, False, [])


async def test_a1823_the_base_breaks_a_silent_job_that_holds_the_row(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1823: копия команд не слушает, задача молчит под замком: предел простоя рвёт её
    соединение, и следующий проход возвращает аудит. Предел боевой — 300 с, здесь — 1 с."""
    assert storage_engine.TASK_IDLE_IN_TRANSACTION_SECONDS == 300
    monkeypatch.setattr(storage_engine, "TASK_IDLE_IN_TRANSACTION_SECONDS", 1)
    put_copy(world.client, "w1", job(1))
    await seed(hanging())
    number = (await row())["id"]
    await age(901)
    async with (
        storage_engine.task_engine() as engine,
        AsyncSession(engine, expire_on_commit=False) as deaf,
    ):
        await deaf.get(Audit, number, with_for_update=True)
        await world.turn()
        held = (await row())["status"]
        await watchtools.until(lambda: not_locked(number))
        await world.turn()
        after = (await row())["status"]
        await deaf.invalidate()
    assert (held, after) == ("running", "queued")


async def test_a1823_only_the_engine_of_a_job_has_the_idle_limit(world: World) -> None:
    """A1823: предел простоя в транзакции — у движка задачи; у движка процесса его нет."""
    limits = []
    async with storage_engine.task_engine() as task:
        for engine in (storage_engine.get_engine(), task):
            async with engine.connect() as conn:
                found = await conn.execute(text("SHOW idle_in_transaction_session_timeout"))
                limits.append(found.scalar_one())
    assert limits == ["0", "5min"]


async def not_locked(number: int) -> bool:
    """Строку аудита больше никто не держит."""
    query = "SELECT count(*) FROM (SELECT 1 FROM audits WHERE id = $1 FOR UPDATE SKIP LOCKED) t"
    return bool(await watchtools.value(query, number))


async def test_a1824_a_job_without_its_audit_is_stopped_after_180_seconds(world: World) -> None:
    """A1824: аудит на паузе, задача исполняется: 179 с — не тронута; 181 с подряд — команда, и
    дальше каждый проход; кончилась — команд нет."""
    put_copy(world.client, "w1", job(1))
    await seed(hanging(status="paused"))
    await world.turn()
    world.now += GONE - 2
    await world.turn()
    early = world.commands()
    world.now += 2
    await world.turn()
    late = world.commands()
    await world.turn()
    again = world.commands()
    put_copy(world.client, "w1")
    await world.turn()
    assert (early, late, again) == ([], [("w1", job(1))], [("w1", job(1))])
    assert world.commands() == []


async def test_a1824_a_job_that_ended_between_the_passes_starts_the_count_again(
    world: World,
) -> None:
    """A1824: задача кончилась между проходами, и копия взяла ту же паузу с другой задачей —
    счёт у каждой задачи свой."""
    put_copy(world.client, "w1", job(1))
    await seed(hanging(status="paused"))
    await world.turn()
    world.now += GONE - 11
    put_copy(world.client, "w1", job(2))
    await world.turn()
    world.now += 20
    await world.turn()
    assert world.commands() == []


async def test_a1824_a_copy_gone_for_a_pass_starts_the_count_again(world: World) -> None:
    """A1824: 181 с — подряд: на один проход копия пропала из живых, и счёт её задачи — с начала."""
    await seed(hanging(status="paused"))
    put_copy(world.client, "w1", job(1))
    await world.turn()
    world.now += 100
    put_copy(world.client, "w1", job(1), silent=121)
    await world.turn()
    world.now += 100
    put_copy(world.client, "w1", job(1))
    await world.turn()
    back = world.commands()
    world.now += GONE
    await world.turn()
    assert (back, world.commands()) == ([], [("w1", job(1))])


WAITING = ("queued", "paused", "review", "failed")


async def test_a1825_the_waiting_are_never_touched(world: World) -> None:
    """A1825: ждущие всех видов, созданы месяц назад, отметка старая; десять проходов — ни одна
    строка не изменилась, тревог нет."""
    put_copy(world.client, "w1")
    await seed(*(hanging(status, status=status) for status in WAITING))
    month = "now() - interval '30 days'"
    await execute(f"UPDATE audits SET beat_at = {month}, created_at = {month}")
    before = {name: without_age(found) for name, found in (await rows()).items()}
    await world.turn(10)
    after = {name: without_age(found) for name, found in (await rows()).items()}
    assert (after, world.alerts(), world.commands()) == (before, [], [])


def without_age(found: dict[str, object]) -> dict[str, object]:
    return {name: value for name, value in found.items() if name not in ("age", "later")}


async def test_a1826_the_third_time_the_audit_stops(world: World) -> None:
    """A1826: счёт 2, снова завис, задача у живой копии: «остановлен сбоем», причина — «прервалась
    три раза», команда остановить; тревога одна — «остановлен»; ждущий есть — звонок. Оба прежних
    продолжения — после сбоя этапа, без пометки: её ставит и остановка."""
    put_copy(world.client, "w1", job(1))
    await seed(hanging(returns=2), audit("new"))
    await age(901)
    await world.turn()
    found = await row()
    assert (found["status"], found["reason"], found["hung"]) == (
        "failed",
        "этап b: обработка прервалась три раза",
        True,
    )
    assert (world.commands(), world.rings()) == ([("w1", job(1))], 1)
    [alert] = world.alerts()
    assert alert.splitlines()[0].endswith(f"СБОЙ: аудит № {found['id']} остановлен")


async def test_a1827_the_person_s_continue_resets_the_count(world: World) -> None:
    """A1827: остановленному — «Продолжить»: счёт 0, пометки, причины и срока нет."""
    await seed(hanging(status="failed", returns=2, hung=True, reason="R"))
    await execute("UPDATE audits SET resume_at = now() + interval '1 hour'")
    number = (await row())["id"]
    async with AsyncSession(world.engine) as session:
        target = await session.get_one(Audit, number)
        changed = await change_status(session, target, AuditStatus.QUEUED)
        held = (target.returns, target.hung, target.reason, target.resume_at)
        await session.commit()
    found = await row()
    assert changed.written
    assert held == (0, False, None, None)
    life = (found["returns"], found["hung"], found["reason"], found["resume_at"])
    assert life == (0, False, None, None)


async def test_a1827_two_soft_stops_do_not_count(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1827: две мягкие остановки подряд — выкат: счёт 0, пометки и тревоги нет."""

    async def stopped(work: Work) -> Ended:
        return Ended.STOPPED

    listed(monkeypatch, a=stopped)
    await seed(audit("a"))
    for n in (1, 2):
        claimed = await take(world.engine, job(n))
        assert claimed.number is not None
        work = Work(world.engine, claimed.number, job(n))
        outcome = await stages.execute(work, 0.0, stage_list.STAGES)
        assert outcome is Outcome.QUEUED
    found = await row()
    assert (found["status"], found["returns"], found["hung"]) == ("queued", 0, False)
    assert world.alerts() == []


def test_the_outcome_of_hold_is_unchanged() -> None:
    """`hold` ещё и отмечает жизнь, но исход — прежние два поля."""
    assert Held._fields == ("holds", "words")


async def test_a1831_two_passes_at_once_return_the_audit_once(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1831: два сторожа прочли одного зависшего и пишут разом — один возврат, счёт 1, одна
    тревога."""
    both = asyncio.Barrier(2)
    real = passage._read

    async def together(engine: object) -> object:
        found = await real(engine)
        await asyncio.wait_for(both.wait(), 10)
        return found

    monkeypatch.setattr(passage, "_read", together)
    await seed(hanging())
    await age(GONE)
    second = Watcher(lambda: world.engine, world.url)
    await asyncio.gather(world.watcher.turn(), second.turn())
    found = await row()
    assert (found["status"], found["returns"], len(world.alerts())) == ("queued", 1, 1)


def to(status: str) -> Callable[[World], Awaitable[None]]:
    """Другое соединение ведёт аудит в `status`."""

    async def change(world: World) -> None:
        async with AsyncSession(world.engine) as session:
            target = await session.get_one(Audit, (await row())["id"])
            assert (await change_status(session, target, status)).written
            await session.commit()

    return change


async def beat(world: World) -> None:
    """Задача отметилась."""
    async with AsyncSession(world.engine) as session:
        assert (await hold(session, (await row())["id"], job(1))).holds
        await session.commit()


async def new_job(world: World) -> None:
    """Сняли, вернули, взяли новой задачей."""
    await to("queued")(world)
    assert (await take(world.engine, job(2))).number is not None


CHANGES = {
    "отметилась": beat,
    "на паузе": to("paused"),
    "отменён": to("cancelled"),
    "готов": to("done"),
    "взят новой задачей": new_job,
}


@pytest.mark.parametrize("change", CHANGES)
async def test_a1836_a_change_between_the_read_and_the_lock_wins(
    world: World, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """A1836: проход прочёл зависшего, до записи строку сменили: возврата нет, счёт прежний,
    тревоги и команды нет."""
    real = passage._read
    changed: list[tuple[object, ...]] = []

    async def then_changed(engine: object) -> object:
        found = await real(engine)
        assert len(found[0]) == 1
        await CHANGES[change](world)
        changed.append(life(await row()))
        return found

    monkeypatch.setattr(passage, "_read", then_changed)
    put_copy(world.client, "w1", job(1))
    await seed(hanging())
    await age(901)
    await world.turn()
    assert [life(await row())] == changed
    assert (world.alerts(), world.commands()) == ([], [])


def life(found: dict[str, object]) -> tuple[object, ...]:
    return tuple(found[name] for name in ("status", "job_id", "returns", "hung", "beat_at"))


async def test_a1836_the_pass_does_not_wait_for_a_locked_row(world: World) -> None:
    """A1836: строку держат без фиксации — проход кончается, не дождавшись; аудит прежний."""
    await seed(hanging())
    await age(GONE)
    number = (await row())["id"]
    async with AsyncSession(world.engine) as holder:
        await holder.get(Audit, number, with_for_update=True)
        await asyncio.wait_for(world.turn(), 10)
        await holder.rollback()
    found = await row()
    assert (found["status"], found["returns"], world.alerts()) == ("running", 0, [])


async def test_a1836_an_empty_mark_of_a_locked_row_is_not_waited_for(world: World) -> None:
    """Пустая отметка у строки, которую держат: проход её не ждёт и ставит отметку следующим."""
    await seed(hanging())
    number = (await row())["id"]
    async with AsyncSession(world.engine) as holder:
        await holder.get(Audit, number, with_for_update=True)
        await asyncio.wait_for(world.turn(), 10)
        await holder.rollback()
    before = (await row())["beat_at"]
    await world.turn()
    assert (before, (await row())["beat_at"] is None) == (None, False)


async def test_a1836_a_stage_failure_and_a_pass_count_once_in_either_order(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1836: задача записала сбой этапа, затем проход; отдельно — возврат, затем исключение этапа
    у прежней задачи: счёт 1 в обоих порядках."""

    async def fails(work: Work) -> Ended:
        raise ValueError

    async def hangs_then_fails(work: Work) -> Ended:
        await age(GONE)
        await world.turn()
        raise ValueError

    async def outcome(run: Callable[[Work], Awaitable[Ended]]) -> tuple[Outcome, object]:
        await execute("UPDATE audits SET returns = 0, resume_at = NULL")
        claimed = await take(world.engine, job(1), "b")
        assert claimed.number is not None
        listed(monkeypatch, b=run)
        work = Work(world.engine, claimed.number, job(1))
        ended = await stages.execute(work, 0.0, stage_list.STAGES)
        await world.turn()
        return ended, (await row())["returns"]

    await seed(watchtools.audit("a"))
    assert await outcome(fails) == (Outcome.LATER, 1)
    assert await outcome(hangs_then_fails) == (Outcome.LOST, 1)


#: Шаги: цель, который раз, статус.
STEPS = (
    "SELECT string_agg(target || ' ' || attempt || ' ' || status, ', ' ORDER BY id)"
    " FROM audit_steps"
)
Start = Callable[[str], subprocess.Popen[bytes]]


@pytest.fixture
def start(world: World, master_file: masterkeys.MasterFile, tmp_path: Path) -> Iterator[Start]:
    """Воркер обвязки с этапами «a» и «b»; снимает его уборка фикстуры."""
    started = []

    def run(how: str) -> subprocess.Popen[bytes]:
        env = workertools.worker_env(world.url, str(master_file.path), tmp_path / "name")
        env |= {worker_jobs.HANG: how, worker_jobs.MARK: str(tmp_path / "mark")}
        started.append(workertools.start(env, tmp_path / "worker", workertools.HARNESS))
        return started[-1]

    yield run
    for process in started:
        workertools.stop(process)


async def hung_on_b() -> bool:
    """Этап «b» взял попытку и не отвечает."""
    return "/b 1 running" in str(await watchtools.value(STEPS))


async def is_done() -> bool:
    return bool((await row())["status"] == "done")


async def idle(world: World) -> bool:
    """У копии нет задачи: rq снял номер."""
    return all(b"current_job" not in found for found in workertools.registrations(world.client))


@pytest.mark.parametrize(("how", "silent"), [("wait", GONE), ("spin", 901)])
async def test_a1820_a1822_the_next_job_finishes_what_the_dead_or_stuck_one_began(
    world: World, start: Start, how: str, silent: float
) -> None:
    """A1820: процессу задачи — SIGKILL; отметка и попытка сдвинуты; проход — возврат, следующая
    задача кончает аудит. A1822: этап в бесконечном цикле, отметке 901 с; проход — процесс задачи
    убит, та же копия берёт следующий звонок и кончает аудит. У каждого шага один результат."""
    await seed(audit("a"))
    process = start(how)
    await watchtools.until(hung_on_b, 30)
    [horse] = workertools.children(process.pid)
    if how == "wait":
        os.kill(horse, signal.SIGKILL)
        await watchtools.until(lambda: idle(world), 30)
    await age(silent)
    await execute("UPDATE audit_steps SET created_at = created_at - interval '2 minutes'")
    await world.turn()
    await watchtools.until(is_done, 30)
    found = await row()
    assert (found["returns"], found["hung"], found["stage"]) == (1, True, "b")
    assert await watchtools.value(STEPS) == "/a 1 done, /b 1 failed, /b 2 done"
    assert process.poll() is None
    assert horse not in workertools.children(process.pid)
    assert len(world.alerts()) == 1


@pytest.mark.parametrize("gone", [None, ProcessLookupError, PermissionError])
async def test_a1822_a_command_without_a_job_process_leaves_the_copy_alive(
    world: World, monkeypatch: pytest.MonkeyPatch, gone: type[OSError] | None
) -> None:
    """A1822: команда пришла, когда процесса задачи уже нет, а номер задачи у копии ещё стоит:
    сигнала нет никому — rq послал бы его группе самой копии. Номер процесса сняли сразу после
    проверки — сигнал идёт прежнему номеру; группы с ним уже нет — команда кончается без сбоя:
    он убил бы поток, который слушает команды."""
    worker = service.build(world.client)
    sent: list[object] = []
    reads: list[int] = []

    def killpg(*args: object) -> None:
        sent.append(args)
        if gone is not None:
            raise gone

    monkeypatch.setattr(os, "killpg", killpg)
    monkeypatch.setattr(service.AuditWorker, "horse_pid", property(lambda _: reads.pop(0)))
    monkeypatch.setattr(worker, "get_current_job_id", lambda: job(1))
    for seen in ([0, 0], [77, 0]):
        reads[:] = seen
        handle_stop_job_command(worker, {"job_id": job(1)})
    assert sent == [(77, signal.SIGKILL)]
