"""Слова правил техники (Ч5.4, п. 2), без номера примера: деталь из частей — разделитель, предел
частей и «и ещё N», `clean` Ч5.1; значение со страницы — до 80 знаков; число и единица; показ
числа — наименьшая точность от трёх знаков, что не меняет сторону ни одной границы, половина —
вверх. Знаки вне ASCII — кодами (L128)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from ai_geo_audit.checks.rules_tech.words import amount, cut, detail, shown
from ai_geo_audit.reference.models import Unit

NB = chr(0xA0)


def test_detail_joins_parts() -> None:
    assert detail(["a", "b", "c"]) == "a; b; c"


@pytest.mark.parametrize(("count", "tail"), [(20, "p19"), (21, "и ещё 1"), (25, "и ещё 5")])
def test_detail_keeps_twenty_parts(count: int, tail: str) -> None:
    """Частей — до 20, прочие — числом."""
    text = detail([f"p{n}" for n in range(count)])
    assert text is not None
    assert text.split("; ")[-1] == tail
    assert len(text.split("; ")) == min(count, 21)


def test_detail_goes_through_clean() -> None:
    """Итог — через `clean` Ч5.1: без NUL, до 1000 знаков, пустой — нет."""
    assert detail(["a" + chr(0) + "b"]) == "ab"
    long = detail(["x" * 600, "y" * 600])
    assert long is not None
    assert (len(long), long[-1]) == (1000, "…")
    assert detail([]) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [("x" * 80, "x" * 80), ("x" * 81, "x" * 79 + "…"), ("", "")],
)
def test_cut_page_value(value: str, expected: str) -> None:
    """Значение со страницы — до 80 знаков; длиннее — 79 и «…»."""
    assert cut(value) == expected


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (Decimal("3.2"), Unit.SECONDS, f"3,2{NB}с"),
        (Decimal("0.07"), Unit.NUMBER, "0,07"),
        (Decimal("12500"), Unit.MILLISECONDS, f"12{NB}500{NB}мс"),
    ],
)
def test_amount(value: Decimal, unit: Unit, expected: str) -> None:
    """Число — `number` Ч5.1, единица — через U+00A0; без слова единицы — одно число."""
    assert amount(value, unit) == expected


@pytest.mark.parametrize(
    ("value", "bounds", "expected"),
    [
        ("3.2", ("3.3",), "3.2"),
        ("6.00000095367431640625", ("6", "9"), "6.000001"),
        ("8.99999904632568359375", ("6", "9"), "8.999999"),
        ("3.3000000", ("3.3",), "3.3"),
        ("2.0625", (), "2.063"),
        ("1.0005", ("1.001",), "1.0005"),
        ("1.2344", ("1.2345",), "1.234"),
        ("1.0006", ("1.0007",), "1.0006"),
        ("1.0014", ("1.0012",), "1.0014"),
    ],
)
def test_shown_least_precision_same_side(
    value: str, bounds: tuple[str, ...], expected: str
) -> None:
    """Наименьшая точность от трёх знаков, при которой число по ту же сторону каждой границы;
    на границе — на ней; половина — вверх. Округление, что перескочило бы границу, не годится."""
    assert shown(Decimal(value), *(Decimal(bound) for bound in bounds)) == Decimal(expected)


def test_shown_exact_when_twenty_places_do_not_keep_side() -> None:
    """Ни одна точность до 20 знаков не сохраняет сторону — точное число."""
    value = Decimal("1." + "0" * 24 + "1")
    assert shown(value, Decimal(1)) is value


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1." + "0" * 19 + "141", "1." + "0" * 19 + "1"),
        ("1." + "0" * 20 + "41", "1." + "0" * 20 + "41"),
    ],
)
def test_shown_last_place_is_twentieth(value: str, expected: str) -> None:
    """Довод предела подбора: сторону держит лишь 20-й знак — он; лишь 21-й — точное число."""
    assert shown(Decimal(value), Decimal(1)) == Decimal(expected)
