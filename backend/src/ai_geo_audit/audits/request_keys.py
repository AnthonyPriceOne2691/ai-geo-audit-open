"""Ключи запросов (Ч3.9в1): какой запрос учётки уже сделал работу — таблица `request_keys`.

Строку пишет сама работа, своей транзакцией: отказ и сбой до фиксации ключа не занимают. Тот же
ключ с тем же маршрутом и отпечатком тела моложе суток — номер аудита, который уже создан; с
другим — `KeyTakenError`. Строка старше суток не действует: учётка снимает свои при следующей
записи ключа, и ключ снова свободен. Границы считает база от начала транзакции (`now()`), поэтому
чтение и уборка одной транзакции судят одинаково. Тела запроса в строке нет — только его sha256.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final, NamedTuple
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    UniqueConstraint,
    delete,
    func,
    insert,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.access.models import User
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit
from ai_geo_audit.storage.models import Base

#: Сколько действует ключ: повтор после обрыва приходит за минуты, сутки — с запасом.
TERM: Final = timedelta(days=1)
TAKEN: Final = "ключ запроса занят другим запросом — повторите с новым ключом"


class KeyTakenError(AuditRefusedError):
    """Ключ учётки уже сделал другую работу: иной маршрут или иное тело."""


class Launch(NamedTuple):
    """Запрос по HTTP: учётка, маршрут, ключ запроса и отпечаток тела."""

    user_id: int
    route: str
    key: UUID
    fingerprint: str


class RequestKey(Base):
    """Сделанная работа: чей запрос, какой ключ, маршрут, отпечаток тела и аудит."""

    __tablename__ = "request_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        CheckConstraint("fingerprint ~ '^[0-9a-f]{64}$'", name="fingerprint"),
        Index("ix_request_keys_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey(User.id, ondelete="RESTRICT"))
    key: Mapped[UUID]
    route: Mapped[str]
    fingerprint: Mapped[str]
    audit_id: Mapped[int] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


async def seen(session: AsyncSession, launch: Launch) -> int | None:
    """Номер аудита, который этот запрос уже создал; `None` — ключ свободен."""
    query = select(RequestKey.route, RequestKey.fingerprint, RequestKey.audit_id).where(
        RequestKey.user_id == launch.user_id,
        RequestKey.key == launch.key,
        RequestKey.created_at > func.now() - TERM,
    )
    found = (await session.execute(query)).one_or_none()
    if found is None:
        return None
    if (found.route, found.fingerprint) != (launch.route, launch.fingerprint):
        raise KeyTakenError(TAKEN)
    number: int = found.audit_id
    return number


async def keep(session: AsyncSession, launch: Launch, audit_id: int) -> None:
    """Строка ключа с номером аудита в транзакции работы; строки учётки старше суток — снять."""
    old = (RequestKey.user_id == launch.user_id, RequestKey.created_at <= func.now() - TERM)
    await session.execute(delete(RequestKey).where(*old))
    await session.execute(insert(RequestKey).values(**launch._asdict(), audit_id=audit_id))
