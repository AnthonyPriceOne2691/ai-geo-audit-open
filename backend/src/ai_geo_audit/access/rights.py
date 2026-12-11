"""Права ролей и личные права учётки (A155, A156).

Право — имя из `Right`, роль — набор прав по таблице «Права ролей» спеки (`ROLE_RIGHTS`); поверх
роли — личное «да» или «нет» учётки (`Actor.own`). Отключённая учётка не может ничего. Личное право
— имя из `Right` и значение ровно `True` или `False`: строка «false», `None` и 1 — `ValueError` при
создании `Actor`, а не право. Отказ `require` называет право словами, а не кодом, и несёт вид:
`SignedOutError` (`signed-out`) — нет учётки или она отключена, `NoRightError` (`permission`) — нет
права. Учётка из строки базы — Ч1.7г, маршруты, которые зовут `require`, — Ч1.9.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from ai_geo_audit.access.refusals import NoRightError, SignedOutError


class Role(StrEnum):
    """Роль учётки; слова — `ROLE_WORDS`."""

    admin = "admin"
    manager = "manager"
    user = "user"


class Right(StrEnum):
    """Право — действие, которое разрешают роль или личное право; слова — `RIGHT_WORDS`."""

    users = "users"
    journal = "journal"
    settings = "settings"
    keys = "keys"
    costs = "costs"


#: Слова ролей — спека, «Обозначения».
ROLE_WORDS = {Role.admin: "Админ", Role.manager: "Руководитель", Role.user: "Юзер"}
#: Слова прав — таблица «Права ролей»; отказ называет право ими.
RIGHT_WORDS = {
    Right.users: "Пользователи",
    Right.journal: "Журнал действий",
    Right.settings: "Основные настройки",
    Right.keys: "Ключи API",
    Right.costs: "Стоимость аудитов",
}
#: Права ролей — таблица «Права ролей» спеки; тест держит её копию.
ROLE_RIGHTS: dict[Role, frozenset[Right]] = {
    Role.user: frozenset(),
    Role.manager: frozenset({Right.settings, Right.costs}),
    Role.admin: frozenset(Right),
}
#: Тексты отказов — спека, «Обозначения».
NO_RIGHT = "Действие «{words}» не выдано этой учётке — права выдаёт Админ"
SIGNED_OUT = "Нужен вход: действие «{words}» требует учётки"
DISABLED = "Учётка отключена — вход закрыт"
#: Тексты `ValueError` негодного личного права — спека, A156.
NOT_BOOL = "личное право «{name}»: значение — только true или false"
UNKNOWN = "право «{name}» неизвестно — известны: {known}"


@dataclass(frozen=True, slots=True)
class Actor:
    """Кто действует: учётка, роль, активность, личные права поверх роли. `own` проверяется при
    создании и хранится копией только для чтения: правка исходного словаря права не меняет."""

    user_id: int
    role: Role
    is_active: bool
    own: Mapping[str, bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "own", _checked(self.own))


def has_right(actor: Actor, right: Right) -> bool:
    """Отключённый — ничего; есть личное — оно; иначе — роль (A155)."""
    if not actor.is_active:
        return False
    if right in actor.own:
        return actor.own[right]
    return right in ROLE_RIGHTS[actor.role]


def rights_of(actor: Actor) -> frozenset[Right]:
    """Все права учётки — через `has_right`: с личными правами и отключением (A155)."""
    return frozenset(right for right in Right if has_right(actor, right))


def require(actor: Actor | None, right: Right) -> None:
    """Нет учётки или она отключена — `SignedOutError`; нет права — `NoRightError` (A156)."""
    if actor is None:
        raise SignedOutError(SIGNED_OUT.format(words=RIGHT_WORDS[right]))
    if not actor.is_active:
        raise SignedOutError(DISABLED)
    if not has_right(actor, right):
        raise NoRightError(NO_RIGHT.format(words=RIGHT_WORDS[right]))


def _checked(own: Mapping[str, bool]) -> Mapping[str, bool]:
    """Личные права: имя — из `Right`, значение — ровно `True` или `False`, иначе `ValueError`
    (A156); копия — только для чтения. Тело — вне `__post_init__`: порчи — в обычной функции."""
    copy = dict(own)
    for name, value in copy.items():
        if name not in Right:
            raise ValueError(UNKNOWN.format(name=name, known=", ".join(Right)))
        if not isinstance(value, bool):
            raise ValueError(NOT_BOOL.format(name=name))
    return MappingProxyType(copy)
