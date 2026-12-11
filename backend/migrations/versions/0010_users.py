"""Таблица учёток `users` (Ч1.7г).

Ревизия 0010, после 0009. Создана 2026-12-09 руками по образцу `0006`: колонки, умолчания и
ограничения — те же, что у `access.models.User`; сверку держат сверка моделей с базой и
`alembic check` (A157), выражения проверок — A236. Выражения записаны так, как их печатает Postgres
(пробы T1, decisions 2026-12-09). Данные не трогаются. Откат снимает таблицу, с ней — её
ограничения; после заведения учёток (Ч1.8) откат стирает и их — на бою только с потерей.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | None = None
depends_on: str | None = None

#: Роли — `access.rights.Role` на день ревизии: ревизия код сервиса не импортирует.
ROLES = ("admin", "manager", "user")
#: Проверки — `access.models` на день ревизии.
RIGHTS_CHECK = (
    "jsonb_typeof(rights) = 'object' AND NOT jsonb_path_exists(rights, "
    "'strict $.* ? (@.type() != \"boolean\")'::jsonpath, '{}'::jsonb, true)"
)
HASH_CHECK = "password_hash ~ '^\\$argon2id\\$'"


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    """Таблица `users` с ограничениями по соглашению имён."""
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("role", _enum(*ROLES, name="role"), server_default="user", nullable=False),
        sa.Column(
            "rights",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("session_epoch", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(RIGHTS_CHECK, name=op.f("ck_users_rights")),
        sa.CheckConstraint(HASH_CHECK, name=op.f("ck_users_password_hash")),
        sa.CheckConstraint("session_epoch >= 0", name=op.f("ck_users_session_epoch")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )


def downgrade() -> None:
    """Таблица уходит, с ней — её ограничения."""
    op.drop_table("users")
