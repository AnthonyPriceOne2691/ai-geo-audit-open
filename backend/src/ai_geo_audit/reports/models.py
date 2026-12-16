"""Таблица версий файлов отчёта `report_files` (Ч5.6б): строка — исход сборки.

`ready` — с телом, размером и суммой; `withheld` — с причиной, без тела. `building` и `none` не
хранятся: их выводит `reports.state` из статуса и этапа аудита. Удаления нет: версии хранятся все,
аудит с файлом не удаляется (`RESTRICT`). Номер версии — свой у аудита, вида и языка, от 1; `id` —
номер строки, с версией не связан.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Final

from sqlalchemy import CheckConstraint, ForeignKey, Identity, LargeBinary, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.audits.models import Audit
from ai_geo_audit.storage.models import Base, enum_column

#: Язык файла на вехе — русский; прочие языки добавит Часть 10.
LANGUAGE: Final = "ru"


class FileKind(StrEnum):
    """Вид файла; PDF и Markdown добавит Часть 10."""

    XLS = "xls"


class Outcome(StrEnum):
    """Исход сборки версии."""

    READY = "ready"
    WITHHELD = "withheld"


class ReportFile(Base):
    """Версия файла отчёта аудита."""

    __tablename__ = "report_files"
    __table_args__ = (
        UniqueConstraint("audit_id", "kind", "language", "version"),
        CheckConstraint("language ~ '^[a-z]{2}$'", name="language"),
        CheckConstraint("version >= 1", name="version"),
        CheckConstraint("octet_length(name) >= 1 AND octet_length(name) <= 255", name="name"),
        CheckConstraint(
            "(state <> 'ready' OR body IS NOT NULL AND size IS NOT NULL AND sha256 IS NOT NULL"
            " AND reason IS NULL)"
            " AND (state <> 'withheld' OR body IS NULL AND size IS NULL AND sha256 IS NULL"
            " AND reason IS NOT NULL)",
            name="outcome",
        ),
        CheckConstraint("size = octet_length(body)", name="size"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="sha256"),
        CheckConstraint("char_length(reason) >= 1 AND char_length(reason) <= 1000", name="reason"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    audit_id: Mapped[int] = mapped_column(ForeignKey(Audit.id, ondelete="RESTRICT"))
    kind: Mapped[FileKind] = mapped_column(enum_column(FileKind, name="kind"))
    language: Mapped[str]
    version: Mapped[int]
    state: Mapped[Outcome] = mapped_column(enum_column(Outcome, name="state"))
    name: Mapped[str]
    body: Mapped[bytes | None] = mapped_column(LargeBinary)
    size: Mapped[int | None]
    sha256: Mapped[str | None]
    reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
