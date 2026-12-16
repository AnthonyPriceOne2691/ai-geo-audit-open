"""Таблица версий файлов отчёта (Ч5.6б).

Ревизия 0022, после 0021: колонки и ограничения — по модели `reports.models`, форма — как у
`0020`: помощник перечисления, условия проверок строкой, как их печатает Postgres (A236). Строк
ревизия не вставляет и кода сервиса не импортирует: перечисления — литералами на день ревизии.
Откат снимает таблицу: после первых файлов в бою их теряет.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | None = None
depends_on: str | None = None

KINDS = ("xls",)
OUTCOMES = ("ready", "withheld")


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    """Таблица `report_files`: версия файла аудита — тело с размером и суммой или причина."""
    op.create_table(
        "report_files",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", _enum(*KINDS, name="kind"), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("state", _enum(*OUTCOMES, name="state"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("body", sa.LargeBinary(), nullable=True),
        sa.Column("size", sa.BigInteger(), nullable=True),
        sa.Column("sha256", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("language ~ '^[a-z]{2}$'", name=op.f("ck_report_files_language")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_report_files_version")),
        sa.CheckConstraint(
            "octet_length(name) >= 1 AND octet_length(name) <= 255",
            name=op.f("ck_report_files_name"),
        ),
        sa.CheckConstraint(
            "(state <> 'ready' OR body IS NOT NULL AND size IS NOT NULL AND sha256 IS NOT NULL"
            " AND reason IS NULL)"
            " AND (state <> 'withheld' OR body IS NULL AND size IS NULL AND sha256 IS NULL"
            " AND reason IS NOT NULL)",
            name=op.f("ck_report_files_outcome"),
        ),
        sa.CheckConstraint("size = octet_length(body)", name=op.f("ck_report_files_size")),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_report_files_sha256")),
        sa.CheckConstraint(
            "char_length(reason) >= 1 AND char_length(reason) <= 1000",
            name=op.f("ck_report_files_reason"),
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_report_files_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_files")),
        sa.UniqueConstraint(
            "audit_id",
            "kind",
            "language",
            "version",
            name=op.f("uq_report_files_audit_id_kind_language_version"),
        ),
    )


def downgrade() -> None:
    """Таблица версий файлов с её ограничениями."""
    op.drop_table("report_files")
