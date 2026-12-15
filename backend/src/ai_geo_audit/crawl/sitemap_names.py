"""Имена тегов одного файла карты (Ч4.1б): пространства имён по приставкам и память имён.

Пространства имён разбираем сами, а не expat: он дописывает адрес пространства к имени каждого тега
и атрибута, и тело в 0,25 МиБ с адресом в 256 КиБ держало 102 МиБ. Здесь адрес — одна строка на
объявление, и память линейна телу.

Имён тегов и атрибутов expat не забывает до конца разбора: 462 тысячи разных тегов в 3,9 МиБ тела
держали 108 МиБ. Поэтому каждое новое имя — в счёте бюджета разбора."""

from __future__ import annotations

import sys
from typing import Final

#: Память нового имени сверх его строк, байт: запись и место в таблицах expat, место в `_seen` — с
#: ростом таблиц (замер — decisions Ч4.1б).
NAME_BYTES: Final = 232
#: Столько имён и объявлений, байт, в счёт не идёт: у обычной карты их десяток-другой.
NAMES_FREE: Final = 64 * 1024
#: Причины стопа на теге — словами expat: их даёт он сам, когда пространства имён разбирает он.
UNBOUND: Final = "unbound prefix"
BAD_NAME: Final = "not well-formed (invalid token)"
_XMLNS: Final = "xmlns"
#: Приставка `xml` объявлена самим XML.
_XML_SPACE: Final = "http://www.w3.org/XML/1998/namespace"
#: Тег без атрибутов: объявлений нет — их большинство, и запись у всех одна.
_NO_SCOPE: Final[tuple[list[str], int]] = ([], 0)


class Names:
    """Имена открытых и виденных тегов: `open` — на каждом теге, `close` — на закрывающем; `held`
    — память виденных имён и объявлений открытых тегов, `kept` — прочая память expat до конца
    разбора (`sitemap_feed`), байт."""

    def __init__(self) -> None:
        self.held = self.kept = 0
        self._broken = False
        self._seen: set[str] = set()
        self._bound: dict[str, list[str]] = {"": [""], "xml": [_XML_SPACE]}
        self._scopes: list[tuple[list[str], int]] = []

    def charged(self) -> int:
        """Сколько — в счёт бюджета: имена сверх `NAMES_FREE` и `kept`."""
        return max(0, self.held - NAMES_FREE) + self.kept

    def open(self, name: str, attrs: list[str]) -> tuple[str, str, str] | str:
        """Открытый тег с атрибутами «имя, значение, …» → пространство имён, имя, приставка — или
        причина стопа: имя с лишним двоеточием, приставка тега или атрибута без объявления."""
        self._see(name)
        self._scopes.append(self._declare(attrs) if attrs else _NO_SCOPE)
        if self._broken:
            return BAD_NAME
        prefix, _, local = name.rpartition(":")
        spaces = self._bound.get(prefix)
        if spaces is None or (attrs and not self._attributes_bound(attrs)):
            return UNBOUND
        return spaces[-1], local, prefix

    def close(self) -> None:
        """Закрытый тег: его объявления сняты, память их — из счёта."""
        prefixes, cost = self._scopes.pop()
        self.held -= cost
        for prefix in prefixes:
            spaces = self._bound[prefix]
            spaces.pop()
            if not spaces:
                del self._bound[prefix]

    def _declare(self, attrs: list[str]) -> tuple[list[str], int]:
        """Объявления тега — поверх прежних: `xmlns` — умолчание (приставка — пусто),
        `xmlns:имя` — приставка → приставки и память объявлений."""
        prefixes, cost = [], 0
        for key, space in zip(attrs[::2], attrs[1::2], strict=True):
            self._see(key)
            if _is_declaration(key):
                prefix = key[len(_XMLNS) + 1 :]
                self._bound.setdefault(prefix, []).append(space)
                prefixes.append(prefix)
                cost += NAME_BYTES + sys.getsizeof(prefix) + sys.getsizeof(space)
        self.held += cost
        return prefixes, cost

    def _attributes_bound(self, attrs: list[str]) -> bool:
        """Приставки всех атрибутов тега, кроме самих объявлений, объявлены."""
        return all(
            _is_declaration(key) or key.rpartition(":")[0] in self._bound for key in attrs[::2]
        )

    def _see(self, name: str) -> None:
        """Новое имя — в виденные и в счёт: строка здесь и две длины в UTF-8 у expat: его запас имён
        растёт вдвое."""
        if name not in self._seen:
            self._seen.add(name)
            self.held += NAME_BYTES + sys.getsizeof(name) + 2 * len(name.encode())
            self._broken = self._broken or (":" in name and not _qualified(name))


def _qualified(name: str) -> bool:
    """Имя с двоеточием — «приставка:имя»: обе части есть, двоеточие одно, второе слово — не с
    цифры, `-` и `.`."""
    prefix, _, local = name.partition(":")
    return bool(prefix and local) and ":" not in local and local[0] not in "-.0123456789"


def _is_declaration(key: str) -> bool:
    """Атрибут — объявление пространства имён: `xmlns` или `xmlns:имя`."""
    return key == _XMLNS or key.startswith(_XMLNS + ":")
