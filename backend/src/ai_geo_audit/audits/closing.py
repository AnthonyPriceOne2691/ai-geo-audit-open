"""Закрытие попытки шага (Ч3.1в): «в работе» → «сделан» с результатом или «не удался» с причиной
и видом сбоя — в транзакции вызывающего.

Закрытие — условный `UPDATE` из «в работе»: закрытое не перезаписывается, исход без записи — по
шагу из базы. Вход, который база не примет, — отказ до запроса к базе; объекты ORM не грузятся,
отказ от карты сессии не зависит (L353, L354). Фиксации, отката и своей транзакции здесь нет,
ошибки базы не перехватываются (L9). Взятие, новая попытка, слова исходов и проверки номера и
текста — `audits/steps.py`. Предел открытой попытки (Ч3.5а) — тот же условный `UPDATE` с ещё одним
условием: попытка старше предела по часам базы.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import timedelta
from typing import Any, Final, NamedTuple

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import AuditStep, StepFailure, StepStatus
from ai_geo_audit.audits.steps import (
    ATTEMPT_COLUMNS,
    FAILURES,
    OUTCOMES,
    Attempt,
    ClaimState,
    checked_number,
    is_clean,
    step_words,
)

STEP_NUMBER: Final = "номер шага — целое"
NO_STEP: Final = "шага № {} нет — перечитайте шаги аудита"
RESULT: Final = (
    "результат шага — словарь JSON: ключи — строки, числа конечные, без знака NUL и одиночных"
    " суррогатов"
)
REASON: Final = "причина сбоя — текст от 1 до 1000 знаков без знака NUL и одиночных суррогатов"
FAILURE: Final = "вид сбоя — retry, final или unknown"
KEPT: Final = "шаг № {number} уже «{status}» — не перезаписан"
#: Причина попытки, закрытой пределом (Ч3.5а): ответа не было за предел с запасом.
EXPIRED: Final = "ответа нет за {} с"
LIMIT: Final = "предел попытки, с — целое от 1"
#: Числа — конечные: NaN и бесконечность `jsonb` не примет.
_JSON: Final = json.JSONEncoder(allow_nan=False)
#: Вложенность результата — до 9000 уровней, корень — первый: глубже `json.dumps` SQLAlchemy при
#: записи упирается в предел рекурсии C раньше кодировщика здесь и раньше Postgres (проба —
#: decisions).
RESULT_DEPTH: Final = 9000


class Closed(NamedTuple):
    """Исход закрытия: номер шага, номер попытки, статус из базы, слова, записан ли."""

    number: int
    attempt: int
    status: StepStatus
    words: str
    written: bool


async def finish_step(session: AsyncSession, step_id: object, result: object) -> Closed:
    """«В работе» → «сделан» с результатом; закрытый раньше шаг — без записи."""
    number = checked_number(step_id, STEP_NUMBER)
    checked = _result(result)
    return await _close(session, number, status=StepStatus.DONE, result=checked)


async def fail_step(
    session: AsyncSession, step_id: object, reason: object, *, failure: object
) -> Closed:
    """«В работе» → «не удался» с причиной и видом сбоя; закрытый раньше шаг — без записи."""
    number = checked_number(step_id, STEP_NUMBER)
    if not (isinstance(reason, str) and is_clean(reason) and 1 <= len(reason) <= 1000):
        raise AuditRefusedError(REASON)
    if not (isinstance(failure, str) and failure in FAILURES):
        raise AuditRefusedError(FAILURE)
    return await _close(session, number, status=StepStatus.FAILED, error=reason, failure=failure)


async def expire_step(session: AsyncSession, step_id: object, *, seconds: object) -> Closed:
    """«В работе» и старше `seconds` по часам базы → «не удался» (повтор поможет) словами
    «ответа нет за N с»; моложе предела или закрытый раньше — без записи (Ч3.5а)."""
    number = checked_number(step_id, STEP_NUMBER)
    if type(seconds) is not int or seconds < 1:
        raise AuditRefusedError(LIMIT)
    older = AuditStep.created_at < func.now() - timedelta(seconds=seconds)
    return await _close(
        session,
        number,
        older,
        status=StepStatus.FAILED,
        error=EXPIRED.format(seconds),
        failure=StepFailure.RETRY,
    )


def _result(result: object) -> dict[str, object]:
    """Результат, который примет `jsonb` и прочтёт обратно драйвер: JSON с конечными числами,
    словарь, ключи — строки, строки без NUL и суррогатов на любой глубине, вложенность — до
    `RESULT_DEPTH`. Кодировщик, упёршийся в предел рекурсии, — тот же отказ."""
    try:
        _JSON.encode(result)
    except (TypeError, ValueError, RecursionError):
        raise AuditRefusedError(RESULT) from None
    if not (isinstance(result, dict) and _fit(result)):
        raise AuditRefusedError(RESULT)
    return result


def _fit(value: dict[Any, object]) -> bool:
    """Ключи — строки, строки — без NUL и суррогатов, вложенность — до `RESULT_DEPTH`: обход
    стеком, без рекурсии — глубину держит предел, а не стек Python. В стек идут словари, списки и
    кортежи с глубиной, строки проверяются на месте."""
    pending: list[tuple[dict[Any, object] | list[object] | tuple[object, ...], int]] = [(value, 1)]
    while pending:
        item, depth = pending.pop()
        if depth > RESULT_DEPTH:
            return False
        children: Iterable[object] = item
        if isinstance(item, dict):
            if not all(isinstance(key, str) and is_clean(key) for key in item):
                return False
            children = item.values()
        for child in children:
            if isinstance(child, str):
                if not is_clean(child):
                    return False
            elif isinstance(child, dict | list | tuple):
                pending.append((child, depth + 1))
    return True


async def _close(
    session: AsyncSession, step_id: int, *when: ColumnElement[bool], **values: object
) -> Closed:
    """Условный `UPDATE` из «в работе» (и условий `when`); не прошёл — исход без записи по шагу
    из базы, шага нет — отказ. Синхронизации сессии нет: объектов шагов в ней нет."""
    query = (
        update(AuditStep)
        .where(AuditStep.id == step_id, AuditStep.status == StepStatus.RUNNING, *when)
        .values(**values, finished_at=func.now())
        .returning(*ATTEMPT_COLUMNS)
        .execution_options(synchronize_session=False)
    )
    closed = (await session.execute(query)).one_or_none()
    if closed is not None:
        return _closed(closed, written=True)
    found = (
        await session.execute(select(*ATTEMPT_COLUMNS).where(AuditStep.id == step_id))
    ).one_or_none()
    if found is None:
        raise AuditRefusedError(NO_STEP.format(step_id))
    return _closed(found, written=False)


def _closed(step: Attempt, *, written: bool) -> Closed:
    """Исход закрытия: записанный — словами нового статуса, без записи — «закрыт раньше»."""
    template = OUTCOMES[ClaimState(step.status)] if written else KEPT
    return Closed(step.id, step.attempt, step.status, step_words(template, step), written)
