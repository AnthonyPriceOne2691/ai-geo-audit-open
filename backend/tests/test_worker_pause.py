"""Воркер против паузы и отмены (Ч3.5а; A1777–A1780, A1787, A1788): внешний запрос этапа — только
внутри попытки, взятой `stages.take` (`hold` и взятие одной транзакцией); ответ пишет
`stages.answer` под `hold_answer` — пока аудит «в очереди», «в работе», «на паузе» или
«остановлен сбоем». Шаг с открытой попыткой `take` не запрашивает, пока не истёк предел попытки.

Боевых этапов ещё нет (Части 4–7): этап теста — «платформа» из списка целей. Попытка — вида
`answer`; «запрос» — запись цели в список отправленных. Пауза и отмена — действием `m` из другой
сессии в заданный миг этапа: до взятия цели или пока её запрос «в полёте». Звонок задачи в конце —
A525 (4), `test_worker_audit_run.py`."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

import dbtools
import passtools
import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_actions import ACTORS, AT, fetch, world
from test_audits_claim import audit, job, state, take
from test_worker_stages import clean_stop, listed

from ai_geo_audit.audits.actions import Action, act
from ai_geo_audit.audits.closing import fail_step
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import AuditStatus
from ai_geo_audit.audits.steps import Claim, ClaimState
from ai_geo_audit.worker import stage_list, stages
from ai_geo_audit.worker.stages import Ended, Outcome, Work

pytestmark = pytest.mark.usefixtures("hang_dump")

password_hash = passtools.password_hash
__all__ = ["clean_stop"]

TARGETS = ("q1", "q2", "q3")
#: Срок запроса и предел попыток этапа теста; предел попытки — срок и запас 10 с.
LIMIT = 60
TRIES = 3
PAST = LIMIT + 10
ATTEMPTS = "SELECT target, status FROM audit_steps WHERE audit_id = :a ORDER BY id"
REASONS = "SELECT attempt, status, error FROM audit_steps WHERE audit_id = $1 AND target = $2"
AGED = "UPDATE audit_steps SET created_at = now() - make_interval(secs => $1) WHERE id = $2"
RUNNING = {"status": "running", "job_id": job(1), "stage": "a"}
Hook = Callable[[Work, str], Awaitable[None]]


async def grab(work: Work, target: str, kind: str = "answer") -> Claim | None:
    return await stages.take(work, kind, target, limit_seconds=LIMIT, max_attempts=TRIES)


async def nothing(work: Work, target: str) -> None:
    return None


class Platform:
    """Подставная платформа: отправленные цели; `before` — что делать перед взятием цели,
    `during` — пока запрос цели «в полёте» (между взятием и ответом)."""

    def __init__(self, *, before: Hook = nothing, during: Hook = nothing) -> None:
        self.sent: list[str] = []
        self.before = before
        self.during = during

    async def run(self, work: Work) -> Ended:
        for target in TARGETS:
            await self.before(work, target)
            step = await grab(work, target)
            if step is None:
                return Ended.STOPPED
            if not step.written:
                # Пропуск — только сделанного: с открытой попыткой этап кончаться не вправе.
                assert step.state is ClaimState.DONE, step
                continue
            self.sent.append(target)
            await self.during(work, target)
            if not await stages.answer(work, step.number, {"answer": target}):
                return Ended.STOPPED
        return Ended.DONE


async def by_manager(engine: AsyncEngine, number: int, action: Action) -> None:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        await act(session, ACTORS["m"], number, action, at=AT)
        await session.commit()


def acting(action: Action, at_target: str) -> Hook:
    """`m` делает действие из другой сессии на цели `at_target`."""

    async def hook(work: Work, target: str) -> None:
        if target == at_target:
            await by_manager(work.engine, work.audit, action)

    return hook


async def attempts(engine: AsyncEngine, number: int) -> dict[str, str]:
    async with AsyncSession(engine) as session:
        found = await session.execute(text(ATTEMPTS), {"a": number})
        return {row.target: row.status for row in found}


async def run_one(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch, platform: Platform
) -> tuple[int, Outcome]:
    """Аудит «a» захватывает задача J и исполняет этап «a» — платформу."""
    listed(monkeypatch, a=platform.run)
    claimed = await take(engine, job(1))
    assert claimed.number is not None, claimed
    work = Work(engine, claimed.number, job(1))
    return claimed.number, await stages.execute(work, time.monotonic(), stage_list.STAGES)


async def test_a1777_pause_refuses_the_next_attempt_before_its_request(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, password_hash: str
) -> None:
    """A1777: пауза `m` после ответа на «q1», до взятия «q2» — взятие под `hold` не держит: ни
    строки, ни запроса; этап кончается «остановлен», исход задачи «потерян»; аудит «на паузе» с
    номером задачи и этапом «a»."""
    platform = Platform(before=acting(Action.PAUSE, "q2"))
    await world(password_hash, audit("a"))
    number, outcome = await run_one(committed, monkeypatch, platform)
    assert (outcome, platform.sent) == (Outcome.LOST, ["q1"])
    assert (await state())["a"][1:4] == ("paused", job(1), "a")
    assert await attempts(committed, number) == {"q1": "done"}


async def test_a1778_cancel_drops_the_answer_in_flight(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, password_hash: str
) -> None:
    """A1778: `m` отменяет, пока «в полёте» запрос «q2»: ответ не записан — `hold_answer` не держит
    «отменён», попытка «в работе»; «q3» не взят; исход «потерян»; «отменён» остаётся."""
    platform = Platform(during=acting(Action.CANCEL, "q2"))
    await world(password_hash, audit("a"))
    number, outcome = await run_one(committed, monkeypatch, platform)
    assert (outcome, platform.sent) == (Outcome.LOST, ["q1", "q2"])
    assert (await state())["a"][1] == "cancelled"
    assert await attempts(committed, number) == {"q1": "done", "q2": "running"}


async def test_a1779_answer_in_flight_is_kept_on_pause(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, password_hash: str
) -> None:
    """A1779: пауза, пока «в полёте» запрос «q2»: его ответ записан той же задачей — попытка
    «сделан»; «q3» не взят; исход «потерян», «на паузе»."""
    platform = Platform(during=acting(Action.PAUSE, "q2"))
    await world(password_hash, audit("a"))
    number, outcome = await run_one(committed, monkeypatch, platform)
    assert (outcome, platform.sent) == (Outcome.LOST, ["q1", "q2"])
    assert (await state())["a"][1] == "paused"
    assert await attempts(committed, number) == {"q1": "done", "q2": "done"}


async def test_a1780_resumed_audit_continues_without_repeats(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, password_hash: str
) -> None:
    """A1780 (и A1779 — «после снятия паузы вторая не запрашивается снова»): пауза при «q2» в
    полёте, снятие; новая задача K продолжает с этапа «a» из строки: «q1» и «q2» не
    запрашиваются снова, «q3» — да; итог «готов»."""
    await world(password_hash, audit("a"))
    number, _ = await run_one(committed, monkeypatch, Platform(during=acting(Action.PAUSE, "q2")))
    await by_manager(committed, number, Action.RESUME)
    again = Platform()
    listed(monkeypatch, a=again.run)
    claimed = await take(committed, job(2))
    outcome = await stages.execute(
        Work(committed, number, job(2)), time.monotonic(), stage_list.STAGES
    )
    assert (claimed.number, outcome, again.sent) == (number, Outcome.DONE, ["q3"])
    assert await attempts(committed, number) == {"q1": "done", "q2": "done", "q3": "done"}


async def resumed_by_k(engine: AsyncEngine, number: int) -> Work:
    """`m` ставит паузу и снимает её, задача K захватывает аудит."""
    await by_manager(engine, number, Action.PAUSE)
    await by_manager(engine, number, Action.RESUME)
    claimed = await take(engine, job(2))
    assert claimed.number == number, claimed
    return Work(engine, number, job(2))


async def open_for_k(engine: AsyncEngine, password_hash: str) -> tuple[int, Claim, Work]:
    """У «q1» открытая попытка задачи J; пауза снята, аудит захватила K."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    first = await grab(Work(engine, number, job(1)), "q1")
    assert first is not None and first.written, first
    return number, first, await resumed_by_k(engine, number)


