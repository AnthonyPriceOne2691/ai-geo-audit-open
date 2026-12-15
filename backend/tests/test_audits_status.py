"""Смена статуса аудита (A354–A357, A460): `change_status` в транзакции вызывающего на настоящих
фиксациях. № 1 по П создаёт `create_audit`, прочие статусы ставит сырая команда с фиксацией;
счётчик аудитов — с 1 (`arrange`, L297). Своя запись вызывающего до вызова — строка Z помощника
`caller_session`: после фиксации теста она цела, если функция не сорвала и не откатила
транзакцию. Замок `AUDIT_START` держит соединение теста (`holding` Ч3.1), ожидание видно в
`pg_locks`. Тексты — литералами спеки (L36). Автор смены `by` и его строка журнала — Ч3.9б
(A964); учётка `m` — сырая вставка."""

from __future__ import annotations

import asyncio
import contextlib
import itertools
from collections.abc import Iterator
from typing import Any
from unittest.mock import ANY

import dbtools
import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import SAME, SHOWN, P, arrange, execute, holders, run
from test_audits_models import insert_committed
from test_audits_races import holding
from test_sets_models import connect, fetch

from ai_geo_audit.audits import create, status
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.storage import locks

#: Семь статусов по порядку `AuditStatus` — их слова.
WORDS = {
    "queued": "в очереди",
    "running": "в работе",
    "paused": "на паузе",
    "review": "ждёт подтверждения",
    "done": "готов",
    "cancelled": "отменён",
    "failed": "остановлен сбоем",
}
#: Таблица переходов спеки — 14 пар по её порядку; из «готов» и «отменён» переходов нет.
ALLOWED = {
    "queued": ("running", "paused", "cancelled"),
    "running": ("queued", "paused", "review", "done", "cancelled", "failed"),
    "paused": ("queued", "cancelled"),
    "review": ("queued", "cancelled"),
    "done": (),
    "cancelled": (),
    "failed": ("queued",),
}
SET_STATUS = "UPDATE audits SET status = $1 WHERE id = $2"
CHANGED = "статус сменён: аудит № 1 — «{}»"
NOT_CHANGED = "статус не сменён: аудит № 1 сейчас «{}» — перечитайте аудит"
NOT_ALLOWED = "переход «{0}» → «{1}» не разрешён: из «{0}» — {2}"
FINAL = "переход «{0}» → «{1}» не разрешён: из «{0}» переходов нет"
NO_STATUS = "статуса «lost» нет — статусы: queued, running, paused, review, done, cancelled, failed"
LISTED = (
    "статуса «['running']» нет — статусы: queued, running, paused, review, done, cancelled, failed"
)
FOREIGN = "аудит — объект этой сессии: загрузите его в ней"
NOT_RETURNED = (
    f"аудит № 1 не возвращён: такой же аудит уже идёт: № 2, в очереди, {SHOWN}"
    " — дождитесь его конца или отмените его"
)
BUSY = "аудиты сейчас пишет другая запись — повторите позже"
BAD_BY = "автор смены «{}» не годен: номер учётки — целое от 1 до 2^63−1 или None — сервис"
#: Учётка `m` — Руководитель с номером 1: граница `by` снизу.
M: tuple[str, dict[str, Any]] = (
    "users",
    {"id": 1, "email": "m@example.test", "role": "manager", "password_hash": "$argon2id$m"},
)
TRAIL = (
    "SELECT from_status, to_status, author_id, at FROM audit_transitions"
    " WHERE from_status IS NOT NULL ORDER BY id"
)
AUTHOR = "SELECT NULLIF(current_setting('ai_geo_audit.author', true), '')"
#: Два возврата спеки — в незаконченные из статуса вне них; только они берут замок `AUDIT_START`.
RETURNS = (("review", "queued"), ("failed", "queued"))
#: П с другой частью тройки: домен, язык, страна (пары — как у `arrange` Ч3.1).
OTHERS = (
    {"domain": "example.org", "priority_pages": ["https://example.org/"]},
    {"language": "en"},
    {"country": "PL"},
)
Said = tuple[int, str, str, bool] | str


async def first(engine: AsyncEngine, value: str | None = None) -> int:
    """№ 1 по П созданием Ч3.1; статус `value` — сырой командой с фиксацией; id версии v1."""
    v1 = await arrange(engine)
    async with AsyncSession(engine) as session:
        await create.create_audit(session, P, set_version_id=v1)
    if value is not None:
        await execute(SET_STATUS, value, 1)
    return v1


