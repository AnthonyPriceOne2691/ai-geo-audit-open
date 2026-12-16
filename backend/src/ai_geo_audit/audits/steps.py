"""Шаги аудита (Ч3.1в): взятие цели, новая попытка и счёт сделанных — в транзакции вызывающего;
закрытие попытки — `audits/closing.py`.

Шаг — попытка строкой, ключ — аудит, вид, цель и номер попытки. Взятие — вставка
`INSERT … SELECT … WHERE EXISTS … ON CONFLICT DO NOTHING` без цели конфликта: дубль ловят оба
уникальных индекса, аудита нет — ни строки, ни ошибки внешнего ключа. Пропуск по конфликту номер
шага тратит, вставка без аудита — нет (проба 3 шага 0). Не вставилась — исход по последней
попытке цели следующим запросом той же транзакции: на READ COMMITTED он видит зафиксированное
после ожидания (L296). У `next_attempt` перечитанная попытка идёт тем же судом, что до вставки:
обогнавшая «не удался (повтор поможет)» ниже предела — вставка следующей, круг заново. Живая
попытка у цели — всегда последняя по номеру: следующую берёт только `next_attempt`, после
закрытой. Вход, который база не примет, — отказ до запроса к базе; объекты ORM не грузятся, отказ
от карты сессии не зависит (L353, L354). Фиксации, отката и своей транзакции здесь нет, ошибки
базы не перехватываются (L9). Слова исходов, колонки попытки и проверки номера и текста — общие с
закрытием.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Final, NamedTuple

from sqlalchemy import BigInteger, Row, cast, exists, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit, AuditStep, StepFailure, StepKind, StepStatus

KIND: Final = "вид шага — page, check, answer, file или speed"
TARGET: Final = "цель шага — строка от 1 до 2048 байт UTF-8 без знака NUL"
AUDIT_NUMBER: Final = "номер аудита — целое"
NO_AUDIT: Final = "аудита № {} нет — перечитайте аудиты"
LIMIT: Final = "предел попыток — целое от 1"
NOT_YET: Final = "шага «{kind} {target}» у аудита № {audit} ещё нет — возьмите его claim_step"


class ClaimState(StrEnum):
    """Исход взятия: взят; последняя попытка в работе, сделана, не удалась; новой не будет —
    повтор не поможет, исход неизвестен, попытки исчерпаны."""

    TAKEN = "taken"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    FINAL = "final"
    UNKNOWN = "unknown"
    EXHAUSTED = "exhausted"


#: Слова исходов взятия и записанного закрытия — по таблице спеки.
OUTCOMES: Final = {
    ClaimState.TAKEN: "взят: шаг № {number}, попытка {attempt}",
    ClaimState.RUNNING: "уже в работе: шаг № {number}, попытка {attempt}",
    ClaimState.DONE: "сделан: шаг № {number}, попытка {attempt}",
    ClaimState.FAILED: "не удался: шаг № {number}, попытка {attempt} — {reason} ({failure})",
    ClaimState.FINAL: "повтор не поможет: шаг № {number}, попытка {attempt} — {reason}",
    ClaimState.UNKNOWN: (
        "исход неизвестен: шаг № {number}, попытка {attempt} — {reason}; повтор — после сверки"
        " с провайдером"
    ),
    ClaimState.EXHAUSTED: "попытки исчерпаны: {attempt} из {limit} — шаг № {number}: {reason}",
}
#: Статусы шага словами.
STATUSES: Final = {
    StepStatus.RUNNING: "в работе",
    StepStatus.DONE: "сделан",
    StepStatus.FAILED: "не удался",
}
#: Виды сбоя словами.
FAILURES: Final = {
    StepFailure.RETRY: "повтор поможет",
    StepFailure.FINAL: "повтор не поможет",
    StepFailure.UNKNOWN: "исход неизвестен",
}
KINDS: Final = frozenset(StepKind)
#: Знаки, которых не примут ни `text`, ни `jsonb`: NUL и суррогаты.
_UNFIT: Final = re.compile(r"[\x00\ud800-\udfff]")
#: Попытка из базы: номер шага, номер попытки, статус, результат, причина и вид сбоя.
ATTEMPT_COLUMNS: Final = (
    AuditStep.id,
    AuditStep.attempt,
    AuditStep.status,
    AuditStep.result,
    AuditStep.error,
    AuditStep.failure,
)
#: Колонки вставки попытки — по порядку выборки `_insert`.
_TAKE: Final = ("audit_id", "kind", "target", "attempt")
Attempt = Row[int, int, StepStatus, dict[str, object] | None, str | None, StepFailure | None]


class Claim(NamedTuple):
    """Исход взятия: номер шага, номер попытки, состояние, результат сделанной попытки, слова,
    записана ли попытка."""

    number: int
    attempt: int
    state: ClaimState
    result: dict[str, object] | None
    words: str
    written: bool


class _Key(NamedTuple):
    """Цель после проверки: аудит, вид, цель."""

    audit: int
    kind: str
    target: str


async def claim_step(
    session: AsyncSession, audit_id: object, kind: object, target: object
) -> Claim:
    """Попытка 1 цели — «взят»; цель уже брали — исход без записи по её последней попытке; аудита
    нет — отказ после чтения."""
    return await _take(session, _key(audit_id, kind, target))


async def next_attempt(
    session: AsyncSession, audit_id: object, kind: object, target: object, *, max_attempts: object
) -> Claim:
    """Попытка k + 1 после «не удался» с видом «повтор поможет», если k меньше предела; иначе исход
    без записи по последней попытке. Вид сбоя решает раньше предела: «повтор не поможет» и «исход
    неизвестен» не становятся «попытки исчерпаны». Попыток у цели нет — отказ после чтения."""
    key = _key(audit_id, kind, target)
    if type(max_attempts) is not int or max_attempts < 1:
        raise AuditRefusedError(LIMIT)
    return await _next(session, key, max_attempts)


async def done_count(session: AsyncSession, audit_id: object, kind: object) -> int:
    """Число целей вида у аудита с попыткой «сделан»: сделанная у цели одна (живой индекс)."""
    audit, checked = _kind_of(audit_id, kind)
    query = select(func.count()).where(
        AuditStep.audit_id == audit, AuditStep.kind == checked, AuditStep.status == StepStatus.DONE
    )
    return (await session.execute(query)).scalar_one()


def checked_number(value: object, refusal: str) -> int:
    """Номер — целое в краях `bigint`, не `bool`: `True` драйвер отправил бы как 1 (L131), номер за
    краями сорвал бы вызов ошибкой кодирования драйвера."""
    if type(value) is not int or not -(2**63) <= value < 2**63:
        raise AuditRefusedError(refusal)
    return value


def is_clean(text: str) -> bool:
    """Нет знака NUL и суррогатов."""
    return _UNFIT.search(text) is None


def step_words(template: str, step: Attempt, limit: int | None = None) -> str:
    """Слова исхода: номер шага и попытки, статус, причина и вид сбоя словами, предел."""
    return template.format(
        number=step.id,
        attempt=step.attempt,
        status=STATUSES[step.status],
        reason=step.error,
        failure=FAILURES.get(step.failure),
        limit=limit,
    )


def _kind_of(audit_id: object, kind: object) -> tuple[int, str]:
    """Номер аудита и вид шага после проверки — по порядку аргументов."""
    audit = checked_number(audit_id, AUDIT_NUMBER)
    if not (isinstance(kind, str) and kind in KINDS):
        raise AuditRefusedError(KIND)
    return audit, kind


def _key(audit_id: object, kind: object, target: object) -> _Key:
    """Цель после проверки: длина — в байтах UTF-8, как у проверки `target` таблицы; суррогат до
    `encode` не доходит."""
    audit, checked = _kind_of(audit_id, kind)
    if not (isinstance(target, str) and is_clean(target) and 1 <= len(target.encode()) <= 2048):
        raise AuditRefusedError(TARGET)
    return _Key(audit, checked, target)


async def _take(session: AsyncSession, key: _Key) -> Claim:
    """Попытка 1; не вставилась — исход по последней попытке цели; попыток нет — аудита нет."""
    taken = await _insert(session, key, 1)
    if taken is not None:
        return _claim(ClaimState.TAKEN, taken)
    last = await _last(session, key)
    if last is None:
        raise AuditRefusedError(NO_AUDIT.format(key.audit))
    return _claim(ClaimState(last.status), last)


async def _next(session: AsyncSession, key: _Key, limit: int) -> Claim:
    """Суд по последней попытке цели и вставка следующей. Вставку обогнали — круг заново свежим
    чтением: обогнавшая попытка зафиксирована, номер последней растёт, и кругов не больше предела —
    дальше суд даёт «попытки исчерпаны»."""
    last = await _last(session, key)
    if last is None:
        raise AuditRefusedError(NOT_YET.format(**key._asdict()))
    state = _verdict(last, limit)
    if state is not None:
        return _claim(state, last, limit)
    taken = await _insert(session, key, last.attempt + 1)
    if taken is not None:
        return _claim(ClaimState.TAKEN, taken)
    return await _next(session, key, limit)


async def _insert(session: AsyncSession, key: _Key, attempt: int) -> Attempt | None:
    """Вставка попытки, если аудит есть; номер аудита — `bigint` колонки, а не `integer`
    литерала. Дубль по любому уникальному индексу или аудита нет — `None`."""
    audit = exists().where(Audit.id == key.audit)
    row = select(
        cast(key.audit, BigInteger), literal(key.kind), literal(key.target), literal(attempt)
    )
    query = insert(AuditStep).from_select(_TAKE, row.where(audit)).on_conflict_do_nothing()
    return (await session.execute(query.returning(*ATTEMPT_COLUMNS))).one_or_none()


async def _last(session: AsyncSession, key: _Key) -> Attempt | None:
    """Последняя по номеру попытка цели — живая, если живая есть."""
    query = (
        select(*ATTEMPT_COLUMNS)
        .where(
            AuditStep.audit_id == key.audit,
            AuditStep.kind == key.kind,
            AuditStep.target == key.target,
        )
        .order_by(AuditStep.attempt.desc())
        .limit(1)
    )
    return (await session.execute(query)).one_or_none()


def _verdict(last: Attempt, limit: int) -> ClaimState | None:
    """Исход без записи у `next_attempt` или `None` — можно брать следующую попытку."""
    if last.status != StepStatus.FAILED:
        return ClaimState(last.status)
    if last.failure != StepFailure.RETRY:
        return ClaimState(last.failure)
    if last.attempt >= limit:
        return ClaimState.EXHAUSTED
    return None


def _claim(state: ClaimState, step: Attempt, limit: int | None = None) -> Claim:
    """Исход взятия по попытке из базы; записан только «взят»."""
    words = step_words(OUTCOMES[state], step, limit)
    return Claim(step.id, step.attempt, state, step.result, words, state is ClaimState.TAKEN)
