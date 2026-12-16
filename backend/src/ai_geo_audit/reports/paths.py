"""Путь страницы для людей (Ч5.6б, «Вид файла»): буквами, как в адресной строке браузера.

Путь лежит в базе процентной формой. Раскрываются только проценты, что вместе дают верный знак
UTF-8: букву не латинского письма (категория Юникода L, в имени знака нет LATIN) и
знаки-модификаторы (M) сразу за такой раскрытой буквой — так буква из нескольких знаков остаётся
целой. Латиница — и с надстрочными знаками, и полной ширины, — цифры, служебные знаки адреса,
пробел, пунктуация, символы, неверные и длинные последовательности, суррогаты, невидимые знаки и
знаки направления письма остаются процентами: иначе путь в файле повёл бы на другую страницу или
спрятал знак. Порядок строк — по пути из базы, не по этому виду.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

_ESCAPE: Final = re.compile("%([0-9A-Fa-f]{2})")
#: Байт начала знака UTF-8 вне ASCII → число байтов знака; длинные записи `C0`, `C1` и `F5`… — нет.
_LENGTHS: Final = {**dict.fromkeys(range(0xC2, 0xE0), 2), **dict.fromkeys(range(0xE0, 0xF0), 3),
                   **dict.fromkeys(range(0xF0, 0xF5), 4)}  # fmt: skip


def shown(path: str) -> str:
    """Путь с раскрытыми буквами не латинского письма; прочее — как в базе."""
    out: list[str] = []
    start = 0
    opened = -1
    for found in _ESCAPE.finditer(path):
        at = found.start()
        if at < start:
            continue
        decoded = _decoded(path, at)
        if decoded is None or not _shown(decoded[0], after_letter=at == opened):
            continue
        char, end = decoded
        out += (path[start:at], char)
        start = opened = end
    out.append(path[start:])
    return "".join(out)


def _shown(char: str, *, after_letter: bool) -> bool:
    """Знак раскрывается: буква не латиницы или знак-модификатор сразу за раскрытой буквой."""
    kind = unicodedata.category(char)[0]
    if kind == "M":
        return after_letter
    return kind == "L" and "LATIN" not in unicodedata.name(char, "")


def _decoded(path: str, at: int) -> tuple[str, int] | None:
    """Знак, что дают проценты с места `at`, и конец их записи; неверная запись — `None`."""
    size = _LENGTHS.get(int(path[at + 1 : at + 3], 16))
    if size is None:
        return None
    end = at + 3 * size
    codes = [_ESCAPE.fullmatch(path, pos, pos + 3) for pos in range(at, end, 3)]
    if any(code is None for code in codes):
        return None
    try:
        char = bytes(int(code[1], 16) for code in codes if code is not None).decode("utf-8")
    except UnicodeDecodeError:
        return None
    return char, end