async def in_base() -> str:
    """Статус № 1 в базе — новым соединением, то есть зафиксированный."""
    conn = await connect()
    try:
        found: str = await conn.fetchval("SELECT status FROM audits WHERE id = 1")
        return found
    finally:
        await conn.close()


async def attempt(session: AsyncSession, audit: object, to: object, **author: object) -> Said:
    """`change_status`: исход — кортежем (номер, статус, слова, записан ли), отказ — текстом;
    `by` — именем в `author`, без него — как до Ч3.9б."""
    try:
        done = await status.change_status(session, audit, to, **author)
    except AuditRefusedError as refused:
        return str(refused)
    return (done.number, str(done.status), done.words, done.written)


@contextlib.contextmanager
def statements(engine: AsyncEngine) -> Iterator[list[str]]:
    """Команды, ушедшие на сервер через движок внутри блока."""
    sent: list[str] = []

    def note(*args: object) -> None:
        sent.append(str(args[2]))

    event.listen(engine.sync_engine, "before_cursor_execute", note)
    try:
        yield sent
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", note)


def expected(source: str, target: str) -> tuple[Said, str]:
    """Исход пары по таблице спеки и статус в базе после фиксации."""
    allowed = ALLOWED[source]
    if target in allowed:
        return (1, target, CHANGED.format(WORDS[target]), True), target
    if not allowed:
        return FINAL.format(WORDS[source], WORDS[target]), source
    names = ", ".join(f"«{WORDS[name]}»" for name in allowed)
    return NOT_ALLOWED.format(WORDS[source], WORDS[target], names), source


async def test_a354_only_the_table_pairs_change_the_status(committed: AsyncEngine) -> None:
    """A354: № 1 в каждом из семи статусов и каждый из семи `to` — 49 пар: 14 пар таблицы меняют
    статус в базе, прочие 35 — отказ с разрешёнными по таблице, без запроса к базе, статус
    прежний."""
    await first(committed)
    said = []
    wanted = []
    for source, target in itertools.product(WORDS, WORDS):
        await execute(SET_STATUS, source, 1)
        async with AsyncSession(committed, expire_on_commit=False) as session:
            audit = await session.get(Audit, 1)
            with statements(committed) as sent:
                outcome = await attempt(session, audit, target)
            await session.commit()
        said.append((source, target, outcome, await in_base(), isinstance(outcome, str), sent))
        result, base = expected(source, target)
        refused = isinstance(result, str)
        wanted.append((source, target, result, base, refused, [] if refused else sent))
    assert said == wanted


async def test_a354_refusals_in_words_keep_the_callers_record(committed: AsyncEngine) -> None:
    """A354: `to="lost"` — отказ со списком статусов; отказ пары «в очереди» → «готов» не трогает
    записанного вызывающим до вызова (Z); отказ «в работе» → «в работе» — полным текстом."""
    await first(committed)
    async with dbtools.caller_session(committed) as session:
        audit = await session.get(Audit, 1)
        await dbtools.write_z(session)
        lost = await attempt(session, audit, "lost")
        done = await attempt(session, audit, "done")
        await session.commit()
        kept = await dbtools.z_rows(session)
    await execute(SET_STATUS, "running", 1)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        audit = await session.get(Audit, 1)
        same = await attempt(session, audit, "running")
    assert lost == NO_STATUS
    assert done == (
        "переход «в очереди» → «готов» не разрешён: из «в очереди» — «в работе», «на паузе»,"
        " «отменён»"
    )
    assert kept == 1
    assert same == (
        "переход «в работе» → «в работе» не разрешён: из «в работе» — «в очереди», «на паузе»,"
        " «ждёт подтверждения», «готов», «отменён», «остановлен сбоем»"
    )
    assert await in_base() == "running"


async def test_a355_a_status_changed_meanwhile_is_not_overwritten(
    committed: AsyncEngine,
) -> None:
    """A355: № 1 «в очереди» загружен вызывающим, другое соединение ставит «на паузе» и фиксирует
    — исход без записи, объект — «на паузе» без перечитывания, запись вызывающего цела (Z)."""
    await first(committed)
    async with dbtools.caller_session(committed) as session:
        audit = await session.get(Audit, 1)
        await dbtools.write_z(session)
        await execute(SET_STATUS, "paused", 1)
        outcome = await attempt(session, audit, "running")
        seen = str(audit.status)  # type: ignore[union-attr]
        await session.commit()
        kept = await dbtools.z_rows(session)
    assert outcome == (1, "paused", NOT_CHANGED.format("на паузе"), False)
    assert (seen, kept) == ("paused", 1)
    assert await in_base() == "paused"


