"""Итог проверки по области: доля ошибок против доли строки и ключевая страница (Ч5.1).

Знаменатель — страницы с «ОК», «Внимание» или «Ошибкой»; «Нет данных» в долю не входит и
считается отдельно. Доля — точной арифметикой: «ошибок × 100 против доли ×
страниц», без деления и округления: у границы округление свело бы «выше» к «равно» (A731).
Произведение — в `Fraction`: `Decimal` округлил бы его до 28 знаков контекста (проба 3 шага 0).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Final

from ai_geo_audit.checks.verdict import (
    WORDS,
    Basis,
    CheckRefusedError,
    Finding,
    PageVerdict,
    Status,
    Tally,
    clean,
)
from ai_geo_audit.reference.models import Scope

AREA: Final = "итог по страницам — для областей pages, sample, priority"
NO_PAGES: Final = "страниц для проверки нет"


def tally(pages: Iterable[PageVerdict]) -> Tally:
    """Счёт страниц по статусам."""
    counts = Counter(page.finding.status for page in pages)
    return Tally(
        counts[Status.OK], counts[Status.ATTENTION], counts[Status.ERROR], counts[Status.NO_DATA]
    )


def site_verdict(
    scope: Scope,
    share_percent: Decimal | None,
    pages: Sequence[PageVerdict],
    *,
    priority: Collection[str],
    main: str = "/",
) -> tuple[Finding, Tally]:
    """Итог по области и счёт страниц: ключевая страница, доля, «Внимание», «ОК» (A731–A734).

    «Все страницы» — «Ошибка» на приоритетной странице или доля ошибок выше доли строки; «выборка»
    и «приоритетные страницы» — на главной, если она в области, или доля не ниже доли строки.
    Путь ключевой страницы в детали — по правилу детали: путь длиннее предела детали.
    """
    if scope is Scope.SITE or share_percent is None:
        raise CheckRefusedError(AREA)
    counts = tally(pages)
    if not counts.judged:
        return _no_data(pages), counts
    keys = set(priority) if scope is Scope.PAGES else {main}
    for page in pages:
        if page.page in keys and page.finding.status is Status.ERROR:
            return Finding(Status.ERROR, Basis.KEY_PAGE, detail=clean(page.page)), counts
    errors, limit = counts.error * 100, Fraction(share_percent) * counts.judged
    above = errors > limit if scope is Scope.PAGES else errors >= limit
    if above:
        status = Status.ERROR
    elif counts.error or counts.attention:
        status = Status.ATTENTION
    else:
        status = Status.OK
    return Finding(status, Basis.SHARE, threshold=share_percent), counts


def _no_data(pages: Sequence[PageVerdict]) -> Finding:
    """Все страницы — «Нет данных»: общий вид; при разных — `failed`, если он есть, иначе
    `not_collected`, счёт по видам — в детали (A734); страниц нет — «страниц для проверки нет»."""
    if not pages:
        return Finding(Status.NO_DATA, Basis.NOT_COLLECTED, detail=NO_PAGES)
    kinds = Counter(page.finding.basis for page in pages)
    if len(kinds) == 1:
        return Finding(Status.NO_DATA, next(iter(kinds)))
    basis = Basis.FAILED if Basis.FAILED in kinds else Basis.NOT_COLLECTED
    detail = "; ".join(f"{WORDS[kind]} — {kinds[kind]}" for kind in Basis if kind in kinds)
    return Finding(Status.NO_DATA, basis, detail=detail)


# проба: файл в диффе, не сливать
