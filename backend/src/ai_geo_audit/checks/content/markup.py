"""Чтение фактов разметки для правил содержания (спека Ч5.5, п. 3).

Тип объекта JSON-LD — строка или список строк, имя — после последнего `/` или `#`; объекты нужного
типа — из `json_ld.items` и их вложенные на один уровень. Тип Microdata — из `microdata` тем же
разбором имени. Объект с `@id` без `@type` — вместе с объектом страницы с тем же `@id`, один шаг.
Иной JSON — «ничего», без исключения.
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


def texts(value: object) -> list[str]:
    """Строки списка фактов; не список — «ничего»."""
    return [one for one in value if isinstance(one, str)] if isinstance(value, list) else []


def headings(facts: Mapping[str, object]) -> list[tuple[int, str]]:
    """Заголовки страницы по порядку — уровень и текст; пара не своего вида пропущена."""
    pairs = facts.get("headings")
    found: list[tuple[int, str]] = []
    for pair in pairs if isinstance(pairs, list) else []:
        if isinstance(pair, list) and len(pair) == 2 and isinstance(pair[1], str):
            level = count(pair[0])
            if level is not None:
                found.append((level, pair[1]))
    return found


def objects(facts: Mapping[str, object], wanted: Collection[str]) -> list[Mapping[str, object]]:
    """Объекты JSON-LD с типом из `wanted`, по порядку: объект `items`, затем его вложенные."""
    return [one for names, one in typed(facts) if not names.isdisjoint(wanted)]


def typed(facts: Mapping[str, object]) -> Iterator[tuple[set[str], Mapping[str, object]]]:
    """Имена типов и сам объект JSON-LD: объект `items`, затем его вложенные на один уровень."""
    for item in items(facts):
        for one in (item, *_nested(item)):
            yield kinds(one), one


def ld_types(facts: Mapping[str, object]) -> set[str]:
    """Имена типов JSON-LD: объектов и их вложенных и списка `json_ld.types` — тот полон и там, где
    объектов больше предела фактов."""
    found = facts.get("json_ld")
    listed = found.get("types") if isinstance(found, Mapping) else None
    names = (
        {_name(one) for one in listed if isinstance(one, str)}
        if isinstance(listed, list)
        else set()
    )
    return names.union(*(found for found, _ in typed(facts)))


def microdata_types(facts: Mapping[str, object]) -> set[str]:
    """Имена типов элементов Microdata."""
    elements = facts.get("microdata")
    if not isinstance(elements, list):
        return set()
    found = (element.get("type") for element in elements if isinstance(element, Mapping))
    return {_name(kind) for kind in found if isinstance(kind, str)}


def items(facts: Mapping[str, object]) -> Iterator[Mapping[str, object]]:
    """Объекты JSON-LD верхнего уровня по порядку."""
    found = facts.get("json_ld")
    listed = found.get("items") if isinstance(found, Mapping) else None
    if isinstance(listed, list):
        yield from (item for item in listed if isinstance(item, Mapping))


def _nested(item: Mapping[str, object]) -> Iterator[Mapping[str, object]]:
    """Объекты в значениях свойств — сами или в списке; глубже не идём."""
    for value in item.values():
        for one in value if isinstance(value, list) else [value]:
            if isinstance(one, Mapping):
                yield one


def kinds(item: Mapping[str, object]) -> set[str]:
    """Имена типов объекта JSON-LD."""
    kind = item.get("@type")
    return {_name(one) for one in texts(kind if isinstance(kind, list) else [kind])}


def by_id(facts: Mapping[str, object], item: Mapping[str, object]) -> Mapping[str, object]:
    """Объект без типа, но с `@id` — вместе с объектом страницы с тем же `@id`: свойства того
    сильнее; один шаг, без цепочек."""
    if "@id" not in item or "@type" in item:
        return item
    same = (one for one in items(facts) if one.get("@id") == item["@id"] and set(one) != {"@id"})
    return {**item, **next(same, {})}


def _name(kind: str) -> str:
    return _NAME.split(kind)[-1]
