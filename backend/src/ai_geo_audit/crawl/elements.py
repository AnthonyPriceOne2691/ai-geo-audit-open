"""Открытые элементы разбора HTML — общие у ссылок страницы (Ч4.3в) и фактов страницы (Ч5.2).

Стопка имён открытых элементов и словарь «имя → глубины»: конец элемента находит последний
открытый с этим именем за шаг и закрывает его и всё внутри; непарный конец — пустой ход. Каждый
элемент входит в стопку и выходит из неё раз — разбор линеен, без рекурсии и дерева. Пустые
элементы в стопку не встают.
"""

from __future__ import annotations

from typing import Final

#: Элементы без конца — в открытые не встают: `<img role="navigation">` меню не открывает.
VOID_TAGS: Final = frozenset(
    {
        *("area", "base", "br", "col", "embed", "hr", "img"),
        *("input", "link", "meta", "source", "track", "wbr"),
    }
)


def attr_map(attrs: list[tuple[str, str | None]]) -> dict[str, str]:
    """Атрибуты тега словарём: у повторного имени — первое значение, у атрибута без значения —
    пустая строка, как у браузера."""
    found: dict[str, str] = {}
    for name, value in attrs:
        found.setdefault(name, value or "")
    return found


class OpenElements:
    """Открытые элементы: стопка имён и глубины, на которых открыт каждый элемент."""

    def __init__(self) -> None:
        self.stack: list[str] = []
        self.open: dict[str, list[int]] = {}

    def inside(self, tag: str) -> bool:
        """Открыт ли элемент `tag`."""
        return bool(self.open.get(tag))

    def push(self, tag: str) -> int | None:
        """Открыть элемент: его глубина в стопке; у пустого элемента — `None`."""
        if tag in VOID_TAGS:
            return None
        depth = len(self.stack)
        self.stack.append(tag)
        self.open.setdefault(tag, []).append(depth)
        return depth

    def close(self, tag: str) -> int | None:
        """Закрыть последний открытый `tag` и всё внутри него: его глубина; не открыт — `None`."""
        depths = self.open.get(tag)
        if not depths:
            return None
        depth = depths[-1]
        for name in self.stack[depth:]:
            self.open[name].pop()
        del self.stack[depth:]
        return depth
