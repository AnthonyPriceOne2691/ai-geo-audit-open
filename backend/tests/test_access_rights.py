"""Права ролей и личные права (A155, A156) — Ч1.7в.

Без базы и без сети. `Юзер`, `Руководитель`, `Админ` — `Actor` своей роли: активный, без личных
прав (спека, «Обозначения»). Ожидания — литералами спеки, не `ROLE_RIGHTS` и не тексты модуля
(L317): `TABLE` — копия таблицы «Права ролей», тексты отказов — из «Обозначений». Тексты отказов и
`ValueError` сравниваются целиком: обёртку строки у mutmut проверка `in` не убивает. Тесты без
номера — утверждения спеки без примера: слова и имена ролей и прав, `require` без отказа, `own` —
копия только для чтения.
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from ai_geo_audit.access.refusals import NoRightError, SignedOutError
from ai_geo_audit.access.rights import (
    RIGHT_WORDS,
    ROLE_WORDS,
    Actor,
    Right,
    Role,
    has_right,
    require,
    rights_of,
)

#: Копия таблицы «Права ролей» спеки: право, слова, Юзер, Руководитель, Админ.
TABLE = (
    ("users", "Пользователи", False, False, True),
    ("journal", "Журнал действий", False, False, True),
    ("settings", "Основные настройки", False, True, True),
    ("keys", "Ключи API", False, False, True),
    ("costs", "Стоимость аудитов", False, True, True),
)
CODES = [row[0] for row in TABLE]
COLUMNS = {"user": 2, "manager": 3, "admin": 4}
FIVE = {"users", "journal", "settings", "keys", "costs"}
#: «Нет права» — спека, «Обозначения»; на месте `{}` — слова права.
NO_RIGHT = "Действие «{}» не выдано этой учётке — права выдаёт Админ"
#: `ValueError` личного права не `true` и не `false` — спека, A156.
NOT_BOOL = "личное право «keys»: значение — только true или false"


def actor(role: str, own: Mapping[str, object] | None = None, *, active: bool = True) -> Actor:
    """`Actor` роли `role`, учётка 7; `own=None` — без аргумента `own`."""
    if own is None:
        return Actor(user_id=7, role=Role(role), is_active=active)
    return Actor(user_id=7, role=Role(role), is_active=active, own=own)


def test_a155_rights_of_user_is_empty() -> None:
    """A155: `rights_of(Юзер)` — пусто."""
    assert rights_of(actor("user")) == set()


def test_a155_rights_of_manager() -> None:
    """A155: `rights_of(Руководитель)` — `settings`, `costs`."""
    assert rights_of(actor("manager")) == {"settings", "costs"}


def test_a155_rights_of_admin_is_all_five() -> None:
    """A155: `rights_of(Админ)` — все пять."""
    assert rights_of(actor("admin")) == FIVE


@pytest.mark.parametrize("row", TABLE, ids=CODES)
@pytest.mark.parametrize("role", sorted(COLUMNS))
def test_a155_matrix_matches_table(role: str, row: tuple[str, str, bool, bool, bool]) -> None:
    """A155: строки `rights_of` Юзера, Руководителя и Админа — по клеткам таблицы «Права ролей»
    спеки: `has_right` роли и права — как в копии таблицы `TABLE`."""
    assert has_right(actor(role), Right(row[0])) is row[COLUMNS[role]]


def test_a155_user_with_own_costs_sees_costs() -> None:
    """A155: Юзер с личным `{"costs": true}` — `rights_of` — `costs`: видит стоимость."""
    assert rights_of(actor("user", {"costs": True})) == {"costs"}


def test_a155_admin_with_own_keys_false() -> None:
    """A155: Админ с личным `{"keys": false}` — все, кроме `keys`; `has_right(…, keys)` —
    `False`."""
    admin = actor("admin", {"keys": False})
    assert rights_of(admin) == FIVE - {"keys"}
    assert has_right(admin, Right.keys) is False


def test_a155_manager_own_empty_is_same_as_no_own() -> None:
    """A155: Руководитель с `own={}` и без аргумента `own` — одно и то же: `settings`, `costs`."""
    assert actor("manager", {}) == actor("manager")
    assert rights_of(actor("manager", {})) == rights_of(actor("manager")) == {"settings", "costs"}


def test_a155_disabled_admin_with_own_costs_has_nothing() -> None:
    """A155: отключённый Админ с `{"costs": true}` — `rights_of` пусто."""
    assert rights_of(actor("admin", {"costs": True}, active=False)) == set()


def test_a156_string_false_is_refused() -> None:
    """A156: личное `{"keys": "false"}` — `ValueError` «значение — только true или false»; права
    нет: учётка не собирается."""
    with pytest.raises(ValueError) as refused:
        actor("user", {"keys": "false"})
    assert str(refused.value) == NOT_BOOL


@pytest.mark.parametrize("value", [None, 1], ids=["null", "one"])
def test_a156_null_and_one_are_refused(value: object) -> None:
    """A156: личное `{"keys": null}`; `{"keys": 1}` — `ValueError` «значение — только true или
    false»."""
    with pytest.raises(ValueError) as refused:
        actor("user", {"keys": value})
    assert str(refused.value) == NOT_BOOL


def test_a156_unknown_right_is_refused_with_list_of_five() -> None:
    """A156: личное `{"wings": true}` — `ValueError` «право «wings» неизвестно» и список пяти
    прав."""
    with pytest.raises(ValueError) as refused:
        actor("user", {"wings": True})
    known = "users, journal, settings, keys, costs"
    assert str(refused.value) == f"право «wings» неизвестно — известны: {known}"


def test_a156_user_without_keys_is_refused_with_words() -> None:
    """A156: Юзер, право `keys` — отказ `require`: `NoRightError`, вид `permission`: «нет права» с
    «Ключи API»."""
    with pytest.raises(NoRightError) as refused:
        require(actor("user"), Right.keys)
    assert refused.value.kind == "permission"
    assert str(refused.value) == "Действие «Ключи API» не выдано этой учётке — права выдаёт Админ"


@pytest.mark.parametrize("row", TABLE, ids=CODES)
def test_a156_refusal_names_each_right_by_words(row: tuple[str, str, bool, bool, bool]) -> None:
    """A156: Юзер, каждое из пяти прав `r` — в тексте отказа `require` слова `r` из таблицы, кода
    `r` нет."""
    code, words = row[0], row[1]
    with pytest.raises(NoRightError) as refused:
        require(actor("user"), Right(code))
    assert str(refused.value) == NO_RIGHT.format(words)
    assert code not in str(refused.value)


def test_a156_no_account_is_signed_out() -> None:
    """A156: учётки нет (`None`), право `keys` — отказ `require`: `SignedOutError`, вид
    `signed-out`: «нет учётки» с «Ключи API»."""
    with pytest.raises(SignedOutError) as refused:
        require(None, Right.keys)
    assert refused.value.kind == "signed-out"
    assert str(refused.value) == "Нужен вход: действие «Ключи API» требует учётки"


def test_a156_disabled_admin_is_signed_out() -> None:
    """A156: отключённый Админ, право `keys` — отказ `require`: `SignedOutError`, вид
    `signed-out`: «отключена»."""
    with pytest.raises(SignedOutError) as refused:
        require(actor("admin", active=False), Right.keys)
    assert refused.value.kind == "signed-out"
    assert str(refused.value) == "Учётка отключена — вход закрыт"


def test_role_and_right_names_and_words() -> None:
    """Без номера (спека, «Обозначения» и таблица «Права ролей»): имена и слова ролей и прав."""
    assert [role.value for role in Role] == ["admin", "manager", "user"]
    assert [right.value for right in Right] == CODES
    assert ROLE_WORDS == {"admin": "Админ", "manager": "Руководитель", "user": "Юзер"}
    assert {row[0]: row[1] for row in TABLE} == RIGHT_WORDS


@pytest.mark.parametrize(
    ("role", "own", "code"),
    [("admin", None, "keys"), ("manager", None, "costs"), ("user", {"costs": True}, "costs")],
)
def test_require_passes_when_right_is_given(
    role: str, own: Mapping[str, object] | None, code: str
) -> None:
    """Без номера: право дано — `require` без отказа: у Админа и Руководителя ролью, у Юзера
    личным правом."""
    require(actor(role, own), Right(code))


def test_own_is_a_read_only_copy() -> None:
    """Без номера (спека, `Actor`): `own` — копия только для чтения: правка исходного словаря
    права не меняет, запись в `own` — `TypeError`."""
    own = {"costs": True}
    user = actor("user", own)
    own["costs"] = False
    own["keys"] = True
    assert rights_of(user) == {"costs"}
    with pytest.raises(TypeError):
        user.own["keys"] = True