async def test_a355_the_callers_rollback_undoes_the_change(committed: AsyncEngine) -> None:
    """A355: «в очереди» → «в работе» и откат вызывающего — в базе снова «в очереди»."""
    await first(committed)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        audit = await session.get(Audit, 1)
        outcome = await attempt(session, audit, "running")
        await session.rollback()
    assert outcome == (1, "running", CHANGED.format("в работе"), True)
    assert await in_base() == "queued"


async def test_a356_two_changes_at_once_make_one(committed: AsyncEngine) -> None:
    """A356: строку № 1 «в работе» держит соединение теста, две сессии меняют статус — «на паузе»
    и «отменён» — и ждут её; после фиксации теста одна меняет, другая — исход без записи."""
    await first(committed, "running")
    holder = await connect()
    held = holder.transaction()
    await held.start()
    await holder.execute("SELECT id FROM audits WHERE id = 1 FOR UPDATE")

    async def change(to: str) -> Said:
        async with AsyncSession(committed, expire_on_commit=False) as session:
            audit = await session.get(Audit, 1)
            outcome = await attempt(session, audit, to)
            await session.commit()
            return outcome

    calls = [asyncio.create_task(change(to)) for to in ("paused", "cancelled")]
    try:
        waiting = await dbtools.row_waiters(at_least=2)
    finally:
        await held.commit()
        await holder.close()
    outcomes = set(await asyncio.gather(*calls))
    won = await in_base()
    assert waiting == 2
    assert won in ("paused", "cancelled")
    assert outcomes == {
        (1, won, CHANGED.format(WORDS[won]), True),
        (1, won, NOT_CHANGED.format(WORDS[won]), False),
    }


async def test_a357_the_object_carries_the_status_from_the_base(committed: AsyncEngine) -> None:
    """A357: «в очереди» → «в работе», затем тем же объектом без перечитывания → «на паузе»:
    условный UPDATE ушёл с прежним статусом из объекта (урок об условной смене)."""
    await first(committed)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        audit = await session.get(Audit, 1)
        running = await attempt(session, audit, "running")
        seen = str(audit.status)  # type: ignore[union-attr]
        paused = await attempt(session, audit, "paused")
        await session.commit()
    assert running == (1, "running", CHANGED.format("в работе"), True)
    assert seen == "running"
    assert paused == (1, "paused", CHANGED.format("на паузе"), True)
    assert await in_base() == "paused"


async def test_a357_a_foreign_object_and_a_number_are_refused(committed: AsyncEngine) -> None:
    """A357: объект № 1, загруженный другой сессией, и номер `1` вместо объекта — отказ; у номера
    запись вызывающего цела (Z)."""
    await first(committed)
    async with AsyncSession(committed, expire_on_commit=False) as other:
        foreign = await other.get(Audit, 1)
        async with dbtools.caller_session(committed) as session:
            alien = await attempt(session, foreign, "running")
            await dbtools.write_z(session)
            number = await attempt(session, 1, "running")
            await session.commit()
            kept = await dbtools.z_rows(session)
    assert (alien, number, kept) == (FOREIGN, FOREIGN, 1)
    assert await in_base() == "queued"


async def test_the_change_writes_only_its_own_audit(committed: AsyncEngine) -> None:
    """Сверх строк примеров (решение ведущей 2026-12-08): № 1 по П и № 2 по П с языком `en` —
    оба «в очереди»; № 1 → «в работе» меняет только № 1, № 2 остаётся «в очереди»: условный
    UPDATE ищет строку по номеру аудита, а не по одному прежнему статусу."""
    v1 = await first(committed)
    async with AsyncSession(committed) as session:
        await create.create_audit(session, P | {"language": "en"}, set_version_id=v1)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        audit = await session.get(Audit, 1)
        outcome = await attempt(session, audit, "running")
        await session.commit()
    conn = await connect()
    try:
        found = await conn.fetch("SELECT id, status FROM audits ORDER BY id")
    finally:
        await conn.close()
    assert (outcome, [tuple(row) for row in found]) == (
        (1, "running", CHANGED.format("в работе"), True),
        [(1, "running"), (2, "queued")],
    )


