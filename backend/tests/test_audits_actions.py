"""Действия с аудитом по ролям (Ч3.5а; A1751–A1766, A1771, A1772, A1783, A1784, A1786): одна
таблица «кто что может» (`allowed`), действие в транзакции вызывающего (`act`), колонки паузы,
выключатель «Пауза для Юзеров», запись журнала действий той же транзакцией.

Аудиты и учётки ставят сырые вставки с фиксацией (`test_audits_claim`, `test_audits_models`);
действие — своя сессия теста и фиксация, как у вызывающего; состояние — новым соединением.
Учётки: `u`, `u2` — Юзеры, `m` — Руководитель, `a` — Админ, `x` — отключённый Юзер."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import asyncpg
import dbtools
import passtools
import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import T0, audit, job, state, take
from test_audits_models import BASE, insert_committed

from ai_geo_audit.access import journal
from ai_geo_audit.access.models import JournalAction
from ai_geo_audit.access.refusals import SignedOutError
from ai_geo_audit.access.rights import DISABLED, Actor, Right, Role
from ai_geo_audit.audits.actions import (
    Acted,
    Action,
    ActionRefusedError,
    Refused,
    Seen,
    act,
    allowed,
    can_cancel,
    cancel_queue,
    set_user_pause,
)
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import WORDS, AuditStatus, PauseReason
from ai_geo_audit.settings import values
from ai_geo_audit.storage import locks

password_hash = passtools.password_hash

AT = datetime(2026, 12, 15, 10, tzinfo=UTC)
_S = AuditStatus
#: Учётки примеров: номер и `Actor`.
ACTORS = {
    "u": Actor(1, Role.user, True),
    "u2": Actor(2, Role.user, True),
    "m": Actor(3, Role.manager, True),
    "a": Actor(4, Role.admin, True),
    "x": Actor(5, Role.user, False),
}
#: Тексты спеки, «Кто что может» и вопрос владельца 1.
CANCEL_ROLE = "Отменять аудиты могут только Руководитель и Админ"
SWITCH_ROLE = "Включать и выключать паузу Юзерам могут только Руководитель и Админ"
PAUSE_OFF = "Пауза для Юзеров выключена — обратитесь к Руководителю"
CONFLICT = "Это уже изменено — обновите страницу"
PAUSE_COLUMNS = "SELECT pause_reason, paused_by, paused_role FROM audits WHERE id = $1"
JOURNAL = "SELECT author, action, subject, details FROM audit_log ORDER BY id"


def users(hash_: str) -> tuple[tuple[str, dict[str, Any]], ...]:
    """Строки `users` пяти учёток примеров."""
    return tuple(
        (
            "users",
            {
                "id": actor.user_id,
                "email": f"{name}@example.test",
                "role": actor.role.value,
                "password_hash": hash_,
                "is_active": actor.is_active,
            },
        )
        for name, actor in ACTORS.items()
    )


async def world(hash_: str, *audits: tuple[str, dict[str, Any]]) -> dict[str, int]:
    """Набор, редакция, пять учёток и аудиты — одной фиксацией; номера аудитов по имени."""
    await insert_committed(*BASE, *users(hash_), *audits)
    return {name: found[0] for name, found in (await state()).items()}


async def do(engine: AsyncEngine, who: str, number: int, action: Action) -> Acted:
    """Действие учётки `who` и фиксация вызывающего."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        acted = await act(session, ACTORS[who], number, action, at=AT)
        await session.commit()
    return acted


async def refused(engine: AsyncEngine, who: str, number: int, action: Action) -> tuple[str, str]:
    """Отказ действия: вид и слова; транзакцию вызывающий откатывает."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        with pytest.raises(ActionRefusedError) as caught:
            await act(session, ACTORS[who], number, action, at=AT)
        await session.rollback()
    return caught.value.kind, caught.value.words


async def switch(engine: AsyncEngine, value: bool) -> None:
    """Выключатель «Пауза для Юзеров» — версией настройки, мимо проверки роли."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        await values.put_setting(session, "user_pause", value)
        await session.commit()


