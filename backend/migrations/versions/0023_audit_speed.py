"""Замеры скорости (Ч4.8б): таблица `audit_speed`, стратегии замера у аудита, вид шага `speed`.

Ревизия 0023, после 0022. Создана руками: колонки и проверки — те же, что у `audits.models`;
сверку держат сверка моделей с базой и `alembic check`, выражения проверок автора — A236,
значения перечислений — A16. Колонка `audits.speed_strategies` у строк до ревизии — NULL «ещё не
выбраны» (соглашение `0006`: колонка задним числом — NULL, а не умолчание). Вид шага — проверка
колонки `audit_steps.kind`: пересоздаётся со всеми видами `audits.models.StepKind` на день ревизии.

Откат снимает таблицу с замерами, колонку стратегий и шаги вида `speed`, затем возвращает прежний
перечень видов: на бою — только с потерей замеров.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | None = None
depends_on: str | None = None

#: Виды шага до ревизии — как у `0008`: ревизия код сервиса не импортирует.
KINDS_BEFORE = ("page", "check", "answer", "file")
KIND_CHECK = "ck_audit_steps_kind"
#: Виды отказа замера — `speed.psi_parse.Kind` на день ревизии.
FAILURES = (
    "network",
    "too_big",
    "api",
    "key",
    "quota",
    "quota_day",
    "lighthouse",
    "form",
    "key_missing",
    "deadline",
)
STRATEGIES_CHECK = (
    "cardinality(speed_strategies) >= 1 AND cardinality(speed_strategies) <= 2"
    " AND speed_strategies <@ ARRAY['mobile', 'desktop']"
)
#: Проверки строки замера: путь — место под приставку стратегии в цели шага; согласие исхода с
#: лабораторией, причиной и видом; источник и отпечаток ключа — оба или ни одного.
CHECKS = {
    "path": "octet_length(path) >= 1 AND octet_length(path) <= 2040",
    "reason": "char_length(reason) >= 1 AND char_length(reason) <= 1000",
    "measured": "outcome <> 'measured' OR lab IS NOT NULL AND reason IS NULL AND kind IS NULL",
    "failed": "outcome <> 'failed' OR lab IS NULL AND reason IS NOT NULL AND kind IS NOT NULL",
    "key": "(key_source IS NULL) = (key_fingerprint IS NULL)",
}


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def _json(name: str) -> sa.Column[object]:
    """Блок значений JSONB, которого может не быть."""
    return sa.Column(name, postgresql.JSONB(astext_type=sa.Text()), nullable=True)


def _kinds(kinds: tuple[str, ...]) -> None:
    """Проверка вида шага заново: прежняя уходит, новая — со списком `kinds`."""
    op.drop_constraint(op.f(KIND_CHECK), "audit_steps", type_="check")
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(op.f(KIND_CHECK), "audit_steps", f"kind IN ({listed})")


def upgrade() -> None:
    """Таблица замеров, колонка стратегий с проверкой, вид шага `speed`."""
    op.create_table(
        "audit_speed",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("strategy", _enum("mobile", "desktop", name="strategy"), nullable=False),
        sa.Column("outcome", _enum("measured", "failed", name="outcome"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("kind", _enum(*FAILURES, name="kind"), nullable=True),
        sa.Column("final_url", sa.Text(), nullable=True),
        _json("lab"),
        _json("page"),
        _json("origin"),
        sa.Column("origin_fallback", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Text(), nullable=True),
        sa.Column("analyzed_at", sa.Text(), nullable=True),
        sa.Column("seconds", sa.Numeric(), nullable=False),
        sa.Column("key_source", _enum("settings", "env", name="key_source"), nullable=True),
        sa.Column("key_fingerprint", sa.Text(), nullable=True),
        sa.Column("copy", sa.LargeBinary(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        *(
            sa.CheckConstraint(condition, name=op.f(f"ck_audit_speed_{name}"))
            for name, condition in CHECKS.items()
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_audit_speed_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_speed")),
        sa.UniqueConstraint(
            "audit_id", "path", "strategy", name=op.f("uq_audit_speed_audit_id_path_strategy")
        ),
    )
    strategies = sa.Column("speed_strategies", postgresql.ARRAY(sa.Text()), nullable=True)
    op.add_column("audits", strategies)
    op.create_check_constraint(op.f("ck_audits_speed_strategies"), "audits", STRATEGIES_CHECK)
    _kinds((*KINDS_BEFORE, "speed"))


def downgrade() -> None:
    """Таблица и колонка уходят со строками и проверками; шаги `speed` — до прежнего перечня."""
    op.drop_table("audit_speed")
    op.drop_column("audits", "speed_strategies")
    op.execute("DELETE FROM audit_steps WHERE kind = 'speed'")
    _kinds(KINDS_BEFORE)
