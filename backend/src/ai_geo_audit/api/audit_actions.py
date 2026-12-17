"""Действия с аудитом и очередью (Ч3.5б): пауза, снятие, отмена, повтор после сбоя, отмена очереди
и выключатель «Пауза для Юзеров» — под `working_user`.

Права, переходы и журнал действий — ядро `audits.actions`; своей проверки роли или статуса у
маршрута нет. Порядок: форма запроса (422) — ключ запроса (`in-progress`, `key_reused`) — ядро; у
отмены очереди право — раньше ключа.
Ключ, смена и записи обоих журналов — одна транзакция; отказ её откатывает, поэтому ключа не
занимает. Повтор того же ключа работы не делает: ответ собран заново по нынешним правам вошедшего.
Отказы — по виду ядра, не по тексту. Звонок очереди — после фиксации, в потоке: он синхронный (rq);
Redis недоступен — строка журнала, ответ прежний. Тела без декораторов — `acted`, `cancelled` и
`switched`: их видят порчи.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Request, Security
from pydantic import Field
from redis import Redis

from ai_geo_audit.access.refusals import SignedOutError
from ai_geo_audit.api.access import Visitor, working_user
from ai_geo_audit.api.audit_create import Key, fingerprint, reused, same
from ai_geo_audit.api.audits import BIGINT_MAX, AuditCard, AuditNumber, opened
from ai_geo_audit.api.changes import fresh_session
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.audits.actions import (
    QUEUE_ROLE,
    Action,
    ActionRefusedError,
    Refused,
    act,
    can_cancel,
    cancel_queue,
    set_user_pause,
)
from ai_geo_audit.audits.request_keys import (
    WAIT_SECONDS,
    KeyBusyError,
    KeyTakenError,
    Launch,
    NoAuditError,
    claim,
    count,
)
from ai_geo_audit.queue.ring import after_commit

QUEUE_CANCEL: Final = "POST /api/queue/cancel"
#: Тело у действий не читается: отпечаток у всех один.
NO_BODY: Final = fingerprint({})

router = APIRouter(prefix="/api", dependencies=[Security(working_user)])
Working = Annotated[Visitor, Security(working_user)]
Whole = Annotated[int, Field(strict=True, ge=1, le=BIGINT_MAX)]


class CancelBody(RequestModel):
    """Что человек видел в подтверждении: сколько аудитов и наибольший номер."""

    expected: Whole
    max_id: Whole


class Cancelled(RequestModel):
    cancelled: int


class UserPause(RequestModel):
    """Выключатель «Пауза для Юзеров» — в запросе и в ответе."""

    user_pause: Annotated[bool, Field(strict=True)]


@contextmanager
def refusing(visitor: Visitor) -> Iterator[None]:
    """Отказы ключа и ядра — видами договора; слова роли и выключателя — из ядра."""
    try:
        yield
    except KeyBusyError:
        raise Refusal("in-progress", headers={"Retry-After": str(WAIT_SECONDS)}) from None
    except KeyTakenError:
        raise reused() from None
    except NoAuditError:
        raise Refusal("not-found") from None
    except SignedOutError:
        raise Refusal("signed-out") from None
    except ActionRefusedError as refused:
        raise _refusal(refused, visitor) from None


def _refusal(refused: ActionRefusedError, visitor: Visitor) -> Refusal:
    """Вид договора по виду ядра: «такой же» — с тем, что идёт; у права — фраза роли; у прочих слова
    вида."""
    if refused.same is not None:
        return same(refused.same, visitor.actor)
    detail = refused.words if refused.kind is Refused.PERMISSION else None
    return Refusal(refused.kind.value, detail=detail)


async def acted(
    number: int, action: Action, key: UUID, visitor: Visitor, queue: Redis
) -> AuditCard:
    """Тело четырёх действий: ключ, ядро, фиксация, звонок, карточка."""
    actor = visitor.actor
    launch = Launch(actor.user_id, f"POST /api/audits/{number}/{action}", key, NO_BODY)
    outcome = None
    async with fresh_session() as session:
        with refusing(visitor):
            if await claim(session, launch, audit_id=number) is None:
                outcome = await act(session, actor, number, action, at=datetime.now(UTC))
        await session.commit()
    if outcome is not None:
        await asyncio.to_thread(after_commit, queue, outcome)
    return await opened(number, visitor)


async def cancelled(body: CancelBody, key: UUID, visitor: Visitor) -> Cancelled:
    """Тело отмены очереди. Право — раньше ключа, судом и словами ядра; звонка нет: ждущие слота не
    занимали."""
    actor = visitor.actor
    if not can_cancel(actor):
        raise Refusal("permission", detail=QUEUE_ROLE)
    launch = Launch(actor.user_id, QUEUE_CANCEL, key, fingerprint(body.model_dump()))
    async with fresh_session() as session:
        with refusing(visitor):
            done = await claim(session, launch)
            if done is not None:
                return Cancelled(cancelled=done.cancelled or 0)
            number = await cancel_queue(
                session, actor, expected=body.expected, max_id=body.max_id, at=datetime.now(UTC)
            )
            await count(session, launch, number)
        await session.commit()
    return Cancelled(cancelled=number)


async def switched(body: UserPause, visitor: Visitor) -> UserPause:
    """Тело выключателя: ключа нет — повтор того же значения ничего не меняет."""
    async with fresh_session() as session:
        with refusing(visitor):
            value = await set_user_pause(
                session, visitor.actor, body.user_pause, at=datetime.now(UTC)
            )
        await session.commit()
    return UserPause(user_pause=value)


@router.post("/audits/{id}/pause")
async def pause(request: Request, id: AuditNumber, key: Key, visitor: Working) -> AuditCard:
    """Поставить аудит на паузу."""
    return await acted(id, Action.PAUSE, key, visitor, request.app.state.queue_redis)


@router.post("/audits/{id}/resume")
async def resume(request: Request, id: AuditNumber, key: Key, visitor: Working) -> AuditCard:
    """Снять аудит с паузы."""
    return await acted(id, Action.RESUME, key, visitor, request.app.state.queue_redis)


@router.post("/audits/{id}/cancel")
async def cancel(request: Request, id: AuditNumber, key: Key, visitor: Working) -> AuditCard:
    """Отменить аудит."""
    return await acted(id, Action.CANCEL, key, visitor, request.app.state.queue_redis)


@router.post("/audits/{id}/retry")
async def retry(request: Request, id: AuditNumber, key: Key, visitor: Working) -> AuditCard:
    """Вернуть упавший аудит в очередь с места остановки."""
    return await acted(id, Action.RETRY, key, visitor, request.app.state.queue_redis)


@router.post("/queue/cancel")
async def cancel_waiting(body: CancelBody, key: Key, visitor: Working) -> Cancelled:
    """Отменить ждущие и стоящие на паузе — не больше подтверждённого."""
    return await cancelled(body, key, visitor)


@router.put("/queue/user-pause")
async def switch_user_pause(body: UserPause, visitor: Working) -> UserPause:
    """Включить или выключить паузу Юзерам."""
    return await switched(body, visitor)
