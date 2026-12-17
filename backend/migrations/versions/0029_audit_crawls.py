"""Запись обхода аудита (Ч4.5): таблица `audit_crawls` — строка на аудит, ключ — сам аудит.

Ревизия 0029, после 0028. Написана по модели `AuditCrawl`: откат одной командой — ограничения
уходят с таблицей; `alembic check` сверяет её с моделью. Строк ревизия не вставляет. Откат снимает
записи обходов вместе со снимками очередей: недошедший обход после него начнётся сначала.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | None = None
depends_on: str | None = None


def _count(name: str) -> sa.Column[int]:
    """Счётчик с нуля."""
    return sa.Column(name, sa.BigInteger(), server_default=sa.text("0"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "audit_crawls",
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("robots", sa.LargeBinary(), nullable=False),
        sa.Column("robots_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sitemap", sa.LargeBinary(), nullable=True),
        sa.Column("snapshot", sa.LargeBinary(), nullable=True),
        sa.Column("snapshot_version", sa.BigInteger(), nullable=True),
        _count("issued"),
        _count("written"),
        _count("copy_bytes"),
        _count("slowdown"),
        sa.Column("in_work", sa.Text(), nullable=True),
        sa.Column(
            "falls",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("spent", sa.Interval(), server_default=sa.text("'00:00:00'"), nullable=False),
        sa.Column("links_lost", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "end_kind",
            sa.Enum(
                "whole",
                "limit",
                "bounds",
                "time",
                "down",
                "elsewhere",
                "robots",
                "no_links",
                name="end_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("end_words", sa.Text(), nullable=True),
        sa.Column("end_detail", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(snapshot IS NULL) = (snapshot_version IS NULL)",
            name=op.f("ck_audit_crawls_snapshot"),
        ),
        sa.CheckConstraint(
            "issued >= 0 AND written >= 0 AND copy_bytes >= 0 AND slowdown >= 0"
            " AND spent >= '00:00:00'::interval",
            name=op.f("ck_audit_crawls_counts"),
        ),
        sa.CheckConstraint(
            "octet_length(in_work) >= 1 AND octet_length(in_work) <= 2048",
            name=op.f("ck_audit_crawls_in_work"),
        ),
        sa.CheckConstraint(
            "char_length(end_words) >= 1 AND (end_kind IS NULL) = (end_words IS NULL)"
            " AND (end_detail IS NULL OR end_words IS NOT NULL)",
            name=op.f("ck_audit_crawls_end"),
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_audit_crawls_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("audit_id", name=op.f("pk_audit_crawls")),
    )


def downgrade() -> None:
    """Таблица уходит со своими ограничениями и записями."""
    op.drop_table("audit_crawls")
