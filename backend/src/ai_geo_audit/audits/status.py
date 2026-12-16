"""Смена статуса аудита (Ч3.1б): таблица переходов и условная смена в транзакции вызывающего.

Порядок спеки: `to` — один из семи статусов; `audit` — объект `Audit` этой сессии; пара — по
таблице, до базы; вход в `ACTIVE` из статуса вне его — под `pg_try_advisory_xact_lock` ключа
`AUDIT_START`, «такой же» — столбцами из базы, кроме самого аудита; условный UPDATE «если
прежний», у повтора упавшего — со сбросом колонок (`RESETS`); статус и сброшенные колонки из базы
— в объект: синхронизация сессии по умолчанию ставит объекту новый статус и тогда, когда
UPDATE строки не нашёл (проба 2 шага 0). В «в работе» входят только из «в очереди» — захватом
(Ч3.3а, [П]1): так держатся N и задача у аудита. Транзакция — вызывающего: здесь нет фиксации,
отката и своей транзакции, ошибки базы не перехватываются (L9). Уровень — READ
COMMITTED: под REPEATABLE READ поиск «такого же» не увидел бы зафиксированное после снимка (L296).

Автор смены (пары П1–П3 Ч3.9б): `by` — номер учётки или `None` — сервис, проверка шагом 1 после
`to`, до базы; перед условным UPDATE — настройка транзакции `ai_geo_audit.author`, её читает
триггер журнала смен статуса. Исход «не возвращён» UPDATE не делает и настройку не ставит.
"""

from __future__ import annotations

from typing import Final, NamedTuple

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.domain import AuditRefusedError, display
from ai_geo_audit.audits.models import ACTIVE, WORDS, Audit, AuditStatus
from ai_geo_audit.storage import locks

_S = AuditStatus
#: Разрешённые переходы — 14 пар, по порядку таблицы спеки; из «готов» и «отменён» переходов нет.
TRANSITIONS: Final[dict[AuditStatus, tuple[AuditStatus, ...]]] = {
    _S.QUEUED: (_S.RUNNING, _S.PAUSED, _S.CANCELLED),
    _S.RUNNING: (_S.QUEUED, _S.PAUSED, _S.REVIEW, _S.DONE, _S.CANCELLED, _S.FAILED),
    _S.PAUSED: (_S.QUEUED, _S.CANCELLED),
    _S.REVIEW: (_S.QUEUED, _S.CANCELLED),
    _S.DONE: (),
    _S.CANCELLED: (),
    _S.FAILED: (_S.QUEUED,),
}
#: Пары, чей условный UPDATE сбрасывает колонки (Ч3.3а, [П]5): повтор упавшего — без времени
#: первого захвата и причины; этап и номер задачи остаются — повтор продолжает с места, но срочных
#: не обгоняет; счёт продолжений, пометка и срок продолжения (Ч3.4) — заново. Выход из «на паузе» —
#: без колонок паузы (Ч3.5а): они живут только у паузы.
_UNPAUSED: Final[dict[str, object]] = {
    "pause_reason": None,
    "paused_by": None,
    "paused_role": None,
}
RESETS: Final[dict[tuple[AuditStatus, AuditStatus], dict[str, object]]] = {
    (_S.FAILED, _S.QUEUED): {
        "started_at": None,
        "reason": None,
        "returns": 0,
        "hung": False,
        "resume_at": None,
    },
    (_S.PAUSED, _S.QUEUED): _UNPAUSED,
    (_S.PAUSED, _S.CANCELLED): _UNPAUSED,
}
NO_STATUS: Final = "статуса «{}» нет — статусы: " + ", ".join(AuditStatus)
NOT_THIS_SESSION: Final = "аудит — объект этой сессии: загрузите его в ней"
NOT_ALLOWED: Final = "переход «{0}» → «{1}» не разрешён: из «{0}» — {2}"
FINAL: Final = "переход «{0}» → «{1}» не разрешён: из «{0}» переходов нет"
CHANGED: Final = "статус сменён: аудит № {} — «{}»"
NOT_CHANGED: Final = "статус не сменён: аудит № {} сейчас «{}» — перечитайте аудит"
NOT_RETURNED: Final = (
    "аудит № {} не возвращён: такой же аудит уже идёт: № {}, {}, {}"
    " — дождитесь его конца или отмените его"
)
BUSY: Final = "аудиты сейчас пишет другая запись — повторите позже"
BAD_BY: Final = "автор смены «{}» не годен: номер учётки — целое от 1 до 2^63−1 или None — сервис"
#: Наибольший номер учётки: колонка автора журнала — `bigint`.
BY_MAX: Final = 2**63 - 1
_VALUES: Final = frozenset(AuditStatus)


