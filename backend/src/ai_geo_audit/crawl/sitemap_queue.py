"""Очередь файлов индекса карт (Ч4.3б): чередование по семье имени (по вопросу 8). Вынесено из
`sitemap_read` (Ч4.1б): файл чтения — у предела длины. Семьи файла индекса — массивами номеров
записей (К8): адреса не копятся, годный берётся заново на втором проходе, только до остатка."""

from __future__ import annotations

import string
from array import array
from collections.abc import Callable, Iterator
from typing import Final

#: Место семей на запись индекса, байт (К13): в счёте бюджета разбора К12 — тело, записи и
#: семьи обоих проходов вместе не выше четырёх потолков; замер у разных семей — до 166 байт
#: (сразу после роста словаря).
FAMILY_BYTES: Final = 192
#: Цифры — прочь из имени файла: имя без них и без расширения — семья (по вопросу 8).
_NO_DIGITS: Final = str.maketrans("", "", string.digits)


class Families:
    """Семьи годных записей файла индекса (К8, первый проход): номер семьи — по хешу её имени в
    порядке первого появления (совпадение хешей сливает две семьи — меняется только порядок); у
    семьи — первая и последняя запись, у записи — следующая той же семьи. Память — числа, а не
    адреса: на время файла."""

    def __init__(self, size: int) -> None:
        self._numbers: dict[int, int] = {}
        self._first = array("i")
        self._last = array("i")
        self._next = array("i", [-1]) * size

    def add(self, at: int, url: str) -> None:
        """Годная запись `at` с адресом `url` — в конец своей семьи."""
        number = self._numbers.setdefault(hash(_family(url)), len(self._first))
        if number == len(self._first):
            self._first.append(at)
            self._last.append(at)
        else:
            self._next[self._last[number]] = at
            self._last[number] = at

    def rounds(self, fresh: Callable[[int], bool]) -> Iterator[int]:
        """Записи по кругу семей (по вопросу 8, второй проход): за круг — по записи каждой семьи,
        семьи — в порядке первого появления; запись, которой `fresh` отказал (повтор), круга не
        занимает — за ней следующая той же семьи; берущий кончает, когда остаток вышел."""
        cursor = array("i", self._first)
        live = array("i", range(len(cursor)))
        while live:
            rest = array("i")
            for number in live:
                at = cursor[number]
                while at >= 0 and not fresh(at):
                    at = self._next[at]
                if at >= 0:
                    yield at
                    cursor[number] = self._next[at]
                    if cursor[number] >= 0:
                        rest.append(number)
            live = rest


def _family(url: str) -> str:
    """Семья файла — имя без расширения и цифр: `p-1.xml` и `p-2.xml` — семья `p-`."""
    name = url.partition("?")[0].partition("#")[0].rpartition("/")[2]
    return (name.rpartition(".")[0] or name).translate(_NO_DIGITS)
