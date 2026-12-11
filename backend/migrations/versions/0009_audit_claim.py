"""Колонки захвата аудита (Ч3.3а): номер задачи, этап, время первого захвата, причина сбоя.

Ревизия 0009, после 0008. Создана 2026-12-09 руками: alembic проверки CHECK не сравнивает —
выражения модели и базы сверяет A236. Четыре колонки с NULL по смыслу — «задачи не было», «этапа
нет», «не брался», «причины нет» (соглашение `0006`: колонка задним числом — NULL, а не
умолчание); у строк до ревизии во всех четырёх NULL (A529). Откат снимает колонки, с ними — их
проверки: номер задачи, этап, время первого захвата и причина аудитов теряются.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | None = None
depends_on: str | None = None

#: Проверки колонок захвата — как их печатает Postgres (A236): номер задачи — `ring-` и 32
#: строчных шестнадцатеричных знака; этап — строчная латиница и `_`, с буквы, до 40 знаков;
#: причина — 1–1000 знаков.
CHECKS = {
    "ck_audits_job_id": "job_id ~ '^ring-[0-9a-f]{32}$'",
    "ck_audits_stage": "stage ~ '^[a-z][a-z_]{0,39}$'",
    "ck_audits_reason": "char_length(reason) >= 1 AND char_length(reason) <= 1000",
}


def upgrade() -> None:
    """Четыре колонки с NULL и три проверки."""
    op.add_column("audits", sa.Column("job_id", sa.Text(), nullable=True))
    op.add_column("audits", sa.Column("stage", sa.Text(), nullable=True))
    op.add_column("audits", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("audits", sa.Column("reason", sa.Text(), nullable=True))
    for name, condition in CHECKS.items():
        op.create_check_constraint(op.f(name), "audits", condition)


def downgrade() -> None:
    """Колонки уходят, с ними — их проверки."""
    for column in ("reason", "started_at", "stage", "job_id"):
        op.drop_column("audits", column)
