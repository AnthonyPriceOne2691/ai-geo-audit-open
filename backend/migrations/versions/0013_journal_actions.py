"""Действия журнала входа по HTTP (Ч1.9а): смена пароля, неудачная смена пароля, выход.

Ревизия 0013, после 0012. Создана руками: перечень действий — проверка колонки `action`, а её
alembic не сравнивает; значения держат A16 и тест ревизии. Проверка пересоздаётся со всеми
действиями `access.models.JournalAction` на день ревизии, в их порядке — тем же выражением, что
даёт перечисление модели.

Откат возвращает прежний перечень только на журнале без записей новых действий: журнал только
дописывается, такую запись нельзя ни снять, ни переписать. Есть она — отказ словами текстом
ошибки базы, база остаётся на этой ревизии.

Номер — следующий по порядку; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | None = None
depends_on: str | None = None

#: Действия журнала до ревизии — как у `0012`: ревизия код сервиса не импортирует.
BEFORE = ("account_created", "password_reset", "login", "login_failed")
#: Новые действия — `access.models.JournalAction` на день ревизии.
ADDED = ("password_changed", "password_change_failed", "logout")
CHECK = "ck_audit_log_action"


def _listed(actions: tuple[str, ...]) -> str:
    """Выражение проверки перечня — как у перечисления модели."""
    return "action IN (" + ", ".join(f"'{action}'" for action in actions) + ")"


#: Отказ отката, если в журнале есть записи новых действий, — слова спеки текстом ошибки базы;
#: перечень — из `ADDED`, тем же выражением, что у проверки.
REFUSE_IF_USED = f"""
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM audit_log WHERE {_listed(ADDED)}) THEN
        RAISE EXCEPTION USING MESSAGE =
            'в журнале есть записи смены пароля или выхода — '
            || 'журнал только дописывается';
    END IF;
END
$$
"""


def _check(actions: tuple[str, ...]) -> None:
    """Проверка перечня заново: прежняя уходит, новая — со списком `actions`."""
    op.drop_constraint(op.f(CHECK), "audit_log", type_="check")
    op.create_check_constraint(op.f(CHECK), "audit_log", _listed(actions))


def upgrade() -> None:
    """Перечень действий — с тремя новыми."""
    _check(BEFORE + ADDED)


def downgrade() -> None:
    """Записи новых действий есть — отказ словами до правки; нет — прежний перечень."""
    op.execute(REFUSE_IF_USED)
    _check(BEFORE)