@pytest.mark.parametrize(("source", "to"), [("review", "queued"), ("failed", "queued")])
async def test_a460_a_return_waits_for_the_same_to_end(
    committed: AsyncEngine, source: str, to: str
) -> None:
    """A460: № 1 «ждёт подтверждения» (отдельно — «остановлен сбоем») и № 2 той же тройки «в
    очереди»: возврат № 1 — без записи «не возвращён» с № 2, № 1 прежний, запись вызывающего цела
    (Z); № 2 «отменён» — возврат проходит."""
    v1 = await first(committed, source)
    async with AsyncSession(committed) as session:
        await create.create_audit(session, P, set_version_id=v1)
    async with dbtools.caller_session(committed) as session:
        audit = await session.get(Audit, 1)
        await dbtools.write_z(session)
        refused = await attempt(session, audit, to)
        await session.commit()
        kept = await dbtools.z_rows(session)
    left = await in_base()
    await execute(SET_STATUS, "cancelled", 2)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        audit = await session.get(Audit, 1)
        returned = await attempt(session, audit, to)
        await session.commit()
    assert (refused, left, kept) == ((1, source, NOT_RETURNED, False), source, 1)
    assert returned == (1, to, CHANGED.format(WORDS[to]), True)
    assert await in_base() == to


async def test_a460_a_busy_lock_refuses_and_keeps_the_transaction(committed: AsyncEngine) -> None:
    """A460: замок `AUDIT_START` держит соединение теста — возврат № 1 из «ждёт подтверждения» —
    отказ «другая запись», статус прежний; следующий запрос в транзакции вызывающего проходит, и
    фиксация сохраняет обе строки Z."""
    await first(committed, "review")
    async with holding(), dbtools.caller_session(committed) as session:
        audit = await session.get(Audit, 1)
        await dbtools.write_z(session)
        busy = await attempt(session, audit, "queued")
        await dbtools.write_z(session)
        await session.commit()
        kept = await dbtools.z_rows(session)
    assert (busy, kept) == (BUSY, 2)
    assert await in_base() == "review"


async def test_a460_a_stale_object_is_not_the_same_as_itself(committed: AsyncEngine) -> None:
    """A460: объект № 1 «ждёт подтверждения» загружен вызывающим, другое соединение ставит № 1 «в
    работе» и фиксирует, других аудитов нет, возврат «в очередь» — без записи «не сменён» со
    статусом из базы, а не «не возвращён» с № 1."""
    await first(committed, "review")
    async with AsyncSession(committed, expire_on_commit=False) as session:
        audit = await session.get(Audit, 1)
        await execute(SET_STATUS, "running", 1)
        stale = await attempt(session, audit, "queued")
        await session.commit()
    assert stale == (1, "running", NOT_CHANGED.format("в работе"), False)


async def test_a460_a_return_holds_creation_until_commit(committed: AsyncEngine) -> None:
    """A460: вызывающий вернул № 1 «в очередь» без фиксации — `create_audit(П)` другой сессией
    ждёт замок (виден в `pg_locks`); вызывающий фиксирует — создание без записи «такой же аудит
    уже идёт: № 1, в очереди»; держателей `AUDIT_START` после — 0."""
    v1 = await first(committed, "review")
    async with AsyncSession(committed, expire_on_commit=False) as session:
        audit = await session.get(Audit, 1)
        returned = await attempt(session, audit, "queued")
        creation = asyncio.create_task(run(committed, v1))
        waiting = await dbtools.lock_waiters(locks.AUDIT_START)
        await session.commit()
    said, _, _ = await creation
    left = await holders()
    assert returned == (1, "queued", CHANGED.format("в очереди"), True)
    assert (waiting, said, left) == (1, (1, "queued", SAME.format("в очереди"), False), 0)


