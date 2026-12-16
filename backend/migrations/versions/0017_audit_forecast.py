"""Прогноз длительности аудита (Ч3.7): колонка `audits.forecast_seconds` и её проверка.

Ревизия 0017, после 0016. Прогноз пишет создание аудита по ключам в миг создания (Р4); у строк до
ревизии — NULL: их прогноз считается по нынешним ключам. Проверка — не меньше одной секунды, имя —
`ck_audits_forecast_seconds`, как у модели. Колонка без умолчания и без переписи строк: подъём
не трогает данные. Откат снимает колонку с записанными прогнозами — после него прогноз всех
аудитов считается по нынешним ключам.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("audits", sa.Column("forecast_seconds", sa.BigInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_audits_forecast_seconds"), "audits", "forecast_seconds >= 1"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_audits_forecast_seconds"), "audits", type_="check")
    op.drop_column("audits", "forecast_seconds")
