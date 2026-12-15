"""Неудачи входа подряд и время последнего входа учёток (Ч1.8б).

Ревизия 0014, после 0013. Создана руками по образцу `0012`: колонки, умолчание и проверка — те
же, что у `access.models`; сверку держат сверка моделей с базой и `alembic check` со сверкой
умолчаний.

Учётки до ревизии не меняются: неудач подряд — 0 умолчанием базы, последний вход — NULL «входа не
было». Неудачи подряд — не меньше 0: проверку держит база, а не только код входа. Откат снимает
проверку и обе колонки — на бою с потерей счёта неудач и времени входов.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Две колонки `users` и проверка неудач подряд."""
    op.add_column(
        "users",
        sa.Column("failed_in_row", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(op.f("ck_users_failed_in_row"), "users", "failed_in_row >= 0")


def downgrade() -> None:
    """Проверка и обе колонки — прочь; прочие колонки `users` и журнал не тронуты."""
    op.drop_constraint(op.f("ck_users_failed_in_row"), "users", type_="check")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "failed_in_row")
