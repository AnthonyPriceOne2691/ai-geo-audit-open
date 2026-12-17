"""Договор этапа с исполнителем: работа, этап и его исход; внешний запрос этапа — внутри попытки.
Своим модулем (Ч4.5): его берут и этапы, и исполнитель (`stages`), и список этапов (`stage_list`).

Внешний запрос этапа (Ч3.5а) — только внутри попытки, взятой `take`: `hold` этой задачи и взятие
шага — одной транзакцией, зафиксированной до запроса; не держит — попытки нет, этап кончается
«остановлен». Ответ пишет `answer`: `hold_answer` и закрытие шага — одной транзакцией; ответ
принадлежит попытке, не задаче. Шаг с открытой попыткой `take` не запрашивает, пока не истёк
предел: срок запроса этапа и запас `ANSWER_MARGIN_SECONDS` по часам базы. `take_in` и `answer_in` —
то же в транзакции вызывающего.
"""

from __future__ import annotations

import enum
from collections.abc import Awaitable, Callable
from typing import NamedTuple

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.closing import LIMIT as ATTEMPT_LIMIT
from ai_geo_audit.audits.closing import expire_step, finish_step
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.hold import hold, hold_answer
from ai_geo_audit.audits.steps import LIMIT as TRIES_LIMIT
from ai_geo_audit.audits.steps import Claim, ClaimState, claim_step, next_attempt
from ai_geo_audit.config.watch_limits import ANSWER_MARGIN_SECONDS


class Ended(enum.Enum):
    """Чем кончился этап."""

    DONE = "кончен"
    STOPPED = "остановлен"


class Work(NamedTuple):
    """Работа этапа: движок задачи, номер аудита, номер задачи."""

    engine: AsyncEngine
    audit: int
    job: str


class Stage(NamedTuple):
    """Этап: имя — в `stage` строки аудита, название — для показа, функция."""

    name: str
    title: str
    run: Callable[[Work], Awaitable[Ended]]


async def take(
    work: Work, kind: object, target: object, *, limit_seconds: object, max_attempts: object
) -> Claim | None:
    """`take_in` своей короткой транзакцией: держит — фиксация до запроса, не держит — откат."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        claim = await take_in(
            session, work, kind, target, limit_seconds=limit_seconds, max_attempts=max_attempts
        )
        if claim is None:
            await session.rollback()
        else:
            await session.commit()
        return claim


async def take_in(
    session: AsyncSession,
    work: Work,
    kind: object,
    target: object,
    *,
    limit_seconds: object,
    max_attempts: object,
) -> Claim | None:
    """Попытка шага под `hold` в транзакции вызывающего; не держит — `None`, ни строки, ни запроса.
    Последняя попытка «в работе» старше предела — «не удался» (повтор поможет), берётся следующая;
    моложе — исход «уже в работе» без записи. «Не удался» — следующая по `next_attempt`.

    «Уже в работе» — не пропуск: этап не кончается, пока у него есть открытая попытка, — ждёт её
    ответа или предела и берёт снова. Иначе аудит дойдёт до «готов», а «готов» ответа не принимает:
    он потерян, хотя за запрос заплачено.

    Порядок замков — сначала строка аудита, потом шаг: `fail_step` до `take_in` в той же транзакции
    — только после `hold`, `answer_in` до `take_in` — никогда (`FOR SHARE` не поднять до `FOR NO KEY
    UPDATE` без взаимной блокировки)."""
    if type(limit_seconds) is not int or limit_seconds < 1:
        raise AuditRefusedError(ATTEMPT_LIMIT)
    if type(max_attempts) is not int or max_attempts < 1:
        raise AuditRefusedError(TRIES_LIMIT)
    held = await hold(session, work.audit, work.job)
    if not held.holds:
        return None
    claim = await claim_step(session, work.audit, kind, target)
    if claim.state is ClaimState.RUNNING:
        limit = limit_seconds + ANSWER_MARGIN_SECONDS
        if not (await expire_step(session, claim.number, seconds=limit)).written:
            return claim
    elif claim.state is not ClaimState.FAILED:
        return claim
    return await next_attempt(session, work.audit, kind, target, max_attempts=max_attempts)


async def answer(work: Work, step: object, result: object) -> bool:
    """`answer_in` своей короткой транзакцией; не записан — откат."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        written = await answer_in(session, work, step, result)
        if written:
            await session.commit()
        else:
            await session.rollback()
        return written


async def answer_in(session: AsyncSession, work: Work, step: object, result: object) -> bool:
    """Ответ начатой попытки под `hold_answer` в транзакции вызывающего: аудит не принимает
    ответ или попытка уже закрыта — не записан. `take_in` той же транзакцией после него нельзя:
    порядок замков — там."""
    held = await hold_answer(session, work.audit)
    if not held.holds:
        return False
    return (await finish_step(session, step, result)).written
