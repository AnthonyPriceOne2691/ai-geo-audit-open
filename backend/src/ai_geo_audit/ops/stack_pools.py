"""Правило `db-connections` (A511): соединения процессов стека к базе против `max_connections` с
запасом. Перечень, порядок и вывод — в `stack_rules`: там код 27 ведёт сюда.

Счёт — по копиям (`deploy.replicas`, нет поля — одна; worker — не меньше запаса роста
`Stack.growth`, флаг `--growth N` правил, A925): у api — пул процесса `DB_POOL_SIZE` и его
запас `DB_MAX_OVERFLOW` и ещё одно соединение проверки здоровья (`api/health.py`, движок без пула);
у worker — пул задачи `DB_TASK_POOL_SIZE` и `TASK_MAX_OVERFLOW` (`storage/engine.py`, в копии одна
задача); у migrate — одно соединение. Числа — из окружения сервиса, а нет — умолчания
`StorageSettings`; окружение — уже разобранное `stack_rules`: в слитом выводе с наложением оно
списком «ИМЯ=…» (L313, проба 2 Ч3.2б). Предел — `max_connections` из команды db
(`-c max_connections=N` боевого наложения), нет — умолчание Postgres 100; запас — 3 соединения
суперпользователя (`superuser_reserved_connections`) и 3 выката: копия базы, скрипт ролей и `psql`
памятки. Не число или незнакомая форма — отказ, а не «нарушений нет» (L52). Строка нарушения —
без чисел: из счёта по частям выводятся копии и рост worker, значения файла сервера, а вывод
выката значений не печатает. Модуль берёт `Stack`
правил стека только для типов, поэтому `stack_rules` импортирует отсюда без круга.
"""

from __future__ import annotations

import itertools
import re
import shlex
from collections.abc import Iterator
from typing import TYPE_CHECKING, NamedTuple

from ai_geo_audit import config
from ai_geo_audit.ops.stack_refusal import InputRefusedError
from ai_geo_audit.storage.engine import TASK_MAX_OVERFLOW

if TYPE_CHECKING:
    from ai_geo_audit.ops.stack_rules import Finding, Stack

#: Умолчание Postgres, когда команда db предела не задаёт.
POSTGRES_MAX_CONNECTIONS = 100
#: Запас: соединения суперпользователя (`superuser_reserved_connections`) и выката.
SUPERUSER_RESERVE, DEPLOY_RESERVE = 3, 3
RESERVE = SUPERUSER_RESERVE + DEPLOY_RESERVE
#: Процессы с соединениями к базе — в порядке счёта; за ними — проверка здоровья api.
COUNTED = ("api", "worker", "migrate")
HEALTH = "здоровье"
#: Умолчания чисел пулов — поля `StorageSettings` по имени переменной.
DEFAULTS = {
    str(f.validation_alias): f.default for f in config.StorageSettings.model_fields.values()
}
#: Нарушение `db-connections` — без чисел счёта (копии и рост worker выводятся из них).
EXCESS = "сумма пулов больше max_connections минус запас"
_SETTING = "max_connections="
_NUMBER = re.compile(r"[0-9]+")


class Tally(NamedTuple):
    """Соединения стека: сумма, `max_connections` и счёт по частям."""

    used: int
    most: int
    parts: dict[str, int]

    @property
    def room(self) -> int:
        """Предел суммы — `max_connections` за вычетом запаса."""
        return self.most - RESERVE


def _number(name: str, var: str, raw: object) -> int:
    """Число, как в файле, — только цифры; ссылка `${…}`, пусто или слово — отказ (L52)."""
    if not _NUMBER.fullmatch(str(raw)):
        raise InputRefusedError(f"{var} у {name} — не число")
    return int(str(raw))


def _setting(stack: Stack, name: str, var: str) -> int:
    values = stack.env[name]
    return _number(name, var, values[var]) if var in values else int(DEFAULTS[var])


def _copies(stack: Stack, name: str) -> int:
    deploy = stack.services[name].get("deploy") or {}
    raw = deploy.get("replicas", 1) if isinstance(deploy, dict) else None
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise InputRefusedError(f"deploy.replicas у {name} — не число")
    return max(raw, stack.growth or 0) if name == "worker" else raw


def _per_copy(stack: Stack, name: str) -> int:
    if name == "api":
        return _setting(stack, name, "DB_POOL_SIZE") + _setting(stack, name, "DB_MAX_OVERFLOW")
    if name == "worker":
        return _setting(stack, name, "DB_TASK_POOL_SIZE") + TASK_MAX_OVERFLOW
    return 1


def _max_connections(stack: Stack) -> int:
    """Предел из команды db — ровно одно `-c max_connections=N`; иное упоминание — отказ."""
    raw = (stack.services.get("db") or {}).get("command") or []
    try:
        words = shlex.split(raw) if isinstance(raw, str) else [str(word) for word in raw]
    except ValueError:
        raise InputRefusedError("сервис db: command не делится на слова оболочки") from None
    named = [word for word in words if "max_connections" in word]
    given = [b for a, b in itertools.pairwise(words) if a == "-c" and b.startswith(_SETTING)]
    if named != given or len(given) > 1:
        raise InputRefusedError("сервис db: max_connections незнакомой формы")
    if not given:
        return POSTGRES_MAX_CONNECTIONS
    return _number("db", "max_connections", given[0].removeprefix(_SETTING))


def tally(stack: Stack) -> Tally:
    """Счёт соединений: нет сервиса — нет его части."""
    parts = {n: _copies(stack, n) * _per_copy(stack, n) for n in COUNTED if n in stack.services}
    if "api" in stack.services:
        parts[HEALTH] = _copies(stack, "api")
    return Tally(sum(parts.values()), _max_connections(stack), parts)


def db_connections(stack: Stack) -> Iterator[Finding]:
    """A511: сумма соединений по копиям — не больше `max_connections` минус запас; в строке —
    имена частей, чисел нет."""
    found = tally(stack)
    if found.used > found.room:
        yield None, None, f"{EXCESS}; части: {', '.join(found.parts)}"
