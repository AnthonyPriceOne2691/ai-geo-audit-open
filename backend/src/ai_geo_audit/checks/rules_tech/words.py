"""Слова правил техники: деталь из частей, значение со страницы и показ числа (Ч5.4, п. 2).

Деталь не растёт с размером чужой страницы: значение со страницы — до 80 знаков, частей — до 20,
итог — через `clean` Ч5.1. Число — `number` Ч5.1: дробь запятой, разряды и единица — через
неразрывный пробел; длинная дробь — с наименьшей точностью, что не меняет сторону ни одной границы.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Context, Decimal
from typing import Final

from ai_geo_audit.checks.basis import NBSP, number
from ai_geo_audit.checks.verdict import clean
from ai_geo_audit.reference.models import UNIT_WORDS, Unit

#: Значение со страницы в детали — до 80 знаков; частей — до 20, остальные — числом.
VALUE_CHARS: Final = 80
PARTS: Final = 20
SEPARATOR: Final = "; "
MORE: Final = "и ещё {}"
#: Знаков дроби у показа: от трёх, не больше 20.
PLACES: Final = 3
LAST_PLACES: Final = 20
_EXACT: Final = Context(prec=100, rounding=ROUND_HALF_UP)


def detail(parts: Sequence[str]) -> str | None:
    """Части по порядку через «; », сверх 20 — «и ещё N»; итог — `clean` Ч5.1 (п. 2)."""
    kept = list(parts[:PARTS])
    if len(parts) > PARTS:
        kept.append(MORE.format(len(parts) - PARTS))
    return clean(SEPARATOR.join(kept))


def cut(value: str) -> str:
    """Значение со страницы — до 80 знаков; длиннее — обрезка с «…» (п. 2)."""
    return value if len(value) <= VALUE_CHARS else value[: VALUE_CHARS - 1] + "…"


def amount(value: Decimal, unit: Unit) -> str:
    """Число и слово единицы через неразрывный пробел; у единицы без слова — одно число."""
    word = UNIT_WORDS[unit]
    return f"{number(value)}{NBSP}{word}" if word else number(value)


def shown(value: Decimal, *bounds: Decimal) -> Decimal:
    """Число вывода и детали — с наименьшей точностью от трёх знаков дроби, при которой оно по ту
    же сторону каждой границы, что и точное: до трёх знаков — как есть; 6 291 457 байт при норме
    6 МБ — 6,000001, а не 6,00000095367431640625 и не 6. Не нашлось до 20 знаков — точное."""
    sides = [_side(value, bound) for bound in bounds]
    for places in range(PLACES, LAST_PLACES + 1):
        near = value.quantize(Decimal(1).scaleb(-places), context=_EXACT)
        if [_side(near, bound) for bound in bounds] == sides:
            return near
    return value


def _side(one: Decimal, other: Decimal) -> int:
    return (one > other) - (one < other)