class Same(NamedTuple):
    """Такой же аудит, что уже идёт: номер, статус из базы и домен в виде для показа."""

    number: int
    status: AuditStatus
    domain: str


class Changed(NamedTuple):
    """Исход смены: номер аудита, его статус из базы, слова исхода, записан ли; не записан из-за
    такого же — он сам: маршрут строит из него свой ответ (Ч3.5б)."""

    number: int
    status: AuditStatus
    words: str
    written: bool
    same: Same | None = None


async def change_status(
    session: AsyncSession, audit: object, to: object, *, by: object = None
) -> Changed:
    """Статус `audit` — `to` по порядку спеки, в транзакции вызывающего; `by` — кто меняет.
    Отказ — `AuditRefusedError`: до запроса к базе, а «замок занят» — после запроса, который
    транзакцию не срывает. Исход без записи — `written=False`; после исхода объект — со статусом
    из базы."""
    target = _target(to)
    author = _author(by)
    if not isinstance(audit, Audit) or audit not in session:
        raise AuditRefusedError(NOT_THIS_SESSION)
    source = audit.status
    _check_pair(source, target)
    if target in ACTIVE and source not in ACTIVE:
        same = await same_running(session, audit)
        if same is not None:
            await session.refresh(audit, ["status"])
            return not_returned(audit, same)
    setting = text("SELECT set_config('ai_geo_audit.author', :author, true)")
    await session.execute(setting, {"author": author})
    query = (
        update(Audit)
        .where(Audit.id == audit.id, Audit.status == source)
        .values(status=target, **RESETS.get((source, target), {}))
        .returning(Audit.id)
        .execution_options(synchronize_session=False)
    )
    written = (await session.execute(query)).first() is not None
    reset = tuple(RESETS.get((source, target), {}))
    return await _outcome(session, audit, written=written, reset=reset)


def _target(to: object) -> AuditStatus:
    if isinstance(to, str) and to in _VALUES:
        return AuditStatus(to)
    raise AuditRefusedError(NO_STATUS.format(to))


def _author(by: object) -> str:
    """`by` — `None` (сервис, пустая строка) или номер учётки от 1 до `BY_MAX`, не `bool`."""
    if by is None:
        return ""
    if isinstance(by, int) and not isinstance(by, bool) and 1 <= by <= BY_MAX:
        return str(by)
    raise AuditRefusedError(BAD_BY.format(by))


def _check_pair(source: AuditStatus, target: AuditStatus) -> None:
    """Пара «статус объекта → `to`» — из таблицы, иначе отказ с разрешёнными по таблице."""
    allowed = TRANSITIONS[source]
    if target in allowed:
        return
    if not allowed:
        raise AuditRefusedError(FINAL.format(WORDS[source], WORDS[target]))
    names = ", ".join(f"«{WORDS[status]}»" for status in allowed)
    raise AuditRefusedError(NOT_ALLOWED.format(WORDS[source], WORDS[target], names))


async def same_running(session: AsyncSession, audit: Audit) -> Same | None:
    """Замок `AUDIT_START` без ожидания до конца транзакции вызывающего; занят — отказ. Такой же
    незаконченный той же тройки, кроме самого аудита, — столбцами из базы. Тот же суд у входа в
    `ACTIVE` и у Ч3.5а: им она называет нарушение индекса «такого же», когда вставка обогнала
    поиск без замка."""
    taken = text("SELECT pg_try_advisory_xact_lock(:key)")
    if not (await session.execute(taken, {"key": locks.AUDIT_START})).scalar_one():
        raise AuditRefusedError(BUSY)
    query = select(Audit.id, Audit.status, Audit.domain).where(
        Audit.domain == audit.domain,
        Audit.language == audit.language,
        Audit.country == audit.country,
        Audit.status.in_(ACTIVE),
        Audit.id != audit.id,
    )
    found = (await session.execute(query)).first()
    if found is None:
        return None
    number, status, domain = found
    return Same(number, status, display(domain))


def not_returned(audit: Audit, same: Same) -> Changed:
    """Исход «не возвращён: такой же уже идёт» — со статусом, который у аудита сейчас."""
    words = NOT_RETURNED.format(audit.id, same.number, WORDS[same.status], same.domain)
    return Changed(audit.id, audit.status, words, written=False, same=same)


async def _outcome(
    session: AsyncSession,
    audit: Audit,
    *,
    written: bool,
    reset: tuple[str, ...] = (),
) -> Changed:
    """Статус из базы — в объект, с ним — колонки, что сбросил UPDATE пары (`RESETS`):
    иначе объект держал бы прежние время захвата и причину. Исход — со статусом из базы."""
    await session.refresh(audit, ["status", *reset])
    words = (CHANGED if written else NOT_CHANGED).format(audit.id, WORDS[audit.status])
    return Changed(audit.id, audit.status, words, written)
