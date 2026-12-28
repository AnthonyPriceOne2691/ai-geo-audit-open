"""Ключи повторов создания аудита Ч3.9в1.

Уникальная пара — учётка и UUID. Отпечаток охватывает исходные поля вместе с set_id.
Чтение и запись выполняет транзакция создания под AUDIT_START. Метаданные отдельные,
чтобы описание таблицы не меняло состав миграций и общей очистки тестовых баз.
Создание и удаление таблицы на этом этапе принадлежат фикстуре test_audit_commit_once.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import timedelta
from typing import Final, NamedTuple
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Table,
    Text,
    Uuid,
    delete,
    func,
    insert,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.models import User
from ai_geo_audit.access.rights import Actor
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit, AuditStatus

LIFETIME: Final = timedelta(hours=24)
CREATED_CODE: Final = 201

REQUEST_KEYS = Table(
    "request_keys",
    MetaData(),
    Column("user_id", BigInteger, ForeignKey(User.id, ondelete="RESTRICT"), primary_key=True),
    Column("key", Uuid, primary_key=True),
    Column("route", Text, nullable=False),
    Column("fingerprint", Text, nullable=False),
    Column("audit_id", BigInteger, ForeignKey(Audit.id, ondelete="RESTRICT"), nullable=False),
    Column("response_code", BigInteger, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("fingerprint ~ '^[0-9a-f]{64}$'", name="ck_request_keys_fingerprint"),
    CheckConstraint("response_code = 201", name="ck_request_keys_response_code"),
    Index("ix_request_keys_user_id_created_at", "user_id", "created_at"),
)


class Launch(NamedTuple):
    actor: Actor
    key: UUID
    route: str
    fingerprint: str
    set_id: int


class KeyTakenError(AuditRefusedError):
    """Ключ учётки уже использован для другого запроса."""


def fingerprint(body: Mapping[str, object]) -> str:
    """Порядок полей объекта и пробелы JSON не влияют на отпечаток."""
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


async def seen(session: AsyncSession, launch: Launch) -> tuple[int, AuditStatus] | None:
    """Проверить живой ключ учётки и прочитать текущий статус его аудита."""
    columns = REQUEST_KEYS.c
    query = (
        select(columns.route, columns.fingerprint, columns.audit_id, columns.response_code)
        .add_columns(Audit.status)
        .select_from(REQUEST_KEYS)
        .join(Audit, Audit.id == columns.audit_id)
        .where(
            columns.user_id == launch.actor.user_id,
            columns.key == launch.key,
            columns.created_at > func.now() - LIFETIME,
        )
    )
    found = (await session.execute(query)).one_or_none()
    if found is None:
        return None
    if found.route != launch.route or found.fingerprint != launch.fingerprint:
        raise KeyTakenError("ключ уже использован для другого запроса")
    if found.response_code != CREATED_CODE:
        raise RuntimeError("неизвестный код сохранённого ответа создания")
    return found.audit_id, found.status


async def keep(session: AsyncSession, launch: Launch, number: int) -> None:
    """Снять истёкшие ключи учётки и записать результат в транзакции вызывающего."""
    user_id = launch.actor.user_id
    expired = delete(REQUEST_KEYS).where(
        REQUEST_KEYS.c.user_id == user_id,
        REQUEST_KEYS.c.created_at <= func.now() - LIFETIME,
    )
    await session.execute(expired)
    record = insert(REQUEST_KEYS).values(
        user_id=user_id,
        key=launch.key,
        route=launch.route,
        fingerprint=launch.fingerprint,
        audit_id=number,
        response_code=CREATED_CODE,
    )
    await session.execute(record)
