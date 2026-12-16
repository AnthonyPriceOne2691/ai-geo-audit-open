"""Учётка в базе (Ч1.7г): таблица `users` — почта, роль, личные права, хеш пароля, флаг
активности, счётчик сеансов и время заведения; с Ч1.8а — «сменить пароль» и срок разового пароля,
и журнал действий `audit_log`; с Ч1.8б — неудачи входа подряд и время последнего входа.

Строка подходит как `PassHolder` Ч1.7б по именам: `id`, `password_hash`, `session_epoch`,
`is_active`; `User.actor()` — `Actor` Ч1.7в по строке. Заведение учёток и первый Админ — Ч1.8,
права на маршрутах — Ч1.9. Колонки NOT NULL, кроме срока разового пароля (NULL — «срока нет»),
последнего входа (NULL — «входа не было») и автора и предмета записи журнала: CHECK с NULL
проходит. Выражения проверок записаны так, как их
печатает Postgres (A236): приведения `::jsonpath` и `'{}'::jsonb` — его, начало хеша — регуляркой,
а не `LIKE` (его Postgres печатает `~~`). Путь личных прав — `strict` с `silent`: в `lax` фильтр
разворачивает массив и пропустил бы `{"keys": [true]}`, а без `silent` отказ не-объекта по имени
держался бы порядком операндов (пробы T1, decisions 2026-12-09).

Журнал только дописывается: правку, удаление и очистку держат триггеры ревизии (A610), в
метаданных моделей их нет. Время записи — явным `now` вызывающего, умолчания базы нет.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Identity, false, func, text, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.access.rights import Actor, Role
from ai_geo_audit.storage.models import Base, enum_column

#: Личные права — объект, значения только `true` и `false` (A160).
RIGHTS_CHECK = (
    "jsonb_typeof(rights) = 'object' AND NOT jsonb_path_exists(rights, "
    "'strict $.* ? (@.type() != \"boolean\")'::jsonpath, '{}'::jsonb, true)"
)
#: Хеш пароля — только argon2id: пароль открытым текстом база не примет (A160).
HASH_CHECK = "password_hash ~ '^\\$argon2id\\$'"
#: Автор записи пуст только у неудачного входа (A614).
AUTHOR_CHECK = "author IS NOT NULL OR action = 'login_failed'"
#: Автор — учётка `user:<id>` или «консоль», одной постоянной (спека, `access/journal.py`):
#: пустую строку и прочее база не примет. NULL судит проверка выше — CHECK с NULL проходит.
AUTHOR_FORM_CHECK = "author ~ '^user:[1-9][0-9]*$' OR author = 'консоль'"


class JournalAction(StrEnum):
    """Действие записи журнала: в базе — значение, слова для людей — у `access.journal`.
    Вход и неудачный вход пишет Ч1.8б; выход — Ч1.9а, смену пароля и неудачную смену — Ч1.9б;
    правку справочника и шаги наборов — Ч2.3.
    Паузу, снятие, отмену, повтор, отмену очереди и выключатель «Пауза для Юзеров» — Ч3.5а; правку
    настроек и ключей, перешифровку и неверный пароль перед сменой ключа — Ч1.12б."""

    account_created = "account_created"
    password_reset = "password_reset"  # noqa: S105 -- код действия  # pragma: allowlist secret
    login = "login"
    login_failed = "login_failed"
    password_changed = "password_changed"  # noqa: S105 -- код действия  # pragma: allowlist secret
    password_change_failed = "password_change_failed"  # noqa: S105 -- код действия  # pragma: allowlist secret
    logout = "logout"
    reference_changed = "reference_changed"
    set_created = "set_created"
    set_saved = "set_saved"
    set_discarded = "set_discarded"
    set_published = "set_published"
    set_archived = "set_archived"
    set_described = "set_described"
    audit_paused = "audit_paused"
    audit_resumed = "audit_resumed"
    audit_cancelled = "audit_cancelled"
    audit_retried = "audit_retried"
    queue_cancelled = "queue_cancelled"
    user_pause_changed = "user_pause_changed"
    setting_changed = "setting_changed"
    key_set = "key_set"
    key_dropped = "key_dropped"
    keys_rekeyed = "keys_rekeyed"
    password_confirm_failed = "password_confirm_failed"  # noqa: S105 -- код действия  # pragma: allowlist secret


class User(Base):
    """Учётка: строка `users`."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(RIGHTS_CHECK, name="rights"),
        CheckConstraint(HASH_CHECK, name="password_hash"),
        CheckConstraint("session_epoch >= 0", name="session_epoch"),
        CheckConstraint("failed_in_row >= 0", name="failed_in_row"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    role: Mapped[Role] = mapped_column(enum_column(Role, name="role"), server_default=Role.user)
    rights: Mapped[dict[str, bool]] = mapped_column(JSONB, server_default=text("'{}'"))
    password_hash: Mapped[str]
    is_active: Mapped[bool] = mapped_column(server_default=true())
    session_epoch: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    must_change_password: Mapped[bool] = mapped_column(server_default=false())
    otp_expires_at: Mapped[datetime | None]
    failed_in_row: Mapped[int] = mapped_column(server_default=text("0"))
    last_login_at: Mapped[datetime | None]

    def actor(self) -> Actor:
        """Кто действует по этой строке: учётка, роль, активность и личные права поверх роли
        (A162). Негодное личное право — `ValueError` проверки `Actor`, а не «права нет». `Actor`
        не хешируется: в множество и ключом кеша его не кладут."""
        return Actor(user_id=self.id, role=self.role, is_active=self.is_active, own=self.rights)


class AuditRecord(Base):
    """Запись журнала действий: строка `audit_log`."""

    __tablename__ = "audit_log"
    __table_args__ = (
        CheckConstraint(AUTHOR_CHECK, name="author"),
        CheckConstraint(AUTHOR_FORM_CHECK, name="author_form"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    at: Mapped[datetime]
    author: Mapped[str | None]
    action: Mapped[JournalAction] = mapped_column(enum_column(JournalAction, name="action"))
    subject: Mapped[str | None]
    details: Mapped[dict[str, object]] = mapped_column(JSONB, server_default=text("'{}'"))
