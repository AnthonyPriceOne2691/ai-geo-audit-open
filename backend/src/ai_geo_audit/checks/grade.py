"""Вывод страницы по порогу: «Ошибка» за границей ошибки, «Внимание» — между границами (Ч5.1).

Граница — значение и признак «значение границы — уже плохо»: у порога «больше N с» граница
хорошая, у порога «от N МБ» — плохая; есть и пороги, где хуже меньшее (A730).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from ai_geo_audit.checks.verdict import CheckRefusedError, Status, finite

ZONE: Final = "зона «Внимание» — по лучшую сторону порога ошибки"


class Worse(StrEnum):
    HIGHER = "higher"
    LOWER = "lower"


@dataclass(frozen=True, slots=True)
class Bound:
    """Граница: значение и признак «значение границы — уже плохо»."""

    value: Decimal
    inclusive: bool = False


def grade(
    value: object, *, error: Bound, attention: Bound | None = None, worse: Worse = Worse.HIGHER
) -> Status:
    """Статус значения: за границей ошибки — «Ошибка», за границей «Внимания» — «Внимание»."""
    number = finite(value)
    limit = finite(error.value)
    if attention is not None and not _better(finite(attention.value), limit, worse):
        raise CheckRefusedError(ZONE)
    if _past(number, error, worse):
        return Status.ERROR
    if attention is not None and _past(number, attention, worse):
        return Status.ATTENTION
    return Status.OK


def _past(number: Decimal, bound: Bound, worse: Worse) -> bool:
    if number == bound.value:
        return bound.inclusive
    return (number > bound.value) == (worse is Worse.HIGHER)


def _better(one: Decimal, other: Decimal, worse: Worse) -> bool:
    return one != other and (one < other) == (worse is Worse.HIGHER)
