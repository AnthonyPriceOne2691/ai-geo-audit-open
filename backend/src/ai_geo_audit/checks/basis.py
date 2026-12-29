"""Тексты основания: одна функция для XLS, экрана и журнала (Ч5.1).

Число у порога — с той точностью, при которой оно лежит по ту же сторону порога, что и вывод:
2,6501 с при пороге 2,65 с — не «2,65 с». Дробь — запятой; разряды (от пяти знаков), число и
единица — через неразрывный пробел. Без `normalize()`: она округляет до знаков контекста (L201).
Доля ошибок у доли строки — `Fraction` и запись числа строкой: умножение и `scaleb` округлили бы
длинную долю до 28 знаков, и подбор точности не кончился бы (проба 3 шага 0).
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from typing import Final

from ai_geo_audit.checks.verdict import DECISIVE, WORDS, Basis, Finding, Status, Tally
from ai_geo_audit.reference.models import UNIT_WORDS, Unit

#: Неразрывный пробел U+00A0: между разрядами, числом и единицей.
NBSP: Final = chr(0xA0)


def describe(finding: Finding, *, unit: Unit | None = None, tally: Tally | None = None) -> str:
    """Основание словами: замер, доля страниц, ключевая страница, найденное или причина (A736);
    единица замера — вывода, если она у него есть, иначе `unit` строки (пара П6 спеки Ч5.4)."""
    if finding.basis is Basis.MEASURE:
        return _measure(finding, unit if finding.unit is None else finding.unit)
    if finding.basis is Basis.SHARE and tally is not None and finding.threshold is not None:
        return _share(tally, finding.threshold)
    if finding.basis is Basis.KEY_PAGE:
        return f"ошибка на ключевой странице {finding.detail}"
    if finding.basis not in DECISIVE or not finding.detail:
        return WORDS[finding.basis]
    return finding.detail


def number(value: Decimal | int) -> str:
    """Число отчёта: без экспоненты и округления, дробь — запятой, разряды от пяти знаков; ноль
    любой записи («-0», «0E-7») — «0»."""
    text = format(Decimal(value) if value else Decimal(0), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    sign = "-" if text.startswith("-") else ""
    whole, _, fraction = text.removeprefix("-").partition(".")
    if len(whole) > 4:
        whole = f"{int(whole):,}".replace(",", NBSP)
    return f"{sign}{whole},{fraction}" if fraction else f"{sign}{whole}"


def _measure(finding: Finding, unit: Unit | None) -> str:
    label = "порог «Внимание»" if finding.status is Status.ATTENTION else "порог"
    return f"{_amount(finding.value, unit)}; {label} — {_amount(finding.threshold, unit)}"


_UNIT_FORMS: Final = {
    Unit.CHARS: ("знак", "знака"),
    Unit.CLICKS: ("клик", "клика"),
}


def _unit_word(value: Decimal | None, unit: Unit | None) -> str:
    """Форма единицы по модулю числа. У дроби — родительный единственного числа."""
    if unit is None:
        return ""
    word = UNIT_WORDS[unit]
    if value is None or unit not in _UNIT_FORMS:
        return word
    one, few = _UNIT_FORMS[unit]
    if value != value.to_integral_value():
        return few
    last = abs(int(value)) % 100
    if last in (11, 12, 13, 14):
        return word
    if last % 10 == 1:
        return one
    return few if last % 10 in (2, 3, 4) else word


def _amount(value: Decimal | None, unit: Unit | None) -> str:
    text = "—" if value is None else number(value)
    word = _unit_word(value, unit)
    return f"{text}{NBSP}{word}" if word else text


def _share(tally: Tally, share: Decimal) -> str:
    judged = tally.judged
    if tally.error:
        percent = _percent(tally.error, judged, share)
        parts = [
            f"ошибка на {number(tally.error)} из {_pages(judged)} ({percent}{NBSP}%)",
            f"доля — {number(share)}{NBSP}%",
        ]
    else:
        parts = ["ошибок нет"]
        if tally.attention:
            parts.append(f"«Внимание» — {number(tally.attention)} из {_pages(judged)}")
    if tally.no_data:
        parts.append(f"«Нет данных» — {number(tally.no_data)}")
    return "; ".join(parts)


def _pages(count: int) -> str:
    """«N страниц»: «страницы» — если N оканчивается на 1, но не на 11 (A736)."""
    word = "страницы" if count % 10 == 1 and count % 100 != 11 else "страниц"
    return f"{number(count)}{NBSP}{word}"


def _percent(errors: int, pages: int, share: Decimal) -> str:
    """Доля ошибок с наименьшей точностью, при которой она по ту же сторону доли строки, что и
    точная; половина — вверх. Шагов — не больше знаков доли после точки и разрядов `pages`: на
    последнем ошибка округления меньше расстояния от точной доли до доли строки, и цикл кончается
    не позже него."""
    limit = Fraction(share)
    side = _side(Fraction(errors * 100, pages), limit)
    last = max(0, -int(share.as_tuple().exponent)) + len(str(pages))
    for places in range(last + 1):
        shown = Decimal(f"{(errors * 200 * 10**places + pages) // (pages * 2)}E-{places}")
        if _side(Fraction(shown), limit) == side:
            break
    return number(shown)


def _side(one: Fraction, other: Fraction) -> int:
    return (one > other) - (one < other)
