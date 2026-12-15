"""Вывод страницы по порогу (A730): граница с признаком «значение границы — уже плохо», зона
«Внимание», «меньше — хуже»; значение — конечное число, зона — по лучшую сторону порога ошибки.
Сверх примеров — зона при «меньше — хуже»: на самой границе ошибки и годная, между границами.
Граница — порог `SECONDS` условного образца справочника, пороги зоны — свои условные."""

from __future__ import annotations

from decimal import Decimal

import pytest
from reference_sample import SECONDS

from ai_geo_audit.checks.grade import Bound, Worse, grade
from ai_geo_audit.checks.verdict import CheckRefusedError, Status

OK, ATTENTION, ERROR = Status.OK, Status.ATTENTION, Status.ERROR
#: Порог с нулём в конце записи: то же число, другая запись.
SECONDS_ZERO = Decimal(f"{SECONDS}0")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (SECONDS, OK),
        (SECONDS + Decimal("0.0001"), ERROR),
        (SECONDS - Decimal("0.01"), OK),
        (SECONDS_ZERO, OK),
    ],
)
def test_a730_error_above_bound(value: Decimal, expected: Status) -> None:
    """A730: ошибка «больше порога» — сама граница и её запись с нулём в конце — «ОК», на
    десятитысячную выше — «Ошибка»."""
    assert grade(value, error=Bound(SECONDS)) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (7, OK),
        (Decimal("7.01"), ATTENTION),
        (Decimal("8.99"), ATTENTION),
        (9, ERROR),
        (11, ERROR),
    ],
)
def test_a730_attention_zone_and_inclusive_error(value: Decimal | int, expected: Status) -> None:
    """A730: зона «больше 7» и ошибка «от 9»: 7 — «ОК», между — «Внимание», 9 и выше — «Ошибка»."""
    status = grade(value, error=Bound(Decimal(9), inclusive=True), attention=Bound(Decimal(7)))
    assert status is expected


@pytest.mark.parametrize(("value", "expected"), [(80, OK), (Decimal("79.9"), ERROR)])
def test_a730_lower_is_worse(value: Decimal | int, expected: Status) -> None:
    """A730: `LOWER`, ошибка «меньше 80»: 80 — «ОК», 79,9 — «Ошибка»."""
    assert grade(value, error=Bound(Decimal(80)), worse=Worse.LOWER) is expected


@pytest.mark.parametrize("value", [Decimal("NaN"), Decimal("Infinity"), True, "3.3"])
def test_a730_value_is_a_finite_number(value: object) -> None:
    """A730: `NaN`, `Infinity`, `True` и строка `"3.3"` — отказ словами."""
    with pytest.raises(CheckRefusedError) as refused:
        grade(value, error=Bound(SECONDS))
    assert str(refused.value) == "значение — конечное число"


def test_a730_attention_zone_on_the_better_side() -> None:
    """A730: зона 18 при ошибке 9 («больше — хуже») — отказ: зона не по лучшую сторону ошибки."""
    with pytest.raises(CheckRefusedError) as refused:
        grade(Decimal(4), error=Bound(Decimal(9)), attention=Bound(Decimal(18)))
    assert str(refused.value) == "зона «Внимание» — по лучшую сторону порога ошибки"


def test_lower_zone_on_the_error_bound() -> None:
    """Сверх примеров: `LOWER`, зона «Внимание» на самой границе ошибки 80 — отказ: при «меньше —
    хуже» равная граница не по лучшую сторону."""
    bound = Bound(Decimal(80))
    with pytest.raises(CheckRefusedError) as refused:
        grade(Decimal(86), error=bound, attention=bound, worse=Worse.LOWER)
    assert str(refused.value) == "зона «Внимание» — по лучшую сторону порога ошибки"


@pytest.mark.parametrize(("value", "expected"), [(5000, OK), (3000, ATTENTION), (86, ERROR)])
def test_lower_zone_between_the_bounds(value: int, expected: Status) -> None:
    """Сверх примеров: `LOWER`, ошибка «меньше 2048», зона «меньше 4096» — годная зона: 5000 —
    «ОК», 3000 — «Внимание», 86 — «Ошибка»."""
    status = grade(
        value, error=Bound(Decimal(2048)), attention=Bound(Decimal(4096)), worse=Worse.LOWER
    )
    assert status is expected
