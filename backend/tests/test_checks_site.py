"""Итог по области (A731–A733, A734 без `91`): доля ошибок против доли строки — точной арифметикой,
ключевая страница, «Внимание» и «ОК»; «Нет данных» — вне знаменателя; все страницы «Нет данных» —
общий вид или старший, счёт по видам — в детали; область «сайт» — отказ. Сверх примеров спеки —
доля с длинной дробью по обе стороны границы (проба 3 шага 0: `Decimal` с точностью контекста по
умолчанию округлял произведение «доля × страниц»); у «приоритетных» — доля ровно на доле строки.
Доли строк — условного образца справочника, число приоритетных страниц — своё условное."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from decimal import Decimal

import pytest
from checks_sample import scope, share
from hang_guard import WATCH, no_hang
from reference_sample import SHARE_CHANGED, SHARE_PAGES, SHARE_PRIORITY

from ai_geo_audit.checks.site import site_verdict
from ai_geo_audit.checks.verdict import (
    Basis,
    CheckRefusedError,
    Finding,
    PageVerdict,
    Status,
    Tally,
)
from ai_geo_audit.reference.models import Scope

#: Приоритетные страницы аудита у `92` — условные четыре.
PRIORITY = tuple(f"/p{n}" for n in range(1, 5))
OK = Finding(Status.OK, Basis.FINDING)
ATTENTION = Finding(Status.ATTENTION, Basis.MEASURE, Decimal("7.1"), Decimal(7))
ERROR = Finding(Status.ERROR, Basis.FINDING)


def gap(basis: Basis) -> Finding:
    """«Нет данных» с причиной."""
    return Finding(Status.NO_DATA, basis)


def area(
    count: int,
    *,
    errors: Iterable[int] = (),
    attention: Iterable[int] = (),
    absent: Iterable[int] = (),
    main: Finding | None = None,
) -> list[PageVerdict]:
    """Страницы `/p1`…`/pN`: ошибки, «Внимание» и не собранные — по номерам, прочие — «ОК»; с
    `main` первой идёт главная `/` с этим выводом."""
    marks = {n: gap(Basis.NOT_COLLECTED) for n in absent}
    marks |= dict.fromkeys(attention, ATTENTION) | dict.fromkeys(errors, ERROR)
    pages = [PageVerdict(f"/p{n}", marks.get(n, OK)) for n in range(1, count + 1)]
    return pages if main is None else [PageVerdict("/", main), *pages]


def judge(
    code: str,
    pages: list[PageVerdict],
    *,
    priority: Collection[str] = PRIORITY,
    share_percent: Decimal | None = None,
) -> tuple[Finding, Tally]:
    """Итог по строке Ф5: область и доля — из строки, доля — подменой."""
    row_share = share(code) if share_percent is None else share_percent
    return site_verdict(scope(code), row_share, pages, priority=priority)


def own(pages: list[PageVerdict]) -> list[str]:
    """Приоритетные страницы аудита у области «приоритетные» — сами страницы области."""
    return [page.page for page in pages]


@pytest.mark.parametrize(
    ("errors", "attention", "status", "counts"),
    [
        (range(5, 42), (), Status.ATTENTION, Tally(63, 0, 37, 0)),
        (range(5, 43), (), Status.ERROR, Tally(62, 0, 38, 0)),
        ((), (4, 5, 6), Status.ATTENTION, Tally(97, 3, 0, 0)),
        ((), (), Status.OK, Tally(100, 0, 0, 0)),
    ],
)
def test_a731_share_of_errors_against_row_share(
    errors: Iterable[int], attention: Iterable[int], status: Status, counts: Tally
) -> None:
    """A731: `92`, 100 страниц, приоритетные `/p1`–`/p4`: ошибки на `/p5`–`/p41` — ровно доля
    строки, «Внимание»; на `/p5`–`/p42` — «Ошибка»; ошибок нет, «Внимание» у трёх — «Внимание»;
    всё «ОК» — «ОК». Основание — доля страниц, порог — доля строки."""
    found, tally = judge("92", area(100, errors=errors, attention=attention))
    assert (found.status, found.basis, found.threshold, tally) == (
        status,
        Basis.SHARE,
        SHARE_PAGES,
        counts,
    )


def test_a731_error_on_priority_page_is_key() -> None:
    """A731: одна ошибка — на приоритетной `/p1`: «Ошибка», ключевая страница, деталь `/p1`."""
    found, tally = judge("92", area(100, errors=[1]))
    assert (found.status, found.basis, found.detail) == (Status.ERROR, Basis.KEY_PAGE, "/p1")
    assert tally == Tally(99, 0, 1, 0)


def test_a731_pages_without_data_out_of_denominator() -> None:
    """A731: `/p51`–`/p100` не собраны, ошибки на `/p5`–`/p23` — 19 из 50 (38 %): «Ошибка»,
    31/0/19/50."""
    found, tally = judge("92", area(100, errors=range(5, 24), absent=range(51, 101)))
    assert (found.status, found.basis, tally) == (Status.ERROR, Basis.SHARE, Tally(31, 0, 19, 50))


@pytest.mark.parametrize(("errors", "status"), [(4441, Status.ERROR), (4440, Status.ATTENTION)])
def test_a731_big_audit(errors: int, status: Status) -> None:
    """A731: 12 000 страниц, ошибки не на приоритетных: 4441 — «Ошибка» (37,01 %), 4440 —
    «Внимание» (ровно доля строки)."""
    found, _ = judge("92", area(12_000, errors=range(5, 5 + errors)))
    assert (found.status, found.basis) == (status, Basis.SHARE)


def test_a731_own_row_share() -> None:
    """A731: доля строки своя — 44, ошибок 43 из 100 — «Внимание»."""
    found, _ = judge("92", area(100, errors=range(5, 48)), share_percent=SHARE_CHANGED)
    assert (found.status, found.basis, found.threshold) == (
        Status.ATTENTION,
        Basis.SHARE,
        SHARE_CHANGED,
    )


@pytest.mark.parametrize(
    ("errors", "status"),
    [(range(1, 14), Status.ERROR), (range(1, 13), Status.ATTENTION), ((), Status.OK)],
)
def test_a732_sample_share(errors: Iterable[int], status: Status) -> None:
    """A732: `92.1`, 25 страниц с `/`: 13 ошибок не на главной — 52 %, «и более» — «Ошибка»; 12 —
    «Внимание»; ни одной — «ОК». Ошибки — на приоритетных страницах аудита: у выборки ключевая —
    только главная."""
    found, _ = judge("92.1", area(24, errors=errors, main=OK))
    assert (found.status, found.basis) == (status, Basis.SHARE)


def test_a732_error_on_main_page_is_key() -> None:
    """A732: `92.1`, одна ошибка — на `/`: «Ошибка», ключевая страница, деталь `/`."""
    found, _ = judge("92.1", area(24, main=ERROR))
    assert (found.status, found.basis, found.detail) == (Status.ERROR, Basis.KEY_PAGE, "/")


@pytest.mark.parametrize(("errors", "status"), [(8, Status.ERROR), (7, Status.ATTENTION)])
def test_a733_priority_pages_share(errors: int, status: Status) -> None:
    """A733: `93`, 12 приоритетных страниц: 8 ошибок — 66,7 %, «Ошибка»; 7 — 58,3 %, «Внимание»."""
    pages = area(12, errors=range(1, errors + 1))
    found, _ = judge("93", pages, priority=own(pages))
    assert (found.status, found.basis) == (status, Basis.SHARE)


def test_a733_main_page_in_area_is_key() -> None:
    """A733: `/` в области, ошибка на нём — «Ошибка», ключевая страница, деталь `/`."""
    pages = area(11, main=ERROR)
    found, _ = judge("93", pages, priority=own(pages))
    assert (found.status, found.basis, found.detail) == (Status.ERROR, Basis.KEY_PAGE, "/")


def test_a733_main_page_out_of_area() -> None:
    """A733: `/` вне области, одна ошибка — «Внимание»: ключевая у «приоритетных» — главная, а не
    любая приоритетная."""
    pages = area(12, errors=[1])
    found, _ = judge("93", pages, priority=own(pages))
    assert (found.status, found.basis) == (Status.ATTENTION, Basis.SHARE)


def test_priority_share_at_the_row_share() -> None:
    """Сверх примеров: `93`, 100 приоритетных страниц, ошибок не на главной — ровно на доле строки:
    у «приоритетных» «не ниже доли» — «Ошибка», а не «Внимание»."""
    pages = area(100, errors=range(1, 1 + int(SHARE_PRIORITY)))
    found, _ = judge("93", pages, priority=own(pages))
    assert (found.status, found.basis) == (Status.ERROR, Basis.SHARE)


def test_a734_no_pages() -> None:
    """A734: `92`, страниц нет — «Нет данных», не собраны, «страниц для проверки нет», 0/0/0/0."""
    found, tally = judge("92", [])
    assert (found.status, found.basis, found.detail, tally) == (
        Status.NO_DATA,
        Basis.NOT_COLLECTED,
        "страниц для проверки нет",
        Tally(0, 0, 0, 0),
    )


@pytest.mark.parametrize(
    ("kinds", "basis", "detail"),
    [
        (
            (Basis.EMPTY, Basis.NOT_COLLECTED, Basis.NOT_COLLECTED),
            Basis.NOT_COLLECTED,
            "данные не собраны — 2; у источника нет данных — 1",
        ),
        (
            (Basis.EMPTY, Basis.FAILED, Basis.NOT_COLLECTED),
            Basis.FAILED,
            "данные не собраны — 1; у источника нет данных — 1; сбой проверки — 1",
        ),
        ((Basis.EMPTY, Basis.EMPTY, Basis.EMPTY), Basis.EMPTY, None),
    ],
)
def test_a734_all_pages_without_data(
    kinds: tuple[Basis, ...], basis: Basis, detail: str | None
) -> None:
    """A734: `92`, три страницы «Нет данных»: первая `empty`, две не собраны — `not_collected`;
    `empty`, `failed`, не собрана — `failed`; все `empty` — `empty`. При разных видах — счёт по
    видам в детали; `empty` — первой страницей, иначе вид первой страницы прошёл бы за старший."""
    pages = [PageVerdict(f"/p{n}", gap(kind)) for n, kind in enumerate(kinds, 1)]
    found, tally = judge("92", pages)
    assert (found.status, found.basis, found.detail, tally) == (
        Status.NO_DATA,
        basis,
        detail,
        Tally(0, 0, 0, 3),
    )


def test_a734_site_scope_refused() -> None:
    """A734: `site_verdict` с областью «сайт» — отказ словами."""
    with pytest.raises(CheckRefusedError) as refused:
        site_verdict(scope("91"), share("91"), area(3), priority=())
    assert str(refused.value) == "итог по страницам — для областей pages, sample, priority"


@pytest.mark.parametrize(
    ("row_share", "status"),
    [
        (Decimal("33." + "3" * 30), Status.ERROR),
        (Decimal("33." + "3" * 29 + "4"), Status.ATTENTION),
    ],
)
def test_long_share_at_the_boundary(row_share: Decimal, status: Status) -> None:
    """Сверх примеров (проба 3 шага 0): доля строки с длинной дробью, ошибка на 1 из 3 — 33,(3) %:
    выше доли 33,3…3 — «Ошибка», ниже доли 33,3…34 — «Внимание». `Decimal` с точностью контекста
    по умолчанию округлял «доля × страниц» до 100 и давал «Внимание» в обоих."""
    with no_hang(WATCH):
        found, _ = site_verdict(Scope.PAGES, row_share, area(3, errors=[3]), priority=())
    assert (found.status, found.basis) == (status, Basis.SHARE)
