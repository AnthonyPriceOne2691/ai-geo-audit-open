"""Правка настроек и ключей под одним замком (Ч1.12б): настройка со знаком правки, запись и снятие
ключа, перешифровка всех ключей текущим мастер-ключом.

Каждая правка — в транзакции вызывающего, фиксирует он же. Первые запросы — предел ожидания и замок
`SETTINGS`: знак того, что видел человек, сверяется под ним, и вторая правка разом видит уже
записанное первой. Предел ожидания действует на всю транзакцию, и на замке строки учётки у
крючков вызывающего: код 55P03 узнаёт `waited_out`. Правила значения и сама запись — `values` и
`keys` Ч1.12а.

Итог правки — что было, что стало и была ли запись; подробности журнала (`details`) — без значений
ключей. Журнал пишет вызывающий: слой настроек его не импортирует. Значение, что уже записано, —
без записи и без отказа, какой бы знак ни пришёл.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.settings import crypto, keys, registry, values
from ai_geo_audit.settings.models import ServiceKey
from ai_geo_audit.storage import locks

#: Предел ожидания замка правки и строки учётки, с — константа без настройки.
LOCK_WAIT_SECONDS = 5
_LOCK_NOT_AVAILABLE: Final = "55P03"
#: Настройки со своим путём правки: общим маршрутом и командой не меняются.
OWN_PATH: Final = {"user_pause": "меняется только своим маршрутом"}
#: Версии с таким номером не бывает: знак, с которым пройдёт только то же значение.
_NO_VERSION: Final = -1
#: Допуск к правке ключа под замком: отказ — исключением вызывающего.
Guard = Callable[[AsyncSession], Awaitable[None]]


class KeyChanged(RuntimeError):  # noqa: N818 -- имя отказа в ряд `SettingChanged` (A1872)
    """Ключ уже изменили: правка шла от другого отпечатка — перечитать и повторить."""


@dataclass(frozen=True, slots=True)
class SettingChange:
    """Правка настройки: прежние значение и версия — нет их у негодного в базе, — новые и была ли
    запись."""

    name: str
    before: values.Versioned | None
    after: values.Versioned

    @property
    def written(self) -> bool:
        return self.before is None or self.before.version != self.after.version

    def details(self) -> dict[str, object]:
        """Подробности журнала: версии и «было → стало»; у списка — что прибыло и что убыло."""
        seen = None if self.before is None else self.before.version
        found: dict[str, object] = {"from": seen, "to": self.after.version}
        was = None if self.before is None else self.before.value
        now = self.after.value
        if isinstance(now, list):
            added, removed = self.moved()
            return found | {"added": added, "removed": removed}
        return found | {"was": was, "now": now}

    def moved(self) -> tuple[list[Any], list[Any]]:
        """У списка — что прибыло и что убыло; после негодного прибыл он весь."""
        was = None if self.before is None else self.before.value
        old: list[Any] = was if isinstance(was, list) else []
        new: list[Any] = self.after.value if isinstance(self.after.value, list) else []
        return [item for item in new if item not in old], [item for item in old if item not in new]


@dataclass(frozen=True, slots=True)
class KeyChange:
    """Запись или снятие ключа: слово исхода, прежний и новый отпечатки; нет ключа — None."""

    name: str
    outcome: str
    before: str | None
    after: str | None

    @property
    def written(self) -> bool:
        return self.before != self.after

    def details(self) -> dict[str, object]:
        """Подробности журнала — отпечатки: у снятого нового нет."""
        found: dict[str, object] = {"from": self.before}
        return found if self.after is None else found | {"to": self.after}


@dataclass(frozen=True, slots=True)
class Rekeyed:
    """Итог перешифровки: номер текущего мастер-ключа, перешифрованные — имя, прежний и новый
    отпечаток, — сколько уже было текущим и имена тех, что не открылись."""

    master_id: str
    done: tuple[tuple[str, str, str], ...]
    current: int
    unreadable: tuple[str, ...]

    @property
    def lost(self) -> list[registry.KeySpec]:
        """Не открывшиеся ключи реестра: прежнюю строку файла снимать нельзя."""
        return [spec for spec in map(registry.key, self.unreadable) if spec is not None]

    @property
    def foreign(self) -> list[str]:
        """Не открывшиеся строки с именем вне реестра: сервис их не берёт."""
        return [name for name in self.unreadable if registry.key(name) is None]

    def details(self) -> dict[str, object]:
        """Подробности журнала: номер мастер-ключа и пары отпечатков."""
        pairs = [{"name": name, "from": old, "to": new} for name, old, new in self.done]
        return {"master_id": self.master_id, "keys": pairs}


def waited_out(failure: Exception) -> bool:
    """Предел ожидания замка вышел — код 55P03 на любом запросе транзакции правки."""
    sqlstate = getattr(failure.orig, "sqlstate", None) if isinstance(failure, DBAPIError) else None
    return sqlstate == _LOCK_NOT_AVAILABLE


async def _lock(session: AsyncSession) -> None:
    """Первые запросы транзакции: предел ожидания и замок `SETTINGS`."""
    setting = text("SELECT set_config('lock_timeout', :value, true)")
    await session.execute(setting, {"value": f"{LOCK_WAIT_SECONDS}s"})
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": locks.SETTINGS})


async def change_setting(
    session: AsyncSession, name: str, value: object, *, expected: int | None
) -> SettingChange:
    """Правка со знаком `expected` — версией, что видел человек. Негодное значение в базе версии не
    имеет: его правка идёт с `None`, а у годного `None` — устаревший знак. Отказы — `SettingRefused`
    и `SettingChanged`."""
    await _lock(session)
    before = await _standing(session, name)
    if before is None:
        sign = None if expected is None else _NO_VERSION
    else:
        sign = _NO_VERSION if expected is None else expected
    return SettingChange(name, before, await _put(session, name, value, sign))


async def overwrite_setting(session: AsyncSession, name: str, value: object) -> SettingChange:
    """Запись без знака — команда на сервере: поверх любого значения, и негодного."""
    await _lock(session)
    before = await _standing(session, name)
    return SettingChange(name, before, await _put(session, name, value, None))


async def _standing(session: AsyncSession, name: str) -> values.Versioned | None:
    """Значение сейчас; негодное в базе — None: строку ERROR о нём пишет `current`."""
    if name in OWN_PATH:
        raise values.SettingRefused(f"{name} — {OWN_PATH[name]}")
    try:
        return await values.current(session, name)
    except values.SettingInvalid:  # silent-ok: ERROR пишет `current`, правка это значение и чинит
        return None


async def _put(
    session: AsyncSession, name: str, value: object, sign: int | None
) -> values.Versioned:
    return await values.put_setting(session, name, value, expected=sign)


async def set_key(
    session: AsyncSession, name: str, value: str, *, expected: str | None, guard: Guard
) -> KeyChange:
    """Запись ключа: замок, допуск `guard`, знак — отпечаток, что видел человек, у незаданного
    `None`, — и запись Ч1.12а. Отказы — `KeyRefused`, `KeyChanged` и свои у допуска."""
    await _lock(session)
    await guard(session)
    before = await _fingerprint(session, name)
    if before != expected and crypto.seal(name, value).fingerprint != before:
        raise KeyChanged(f"ключ {registry.key_word(name)} уже изменили — перечитайте")
    written = await keys.put_key(session, name, value)
    return KeyChange(name, written.outcome, before, written.state.fingerprint)


async def drop_key(
    session: AsyncSession, name: str, *, expected: str | None, guard: Guard
) -> KeyChange:
    """Снятие ключа тем же порядком; не задан — «не был задан» при любом знаке."""
    await _lock(session)
    await guard(session)
    before = await _fingerprint(session, name)
    if before is not None and before != expected:
        raise KeyChanged(f"ключ {registry.key_word(name)} уже изменили — перечитайте")
    return KeyChange(name, await keys.drop_key(session, name), before, None)


async def _fingerprint(session: AsyncSession, name: str) -> str | None:
    query = select(ServiceKey.fingerprint).where(ServiceKey.name == name)
    return (await session.execute(query)).scalar_one_or_none()


async def rekey(session: AsyncSession) -> Rekeyed:
    """Все строки, чей мастер-ключ не текущий, — расшифровать строкой файла, какой они зашифрованы,
    и зашифровать первой. Подсказка и время прежние: значение то же. Не открылась — не тронута и
    названа; строка с именем вне реестра перешифровывается как все."""
    await _lock(session)
    current = crypto.current_master_id()
    columns = select(
        ServiceKey.name, ServiceKey.ciphertext, ServiceKey.master_id, ServiceKey.fingerprint
    )
    rows = (await session.execute(columns.order_by(ServiceKey.name))).all()
    done: list[tuple[str, str, str]] = []
    unreadable: list[str] = []
    for row in rows:
        if row.master_id == current:
            continue
        try:
            value = crypto.unseal(row.name, row.ciphertext, row.master_id)
        except crypto.KeyUnreadable:  # silent-ok: имя — в итоге, команда называет его человеку
            unreadable.append(row.name)
            continue
        sealed = crypto.seal(row.name, value)
        renewed = {
            "ciphertext": sealed.ciphertext,
            "master_id": sealed.master_id,
            "fingerprint": sealed.fingerprint,
        }
        await session.execute(
            update(ServiceKey).where(ServiceKey.name == row.name).values(**renewed)
        )
        done.append((row.name, row.fingerprint, sealed.fingerprint))
    already = len(rows) - len(done) - len(unreadable)
    return Rekeyed(current, tuple(done), already, tuple(unreadable))
