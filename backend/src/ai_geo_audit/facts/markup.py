"""Разметка страницы. JSON-LD (Ч5.2а1): объекты по порядку, `@graph` раскрыт, `@type` — строка или
список. Microdata (Ч5.2а2): элемент — тип и имена свойств; тип — первый адрес `itemtype`, у
schema.org — имя типа, как у `@type` JSON-LD; без `itemtype` — ключа нет.

Глубина — подсчётом скобок вне строк до `json.loads`: глубже 64 — битый текст, без
`RecursionError`. Скрипт длиннее 256 КиБ — пропуск и признак. `NaN` и бесконечность — битый
текст: `jsonb` их не примет.
"""

from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass
from typing import Any, Final

#: Скрипт JSON-LD длиннее (байт UTF-8) — пропуск и признак.
SCRIPT_MAX: Final = 256 * 1024
#: Объекты страницы в памяти (байт) — не больше: дальше пропуск и признак. Пустые списки и словари
#: весят в 30 раз больше своего JSON, объекты обычной разметки — в 5.
WEIGHT_MAX: Final = 8 * 1024 * 1024
#: Вложенность глубже — битый текст.
DEPTH_MAX: Final = 64
#: Адрес типа schema.org — имя типа.
_SCHEMA: Final = re.compile(r"https?://(?:www\.)?schema\.org/([^/?#]+)/?", re.IGNORECASE)
#: Строка JSON до кавычки или до конца текста — линейно, без повторного захода; скобка.
_TOKENS: Final = re.compile(r'"(?:[^"\\]++|\\[\s\S])*+(?:"|\\?\Z)|[\[\]{}]')


@dataclass(frozen=True, slots=True)
class JsonLd:
    """Типы по порядку без повторов, объекты, счёт битых, был ли пропуск по длине или весу."""

    types: list[str]
    items: list[dict[str, Any]]
    broken: int
    skipped: bool


def json_size(value: Any) -> int:
    """Байт UTF-8 значения в JSON."""
    return len(json.dumps(value, ensure_ascii=False).encode())


def json_ld(texts: list[str], limit: int) -> JsonLd:
    """JSON-LD текстов скриптов по порядку документа: типы — все; объекты — пока их JSON не
    перешёл `limit` байт, с тем, на котором перешёл, — прочие урезка словаря сняла бы всё равно, —
    и пока в памяти они не тяжелее `WEIGHT_MAX`."""
    types: dict[str, None] = {}
    items: list[dict[str, Any]] = []
    broken = 0
    skipped = heavy = False
    size = weight = 0
    for text in texts:
        if len(text.encode()) > SCRIPT_MAX:
            skipped = True
            continue
        value = _load(text)
        if value is None:
            broken += 1
            continue
        for item in _objects(value):
            types.update(dict.fromkeys(_types(item)))
            if heavy or size > limit:
                continue
            weight += _weight(item)
            heavy = weight > WEIGHT_MAX
            if not heavy:
                items.append(item)
                size += json_size(item)
    return JsonLd(list(types), items, broken, skipped or heavy)


def _weight(value: Any) -> int:
    """Байт значения в памяти, вглубь списков и словарей — до `DEPTH_MAX`, дальше их нет."""
    own = sys.getsizeof(value)
    if isinstance(value, list):
        return own + sum(map(_weight, value))
    if isinstance(value, dict):
        return own + sum(map(_weight, value)) + sum(map(_weight, value.values()))
    return own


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


def microdata(raw: list[tuple[str, dict[str, None]]]) -> list[dict[str, Any]]:
    """Элементы Microdata по порядку документа: `type`, если есть, и имена свойств."""
    return [_item(itemtype, props) for itemtype, props in raw]


def _item(itemtype: str, props: dict[str, None]) -> dict[str, Any]:
    first = next(iter(itemtype.split()), None)
    if first is None:
        return {"props": list(props)}
    schema = _SCHEMA.fullmatch(first)
    return {"type": schema.group(1) if schema else first, "props": list(props)}
