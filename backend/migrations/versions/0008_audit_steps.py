"""Таблица шагов прогона, «без robots.txt» и отметки специалиста у аудитов (Ч3.1в).

Ревизия 0008, после 0007. Создана 2026-12-08 14:48:42.446970+00:00 командой
`alembic revision --autogenerate`; руками — только форма: помощник перечисления и откат без
`drop_index` (индекс уходит с таблицей), как у `0006`, условие индекса одной строкой. Строк ревизия
не вставляет: прежние аудиты получают умолчания колонок. Откат снимает таблицу шагов, с ней — её
ограничения и индекс, и четыре колонки аудитов: после первых шагов и отметок на бою их теряет.

Соглашение: колонка, добавленная задним числом, получает NULL — «неизвестно», а не умолчание,
которое читается как измеренное значение. Отметки специалиста прежних аудитов — NULL «не
отмечено»; у «без robots.txt» умолчание «нет» — известное значение: прежние аудиты созданы без
отключения robots.txt. Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою
ревизию.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | None = None
depends_on: str | None = None

#: Попытки, что держат цель, — `audits.models.LIVE` на день ревизии: ревизия код сервиса не
#: импортирует.
LIVE_WHERE = "status IN ('running', 'done')"


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    """Таблица `audit_steps` с ограничениями и индексом живой попытки; четыре колонки `audits`."""
    op.create_table(
        "audit_steps",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", _enum("page", "check", "answer", "file", name="kind"), nullable=False),
        sa.Column("target", sa.Text(), nullable=False),
        sa.Column("attempt", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "status",
            _enum("running", "done", "failed", name="status"),
            server_default="running",
            nullable=False,
        ),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("failure", _enum("retry", "final", "unknown", name="failure"), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status <> 'done' OR result IS NOT NULL)"
            " AND (status <> 'running' AND status <> 'failed' OR result IS NULL)",
            name=op.f("ck_audit_steps_result"),
        ),
        sa.CheckConstraint(
            "(status <> 'failed' OR error IS NOT NULL AND failure IS NOT NULL)"
            " AND (status <> 'running' AND status <> 'done' OR error IS NULL AND failure IS NULL)"
            " AND char_length(error) >= 1 AND char_length(error) <= 1000",
            name=op.f("ck_audit_steps_error"),
        ),
        sa.CheckConstraint(
            "(status <> 'running' OR finished_at IS NULL)"
            " AND (status <> 'done' AND status <> 'failed' OR finished_at IS NOT NULL)",
            name=op.f("ck_audit_steps_finished"),
        ),
        sa.CheckConstraint("attempt >= 1", name=op.f("ck_audit_steps_attempt")),
        sa.CheckConstraint(
            "octet_length(target) >= 1 AND octet_length(target) <= 2048",
            name=op.f("ck_audit_steps_target"),
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_audit_steps_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_steps")),
        sa.UniqueConstraint(
            "audit_id",
            "kind",
            "target",
            "attempt",
            name=op.f("uq_audit_steps_audit_id_kind_target_attempt"),
        ),
    )
    op.create_index(
        "uq_audit_steps_live",
        "audit_steps",
        ["audit_id", "kind", "target"],
        unique=True,
        postgresql_where=sa.text(LIVE_WHERE),
    )
    op.add_column(
        "audits",
        sa.Column("ignore_robots", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("audits", sa.Column("sc_sitemap_submitted", sa.Boolean(), nullable=True))
    op.add_column("audits", sa.Column("sc_video_indexed", sa.Boolean(), nullable=True))
    op.add_column(
        "audits",
        sa.Column("logs_ai_bots", _enum("served", "blocked", name="logs_ai_bots"), nullable=True),
    )


def downgrade() -> None:
    """Четыре колонки аудитов уходят, с ними — проверка ИИ-ботов; таблица шагов — с её
    ограничениями и индексом."""
    op.drop_column("audits", "logs_ai_bots")
    op.drop_column("audits", "sc_video_indexed")
    op.drop_column("audits", "sc_sitemap_submitted")
    op.drop_column("audits", "ignore_robots")
    op.drop_table("audit_steps")
