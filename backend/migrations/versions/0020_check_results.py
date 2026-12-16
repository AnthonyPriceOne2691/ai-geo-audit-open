"""Таблицы итогов проверок и выводов страниц (Ч5.1б).

Ревизия 0020, после 0019: колонки и ограничения — по моделям `checks.models`, форма — как у
`0008`: помощник перечисления, условия проверок строкой, как их печатает Postgres (A236), откат без
`drop_index`. Строк ревизия не вставляет и кода сервиса не импортирует: перечисления и списки видов
основания — литералами на день ревизии. Откат снимает выводы страниц, затем итоги: после первых
записей в бою их теряет.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | None = None
depends_on: str | None = None

STATUSES = ("ok", "attention", "error", "no_data")
BASES = (
    "measure",
    "finding",
    "mark",
    "share",
    "key_page",
    "no_source",
    "model",
    "model_part",
    "platforms",
    "no_mark",
    "not_collected",
    "empty",
    "setup",
    "failed",
)
UNITS = ("s", "ms", "mb", "percent", "chars", "clicks", "count", "number")
#: Решающие виды основания и причины «Нет данных» — `checks.verdict.DECISIVE` на день ревизии.
DECISIVE = BASES[:5]
REASONS = BASES[5:]
UNDECIDED = "status <> 'ok' AND status <> 'attention' AND status <> 'error'"
COUNTS = "pages_ok, pages_attention, pages_error, pages_no_data"


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def _none_of(values: tuple[str, ...]) -> str:
    """«Вид основания — ни одно из значений» цепочкой `<>`, как её печатает Postgres."""
    return " AND ".join(f"basis <> '{value}'" for value in values)


def upgrade() -> None:
    """Таблица итогов `check_results` и выводов страниц `check_result_pages` с ограничениями."""
    op.create_table(
        "check_results",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("status", _enum(*STATUSES, name="status"), nullable=False),
        sa.Column("basis", _enum(*BASES, name="basis"), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=True),
        sa.Column("threshold", sa.Numeric(), nullable=True),
        sa.Column("unit", _enum(*UNITS, name="unit"), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("pages_ok", sa.BigInteger(), nullable=True),
        sa.Column("pages_attention", sa.BigInteger(), nullable=True),
        sa.Column("pages_error", sa.BigInteger(), nullable=True),
        sa.Column("pages_no_data", sa.BigInteger(), nullable=True),
        sa.Column("recommendation", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            r"code ~ '^[0-9]{1,2}(\.[0-9]{1,2})?$'", name=op.f("ck_check_results_code")
        ),
        sa.CheckConstraint(
            f"(status <> 'no_data' OR {_none_of(DECISIVE)})"
            f" AND ({UNDECIDED} OR {_none_of(REASONS)})",
            name=op.f("ck_check_results_basis_kind"),
        ),
        sa.CheckConstraint(
            "char_length(detail) >= 1 AND char_length(detail) <= 1000",
            name=op.f("ck_check_results_detail"),
        ),
        sa.CheckConstraint(
            f"num_nulls({COUNTS}) = 4 OR num_nulls({COUNTS}) = 0 AND pages_ok >= 0"
            " AND pages_attention >= 0 AND pages_error >= 0 AND pages_no_data >= 0",
            name=op.f("ck_check_results_pages"),
        ),
        sa.CheckConstraint(
            "(status <> 'attention' AND status <> 'error' OR recommendation IS NOT NULL)"
            " AND (status <> 'ok' AND status <> 'no_data' OR recommendation IS NULL)"
            # Предел рекомендации = reference.file.TEXT_MAX на день ревизии.
            " AND char_length(recommendation) >= 1 AND char_length(recommendation) <= 4000",
            name=op.f("ck_check_results_recommendation"),
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_check_results_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_check_results")),
        sa.UniqueConstraint("audit_id", "code", name=op.f("uq_check_results_audit_id_code")),
    )
    op.create_table(
        "check_result_pages",
        sa.Column("result_id", sa.BigInteger(), nullable=False),
        sa.Column("page", sa.Text(), nullable=False),
        sa.Column("status", _enum(*STATUSES, name="status"), nullable=False),
        sa.Column("basis", _enum(*BASES, name="basis"), nullable=True),
        sa.Column("value", sa.Numeric(), nullable=True),
        sa.Column("threshold", sa.Numeric(), nullable=True),
        sa.Column("unit", _enum(*UNITS, name="unit"), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "octet_length(page) >= 1 AND octet_length(page) <= 2048",
            name=op.f("ck_check_result_pages_page"),
        ),
        sa.CheckConstraint(
            "(status <> 'ok' OR basis IS NULL)"
            " AND (status <> 'attention' AND status <> 'error'"
            f" OR basis IS NOT NULL AND {_none_of(REASONS)})"
            f" AND (status <> 'no_data' OR basis IS NOT NULL AND {_none_of(DECISIVE)})",
            name=op.f("ck_check_result_pages_basis_kind"),
        ),
        sa.CheckConstraint(
            "status <> 'ok' OR value IS NULL AND threshold IS NULL AND unit IS NULL",
            name=op.f("ck_check_result_pages_numbers"),
        ),
        sa.CheckConstraint(
            "(status <> 'ok' OR detail IS NULL) AND char_length(detail) >= 1"
            " AND char_length(detail) <= 1000",
            name=op.f("ck_check_result_pages_detail"),
        ),
        sa.ForeignKeyConstraint(
            ["result_id"],
            ["check_results.id"],
            name=op.f("fk_check_result_pages_result_id_check_results"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("result_id", "page", name=op.f("pk_check_result_pages")),
    )


def downgrade() -> None:
    """Выводы страниц уходят первыми — их ключ держит итоги; затем итоги с их ограничениями."""
    op.drop_table("check_result_pages")
    op.drop_table("check_results")
