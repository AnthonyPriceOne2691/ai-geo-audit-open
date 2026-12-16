"""Создание аудита (Ч3.9в1): `POST /api/audits` под `working_user` — поля ввода, `set_id` и ключ
запроса `Idempotency-Key`; удача — 201 и карточка.

Схема держит имена полей, `set_id` и ключ; значения полей судят правила аудита (`audits.launch`) —
неверный тип поля приходит причиной 400 вместе с остальными, а не 422. Тело без декоратора —
`created`: его видят порчи. Отказы — по классу исхода, не по тексту: причины — `audit-refused`,
такой же — `same-audit` с номером, статусом и доменом того, что идёт, ключ другого запроса — 422
`key_reused` у заголовка, замок занят — `busy`. Сбой записи и фиксации, ключ настроек не задан —
наверх, слой входа отвечает `internal`: исход фиксации сверяет повтор тем же ключом. Звонок очереди
— после фиксации и только новому аудиту; он синхронный (rq), поэтому идёт в потоке, а Redis
недоступен — строка журнала, ответ всё равно 201.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Annotated, Any, Final
from uuid import UUID

from fastapi import APIRouter, Header, Request, Security
from fastapi.exceptions import RequestValidationError
from pydantic import Field
from redis import Redis

from ai_geo_audit.access.rights import Actor
from ai_geo_audit.api.access import Visitor, working_user
from ai_geo_audit.api.audits import BIGINT_MAX, AuditCard, opened
from ai_geo_audit.api.changes import fresh_session
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.audits.actions import can_cancel
from ai_geo_audit.audits.create import AuditBusyError
from ai_geo_audit.audits.launch import LaunchRefusedError, launch
from ai_geo_audit.audits.models import WORDS
from ai_geo_audit.audits.request_keys import KeyTakenError, Launch
from ai_geo_audit.audits.status import Same
from ai_geo_audit.queue.ring import after_commit

KEY_HEADER: Final = "Idempotency-Key"
#: Маршрут в строке ключа: тот же ключ у другого маршрута — другой запрос.
ROUTE: Final = "POST /api/audits"
SAME: Final = "Такой же аудит уже идёт — № {}, «{}», {}; дождитесь его конца"
#: Хвост тому, кто вправе отменить: Руководителю и Админу.
OR_CANCEL: Final = " или отмените его"

router = APIRouter(prefix="/api/audits")
Working = Annotated[Visitor, Security(working_user)]
Key = Annotated[UUID, Header(alias=KEY_HEADER)]


class CreateBody(RequestModel):
    """Поля ввода Ч3.1 — как пришли, их судят правила аудита; `set_id` — номер набора."""

    domain: Any = None
    priority_pages: Any = None
    queries: Any = None
    competitors: Any = None
    language: Any = None
    country: Any = None
    mode: Any = None
    page_limit: Any = None
    ignore_robots: Any = None
    sc_sitemap_submitted: Any = None
    sc_video_indexed: Any = None
    logs_ai_bots: Any = None
    set_id: Annotated[int, Field(strict=True, ge=1, le=BIGINT_MAX)]


def fingerprint(body: dict[str, Any]) -> str:
    """sha256 канонического JSON тела: порядок ключей значения не имеет. Знаки — кодами (ASCII):
    одиночный суррогат в строке UTF-8 не записал бы."""
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


async def created(body: CreateBody, key: UUID, visitor: Visitor, queue: Redis) -> AuditCard:
    """Тело маршрута без декоратора — его видят порчи."""
    given = body.model_dump(exclude_unset=True)
    request = Launch(visitor.actor.user_id, ROUTE, key, fingerprint(given))
    del given["set_id"]
    async with fresh_session() as session:
        try:
            done = await launch(session, given, body.set_id, visitor.actor.role, request)
        except LaunchRefusedError as refused:
            reasons: list[dict[str, object]] = [reason._asdict() for reason in refused.reasons]
            raise Refusal("audit-refused", detail=str(refused), reasons=reasons) from None
        except KeyTakenError:
            raise reused() from None
        except AuditBusyError:
            raise Refusal("busy") from None
    await asyncio.to_thread(after_commit, queue, done)
    card = await opened(done.number, visitor)
    if not (done.written or done.replay):
        raise same(Same(done.number, done.status, card.domain), visitor.actor)
    return card


def reused() -> RequestValidationError:
    """422 `key_reused` у заголовка: ключ учётки уже сделал другую работу."""
    return RequestValidationError([{"loc": ("header", KEY_HEADER), "type": "key_reused"}])


def same(found: Same, actor: Actor) -> Refusal:
    """Отказ «такой же» у создания и у повтора после сбоя: статус — тот, что видела работа под
    замком; кто вправе отменить, узнаёт и об этом."""
    detail = SAME.format(found.number, WORDS[found.status], found.domain)
    detail += OR_CANCEL if can_cancel(actor) else ""
    audit = {"id": found.number, "status": found.status, "domain": found.domain}
    return Refusal("same-audit", detail=detail, audit=audit)


@router.post("", status_code=201)
async def create_audit(request: Request, body: CreateBody, key: Key, visitor: Working) -> AuditCard:
    """Создать аудит; `no-store` ставит прослойка входа."""
    return await created(body, key, visitor, request.app.state.queue_redis)
