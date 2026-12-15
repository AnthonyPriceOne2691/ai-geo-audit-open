"""Пауза и отмена аудита: колонки паузы и шесть новых действий журнала (Ч3.5а).

Ревизия 0018, после 0017. Создана руками по образцу `0012`: колонки, внешний ключ и проверки — те
же, что у `audits.models`; сверку держат сверка моделей с базой и `alembic check`, значения
перечислений — A16, выражения проверок — A236. У строк до ревизии колонки паузы — NULL: «на паузе»
без них значит «кто поставил — неизвестно», такую снимают Руководитель и Админ. Проверка действий
журнала пересоздаётся шире, записи не трогаются.

Откат снимает колонки и возвращает прежнюю проверку действий. Журнал только дописывается: записи
новых действий не удалить, а прежняя проверка с ними не встанет — откат отказывает словами с их
числом до первой правки схемы.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | None = None
depends_on: str | None = None

#: Действия журнала — `access.models.JournalAction` до ревизии и новые: ревизия код сервиса не
#: импортирует.
ACTIONS = (
    "account_created",
    "password_reset",
    "login",
    "login_failed",
    "password_changed",
    "password_change_failed",
    "logout",
    "reference_changed",
    "set_created",
    "set_saved",
    "set_discarded",
    "set_published",
    "set_archived",
    "set_described",
)
NEW_ACTIONS = (
    "audit_paused",
    "audit_resumed",
    "audit_cancelled",
    "audit_retried",
    "queue_cancelled",
    "user_pause_changed",
)
ACTION_CHECK = "ck_audit_log_action"
#: Колонки паузы — только у «на паузе»; пауза человека — с учёткой и ролью.
CHECKS = {
    "ck_audits_pause_only_paused": (
        "status = 'paused' OR pause_reason IS NULL AND paused_by IS NULL AND paused_role IS NULL"
    ),
    "ck_audits_pause_person": (
        "pause_reason IS NULL OR pause_reason <> 'person'"
        " OR paused_by IS NOT NULL AND paused_role IS NOT NULL"
    ),
}
REFUSED = (
    "ревизию паузы не снять: в журнале есть записи паузы, отмены, повтора"
    " или выключателя «Пауза для Юзеров» — {}"
)


def _enum(*values: str, name: str) -> sa.Enum:
    """Перечисление, как его даёт `storage.models.enum_column`: строка 32 с проверкой."""
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def _actions(*values: str) -> None:
    """Проверка действий журнала — заново с этими значениями."""
    op.drop_constraint(op.f(ACTION_CHECK), "audit_log", type_="check")
    listed = ", ".join(f"'{value}'" for value in values)
    op.create_check_constraint(op.f(ACTION_CHECK), "audit_log", f"action IN ({listed})")


def upgrade() -> None:
    """Три колонки с NULL, внешний ключ, две проверки и шесть действий журнала."""
    op.add_column(
        "audits", sa.Column("pause_reason", _enum("person", name="pause_reason"), nullable=True)
    )
    op.add_column("audits", sa.Column("paused_by", sa.BigInteger(), nullable=True))
    op.add_column(
        "audits",
        sa.Column(
            "paused_role", _enum("admin", "manager", "user", name="paused_role"), nullable=True
        ),
    )
    op.create_foreign_key(
        op.f("fk_audits_paused_by_users"),
        "audits",
        "users",
        ["paused_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    for name, condition in CHECKS.items():
        op.create_check_constraint(op.f(name), "audits", condition)
    _actions(*ACTIONS, *NEW_ACTIONS)


def downgrade() -> None:
    """Записи новых действий есть — отказ; иначе прежняя проверка действий, колонки уходят с их
    проверками и внешним ключом."""
    logged = sa.text("SELECT count(*) FROM audit_log WHERE action IN :actions").bindparams(
        sa.bindparam("actions", NEW_ACTIONS, expanding=True)
    )
    count = op.get_bind().execute(logged).scalar_one()
    if count:
        raise RuntimeError(REFUSED.format(count))
    _actions(*ACTIONS)
    for column in ("paused_role", "paused_by", "pause_reason"):
        op.drop_column("audits", column)