async def fetch(query: str, *args: object) -> list[tuple[Any, ...]]:
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return [tuple(found) for found in await conn.fetch(query, *args)]
    finally:
        await conn.close()


async def paused_columns(number: int) -> tuple[Any, ...]:
    return (await fetch(PAUSE_COLUMNS, number))[0]


async def entries() -> list[tuple[Any, ...]]:
    """Записи журнала действий: автор, действие, предмет, подробности (JSON текстом)."""
    return await fetch(JOURNAL)


def entry(who: str, action: str, number: int | None, details: str) -> tuple[Any, ...]:
    subject = None if number is None else f"audit:{number}"
    return (f"user:{ACTORS[who].user_id}", action, subject, details)


def changed(number: int, status: AuditStatus, *, ring: bool) -> Acted:
    words = f"статус сменён: аудит № {number} — «{WORDS[status]}»"
    return Acted(number, status, words, ring)


# --- Критерий 1. Таблица прав — одна.

#: Таблица спеки строками: статус, кто поставил паузу; Юзер при включённом выключателе, Юзер при
#: выключенном, Руководитель и Админ.
TABLE: tuple[tuple[AuditStatus, str | None, str, str, str], ...] = (
    (_S.QUEUED, None, "pause", "", "pause cancel"),
    (_S.RUNNING, None, "pause", "", "pause cancel"),
    (_S.PAUSED, "user", "resume", "", "resume cancel"),
    (_S.PAUSED, "manager", "", "", "resume cancel"),
    (_S.PAUSED, "admin", "", "", "resume cancel"),
    (_S.PAUSED, None, "", "", "resume cancel"),
    (_S.FAILED, None, "retry", "retry", "retry"),
    (_S.REVIEW, None, "", "", ""),
    (_S.DONE, None, "", "", ""),
    (_S.CANCELLED, None, "", "", ""),
)


def seen(status: AuditStatus, by: str | None) -> Seen:
    if status is not _S.PAUSED or by is None:
        return Seen(status, None, None)
    return Seen(status, PauseReason.PERSON, Role(by))


def listed(words: str) -> tuple[Action, ...]:
    return tuple(Action(word) for word in words.split())


@pytest.mark.parametrize("row", TABLE, ids=[f"{r[0]}-{r[1]}" for r in TABLE])
def test_a1751_allowed_follows_the_table(
    row: tuple[AuditStatus, str | None, str, str, str],
) -> None:
    """A1751: `allowed` для `u`, `m`, `a`, `x` × статус × выключатель × вид паузы — ровно по
    таблице спеки; у отключённой учётки — пусто при любом выключателе."""
    status, by, user_on, user_off, managers = row
    view = seen(status, by)
    found = {
        (who, on): allowed(ACTORS[who], view, on)
        for who in ("u", "m", "a", "x")
        for on in (True, False)
    }
    assert found == {
        ("u", True): listed(user_on),
        ("u", False): listed(user_off),
        ("m", True): listed(managers),
        ("m", False): listed(managers),
        ("a", True): listed(managers),
        ("a", False): listed(managers),
        ("x", True): (),
        ("x", False): (),
    }


def test_a1752_cancel_is_a_role_check() -> None:
    """A1752: `can_cancel` — Руководитель и Админ; личное «нет» на каждое из пяти прав роль не
    меняет; отключённая учётка не может ничего."""
    stripped = Actor(3, Role.manager, True, dict.fromkeys(Right, False))
    found = [can_cancel(ACTORS[w]) for w in ("u", "m", "a", "x")] + [can_cancel(stripped)]
    assert found == [False, True, True, False, True]


def test_a_disabled_manager_and_a_pause_without_a_reason_give_nothing() -> None:
    """Без номера примера: отключённый Руководитель — ничего, как отключённый Юзер; роль Юзера
    у паузы без причины `person` снять её Юзеру не даёт («кто поставил — неизвестно»)."""
    off = Actor(6, Role.manager, False)
    found = [allowed(off, seen(status, None), True) for status in AuditStatus]
    assert (found, can_cancel(off)) == ([()] * len(AuditStatus), False)
    assert allowed(ACTORS["u"], Seen(_S.PAUSED, None, Role.user), True) == ()


