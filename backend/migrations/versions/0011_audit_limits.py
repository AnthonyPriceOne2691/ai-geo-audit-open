"""Ограничения аудита без значений: прежние ограничения лимита страниц, приоритетных страниц и
конкурентов и умолчание лимита сняты; общие стоят — лимит страниц не меньше единицы, приоритетные
страницы не пусты; числа конкурентов база не судит.

Ревизия 0011, после 0010. На новой базе ревизия аудитов уже даёт общий вид: снятие по `IF EXISTS`
и общее ограничение под тем же именем дают ту же схему и там, где прежняя редакция ревизии аудитов
с числами уже применена (база стенда). Данные не трогаются. Откат пуст: прежних ограничений с
числами он не возвращает — варианты и пределы ввода живут в настройках, а не в базе. Предел
ожидания замка миграций — общий, из `migrations/env.py`.
"""

from __future__ import annotations

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE audits DROP CONSTRAINT IF EXISTS ck_audits_page_limit")
    op.execute("ALTER TABLE audits DROP CONSTRAINT IF EXISTS ck_audits_priority_pages")
    op.execute("ALTER TABLE audits DROP CONSTRAINT IF EXISTS ck_audits_competitors")
    op.alter_column("audits", "page_limit", server_default=None)
    op.create_check_constraint(op.f("ck_audits_page_limit"), "audits", "page_limit >= 1")
    op.create_check_constraint(
        op.f("ck_audits_priority_pages"), "audits", "cardinality(priority_pages) >= 1"
    )


def downgrade() -> None:
    """Пусто: прежних ограничений с числами откат не возвращает — их значений в коде нет; общие
    ограничения остаются, как у ревизии аудитов."""
