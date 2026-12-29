"""Ключи повторных запросов создания аудита Ч3.9."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | None = None
depends_on: str | None = None


INDEX = "ix_request_keys_user_id_created_at"


def upgrade() -> None:
    op.create_table(
        "request_keys",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("route", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("audit_id", sa.BigInteger(), nullable=False),
        sa.Column("response_code", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("user_id", "key", name=op.f("pk_request_keys")),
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
        sa.CheckConstraint(
            "fingerprint ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_request_keys_fingerprint"),
        ),
        sa.CheckConstraint(
            "response_code = 201",
            name=op.f("ck_request_keys_response_code"),
        ),
    )
    op.create_index(INDEX, "request_keys", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index(INDEX, table_name="request_keys")
    op.drop_table("request_keys")
