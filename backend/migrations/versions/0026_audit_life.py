"""Жизнь аудита: отметка, счёт продолжений, пометка и срок продолжения (Ч3.4).

Ревизия 0026, после 0025. Создана руками по образцу `0018`: колонки и проверка — те же, что у
`audits.models`; сверку держат сверка моделей с базой и `alembic check`, выражение проверки — A236.
У аудита «в работе» отметка — миг ревизии: без неё сторож начал бы счёт только со своего первого
прохода. Счёт у всех — 0, пометки и срока нет.

Откат снимает колонки с проверкой; прочее в строках цело.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Четыре колонки и проверка счёта; идущим — отметка этого мига."""
    op.add_column("audits", sa.Column("beat_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "audits",
        sa.Column("returns", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column(
        "audits", sa.Column("hung", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column("audits", sa.Column("resume_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(op.f("ck_audits_returns"), "audits", "returns >= 0")
    op.execute("UPDATE audits SET beat_at = clock_timestamp() WHERE status = 'running'")


def downgrade() -> None:
    """Колонки уходят вместе с проверкой."""
    for column in ("resume_at", "hung", "returns", "beat_at"):
        op.drop_column("audits", column)
