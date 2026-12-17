"""Ключи запросов (Ч3.9в1, Ч3.5б): какой запрос учётки уже сделал работу — таблица
`request_keys`.

Строку пишет сама работа, своей транзакцией: отказ и сбой до фиксации ключа не занимают. Тот же
ключ с тем же маршрутом и отпечатком тела моложе суток — исход сделанной работы: номер аудита или
число отменённых; с другим — `KeyTakenError`. Строка старше суток не действует: учётка снимает свои
при следующей записи ключа, и ключ снова свободен. Границы считает база от начала транзакции
(`now()`), поэтому чтение и уборка одной транзакции судят одинаково. Тела запроса в строке нет —
только его sha256.

Создание пишет ключ последним (`keep`): одну работу на ключ держит замок запуска. У действий
общего замка нет — они занимают ключ первым запросом транзакции (`claim`).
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
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.access.models import User
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit
from ai_geo_audit.storage.models import Base, constraint_of

#: Сколько действует ключ: повтор после обрыва приходит за минуты, сутки — с запасом.
TERM: Final = timedelta(days=1)
TAKEN: Final = "ключ запроса занят другим запросом — повторите с новым ключом"
#: Сколько действие ждёт работу с тем же ключом, с — договор Ч3.9, «Ключ запроса».
WAIT_SECONDS: Final = 5
_WAIT: Final = text("SELECT set_config('lock_timeout', :value, true)")
_LOCK_NOT_AVAILABLE: Final = "55P03"
_NO_AUDIT: Final = "fk_request_keys_audit_id_audits"


class KeyTakenError(AuditRefusedError):
    """Ключ учётки уже сделал другую работу: иной маршрут или иное тело."""


class KeyBusyError(Exception):
    """Работа с этим ключом ещё идёт — дольше предела ожидания."""


class NoAuditError(Exception):
    """Аудита, с которым просят работать, нет."""


class Launch(NamedTuple):
    """Запрос по HTTP: учётка, маршрут, ключ запроса и отпечаток тела."""

    user_id: int
    route: str
    key: UUID
    fingerprint: str


class Done(NamedTuple):
    """Что этот запрос уже сделал: номер аудита или число отменённых — одно из двух."""

    audit_id: int | None
    cancelled: int | None


class RequestKey(Base):
    """Сделанная работа: чей запрос, какой ключ, маршрут, отпечаток тела и исход — аудит или
    число отменённых."""

    __tablename__ = "request_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        CheckConstraint("fingerprint ~ '^[0-9a-f]{64}$'", name="fingerprint"),
        CheckConstraint("num_nonnulls(audit_id, cancelled) = 1", name="outcome"),
        Index("ix_request_keys_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey(User.id, ondelete="RESTRICT"))
    key: Mapped[UUID]
    route: Mapped[str]
    fingerprint: Mapped[str]
    audit_id: Mapped[int | None] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    cancelled: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


async def seen(session: AsyncSession, launch: Launch) -> Done | None:
    """Что этот запрос уже сделал; `None` — ключ свободен."""
    outcome = (RequestKey.audit_id, RequestKey.cancelled)
    query = select(RequestKey.route, RequestKey.fingerprint, *outcome).where(
        RequestKey.user_id == launch.user_id,
        RequestKey.key == launch.key,
        RequestKey.created_at > func.now() - TERM,
    )
    found = (await session.execute(query)).one_or_none()
    if found is None:
        return None
    if (found.route, found.fingerprint) != (launch.route, launch.fingerprint):
        raise KeyTakenError(TAKEN)
    return Done(found.audit_id, found.cancelled)


async def claim(
    session: AsyncSession, launch: Launch, *, audit_id: int | None = None
) -> Done | None:
    """Занять ключ первым запросом транзакции работы: `None` — ключ наш, работа впереди; `Done` —
    она уже сделана. Без номера аудита строка — об отмене очереди, с нулём отменённых: число ставит
    `count`. Вставка того же ключа разом ждёт первую до `WAIT_SECONDS`: первая зафиксирована —
    её исход, откатилась — ключ наш. Старую строку под замком другого запроса уборка обходит."""
    await session.execute(_WAIT, {"value": f"{WAIT_SECONDS}s"})
    old = (
        select(RequestKey.id)
        .where(RequestKey.user_id == launch.user_id, RequestKey.created_at <= func.now() - TERM)
        .with_for_update(skip_locked=True)
    )
    await session.execute(delete(RequestKey).where(RequestKey.id.in_(old)))
    row = {"audit_id": audit_id, "cancelled": 0 if audit_id is None else None}
    taking = (
        pg_insert(RequestKey)
        .values(**launch._asdict(), **row)
        .on_conflict_do_nothing(index_elements=[RequestKey.user_id, RequestKey.key])
        .returning(RequestKey.id)
    )
    try:
        ours = (await session.execute(taking)).first() is not None
    except IntegrityError as failure:
        if constraint_of(failure) != _NO_AUDIT:
            raise
        raise NoAuditError from None
    except DBAPIError as failure:
        if getattr(failure.orig, "sqlstate", None) != _LOCK_NOT_AVAILABLE:
            raise
        raise KeyBusyError from None
    if ours:
        return None
    done = await seen(session, launch)
    if done is None:
        raise KeyBusyError
    return done


async def count(session: AsyncSession, launch: Launch, cancelled: int) -> None:
    """Число отменённых — в строку своего ключа, той же транзакцией."""
    mine = (RequestKey.user_id == launch.user_id, RequestKey.key == launch.key)
    await session.execute(update(RequestKey).where(*mine).values(cancelled=cancelled))


async def keep(session: AsyncSession, launch: Launch, audit_id: int) -> None:
    """Строка ключа с номером аудита в транзакции работы; строки учётки старше суток — снять."""
    old = (RequestKey.user_id == launch.user_id, RequestKey.created_at <= func.now() - TERM)
    await session.execute(delete(RequestKey).where(*old))
    await session.execute(insert(RequestKey).values(**launch._asdict(), audit_id=audit_id))
