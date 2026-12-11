"""Учётка в базе (Ч1.7г): таблица `users` — почта, роль, личные права, хеш пароля, флаг
активности, счётчик сеансов и время заведения.

Строка подходит как `PassHolder` Ч1.7б по именам: `id`, `password_hash`, `session_epoch`,
`is_active`; `User.actor()` — `Actor` Ч1.7в по строке. Заведение учёток и первый Админ — Ч1.8,
права на маршрутах — Ч1.9. Все колонки NOT NULL: CHECK с NULL проходит. Выражения проверок
записаны так, как их печатает Postgres (A236): приведения `::jsonpath` и `'{}'::jsonb` — его,
начало хеша — регуляркой, а не `LIKE` (его Postgres печатает `~~`). Путь личных прав — `strict` с
`silent`: в `lax` фильтр разворачивает массив и пропустил бы `{"keys": [true]}`, а без `silent`
отказ не-объекта по имени держался бы порядком операндов (пробы T1, decisions 2026-12-09).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, Identity, func, text, true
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


class User(Base):
    """Учётка: строка `users`."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(RIGHTS_CHECK, name="rights"),
        CheckConstraint(HASH_CHECK, name="password_hash"),
        CheckConstraint("session_epoch >= 0", name="session_epoch"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    role: Mapped[Role] = mapped_column(enum_column(Role, name="role"), server_default=Role.user)
    rights: Mapped[dict[str, bool]] = mapped_column(JSONB, server_default=text("'{}'"))
    password_hash: Mapped[str]
    is_active: Mapped[bool] = mapped_column(server_default=true())
    session_epoch: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def actor(self) -> Actor:
        """Кто действует по этой строке: учётка, роль, активность и личные права поверх роли
        (A162). Негодное личное право — `ValueError` проверки `Actor`, а не «права нет». `Actor`
        не хешируется: в множество и ключом кеша его не кладут."""
        return Actor(user_id=self.id, role=self.role, is_active=self.is_active, own=self.rights)
