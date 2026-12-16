"""Таблица фактов страниц (Ч5.2а2).

Ревизия 0025, после 0024. Написана по модели `PageFacts` в форме `0012`: помощник перечисления,
откат одной командой — ограничения уходят с таблицей; `alembic check` сверяет её с моделью. Строк
ревизия не вставляет. Откат снимает таблицу фактов целиком: факты разбираются заново проходом
разбора из записанных страниц.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Таблица `audit_page_facts`: «аудит, путь, вид» — одна строка, ключ на аудит без каскада."""
    op.create_table(
        "audit_page_facts",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column(
            "view",
            sa.Enum(
                "raw",
                "rendered",
                name="view",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("facts", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("failure", sa.Text(), nullable=True),
        sa.Column(
            "written_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "octet_length(path) >= 1 AND octet_length(path) <= 2048",
            name=op.f("ck_audit_page_facts_path"),
        ),
        sa.CheckConstraint("version >= 0", name=op.f("ck_audit_page_facts_version")),
        sa.CheckConstraint(
            "(facts IS NULL) <> (failure IS NULL)", name=op.f("ck_audit_page_facts_one_of")
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_audit_page_facts_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_page_facts")),
        sa.UniqueConstraint(
            "audit_id", "path", "view", name=op.f("uq_audit_page_facts_audit_id_path_view")
        ),
    )


def downgrade() -> None:
    """Таблица фактов уходит с её ограничениями и строками."""
    op.drop_table("audit_page_facts")
