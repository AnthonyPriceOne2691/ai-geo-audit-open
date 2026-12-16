"""Ключи запросов `request_keys` (Ч3.9в1).

Ревизия 0027, после 0026. Написана по модели `audits.request_keys.RequestKey` в форме `0019`: одна
новая таблица, прежние строки не трогаются; `alembic check` сверяет её с моделью, проверку
отпечатка — тест на базе: CHECK alembic не сравнивает. Права роли сервиса — умолчаниями ролей.

Откат снимает таблицу вместе с живыми ключами: повтор запроса после него делает работу заново.
Второй аудит при этом держит «такой же» — пока первый не кончен.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Таблица ключей: пара «учётка, ключ» — одна, ключи на учётку и аудит — без каскада."""
    op.create_table(
        "request_keys",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("route", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "fingerprint ~ '^[0-9a-f]{64}$'", name=op.f("ck_request_keys_fingerprint")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_request_keys_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audits.id"],
            name=op.f("fk_request_keys_audit_id_audits"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_request_keys")),
        sa.UniqueConstraint("user_id", "key", name=op.f("uq_request_keys_user_id_key")),
    )
    op.create_index("ix_request_keys_user_id_created_at", "request_keys", ["user_id", "created_at"])


def downgrade() -> None:
    """Таблица уходит с ограничениями, индексом и живыми ключами."""
    op.drop_table("request_keys")