async def test_a1780_an_answer_within_the_margin_is_written(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1780: K не запрашивает шаг с открытой попыткой ни сразу, ни через срок запроса, пока идёт
    запас (3 с до его конца); ответ J в запасе — записан, шаг «сделан» одной попыткой."""
    number, first, k = await open_for_k(committed, password_hash)
    at_once = await grab(k, "q1")
    await fetch(AGED, float(PAST - 3), first.number)
    in_margin = await grab(k, "q1")
    written = await stages.answer(Work(committed, number, job(1)), first.number, {"answer": "j"})
    for found in (at_once, in_margin):
        assert found is not None and (found.state, found.written) == (ClaimState.RUNNING, False)
    assert written is True
    assert await fetch(REASONS, number, "q1") == [(1, "done", None)]


async def test_a1780_an_open_attempt_past_its_limit_is_taken_again(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1780: предел — срок запроса и запас 10 с; истёк — прежняя «не удался» словами «ответа нет
    за N с», вторая взята и запрошена; поздний ответ J не записан."""
    number, first, k = await open_for_k(committed, password_hash)
    await fetch(AGED, float(PAST + 1), first.number)
    late = await grab(k, "q1")
    stale = await stages.answer(Work(committed, number, job(1)), first.number, {"answer": "j"})
    assert late is not None and (late.state, late.attempt, late.written) == (
        ClaimState.TAKEN,
        2,
        True,
    )
    assert stale is False
    assert await fetch(REASONS, number, "q1") == [
        (1, "failed", "ответа нет за 70 с"),
        (2, "running", None),
    ]


async def test_a1780_the_new_job_goes_on_from_the_stage_of_the_row(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, password_hash: str
) -> None:
    """A1780: этапы «z» и «a»; пауза на «a» — новая задача начинает с «a» из строки: «z» второй
    раз не идёт, сделанный «q1» не запрашивается."""
    ran: list[str] = []

    async def first_stage(work: Work) -> Ended:
        ran.append(work.job)
        return Ended.DONE

    number = (await world(password_hash, audit("a")))["a"]
    before = Platform(before=acting(Action.PAUSE, "q2"))
    listed(monkeypatch, z=first_stage, a=before.run)
    await take(committed, job(1), "z")
    lost = await stages.execute(
        Work(committed, number, job(1)), time.monotonic(), stage_list.STAGES
    )
    await by_manager(committed, number, Action.RESUME)
    again = Platform()
    listed(monkeypatch, z=first_stage, a=again.run)
    await take(committed, job(2), "z")
    ended = await stages.execute(
        Work(committed, number, job(2)), time.monotonic(), stage_list.STAGES
    )
    assert (lost, ended, ran) == (Outcome.LOST, Outcome.DONE, [job(1)])
    assert (before.sent, again.sent) == (["q1"], ["q2", "q3"])


async def test_a_failed_attempt_is_taken_again_up_to_the_limit_of_tries(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера (решение 8): «не удался» с «повтор поможет» — `take` берёт следующую;
    третья истекла — «попытки исчерпаны» без новой строки, а закрытие истёкшей записано."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    work = Work(committed, number, job(1))
    for attempt in (1, 2):
        step = await grab(work, "q1")
        assert step is not None and (step.attempt, step.written) == (attempt, True), step
        async with AsyncSession(committed) as session:
            await fail_step(session, step.number, "сбой сети", failure="retry")
            await session.commit()
    third = await grab(work, "q1")
    assert third is not None and (third.attempt, third.written) == (TRIES, True), third
    await fetch(AGED, float(PAST + 1), third.number)
    spent = await grab(work, "q1")
    assert spent is not None and (spent.state, spent.written) == (ClaimState.EXHAUSTED, False)
    assert await fetch(REASONS, number, "q1") == [
        (1, "failed", "сбой сети"),
        (2, "failed", "сбой сети"),
        (3, "failed", "ответа нет за 70 с"),
    ]


SECONDS = "предел попытки, с — целое от 1"
MOST = "предел попыток — целое от 1"


@pytest.mark.parametrize(
    ("seconds", "tries", "words"),
    [(0, 1, SECONDS), (True, 1, SECONDS), ("60", 1, SECONDS), (1, 0, MOST), (1, True, MOST)],
)
async def test_unfit_limits_of_an_attempt_are_refused_before_the_database(
    committed: AsyncEngine, seconds: object, tries: object, words: str
) -> None:
    """Без номера примера (L353): негодный срок запроса и негодный предел попыток — отказ словами
    поля, ни одной команды на сервер."""
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    event.listen(committed.sync_engine, "before_cursor_execute", listener)
    work = Work(committed, 1, job(1))
    try:
        with pytest.raises(AuditRefusedError) as caught:
            await stages.take(work, "answer", "q1", limit_seconds=seconds, max_attempts=tries)
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", listener)
    assert (str(caught.value), sent) == (words, [])


async def test_a1787_after_pause_the_job_writes_nothing_of_its_own(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1787: после фиксации паузы задача J пишет имя этапа «b», статус «готов» и берёт «q2» —
    каждая «потерян», в базе ничего, строки «q2» нет."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    work = Work(committed, number, job(1))
    assert await grab(work, "q1") is not None
    await by_manager(committed, number, Action.PAUSE)
    before = await state()
    lost = [
        await stages._write(work, "b", None, None),
        await stages._write(work, None, AuditStatus.DONE, None),
        await grab(work, "q2"),
    ]
    assert (lost, await state()) == ([Outcome.LOST, Outcome.LOST, None], before)
    assert await attempts(committed, number) == {"q1": "running"}


async def test_a1787_a_batch_after_pause_keeps_its_answers_and_loses_its_state(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1787: пачка после паузы — две фиксации: ответ «q1» под `hold_answer` своей фиксацией
    записан; состояние задачи (имя этапа «b») под `hold` — «потерян»; ответ в базе остаётся."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    work = Work(committed, number, job(1))
    step = await grab(work, "q1")
    assert step is not None and step.written, step
    await by_manager(committed, number, Action.PAUSE)
    answered = await stages.answer(work, step.number, {"answer": "q1"})
    state_written = await stages._write(work, "b", None, None)
    assert (answered, state_written) == (True, Outcome.LOST)
    assert (await state())["a"][3] == "a"
    assert await attempts(committed, number) == {"q1": "done"}


@pytest.mark.parametrize("order", ["paused", "resumed", "claimed"])
async def test_a1787_the_started_answer_is_written_and_asked_once(
    committed: AsyncEngine, password_hash: str, order: str
) -> None:
    """A1787 (вопрос владельца 2): строка «q1» задачи J зафиксирована до паузы; её ответ приходит
    на паузе, после снятия паузы или после захвата задачей K. Во всех трёх порядках ответ
    записан, у шага одна попытка — один запрос, K шаг не запрашивает."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    j = Work(committed, number, job(1))
    step = await grab(j, "q1")
    assert step is not None and step.written, step
    await by_manager(committed, number, Action.PAUSE)
    written = []
    if order == "paused":
        written.append(await stages.answer(j, step.number, {"answer": "q1"}))
    await by_manager(committed, number, Action.RESUME)
    if order == "resumed":
        written.append(await stages.answer(j, step.number, {"answer": "q1"}))
    claimed = await take(committed, job(2))
    asked = await grab(Work(committed, number, job(2)), "q1")
    if order == "claimed":
        written.append(await stages.answer(j, step.number, {"answer": "q1"}))
    assert (claimed.number, written) == (number, [True])
    assert asked is not None and asked.written is False, asked
    assert await fetch(REASONS, number, "q1") == [(1, "done", None)]


@pytest.mark.parametrize(("status", "kept"), [("failed", True), ("done", False)])
async def test_a1787_a_failed_audit_keeps_the_answer_and_a_done_one_does_not(
    committed: AsyncEngine, password_hash: str, status: str, kept: bool
) -> None:
    """A1787 (список «кто держит ответ» спеки): «остановлен сбоем» ответ начатой попытки
    принимает — повтор продолжит с него; «готов» — нет."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    j = Work(committed, number, job(1))
    step = await grab(j, "q1")
    assert step is not None and step.written, step
    await fetch("UPDATE audits SET status = $1 WHERE id = $2", status, number)
    written = await stages.answer(j, step.number, {"answer": "q1"})
    after = "done" if kept else "running"
    assert (written, await attempts(committed, number)) == (kept, {"q1": after})


async def test_a1787_an_answer_waits_for_an_uncommitted_cancel(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1787: отмена `m` держит строку незафиксированной — ответ ждёт её (`hold_answer` под
    замком, а не чтением) и после фиксации не записан."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    j = Work(committed, number, job(1))
    step = await grab(j, "q1")
    assert step is not None and step.written, step
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await act(session, ACTORS["m"], number, Action.CANCEL, at=AT)
        answering = asyncio.create_task(stages.answer(j, step.number, {"answer": "q1"}))
        waiters = await dbtools.row_waiters()
        await session.commit()
    written = await asyncio.wait_for(answering, timeout=15)
    assert (waiters, written) == (1, False)
    assert await attempts(committed, number) == {"q1": "running"}


@pytest.mark.parametrize(("status", "action"), [("review", None), ("cancelled", Action.CANCEL)])
async def test_a1787_review_and_cancelled_hold_no_answer(
    committed: AsyncEngine, password_hash: str, status: str, action: Action | None
) -> None:
    """A1787: ответ начатой попытки у «ждёт подтверждения» и после отмены `m` — не записан,
    попытка «в работе»; `hold_answer` держит только «в очереди», «в работе», «на паузе» и
    «остановлен сбоем»."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    j = Work(committed, number, job(1))
    step = await grab(j, "q1")
    assert step is not None and step.written, step
    if action is None:
        await fetch("UPDATE audits SET status = $1 WHERE id = $2", status, number)
    else:
        await by_manager(committed, number, action)
    written = await stages.answer(j, step.number, {"answer": "q1"})
    assert (written, (await state())["a"][1]) == (False, status)
    assert await attempts(committed, number) == {"q1": "running"}


async def test_a1788_parallel_attempts_against_a_pause_send_only_what_they_took(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1788: обход берёт 20 попыток — 10 разом, затем ещё 10 разом против паузы `m`. Запросов
    ровно столько, сколько строк попыток; каждая строка — «сделан» (ответы начатых записаны на
    паузе); строк после фиксации паузы не прибавилось; первые 10 — все."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    work = Work(committed, number, job(1))
    sent: list[str] = []

    async def page(target: str) -> None:
        step = await grab(work, target, "page")
        if step is None:
            return
        sent.append(target)
        await asyncio.sleep(0)
        assert await stages.answer(work, step.number, {"page": target})

    async def pause() -> int:
        await by_manager(committed, number, Action.PAUSE)
        return len(await attempts(committed, number))

    await asyncio.gather(*(page(f"p{i:02}") for i in range(10)))
    *_, at_pause = await asyncio.gather(*(page(f"p{i:02}") for i in range(10, 20)), pause())
    rows = await attempts(committed, number)
    assert (sorted(sent), at_pause) == (sorted(rows), len(rows))
    assert set(rows.values()) == {"done"}
    assert {f"p{i:02}" for i in range(10)} <= set(rows)
    assert (await state())["a"][1] == "paused"


async def test_a1788_attempts_waiting_for_the_pause_are_all_refused(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1788, заданным порядком: 10 попыток взяты и «в полёте», пауза `m` держит строку
    незафиксированной, ещё 10 взятий ждут её — после фиксации ни строки, ни запроса; ответы
    первых 10 записаны на паузе."""
    number = (await world(password_hash, audit("a", **RUNNING)))["a"]
    work = Work(committed, number, job(1))
    flying = {f"p{i:02}": await grab(work, f"p{i:02}", "page") for i in range(10)}
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await act(session, ACTORS["m"], number, Action.PAUSE, at=AT)
        late = [asyncio.create_task(grab(work, f"p{i:02}", "page")) for i in range(10, 20)]
        waiters = await dbtools.row_waiters(10)
        await session.commit()
    refused = await asyncio.wait_for(asyncio.gather(*late), timeout=15)
    for target, step in flying.items():
        assert step is not None and step.written, target
        assert await stages.answer(work, step.number, {"page": target}), target
    assert (waiters, refused) == (10, [None] * 10)
    assert await attempts(committed, number) == dict.fromkeys(flying, "done")
