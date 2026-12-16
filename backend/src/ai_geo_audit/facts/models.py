"""Таблица фактов страниц (Ч5.2а2): строка на «аудит, путь, вид» — версия набора и факты или
причина сбоя разбора, ровно одно из двух. Вид `raw` — разбор HTML записи страницы, `rendered` —
отрисованный HTML (Ч4.7). Путь — как у страниц Ч4.4: от 1 до 2048 байт. Ключ на аудит без каскада.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Identity, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.audits.models import Audit
from ai_geo_audit.storage.models import Base, enum_column


class FactsView(StrEnum):
    """Вид фактов: разбор HTML записи страницы или отрисованного."""

    RAW = "raw"
    RENDERED = "rendered"


class PageFacts(Base):
    """Факты страницы аудита одного вида: версия набора, факты или причина сбоя, время записи."""

    __tablename__ = "audit_page_facts"
    __table_args__ = (
        UniqueConstraint("audit_id", "path", "view"),
        CheckConstraint("octet_length(path) >= 1 AND octet_length(path) <= 2048", name="path"),
        CheckConstraint("version >= 0", name="version"),
        CheckConstraint("(facts IS NULL) <> (failure IS NULL)", name="one_of"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    audit_id: Mapped[int] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    path: Mapped[str]
    view: Mapped[FactsView] = mapped_column(enum_column(FactsView, name="view"))
    version: Mapped[int]
    facts: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    failure: Mapped[str | None]
    written_at: Mapped[datetime] = mapped_column(server_default=func.now())
