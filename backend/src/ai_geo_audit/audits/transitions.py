"""Журнал смен статуса аудита (Ч3.9б): строка на каждую запись статуса — «из» (`NULL` — само
создание), «в», время транзакции и автор (`NULL` — сервис). Пишет только триггер базы той же
транзакцией, что запись статуса (ревизия `audit_transitions`); правку и удаление держат её
триггеры, `TRUNCATE` — право: у роли сервиса его нет. Номер строки — порядок записи статусов
одного аудита (Р5): кэш последовательности — 1 (по умолчанию Postgres), а строку триггер вставляет
под замком строки аудита. Индекс — аудит и номер: журнал читают по аудиту в порядке номеров.
Модель — своим модулем, не в `models.py`: так её файл не встаёт в долю порч к `api/audits.py`.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.access.models import User
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.storage.models import Base, enum_column


class AuditTransition(Base):
    """Строка журнала: аудит, «из», «в», время транзакции, автор."""

    __tablename__ = "audit_transitions"
    __table_args__ = (
        CheckConstraint("from_status IS DISTINCT FROM to_status", name="change"),
        Index("ix_audit_transitions_audit_id_id", "audit_id", "id"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    audit_id: Mapped[int] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    from_status: Mapped[AuditStatus | None] = mapped_column(
        enum_column(AuditStatus, name="from_status")
    )
    to_status: Mapped[AuditStatus] = mapped_column(enum_column(AuditStatus, name="to_status"))
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    author_id: Mapped[int | None] = mapped_column(ForeignKey(User.id, ondelete="RESTRICT"))
