"""Действия с аудитом и очередью по ролям (Ч3.5а): пауза, снятие паузы, отмена, повтор после
сбоя, отмена очереди и выключатель «Пауза для Юзеров» — с журналом действий той же транзакцией.

Порядок отказа: учётка не `Actor`, номер аудита не целое в краях `bigint` от 1, действие не из
`Action` — `AuditRefusedError` до базы; отключённая учётка — `SignedOutError` словами `DISABLED`
до базы. Дальше — транзакция вызывающего: первым запросом предел ожидания замка 5 с только на
транзакцию (L302); строка аудита `FOR NO KEY UPDATE`, перечитанная под замком (`populate_existing`,
L386); выключатель — из базы без кэша (A1789). Аудита нет — `not-found`; действия нет в ответе
`allowed` — `permission`, `pause-off` или `conflict` по порядку спеки. Смена статуса —
`change_status` Ч3.1б на точке сохранения: вставку такого же мимо замка `AUDIT_START` индекс
`uq_audits_active_target` называет `same-audit` словами `NOT_RETURNED`, а не сбоем базы (A1790).
Замок занят дольше 5 с (55P03) или занят `AUDIT_START` — `busy`. Отказ после запроса к базе
транзакцию не чинит: откатывает вызывающий. Звонок — после фиксации, `queue.ring.after_commit` по
`Acted.ring`; фиксации, отката и своей транзакции здесь нет.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from enum import StrEnum
from typing import Final, NamedTuple

from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access import journal
from ai_geo_audit.access.models import JournalAction
from ai_geo_audit.access.refusals import SignedOutError
from ai_geo_audit.access.rights import DISABLED, Actor, Role
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.hold import NO_AUDIT
from ai_geo_audit.audits.models import Audit, AuditStatus, PauseReason
from ai_geo_audit.audits.status import (
    BUSY,
    Changed,
    Same,
    change_status,
    not_returned,
    same_running,
)
from ai_geo_audit.settings import registry, values
from ai_geo_audit.storage.models import constraint_of

_S = AuditStatus
#: Предел ожидания замка действия, с — на транзакцию; запас ответа воркера — вдвое больше.
LOCK_WAIT_SECONDS: Final = 5
_LOCK_NOT_AVAILABLE: Final = "55P03"
_LOCK_WAIT: Final = text("SELECT set_config('lock_timeout', :value, true)")
#: Индекс «такого же» — его нарушение у повтора после сбоя называет `same-audit`.
SAME_TARGET: Final = "uq_audits_active_target"
USER_PAUSE: Final = "user_pause"
_BIGINT_END: Final = 2**63
#: Фразы роли — вопрос владельца 1; `pause-off` — текст Ч3.9; `conflict` — текст Ч1.3.
CANCEL_ROLE: Final = "Отменять аудиты могут только Руководитель и Админ"
QUEUE_ROLE: Final = "Отменять очередь могут только Руководитель и Админ"
SWITCH_ROLE: Final = "Включать и выключать паузу Юзерам могут только Руководитель и Админ"
PAUSE_OFF: Final = "Пауза для Юзеров выключена — обратитесь к Руководителю"
CONFLICT: Final = "Это уже изменено — обновите страницу"
NOT_ACTOR: Final = "кто действует — учётка Actor"
NUMBER: Final = "номер аудита — целое от 1 до 9223372036854775807"
NO_ACTION: Final = "действие — pause, resume, cancel или retry"
EXPECTED: Final = "число аудитов в подтверждении — целое от 1"
MAX_ID: Final = "наибольший номер в подтверждении — целое от 1 до 9223372036854775807"
SWITCH_VALUE: Final = f"Пауза для Юзеров — {registry.FLAG_NEED}"


class Action(StrEnum):
    """Действие с аудитом; порядок — порядок ответа `allowed`."""

    PAUSE = "pause"
    RESUME = "resume"
    CANCEL = "cancel"
    RETRY = "retry"


class Refused(StrEnum):
    """Вид отказа действия — вид договора Ч1.3 и Ч3.9."""

    PERMISSION = "permission"
    PAUSE_OFF = "pause-off"
    CONFLICT = "conflict"
    SAME_AUDIT = "same-audit"
    BUSY = "busy"
    NOT_FOUND = "not-found"


class ActionRefusedError(Exception):
    """Отказ действия после проверок до базы: вид и слова для человека; у `same-audit` — ещё такой
    же аудит, что идёт."""

    def __init__(self, kind: Refused, words: str, same: Same | None = None) -> None:
        super().__init__(words)
        self.kind = kind
        self.words = words
        self.same = same


class Seen(NamedTuple):
    """Что судит `allowed`: статус и колонки паузы строки аудита."""

    status: AuditStatus
    pause_reason: PauseReason | None
    paused_role: Role | None


class Acted(NamedTuple):
    """Исход действия: номер аудита, статус из базы, слова исхода, нужен ли звонок после
    фиксации."""

    number: int
    status: AuditStatus
    words: str
    ring: bool


MANAGERS: Final = frozenset({Role.manager, Role.admin})
#: Ответ `allowed` Руководителю и Админу — по таблице «Кто что может».
_MANAGED: Final[dict[AuditStatus, tuple[Action, ...]]] = {
    _S.QUEUED: (Action.PAUSE, Action.CANCEL),
    _S.RUNNING: (Action.PAUSE, Action.CANCEL),
    _S.PAUSED: (Action.RESUME, Action.CANCEL),
    _S.FAILED: (Action.RETRY,),
}
#: Ответ Юзеру: выключатель включён (паузу снимает только Юзера — `_by_user`) и выключен.
_USER: Final[dict[AuditStatus, tuple[Action, ...]]] = {
    _S.QUEUED: (Action.PAUSE,),
    _S.RUNNING: (Action.PAUSE,),
    _S.PAUSED: (Action.RESUME,),
    _S.FAILED: (Action.RETRY,),
}
_USER_OFF: Final[dict[AuditStatus, tuple[Action, ...]]] = {_S.FAILED: (Action.RETRY,)}
_TARGETS: Final = {
    Action.PAUSE: _S.PAUSED,
    Action.RESUME: _S.QUEUED,
    Action.CANCEL: _S.CANCELLED,
    Action.RETRY: _S.QUEUED,
}
_JOURNAL: Final = {
    Action.PAUSE: JournalAction.audit_paused,
    Action.RESUME: JournalAction.audit_resumed,
    Action.CANCEL: JournalAction.audit_cancelled,
    Action.RETRY: JournalAction.audit_retried,
}
#: Действия, после которых в очереди появился ждущий: звонок всегда; пауза и отмена — только у
#: «в работе» (освободился слот).
_RINGING: Final = (Action.RESUME, Action.RETRY)
_ACTIONS: Final = frozenset(Action)


def allowed(actor: Actor, seen: Seen, user_pause: bool) -> tuple[Action, ...]:
    """Действия учётки над аудитом — по таблице «Кто что может»; отключённой — ничего."""
    if not actor.is_active:
        return ()
    if actor.role in MANAGERS:
        return _MANAGED.get(seen.status, ())
    if seen.status == _S.PAUSED and not _by_user(seen):
        return ()
    return (_USER if user_pause else _USER_OFF).get(seen.status, ())


async def switch_on(session: AsyncSession) -> bool:
    """Выключатель «Пауза для Юзеров» из базы, без кэша (A1789). Негодное значение — «выкл.»: о нём
    уже сказал строкой журнала `values.current`, а список и отказ говорят одно."""
    try:
        return (await values.current(session, USER_PAUSE)).value is True
    except values.SettingInvalid:
        return False


def can_cancel(actor: Actor) -> bool:
    """Отмена аудита и очереди, выключатель — проверка роли, не права (вопрос владельца 1)."""
    return actor.is_active and actor.role in MANAGERS


async def act(
    session: AsyncSession, actor: object, audit_id: object, action: object, *, at: datetime
) -> Acted:
    """Действие учётки над аудитом в транзакции вызывающего с записью журнала; отказ — по порядку
    спеки, после запроса к базе — `ActionRefusedError`."""
    who = _actor(actor)
    number = _number(audit_id, NUMBER)
    if not (isinstance(action, str) and action in _ACTIONS):
        raise AuditRefusedError(NO_ACTION)
    _signed_in(who)
    return await _bounded(session, lambda: _act(session, who, number, Action(action), at))


async def cancel_queue(
    session: AsyncSession, actor: object, *, expected: object, max_id: object, at: datetime
) -> int:
    """Отмена ждущих и на паузе с номером не выше `max_id` — не больше `expected`, иначе
    `conflict` и ничего; одна запись журнала с номерами; число отменённых."""
    who = _signed_in(_actor(actor))
    if not can_cancel(who):
        raise ActionRefusedError(Refused.PERMISSION, QUEUE_ROLE)
    count = _number(expected, EXPECTED)
    top = _number(max_id, MAX_ID)
    return await _bounded(session, lambda: _cancel_queue(session, who, count, top, at))


async def set_user_pause(
    session: AsyncSession, actor: object, value: object, *, at: datetime
) -> bool:
    """Выключатель «Пауза для Юзеров» новой версией настройки; то же значение — без версии и
    записи; значение после записи."""
    who = _signed_in(_actor(actor))
    if not can_cancel(who):
        raise ActionRefusedError(Refused.PERMISSION, SWITCH_ROLE)
    if type(value) is not bool:
        raise AuditRefusedError(SWITCH_VALUE)
    return await _bounded(session, lambda: _switch(session, who, value, at))


def _by_user(seen: Seen) -> bool:
    """Паузу поставил Юзер: причина `person`, роль в миг паузы — Юзер."""
    return seen.pause_reason == PauseReason.PERSON and seen.paused_role == Role.user


def _actor(actor: object) -> Actor:
    if not isinstance(actor, Actor):
        raise AuditRefusedError(NOT_ACTOR)
    return actor


def _signed_in(actor: Actor) -> Actor:
    if not actor.is_active:
        raise SignedOutError(DISABLED)
    return actor


def _number(value: object, words: str) -> int:
    """Целое от 1 в краях `bigint`, не `bool`."""
    if type(value) is not int or not 1 <= value < _BIGINT_END:
        raise AuditRefusedError(words)
    return value


async def _bounded[T](session: AsyncSession, work: Callable[[], Awaitable[T]]) -> T:
    """Первый запрос транзакции — предел ожидания замка; 55P03 — `busy`."""
    await session.execute(_LOCK_WAIT, {"value": f"{LOCK_WAIT_SECONDS}s"})
    try:
        return await work()
    except DBAPIError as failure:
        if getattr(failure.orig, "sqlstate", None) != _LOCK_NOT_AVAILABLE:
            raise
        raise ActionRefusedError(Refused.BUSY, BUSY) from None


async def _act(
    session: AsyncSession, actor: Actor, number: int, action: Action, at: datetime
) -> Acted:
    """Строка под замком, выключатель, суд `allowed`, смена, колонки паузы, журнал."""
    row = (
        select(Audit)
        .where(Audit.id == number)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    audit = (await session.execute(row)).scalar()
    if audit is None:
        raise ActionRefusedError(Refused.NOT_FOUND, NO_AUDIT.format(number))
    # Выключатель судит только Юзера: негодное значение в базе не закроет отмену Руководителю.
    switch = actor.role in MANAGERS or await switch_on(session)
    seen = Seen(audit.status, audit.pause_reason, audit.paused_role)
    if action not in allowed(actor, seen, switch):
        raise _refusal(actor, action, switch)
    source, reason = audit.status, audit.reason
    changed = await _change(session, audit, _TARGETS[action], actor.user_id)
    if action is Action.PAUSE:
        await session.execute(
            update(Audit)
            .where(Audit.id == number)
            .values(
                pause_reason=PauseReason.PERSON, paused_by=actor.user_id, paused_role=actor.role
            )
        )
    details: dict[str, object] = {"role": actor.role.value}
    if action is Action.RETRY:
        details["reason"] = reason
    await _journal(session, actor, at, _JOURNAL[action], f"audit:{number}", details)
    ring = action in _RINGING or source == _S.RUNNING
    return Acted(number, changed.status, changed.words, ring)


def _refusal(actor: Actor, action: Action, switch: bool) -> ActionRefusedError:
    """Порядок спеки: отмена от Юзера — `permission`; пауза и снятие от Юзера при выключенном
    выключателе — `pause-off`; прочее — `conflict`."""
    if actor.role not in MANAGERS:
        if action is Action.CANCEL:
            return ActionRefusedError(Refused.PERMISSION, CANCEL_ROLE)
        if action in (Action.PAUSE, Action.RESUME) and not switch:
            return ActionRefusedError(Refused.PAUSE_OFF, PAUSE_OFF)
    return ActionRefusedError(Refused.CONFLICT, CONFLICT)


async def _change(session: AsyncSession, audit: Audit, to: AuditStatus, by: int) -> Changed:
    """Смена под замком строки от учётки `by`: занят `AUDIT_START` — `busy`; не записана —
    `same-audit` словами исхода (под замком строки статус не уйдёт — не записан только «такой же
    уже идёт»)."""
    try:
        changed = await _saved_change(session, audit, to, by)
    except AuditRefusedError as refused:
        if str(refused) != BUSY:
            raise
        raise ActionRefusedError(Refused.BUSY, BUSY) from None
    if not changed.written:
        raise ActionRefusedError(Refused.SAME_AUDIT, changed.words, changed.same)
    return changed


async def _saved_change(session: AsyncSession, audit: Audit, to: AuditStatus, by: int) -> Changed:
    """`change_status` на точке сохранения. Вставку такого же, обогнавшую поиск, ловит индекс
    «такого же»: откат точки, строка — из базы (после отката точки карта сессии ей не верна),
    исход — тем же судом `same_running`; такого же уже нет — `busy`, повторить."""
    try:
        async with session.begin_nested():
            return await change_status(session, audit, to, by=by)
    except IntegrityError as failure:
        if constraint_of(failure) != SAME_TARGET:
            raise
    await session.refresh(audit)
    same = await same_running(session, audit)
    if same is None:
        raise AuditRefusedError(BUSY)
    return not_returned(audit, same)


async def _cancel_queue(
    session: AsyncSession, actor: Actor, count: int, top: int, at: datetime
) -> int:
    """Кандидаты под замком строк по номеру; больше `count` — `conflict`; каждый — «отменён»."""
    waiting = (
        select(Audit)
        .where(Audit.status.in_((_S.QUEUED, _S.PAUSED)), Audit.id <= top)
        .order_by(Audit.id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    found = list((await session.execute(waiting)).scalars())
    if len(found) > count:
        raise ActionRefusedError(Refused.CONFLICT, CONFLICT)
    for audit in found:
        await change_status(session, audit, _S.CANCELLED, by=actor.user_id)
    numbers = [audit.id for audit in found]
    if numbers:
        details = {"role": actor.role.value, "max_id": top, "numbers": numbers}
        await _journal(session, actor, at, JournalAction.queue_cancelled, None, details)
    return len(numbers)


async def _switch(session: AsyncSession, actor: Actor, value: bool, at: datetime) -> bool:
    """Версия настройки от прочитанной; изменили разом — `conflict`; записано — журнал."""
    before = await values.current(session, USER_PAUSE)
    try:
        after = await values.put_setting(session, USER_PAUSE, value, expected=before.version)
    except values.SettingChanged:
        raise ActionRefusedError(Refused.CONFLICT, CONFLICT) from None
    if after.version != before.version:
        details = {"role": actor.role.value, "value": value}
        await _journal(session, actor, at, JournalAction.user_pause_changed, None, details)
    return after.value is True


async def _journal(
    session: AsyncSession,
    actor: Actor,
    at: datetime,
    action: JournalAction,
    subject: str | None,
    details: Mapping[str, object],
) -> None:
    await journal.write(
        session,
        at=at,
        author=journal.account(actor.user_id),
        action=action,
        subject=subject,
        details=details,
    )
