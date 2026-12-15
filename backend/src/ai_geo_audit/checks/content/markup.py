"""Чтение фактов разметки для правил содержания (спека Ч5.5, п. 3).

Тип объекта JSON-LD — строка или список строк, имя — после последнего `/` или `#`; объекты нужного
типа — из `json_ld.items` и их вложенные на один уровень. Тип Microdata — из `microdata` тем же
разбором имени. Иной JSON — «ничего», без исключения. Шаг по `@id` правилам Ч5.5а не нужен.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator, Mapping
from typing import Final

_SPACES: Final = re.compile(r"\s+")
_NAME: Final = re.compile(r"[/#]")


def fold(text: str) -> str:
    """Сведение строки: пробелы свёрнуты, края сняты, регистр сложен (`casefold`)."""
    return _SPACES.sub(" ", text).strip().casefold()


def count(value: object) -> int | None:
    """Счёт из фактов — целое от нуля, не `bool`; иное — нет счёта."""
    return value if type(value) is int and value >= 0 else None


def objects(facts: Mapping[str, object], wanted: Collection[str]) -> list[Mapping[str, object]]:
    """Объекты JSON-LD с типом из `wanted`, по порядку: объект `items`, затем его вложенные."""
    found: list[Mapping[str, object]] = []
    for item in _items(facts):
        found += [one for one in (item, *_nested(item)) if not _types(one).isdisjoint(wanted)]
    return found


def microdata_types(facts: Mapping[str, object]) -> set[str]:
    """Имена типов элементов Microdata."""
    elements = facts.get("microdata")
    if not isinstance(elements, list):
        return set()
    kinds = (element.get("type") for element in elements if isinstance(element, Mapping))
    return {_name(kind) for kind in kinds if isinstance(kind, str)}


def _items(facts: Mapping[str, object]) -> Iterator[Mapping[str, object]]:
    found = facts.get("json_ld")
    items = found.get("items") if isinstance(found, Mapping) else None
    if isinstance(items, list):
        yield from (item for item in items if isinstance(item, Mapping))


def _nested(item: Mapping[str, object]) -> Iterator[Mapping[str, object]]:
    """Объекты в значениях свойств — сами или в списке; глубже не идём."""
    for value in item.values():
        for one in value if isinstance(value, list) else [value]:
            if isinstance(one, Mapping):
                yield one


def _types(item: Mapping[str, object]) -> set[str]:
    kind = item.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    return {_name(one) for one in kinds if isinstance(one, str)}


def _name(kind: str) -> str:
    return _NAME.split(kind)[-1]
