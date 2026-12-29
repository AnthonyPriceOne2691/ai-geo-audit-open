"""Ячейки книги (Ч5.6а, «Ячейки»): текст — встроенной строкой, число — числом, пусто — ничего.

Текст формулой не становится: элементов `<f>` нет, а опасное начало получает стиль с
`quotePrefix`; переводы строки в начале — тоже. Число вне пределов `double` таблица не прочтёт —
ячейки нет, как у нечисла. Знаки вне XML — U+FFFD. CR — ссылкой `&#13;`: сырой CR любой разбор
XML превращает в LF. Предел таблицы считается в единицах `utf-16`, как у неё. Код знака `_xHHHH_`
таблица раскрывает (ECMA-376, ST_Xstring): подчёркивание перед ним пишется кодом `_x005F_`, и
таблица показывает текст как в данных.
"""

from __future__ import annotations

import re
import sys
from datetime import date, datetime
from decimal import Decimal
from typing import Final
from xml.sax.saxutils import escape

#: Предел текста ячейки таблицы — в единицах `utf-16`.
LIMIT: Final = 32_767
#: Индексы `cellXfs` в `xl/styles.xml`: обычный, с `quotePrefix`, шапка жирным, дата со временем.
PLAIN: Final = 0
QUOTED: Final = 1
HEAD: Final = 2
DATE_TIME: Final = 3
#: Начало отсчёта Excel для современных дат в системе 1900 с учётом фиктивного 29 февраля.
_EXCEL_EPOCH: Final = date(1899, 12, 30)

_DANGER: Final = ("=", "+", "-", "@", "\t", "\r", "\n")
#: Пределы `double`: конечное `Decimal` вне них таблица не прочтёт, а огромный порядок дал бы
#: строку в миллионы знаков.
_DOUBLE_MAX: Final = Decimal(sys.float_info.max)
_DOUBLE_MIN: Final = Decimal(sys.float_info.min)
_NOT_XML: Final = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
_ENTITIES: Final = {"\r": "&#13;"}
#: Подчёркивание, с которого начинается код знака; поиск вперёд ловит и коды, идущие встык.
_XSTRING: Final = re.compile("_(?=x[0-9A-Fa-f]{4}_)")


def column(index: int) -> str:
    """Буквы колонки: 1 — A, 27 — AA."""
    letters = ""
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def clean(text: str) -> str:
    """Знаки вне XML — U+FFFD; длиннее предела — обрезка с «…» по целым знакам."""
    text = _NOT_XML.sub("\ufffd", text)
    if len(text.encode("utf-16-le")) <= 2 * LIMIT:
        return text
    kept = units = 0
    for char in text:
        units += 2 if ord(char) > 0xFFFF else 1
        if units >= LIMIT:
            break
        kept += 1
    return text[:kept] + "…"


def text(ref: str, value: str, *, style: int = PLAIN) -> str:
    value = clean(value)
    if value.startswith(_DANGER):
        style = QUOTED
    mark = f' s="{style}"' if style else ""
    body = escape(_XSTRING.sub("_x005F_", value), _ENTITIES)
    return f'<c r="{ref}" t="inlineStr"{mark}><is><t xml:space="preserve">{body}</t></is></c>'


def number(ref: str, value: int | Decimal) -> str:
    shown = format(value, "f") if isinstance(value, Decimal) else str(value)
    return f'<c r="{ref}"><v>{shown}</v></c>'


def cell(ref: str, value: str | int | Decimal | datetime | None, *, style: int = PLAIN) -> str:
    """Ячейка по виду значения; `None`, пустой текст, нечисло, бесконечность и число вне `double` —
    ячейки нет.

    `numeric` базы держит NaN и бесконечности, а у таблицы таких чисел нет: ячейка с ними — битый
    файл.
    """
    if value is None or value == "":
        return ""
    if isinstance(value, Decimal) and not value.is_finite():
        return ""
    if isinstance(value, str):
        return text(ref, value, style=style)
    if isinstance(value, datetime):
        days = (value.date() - _EXCEL_EPOCH).days
        seconds = value.hour * 3600 + value.minute * 60 + value.second
        serial = days + seconds / 86_400
        return f'<c r="{ref}" s="{DATE_TIME}"><v>{serial}</v></c>'
    if not _fits(value):
        return ""
    return number(ref, value)


def _fits(value: int | Decimal) -> bool:
    """Число в пределах `double`; у дробного и малое по модулю, кроме нуля."""
    size = abs(Decimal(value))
    return size <= _DOUBLE_MAX and (isinstance(value, int) or size == 0 or size >= _DOUBLE_MIN)
