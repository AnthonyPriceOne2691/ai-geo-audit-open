"""Ключ запроса у действий (Ч3.5б): исход — аудит или число отменённых.

Ревизия 0028, после 0027. Написана по модели `audits.request_keys.RequestKey`: номер аудита
необязателен, рядом — число отменённых, проверка базы — заполнено ровно одно из двух. Отмене очереди
иначе негде хранить ответ для повтора. Прежние строки — с аудитом и проверку проходят; сверку её с
моделью держит тест на базе: CHECK alembic не сравнивает.

Откат снимает строки ключей без аудита, затем колонку, номер снова обязателен; аудиты и журналы не
трогает. Повтор отмены очереди после него делает работу заново — не больше подтверждённого числа и
номера.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Колонка без умолчания — строки не переписываются; проверка — по короткой таблице ключей."""
    op.alter_column("request_keys", "audit_id", existing_type=sa.BigInteger(), nullable=True)
    op.add_column("request_keys", sa.Column("cancelled", sa.BigInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_request_keys_outcome"), "request_keys", "num_nonnulls(audit_id, cancelled) = 1"
    )


def downgrade() -> None:
    """Сначала строки без аудита: номеру снова быть обязательным."""
    op.execute("DELETE FROM request_keys WHERE audit_id IS NULL")
    op.drop_constraint(op.f("ck_request_keys_outcome"), "request_keys", type_="check")
    op.drop_column("request_keys", "cancelled")
    op.alter_column("request_keys", "audit_id", existing_type=sa.BigInteger(), nullable=False)
