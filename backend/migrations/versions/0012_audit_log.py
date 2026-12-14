"""Журнал действий и колонки разового пароля учёток (Ч1.8а).

Ревизия 0012, после 0011. Создана руками по образцу `0010`: колонки, умолчания и проверки — те
же, что у `access.models`; сверку держат сверка моделей с базой и `alembic check`, выражения
проверок автора — A236, значения действий — A16. Журнал только дописывается: функция замка и два
триггера — строк на правку и удаление, оператора на очистку — дописаны руками, alembic их не
видит; их держат тест ревизии и A610. Отказ замка — SQLSTATE 42501 вне класса 23: «почта
занята» его не поймает (проба 1 T1). REVOKE здесь нет: права роли приложения выдаёт
`deploy/db/roles.sql` на каждом выкате.

Учётки до ревизии не меняются: «сменить пароль» — false умолчанием, срок разового пароля — NULL
«срока нет». Откат снимает журнал с его записями, функцию замка и две колонки — на бою только с
потерей журнала.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | None = None
depends_on: str | None = None

#: Действия журнала — `access.models.JournalAction` на день ревизии: ревизия код сервиса не
#: импортирует.
ACTIONS = ("account_created", "password_reset", "login", "login_failed")
#: Автор пуст только у неудачного входа — так выражение печатает Postgres (проба 3 T1).
AUTHOR_CHECK = "author IS NOT NULL OR action = 'login_failed'"
#: Автор — `user:<id>` или «консоль», как `access.journal.CONSOLE` на день ревизии.
AUTHOR_FORM_CHECK = "author ~ '^user:[1-9][0-9]*$' OR author = 'консоль'"
#: Замок журнала: правка, удаление и очистка — отказ 42501 текстом триггера (проба 1 T1).
APPEND_ONLY = """
CREATE FUNCTION audit_log_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'журнал только дописывается' USING ERRCODE = '42501';
END
$$
"""


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    """Две колонки `users`, журнал с проверками, функция и два триггера замка."""
    op.add_column(
        "users",
        sa.Column(
            "must_change_password", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column("users", sa.Column("otp_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("author", sa.Text(), nullable=True),
        sa.Column("action", _enum(*ACTIONS, name="action"), nullable=False),
        sa.Column("subject", sa.Text(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.CheckConstraint(AUTHOR_CHECK, name=op.f("ck_audit_log_author")),
        sa.CheckConstraint(AUTHOR_FORM_CHECK, name=op.f("ck_audit_log_author_form")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.execute(APPEND_ONLY)
    op.execute(
        "CREATE TRIGGER audit_log_no_change BEFORE UPDATE OR DELETE ON audit_log"
        " FOR EACH ROW EXECUTE FUNCTION audit_log_append_only()"
    )
    op.execute(
        "CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log"
        " FOR EACH STATEMENT EXECUTE FUNCTION audit_log_append_only()"
    )


def downgrade() -> None:
    """Журнал уходит с триггерами и записями, затем функция замка и две колонки `users`."""
    op.drop_table("audit_log")
    op.execute("DROP FUNCTION audit_log_append_only()")
    op.drop_column("users", "otp_expires_at")
    op.drop_column("users", "must_change_password")
