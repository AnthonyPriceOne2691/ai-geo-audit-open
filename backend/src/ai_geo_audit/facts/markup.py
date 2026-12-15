"""JSON-LD страницы (Ч5.2а1): объекты по порядку, `@graph` раскрыт, `@type` — строка или список.

Глубина — подсчётом скобок вне строк до `json.loads`: глубже 64 — битый текст, без
`RecursionError`. Скрипт длиннее 256 КиБ — пропуск и признак. `NaN` и бесконечность — битый
текст: `jsonb` их не примет.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any, Final

#: Скрипт JSON-LD длиннее (байт UTF-8) — пропуск и признак.
SCRIPT_MAX: Final = 256 * 1024
#: Вложенность глубже — битый текст.
DEPTH_MAX: Final = 64
#: Строка JSON до кавычки или до конца текста — линейно, без повторного захода; скобка.
_TOKENS: Final = re.compile(r'"(?:[^"\\]++|\\[\s\S])*+(?:"|\\?\Z)|[\[\]{}]')


@dataclass(frozen=True, slots=True)
class JsonLd:
    """Типы по порядку без повторов, объекты, счёт битых, был ли пропуск по длине."""

    types: list[str]
    items: list[dict[str, Any]]
    broken: int
    skipped: bool


def json_ld(texts: list[str]) -> JsonLd:
    """JSON-LD текстов скриптов по порядку документа."""
    types: dict[str, None] = {}
    items: list[dict[str, Any]] = []
    broken = 0
    skipped = False
    for text in texts:
        if len(text.encode()) > SCRIPT_MAX:
            skipped = True
            continue
        value = _load(text)
        if value is None:
            broken += 1
            continue
        for item in _objects(value):
            items.append(item)
            types.update(dict.fromkeys(_types(item)))
    return JsonLd(list(types), items, broken, skipped)


def _load(text: str) -> Any:
    """Значение JSON или `None`: битый текст, вложенность глубже предела, `NaN`."""
    depth = deepest = 0
    for found in _TOKENS.finditer(text):
        token = found.group()
        if token in ("[", "{"):
            depth += 1
            deepest = max(deepest, depth)
        elif token in ("]", "}"):
            depth -= 1
    if deepest > DEPTH_MAX:
        return None
    try:
        return json.loads(text, parse_constant=_refuse, parse_float=_finite)
    except ValueError:
        return None


def _refuse(text: str) -> None:
    """`NaN`, `Infinity` — не JSON базы."""
    raise ValueError(text)


def _finite(text: str) -> float:
    """Дробное число; `1e999` — не JSON базы."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(text)
    return value


def _objects(value: Any) -> list[dict[str, Any]]:
    """Объекты верхнего уровня: массив — его объекты, `@graph` — его объекты."""
    found: list[dict[str, Any]] = []
    for item in value if isinstance(value, list) else [value]:
        graph = item.get("@graph") if isinstance(item, dict) else None
        if isinstance(graph, list):
            found += [node for node in graph if isinstance(node, dict)]
        elif isinstance(item, dict):
            found.append(item)
    return found


def _types(item: dict[str, Any]) -> list[str]:
    """`@type` объекта: строка или строки списка."""
    kind = item.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    return [name for name in kinds if isinstance(name, str)]
