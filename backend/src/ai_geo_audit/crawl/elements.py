"""Открытые элементы разбора HTML — общие у ссылок страницы (Ч4.3в) и фактов страницы (Ч5.2).

Стопка открытых элементов и последняя глубина каждого имени: конец элемента находит последний
открытый с этим именем за шаг и закрывает его и всё внутри; непарный конец — пустой ход. Каждый
элемент входит в стопку и выходит из неё раз — разбор линеен, без рекурсии и дерева. Пустые
элементы в стопку не встают.
"""

from __future__ import annotations

from array import array
from typing import Final, NamedTuple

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


class Entered(NamedTuple):
    """Открытый тег: атрибуты словарём, внутри ли `<template>` (его содержимое — не документ),
    глубина в стопке (у пустого элемента — `None`)."""

    found: dict[str, str]
    inert: bool
    depth: int | None


class OpenElements:
    """Открытые элементы — массивами чисел: у страницы из полумиллиона незакрытых тегов строка имени
    и список глубин на каждый весили бы десятки МиБ. `stack` — номера имён по глубине, `before` —
    где элемент с тем же именем открыт до этого, `last` — последняя глубина имени; нет — −1."""

    def __init__(self) -> None:
        self.names: dict[str, int] = {}
        self.last = array("i")
        self.stack = array("i")
        self.before = array("i")

    def depth(self, tag: str) -> int:
        """Глубина последнего открытого `tag`; не открыт — −1."""
        name = self.names.get(tag)
        return -1 if name is None else self.last[name]

    def inside(self, tag: str) -> bool:
        """Открыт ли элемент `tag`."""
        return self.depth(tag) >= 0

    def enter(self, tag: str, attrs: list[tuple[str, str | None]]) -> Entered:
        """Открыть тег начала: атрибуты, инертен ли он, глубина — общий первый шаг разборщиков."""
        inert = self.inside("template")
        return Entered(attr_map(attrs), inert, self.push(tag))

    def push(self, tag: str) -> int | None:
        """Открыть элемент: его глубина в стопке; у пустого элемента — `None`."""
        if tag in VOID_TAGS:
            return None
        depth, name = len(self.stack), self.names.setdefault(tag, len(self.names))
        if name == len(self.last):
            self.last.append(-1)
        self.stack.append(name)
        self.before.append(self.last[name])
        self.last[name] = depth
        return depth

    def close(self, tag: str) -> int | None:
        """Закрыть последний открытый `tag` и всё внутри него: его глубина; не открыт — `None`."""
        depth = self.depth(tag)
        if depth < 0:
            return None
        while len(self.stack) > depth:
            self.last[self.stack.pop()] = self.before.pop()
        return depth