async def test_the_input_is_checked_in_spec_order_before_the_base(committed: AsyncEngine) -> None:
    """Сверх строк примеров (решение ведущей 2026-12-08): шаги 1 → 2 → 3 спеки — по порядку и до
    базы. Номер с `to="lost"` — «статуса нет»; объект другой сессии с парой не по таблице «в
    очереди» → «готов» — «объект этой сессии»; номер и объект другой сессии с «в работе» —
    «объект этой сессии»; список вместо строки — «статуса нет». Все пять — без команд на сервер
    в сессии, куда № 1 ещё не загружен: иначе чтение по номеру взяло бы его из карты сессии без
    команды. Затем `AuditStatus.RUNNING` — значение спеки наравне со строкой — меняет статус."""
    await first(committed)
    async with (
        AsyncSession(committed, expire_on_commit=False) as other,
        AsyncSession(committed, expire_on_commit=False) as session,
    ):
        foreign = await other.get(Audit, 1)
        with statements(committed) as sent:
            refused = [
                await attempt(session, 1, "lost"),
                await attempt(session, foreign, "done"),
                await attempt(session, 1, "running"),
                await attempt(session, foreign, "running"),
                await attempt(session, foreign, ["running"]),
            ]
        audit = await session.get(Audit, 1)
        member = await attempt(session, audit, AuditStatus.RUNNING)
        await session.commit()
    assert refused == [NO_STATUS, FOREIGN, FOREIGN, FOREIGN, LISTED]
    assert sent == []
    assert member == (1, "running", CHANGED.format("в работе"), True)


async def test_only_the_two_returns_take_the_lock(committed: AsyncEngine) -> None:
    """Сверх строк примеров (решение ведущей 2026-12-08): замок `AUDIT_START` держит соединение
    теста — 12 пар таблицы, кроме двух возвратов, меняют статус, оба возврата — отказ «другая
    запись»: замок, а за ним поиск «такого же», — только у возвратов. Прежний статус пары ставит
    сама сессия вызывающего в своей транзакции, все пары — на одном её соединении."""
    await first(committed)
    pairs = [(source, target) for source, targets in ALLOWED.items() for target in targets]
    said = []
    async with holding(), dbtools.caller_session(committed) as session:
        audit = await session.get(Audit, 1)
        for source, target in pairs:
            await session.execute(text("UPDATE audits SET status = :s WHERE id = 1"), {"s": source})
            await session.refresh(audit, ["status"])
            said.append(await attempt(session, audit, target))
            await session.commit()
    assert said == [
        BUSY if pair in RETURNS else (1, pair[1], CHANGED.format(WORDS[pair[1]]), True)
        for pair in pairs
    ]


async def test_a_return_looks_at_the_whole_triple_and_frees_the_lock(
    committed: AsyncEngine,
) -> None:
    """Сверх строк примеров (решение ведущей 2026-12-08): № 1 «ждёт подтверждения» по П, №№ 2–4
    «в очереди» — П с другим доменом, языком и страной: возврат № 1 «в очередь» сменён — «такой
    же» сверяет всю тройку. Сразу после фиксации, пока соединение вызывающего открыто,
    держателей `AUDIT_START` 0: замок — транзакции, а не соединения."""
    v1 = await first(committed, "review")
    async with AsyncSession(committed) as session:
        for other in OTHERS:
            await create.create_audit(session, P | other, set_version_id=v1)
    async with dbtools.caller_session(committed) as session:
        audit = await session.get(Audit, 1)
        returned = await attempt(session, audit, "queued")
        await session.commit()
        left = await holders()
    assert returned == (1, "queued", CHANGED.format("в очереди"), True)
    assert left == 0


async def test_the_outcomes_without_a_write_do_not_commit(committed: AsyncEngine) -> None:
    """Сверх строк примеров (решение ведущей 2026-12-08): все выходы без записи — «статуса нет»,
    номер, объект другой сессии, пара не по таблице, из «готов», «не сменён», «другая запись» и
    «не возвращён»; после каждого откат вызывающего снимает его строку Z: внутри нет фиксации
    (её не видит `statements`)."""
    v1 = await first(committed)
    outcomes: list[tuple[Said, int]] = []
    async with AsyncSession(committed, expire_on_commit=False) as other:
        foreign = await other.get(Audit, 1)
        async with dbtools.caller_session(committed) as session:
            audit = await session.get(Audit, 1)

            async def rolled_back(what: object, to: str) -> None:
                await dbtools.write_z(session)
                said = await attempt(session, what, to)
                await session.rollback()
                outcomes.append((said, await dbtools.z_rows(session)))
                await session.refresh(audit)

            for what, to in ((audit, "lost"), (1, "running"), (foreign, "running")):
                await rolled_back(what, to)
            await rolled_back(audit, "done")
            await execute(SET_STATUS, "paused", 1)
            await rolled_back(audit, "running")
            await execute(SET_STATUS, "done", 1)
            await session.refresh(audit)
            await rolled_back(audit, "queued")
            await execute(SET_STATUS, "review", 1)
            await session.refresh(audit)
            async with holding():
                await rolled_back(audit, "queued")
            async with AsyncSession(committed) as creating:
                await create.create_audit(creating, P, set_version_id=v1)
            await rolled_back(audit, "queued")
    assert outcomes == [
        (NO_STATUS, 0),
        (FOREIGN, 0),
        (FOREIGN, 0),
        (expected("queued", "done")[0], 0),
        ((1, "paused", NOT_CHANGED.format("на паузе"), False), 0),
        (expected("done", "queued")[0], 0),
        (BUSY, 0),
        ((1, "review", NOT_RETURNED, False), 0),
    ]


