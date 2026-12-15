"""Таблица страниц аудита (Ч4.4).

Ревизия 0019, после 0018. Написана по модели `AuditPage` в форме `0008`: помощник перечисления,
откат одной командой — ограничения уходят с таблицей; `alembic check` сверяет её с моделью. Строк
ревизия не вставляет. Откат снимает таблицу страниц целиком: после первых обходов на бою — с их
записями и копиями.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | None = None
depends_on: str | None = None


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    """Таблица `audit_pages`: путь у аудита — одна строка, ключ на аудит без каскада."""
    op.create_table(
        "audit_pages",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("source", _enum("crawl", "export", name="source"), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("final_url", sa.Text(), nullable=False),
        sa.Column("status", sa.BigInteger(), nullable=True),
        sa.Column(
            "outcome",
            _enum("read", "not_html", "error", "redirect", "failed", name="outcome"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("cause", sa.Text(), nullable=True),
        sa.Column("chain", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("headers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("elapsed", sa.Interval(), nullable=False),
        sa.Column("body_bytes", sa.BigInteger(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False),
        sa.Column("copy", sa.LargeBinary(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "octet_length(path) >= 1 AND octet_length(path) <= 2048",
            name=op.f("ck_audit_pages_path"),
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_audit_pages_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_pages")),
        sa.UniqueConstraint("audit_id", "path", name=op.f("uq_audit_pages_audit_id_path")),
    )


def downgrade() -> None:
    """Таблица страниц уходит с её ограничениями и записями."""
    op.drop_table("audit_pages")