# --- Критерий 2. Пауза.


async def test_a1753_user_pauses_a_queued_audit(committed: AsyncEngine, password_hash: str) -> None:
    """A1753: `u` ставит на паузу «в очереди» при включённом выключателе: «на паузе», колонки
    паузы — `person`, `u`, `user`; запись «пауза аудита» с ролью; звонка нет."""
    number = (await world(password_hash, audit("a")))["a"]
    acted = await do(committed, "u", number, Action.PAUSE)
    assert acted == changed(number, _S.PAUSED, ring=False)
    assert await paused_columns(number) == ("person", 1, "user")
    assert await entries() == [entry("u", "audit_paused", number, '{"role": "user"}')]


async def test_a1754_pause_of_running_frees_the_slot(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1754: `m` ставит на паузу «в работе» за задачей J: номер задачи и этап остаются; исход —
    «звонок нужен»."""
    running = audit("a", status="running", job_id=job(1), stage="b", started_at=T0)
    number = (await world(password_hash, running))["a"]
    acted = await do(committed, "m", number, Action.PAUSE)
    assert acted == changed(number, _S.PAUSED, ring=True)
    assert (await state())["a"][1:4] == ("paused", job(1), "b")
    assert await paused_columns(number) == ("person", 3, "manager")


async def test_a1755_user_pause_needs_the_switch(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1755: выключатель выключен: у `u` — `pause-off`, статус прежний, журнала нет; у `m` и `a`
    — «на паузе»."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1), audit("c", minute=2))
    await switch(committed, False)
    no = await refused(committed, "u", numbers["a"], Action.PAUSE)
    before = await entries()
    await do(committed, "m", numbers["b"], Action.PAUSE)
    await do(committed, "a", numbers["c"], Action.PAUSE)
    statuses = {name: found[1] for name, found in (await state()).items()}
    assert (no, before) == ((Refused.PAUSE_OFF, PAUSE_OFF), [])
    assert statuses == {"a": "queued", "b": "paused", "c": "paused"}


@pytest.mark.parametrize("status", ["paused", "review", "failed", "done", "cancelled"])
async def test_a1756_pause_from_other_statuses_is_a_conflict(
    committed: AsyncEngine, password_hash: str, status: str
) -> None:
    """A1756: пауза у «на паузе», «ждёт подтверждения», «остановлен сбоем», «готов», «отменён» —
    `conflict` словами Ч1.3; ничего не записано, журнала нет."""
    number = (await world(password_hash, audit("a", status=status)))["a"]
    before = await state()
    no = await refused(committed, "m", number, Action.PAUSE)
    assert (no, await state(), await entries()) == ((Refused.CONFLICT, CONFLICT), before, [])


# --- Критерий 3. Снятие паузы.


async def test_a1757_user_resumes_a_user_pause(committed: AsyncEngine, password_hash: str) -> None:
    """A1757: пауза `u`, снимает `u2` при включённом выключателе: «в очереди», колонки паузы
    пусты, запись «снятие паузы», исход «звонок нужен»."""
    number = (await world(password_hash, audit("a")))["a"]
    await do(committed, "u", number, Action.PAUSE)
    acted = await do(committed, "u2", number, Action.RESUME)
    assert acted == changed(number, _S.QUEUED, ring=True)
    assert await paused_columns(number) == (None, None, None)
    assert (await entries())[1] == entry("u2", "audit_resumed", number, '{"role": "user"}')


async def test_a1758_manager_pause_is_lifted_only_by_managers(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1758: пауза `m`; снимает `u` — `conflict`, пауза прежняя; снимает `a` — «в очереди»."""
    number = (await world(password_hash, audit("a")))["a"]
    await do(committed, "m", number, Action.PAUSE)
    kind, _ = await refused(committed, "u", number, Action.RESUME)
    kept = await paused_columns(number)
    acted = await do(committed, "a", number, Action.RESUME)
    assert (kind, kept) == (Refused.CONFLICT, ("person", 3, "manager"))
    assert acted.status is _S.QUEUED


async def test_a1759_switch_off_leaves_user_pauses_to_managers(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1759: пауза `u`, выключатель выключили; снимает `u` — `pause-off`; снимает `m` — «в
    очереди»."""
    number = (await world(password_hash, audit("a")))["a"]
    await do(committed, "u", number, Action.PAUSE)
    await switch(committed, False)
    no = await refused(committed, "u", number, Action.RESUME)
    acted = await do(committed, "m", number, Action.RESUME)
    assert (no, acted.status) == ((Refused.PAUSE_OFF, PAUSE_OFF), _S.QUEUED)


async def test_a1760_pause_without_columns_is_for_managers(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1760: «на паузе» без колонок паузы (статус — сырым SQL); снимает `u` — `conflict`;
    снимает `m` — «в очереди»."""
    number = (await world(password_hash, audit("a", status="paused")))["a"]
    kind, _ = await refused(committed, "u", number, Action.RESUME)
    acted = await do(committed, "m", number, Action.RESUME)
    assert (kind, acted.status) == (Refused.CONFLICT, _S.QUEUED)


async def test_a1761_resumed_audit_continues_first_from_its_stage(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1761: аудит был взят (время захвата, этап «b»), встал на паузу и снят; ждёт новый
    срочный — захват берёт снятый первым и с этапа «b»."""
    started = audit("a", status="running", job_id=job(1), stage="b", started_at=T0)
    numbers = await world(password_hash, started, audit("c", urgent=True, minute=5))
    await do(committed, "m", numbers["a"], Action.PAUSE)
    await do(committed, "m", numbers["a"], Action.RESUME)
    claimed = await take(committed, job(2))
    assert claimed.number == numbers["a"]
    assert (await state())["a"][1:4] == ("running", job(2), "b")


# --- Критерий 4. Отмена аудита.


async def test_a1762_manager_cancels(committed: AsyncEngine, password_hash: str) -> None:
    """A1762: `m` отменяет «в очереди», «в работе», «на паузе» (пауза `u`): «отменён», колонки
    паузы пусты, запись «отмена аудита»; звонок нужен только у «в работе»."""
    running = audit("b", status="running", job_id=job(1), stage="a", started_at=T0)
    numbers = await world(password_hash, audit("a"), running, audit("c", minute=2))
    await do(committed, "u", numbers["c"], Action.PAUSE)
    acted = [await do(committed, "m", numbers[n], Action.CANCEL) for n in ("a", "b", "c")]
    assert [(a.status, a.ring) for a in acted] == [
        (_S.CANCELLED, False),
        (_S.CANCELLED, True),
        (_S.CANCELLED, False),
    ]
    assert await paused_columns(numbers["c"]) == (None, None, None)
    cancels = [e for e in await entries() if e[1] == "audit_cancelled"]
    assert cancels == [
        entry("m", "audit_cancelled", numbers[n], '{"role": "manager"}') for n in ("a", "b", "c")
    ]


async def test_a1763_user_cannot_cancel(committed: AsyncEngine, password_hash: str) -> None:
    """A1763: `u` отменяет аудит «в очереди» — `permission` фразой роли; статус прежний, журнала
    нет."""
    number = (await world(password_hash, audit("a")))["a"]
    no = await refused(committed, "u", number, Action.CANCEL)
    assert (no, (await state())["a"][1], await entries()) == (
        (Refused.PERMISSION, CANCEL_ROLE),
        "queued",
        [],
    )


@pytest.mark.parametrize("status", ["review", "failed", "done", "cancelled"])
async def test_a1764_cancel_from_other_statuses_is_a_conflict(
    committed: AsyncEngine, password_hash: str, status: str
) -> None:
    """A1764: `m` отменяет «ждёт подтверждения», «остановлен сбоем», «готов», «отменён» —
    `conflict`, ничего не записано."""
    number = (await world(password_hash, audit("a", status=status)))["a"]
    before = await state()
    kind, _ = await refused(committed, "m", number, Action.CANCEL)
    assert (kind, await state(), await entries()) == (Refused.CONFLICT, before, [])


# --- Критерий 5. Повтор после сбоя.

REASON = "этап b: сбой TimeoutError"


async def test_a1765_retry_returns_to_queue_from_its_stage(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1765: «остановлен сбоем» с причиной R и этапом «b»; повтор от `u`: «в очереди», время
    захвата и причина пусты, этап «b» остаётся; запись «повтор после сбоя» с R; звонок нужен."""
    failed = audit("a", status="failed", job_id=job(1), stage="b", started_at=T0, reason=REASON)
    number = (await world(password_hash, failed))["a"]
    acted = await do(committed, "u", number, Action.RETRY)
    reason = (await fetch("SELECT reason FROM audits WHERE id = $1", number))[0][0]
    assert acted == changed(number, _S.QUEUED, ring=True)
    assert ((await state())["a"][1:], reason) == (("queued", job(1), "b", None), None)
    assert await entries() == [
        entry("u", "audit_retried", number, f'{{"role": "user", "reason": "{REASON}"}}')
    ]


async def test_a1766_retry_with_the_same_audit_running(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1766: такой же аудит (домен, язык, страна) уже «в очереди» — `same-audit` словами
    `NOT_RETURNED`; ничего не записано, журнала нет."""
    await world(password_hash, audit("a", status="failed"), audit("a", minute=1))
    first, second = (row[0] for row in await fetch("SELECT id FROM audits ORDER BY id"))
    kind, words = await refused(committed, "u", first, Action.RETRY)
    statuses = [row[0] for row in await fetch("SELECT status FROM audits ORDER BY id")]
    assert (kind, statuses, await entries()) == (Refused.SAME_AUDIT, ["failed", "queued"], [])
    assert words.startswith(f"аудит № {first} не возвращён: такой же аудит уже идёт: № {second}")


async def test_retry_while_the_start_lock_is_held_is_busy(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера: замок старта `AUDIT_START` держит другое соединение — повтор
    отказывает `busy`, статус прежний (Ч3.9, A985: 503 `busy`)."""
    number = (await world(password_hash, audit("a", status="failed")))["a"]
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock($1)", locks.AUDIT_START)
            kind, _ = await refused(committed, "u", number, Action.RETRY)
    finally:
        await conn.close()
    assert (kind, (await state())["a"][1]) == (Refused.BUSY, "failed")


async def test_an_action_on_a_missing_audit_is_not_found(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера: аудита с таким номером нет — `not-found` (Ч3.9: 404), журнала нет."""
    number = (await world(password_hash, audit("a")))["a"]
    no = await refused(committed, "m", number + 1, Action.PAUSE)
    assert (no, await entries()) == ((Refused.NOT_FOUND, f"аудита № {number + 1} нет"), [])


# --- Критерий 7. Выключатель (A1770 — строка реестра, `test_settings_values.py`).


async def put(engine: AsyncEngine, who: str, value: bool) -> bool:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        found = await set_user_pause(session, ACTORS[who], value, at=AT)
        await session.commit()
    return found


async def current(engine: AsyncEngine) -> tuple[object, int]:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        found = await values.current(session, "user_pause")
    return found.value, found.version


async def test_a1771_switch_is_for_managers(committed: AsyncEngine, password_hash: str) -> None:
    """A1771: `m` выключает — версия и запись «пауза для Юзеров»; ещё раз — без версии и записи;
    `a` включает — версия и запись; `u` — `permission` фразой роли."""
    await world(password_hash)
    off = await put(committed, "m", False)
    first = (await current(committed), len(await entries()))
    await put(committed, "m", False)
    again = (await current(committed), len(await entries()))
    on = await put(committed, "a", True)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        with pytest.raises(ActionRefusedError) as caught:
            await set_user_pause(session, ACTORS["u"], False, at=AT)
    assert (off, first, again, on) == (False, ((False, 1), 1), ((False, 1), 1), True)
    assert await entries() == [
        entry("m", "user_pause_changed", None, '{"role": "manager", "value": false}'),
        entry("a", "user_pause_changed", None, '{"role": "admin", "value": true}'),
    ]
    assert (caught.value.kind, caught.value.words) == (Refused.PERMISSION, SWITCH_ROLE)


async def test_a1772_switch_off_keeps_existing_pauses(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1772: паузы `u` стоят, выключатель выключили — паузы прежние; снимают их `m` и `a`."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1))
    for number in numbers.values():
        await do(committed, "u", number, Action.PAUSE)
    await put(committed, "m", False)
    kept = [(found[1], await paused_columns(found[0])) for found in (await state()).values()]
    lifted = [await do(committed, who, numbers[n], Action.RESUME) for who, n in ("ma", "ab")]
    assert kept == [("paused", ("person", 1, "user"))] * 2
    assert [acted.status for acted in lifted] == [_S.QUEUED] * 2


UNFIT_SWITCH = (
    "INSERT INTO setting_versions (name, version, value) VALUES ('user_pause', 1, '\"да\"')"
)


async def test_an_unfit_switch_in_the_base_stops_only_a_user(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера (чтение риска): в базе мимо `put_setting` негодный выключатель —
    Руководитель аудит отменяет, Юзеру — сбой настройки, а не умолчание, и ничего не записано."""
    numbers = await world(password_hash, audit("a"), audit("b", minute=1))
    await fetch(UNFIT_SWITCH)
    acted = await do(committed, "m", numbers["a"], Action.CANCEL)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        with pytest.raises(values.SettingInvalid):
            await act(session, ACTORS["u"], numbers["b"], Action.PAUSE, at=AT)
        await session.rollback()
    assert (acted.status, (await state())["b"][1]) == (_S.CANCELLED, "queued")
    assert [e[1] for e in await entries()] == ["audit_cancelled"]


@pytest.mark.parametrize("value", [1, "false", None])
async def test_an_unfit_switch_value_is_refused_in_words(
    committed: AsyncEngine, password_hash: str, value: object
) -> None:
    """Без номера примера (A1770 — у записи настройки): `set_user_pause` с не-`bool` — отказ
    словами настройки; версии и записи журнала нет."""
    await world(password_hash)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        with pytest.raises(AuditRefusedError) as caught:
            await set_user_pause(session, ACTORS["m"], value, at=AT)
    assert str(caught.value) == "Пауза для Юзеров — да или нет"
    assert (await current(committed), await entries()) == ((True, 0), [])


# --- Критерий 11. Журнал действий — та же транзакция.

NEW_WORDS = {
    JournalAction.audit_paused: "пауза аудита",
    JournalAction.audit_resumed: "снятие паузы",
    JournalAction.audit_cancelled: "отмена аудита",
    JournalAction.audit_retried: "повтор после сбоя",
    JournalAction.queue_cancelled: "отмена очереди",
    JournalAction.user_pause_changed: "пауза для Юзеров",
}


async def test_a1783_journal_actions(committed: AsyncEngine) -> None:
    """A1783: шесть новых действий журнала — слова вопроса владельца 3; база принимает каждое и
    не принимает `audit_unknown`."""
    insert = "INSERT INTO audit_log (at, author, action) VALUES ($1, 'консоль', $2)"
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        for action in NEW_WORDS:
            await conn.execute(insert, AT, action.value)
        with pytest.raises(asyncpg.CheckViolationError) as caught:
            await conn.execute(insert, AT, "audit_unknown")
    finally:
        await conn.close()
    assert {action: journal.WORDS[action] for action in NEW_WORDS} == NEW_WORDS
    assert caught.value.constraint_name == "ck_audit_log_action"


async def test_a1784_no_journal_without_the_action(
    committed: AsyncEngine, password_hash: str
) -> None:
    """A1784: действие, затем откат вызывающего — ни действия, ни записи; отказы `permission` и
    `conflict` — записи нет."""
    number = (await world(password_hash, audit("a")))["a"]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await act(session, ACTORS["m"], number, Action.PAUSE, at=AT)
        await session.rollback()
    await refused(committed, "u", number, Action.CANCEL)
    await refused(committed, "m", number, Action.RESUME)
    assert ((await state())["a"][1], await entries()) == ("queued", [])


# --- Критерий 12. Отказы до базы.

BAD_NUMBER = "номер аудита — целое от 1 до 9223372036854775807"
#: Учётка, номер, действие и слова отказа.
UNFIT: dict[str, tuple[object, object, object, str]] = {
    "number-bool": ("m", True, Action.PAUSE, BAD_NUMBER),
    "number-str": ("m", "7", Action.PAUSE, BAD_NUMBER),
    "number-zero": ("m", 0, Action.PAUSE, BAD_NUMBER),
    "number-above-bigint": ("m", 2**63, Action.PAUSE, BAD_NUMBER),
    "action-unknown": ("m", 1, "stop", "действие — pause, resume, cancel или retry"),
    "actor-not-actor": ("not-actor", 1, Action.PAUSE, "кто действует — учётка Actor"),
}


@pytest.mark.parametrize("case", sorted(UNFIT))
async def test_a1786_refusals_before_the_database(committed: AsyncEngine, case: str) -> None:
    """A1786: номер аудита `True`, `"7"`, `0`, `2**63`; действие не из `Action`; учётка не
    `Actor` — отказ словами; ни одной команды на сервер (новая сессия, карта пуста — L353)."""
    who, number, action, words = UNFIT[case]
    actor = ACTORS.get(who, who)
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    event.listen(committed.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(committed) as session:
            with pytest.raises(AuditRefusedError) as caught:
                await act(session, actor, number, action, at=AT)  # type: ignore[arg-type]
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", listener)
    assert (str(caught.value), sent) == (words, [])


#: Три входа учётки `x`: действие, отмена очереди, выключатель.
DISABLED_CALLS = {
    "act": lambda session, who: act(session, who, 1, Action.PAUSE, at=AT),
    "queue": lambda session, who: cancel_queue(session, who, expected=1, max_id=1, at=AT),
    "switch": lambda session, who: set_user_pause(session, who, False, at=AT),
}


@pytest.mark.parametrize("call", sorted(DISABLED_CALLS))
async def test_a1786_a_disabled_account_is_signed_out_before_the_database(
    committed: AsyncEngine, call: str
) -> None:
    """A1786: учётка `x` (отключена) — `signed-out` словами `DISABLED`, ни одной команды: у
    действия, отмены очереди и выключателя."""
    sent: list[str] = []
    listener = lambda *args: sent.append(args[2])  # noqa: E731
    event.listen(committed.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(committed) as session:
            with pytest.raises(SignedOutError) as caught:
                await DISABLED_CALLS[call](session, ACTORS["x"])
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", listener)
    assert (str(caught.value), sent) == (DISABLED, [])


async def test_the_lock_limit_lives_only_in_the_action_transaction(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера (L302): после фиксации действия у соединения нет предела ожидания
    замка — `set_config(…, true)` только на транзакцию."""
    number = (await world(password_hash, audit("a")))["a"]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await act(session, ACTORS["m"], number, Action.PAUSE, at=AT)
        inside = (await session.execute(text("SHOW lock_timeout"))).scalar_one()
        await session.commit()
        after = (await session.execute(text("SHOW lock_timeout"))).scalar_one()
    assert (inside, after) == ("5s", "0")


async def test_another_database_error_is_not_called_busy(
    committed: AsyncEngine, password_hash: str
) -> None:
    """Без номера примера: `busy` — только ожидание замка. Учётки № 99 в базе нет — нарушение
    внешнего ключа (автор строки журнала смен Ч3.9б, он пишется раньше колонок паузы) уходит как
    есть, а не словами «пишет другая запись»."""
    number = (await world(password_hash, audit("a")))["a"]
    async with AsyncSession(committed, expire_on_commit=False) as session:
        with pytest.raises(IntegrityError, match="fk_audit_transitions_author_id_users"):
            await act(session, Actor(99, Role.manager, True), number, Action.PAUSE, at=AT)
        await session.rollback()
    assert ((await state())["a"][1], await entries()) == ("queued", [])
