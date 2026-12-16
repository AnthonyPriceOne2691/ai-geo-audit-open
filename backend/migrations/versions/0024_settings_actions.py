"""Действия журнала настроек и ключей (Ч1.12б): правка настройки, запись, снятие и перешифровка
ключей, неверный пароль перед сменой ключа.

Ревизия 0024, после 0023. Создана руками по образцу `0015`: перечень действий — проверка колонки
`action`, а её alembic не сравнивает; значения держат A16 и тест ревизии. Проверка пересоздаётся
со всеми действиями `access.models.JournalAction` на день ревизии, в их порядке.

Откат возвращает прежний перечень только на журнале без записей новых действий: журнал только
дописывается, такую запись нельзя ни снять, ни переписать. Есть она — отказ словами текстом
ошибки базы, база остаётся на этой ревизии.

Номер — по голове main в день кода; кто сливает вторым, перенумеровывает свою ревизию вместе с
оснасткой тестов: пробы цепочки — на номер выше, `dbtools.HEAD`.
"""

from __future__ import annotations

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | None = None
depends_on: str | None = None

#: Действия журнала до ревизии — как после `0018`: ревизия код сервиса не импортирует.
BEFORE = (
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
    "audit_paused",
    "audit_resumed",
    "audit_cancelled",
    "audit_retried",
    "queue_cancelled",
    "user_pause_changed",
)
#: Новые действия — `access.models.JournalAction` на день ревизии.
ADDED = (
    "setting_changed",
    "key_set",
    "key_dropped",
    "keys_rekeyed",
    "password_confirm_failed",
)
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
            'в журнале есть записи правок настроек или ключей — '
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
    """Перечень действий — с пятью новыми."""
    _check(BEFORE + ADDED)


def downgrade() -> None:
    """Записи новых действий есть — отказ словами до правки; нет — прежний перечень."""
    op.execute(REFUSE_IF_USED)
    _check(BEFORE)