async def test_the_change_leaves_the_other_fields_of_the_object(committed: AsyncEngine) -> None:
    """Сверх строк примеров (решение ведущей 2026-12-08): вызывающий загрузил № 1 «в очереди» с
    режимом `economy`, другое соединение ставит `urgent` и фиксирует; № 1 → «в работе» сменён, а
    режим в объекте прежний: из базы в объект перечитан только статус (урок об условной смене)."""
    await first(committed)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        audit = await session.get(Audit, 1)
        await execute("UPDATE audits SET mode = 'urgent' WHERE id = 1")
        outcome = await attempt(session, audit, "running")
        mode = str(audit.mode)  # type: ignore[union-attr]
        await session.commit()
    assert outcome == (1, "running", CHANGED.format("в работе"), True)
    assert mode == "economy"


async def test_a964_the_author_lands_in_the_journal_only_with_a_write(
    committed: AsyncEngine,
) -> None:
    """A964 и П3: смены с `by` = `m` — откат вызывающего после записи, отказ пары «в очереди →
    готов», «не сменён» после чужой сырой смены — строк журнала нет; запись «на паузе → в
    очереди» — строка с `m` и временем своей транзакции; строка чужой сырой смены — без автора.
    Автор — настройка транзакции: на том же соединении после фиксации её нет."""
    await first(committed)
    await insert_committed(M)
    async with dbtools.caller_session(committed) as session:
        audit = await session.get_one(Audit, 1)
        rolled = await attempt(session, audit, "running", by=1)
        await session.rollback()
        await session.refresh(audit)
        pair = await attempt(session, audit, "done", by=1)
        await execute(SET_STATUS, "paused", 1)
        stale = await attempt(session, audit, "running", by=1)
        written = await attempt(session, audit, "queued", by=1)
        moment = (await session.execute(text("SELECT now()"))).scalar_one()
        await session.commit()
        left = (await session.execute(text(AUTHOR))).scalar_one()
    assert (rolled, pair) == (
        (1, "running", CHANGED.format("в работе"), True),
        expected("queued", "done")[0],
    )
    assert (stale, written, left) == (
        (1, "paused", NOT_CHANGED.format("на паузе"), False),
        (1, "queued", CHANGED.format("в очереди"), True),
        None,
    )
    assert await fetch(TRAIL) == [("queued", "paused", None, ANY), ("paused", "queued", 1, moment)]


async def test_a964_an_unfit_author_is_refused_at_step_one_before_the_base(
    committed: AsyncEngine,
) -> None:
    """A964 и П2: `by` `0`, `True`, `"7"` и 2^63 — отказ до базы (верхняя граница — решение 7
    третьей). `by` судится шагом 1 после `to` и раньше объекта: номер вместо аудита в сессии, куда
    № 1 не загружен (L353), — отказ о `by`, при `"lost"` — о статусе. 2^63−1 проверку проходит и
    упирается во внешний ключ учётки."""
    await first(committed)
    unfit = (0, True, "7", 2**63)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        with statements(committed) as sent:
            refused = [await attempt(session, 1, "running", by=by) for by in unfit]
            lost = await attempt(session, 1, "lost", by=0)
        audit = await session.get_one(Audit, 1)
        with pytest.raises(IntegrityError):
            await attempt(session, audit, "running", by=2**63 - 1)
    assert (refused, lost, sent) == ([BAD_BY.format(by) for by in unfit], NO_STATUS, [])
