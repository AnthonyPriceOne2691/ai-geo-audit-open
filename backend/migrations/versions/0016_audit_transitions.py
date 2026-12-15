"""Журнал смен статуса аудитов `audit_transitions` (Ч3.9б).

Ревизия 0016, после 0015 (действия правок). Создана 2026-12-11 руками по образцу `0008` и `0003`: таблица — как у
`audits.transitions.AuditTransition`, сверку держат сверка моделей с базой и `alembic check`.
Строку журнала пишут триггеры записи на `audits` той же транзакцией, что запись статуса:
`AFTER INSERT` — «— → статус», `AFTER UPDATE OF status` при смене значения — «из → в»; автор — из
настройки транзакции `ai_geo_audit.author`, пустая строка — сервис, негодное значение — ошибка
записи статуса целиком. Правку и удаление строк держит триггер журнала. Функции — без
`SECURITY DEFINER`: вставку делает роль, что пишет статус, права у неё — умолчаниями ролей.

Данные не трогаются: прежние аудиты строк журнала не получают. Откат — только на пустом журнале:
иначе отказ словами до снятия триггеров, схему меняет ревизия вперёд. Номер — следующий по
порядку; кто сливает вторым, перенумеровывает свою ревизию.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | None = None
depends_on: str | None = None

#: Статусы — `audits.models.AuditStatus` на день ревизии: ревизия код сервиса не импортирует.
STATUSES = ("queued", "running", "paused", "review", "done", "cancelled", "failed")
#: По команде на вызов: asyncpg не принимает несколько команд в одном подготовленном запросе.
FUNCTIONS = (
    """
CREATE FUNCTION audit_created_journal() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO audit_transitions (audit_id, from_status, to_status, at, author_id)
    VALUES (NEW.id, NULL, NEW.status, now(),
        NULLIF(current_setting('ai_geo_audit.author', true), '')::bigint);
    RETURN NULL;
END $$
""",
    """
CREATE FUNCTION audit_status_journal() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO audit_transitions (audit_id, from_status, to_status, at, author_id)
    VALUES (NEW.id, OLD.status, NEW.status, now(),
        NULLIF(current_setting('ai_geo_audit.author', true), '')::bigint);
    RETURN NULL;
END $$
""",
    """
CREATE FUNCTION audit_transitions_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'журнал смен статуса только дописывается — строку не правят и не удаляют';
END $$
""",
)
TRIGGERS = (
    "CREATE TRIGGER audits_created_journal AFTER INSERT ON audits"
    " FOR EACH ROW EXECUTE FUNCTION audit_created_journal()",
    "CREATE TRIGGER audits_status_journal AFTER UPDATE OF status ON audits"
    " FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)"
    " EXECUTE FUNCTION audit_status_journal()",
    "CREATE TRIGGER audit_transitions_frozen BEFORE UPDATE OR DELETE ON audit_transitions"
    " FOR EACH ROW EXECUTE FUNCTION audit_transitions_frozen()",
)
NOT_EMPTY = "журнал смен статуса не пуст — откат стёр бы историю: схему меняет ревизия вперёд"


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    """Таблица журнала, индекс по аудиту и номеру, три функции и три триггера."""
    op.create_table(
        "audit_transitions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("from_status", _enum(*STATUSES, name="from_status"), nullable=True),
        sa.Column("to_status", _enum(*STATUSES, name="to_status"), nullable=False),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("author_id", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "from_status IS DISTINCT FROM to_status", name=op.f("ck_audit_transitions_change")
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_audit_transitions_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_audit_transitions_author_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_transitions")),
    )
    op.create_index("ix_audit_transitions_audit_id_id", "audit_transitions", ["audit_id", "id"])
    for statement in (*FUNCTIONS, *TRIGGERS):
        op.execute(statement)


def downgrade() -> None:
    """На пустом журнале — снять триггеры, таблицу и функции; строки есть — отказ словами. Замок
    журнала до счёта: строка, вставленная между счётом и сносом, ушла бы молча."""
    op.execute("LOCK TABLE audit_transitions IN EXCLUSIVE MODE")
    if op.get_bind().execute(sa.text("SELECT count(*) FROM audit_transitions")).scalar_one():
        raise RuntimeError(NOT_EMPTY)
    op.execute("DROP TRIGGER audits_status_journal ON audits")
    op.execute("DROP TRIGGER audits_created_journal ON audits")
    op.drop_table("audit_transitions")
    op.execute(
        "DROP FUNCTION audit_transitions_frozen(), audit_status_journal(), audit_created_journal()"
    )
