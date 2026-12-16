"""Мета-теги, код 13 (A1472–A1474): правило боевого реестра над фактами страницы A1472 с
правками. Причины — литералами спеки, по порядку п. 4, через «; »."""

from __future__ import annotations

from typing import Any

import pytest
from content_sample import DROP, judged, page

from ai_geo_audit.checks.verdict import Basis, Finding, Status

OK = Finding(Status.OK, Basis.FINDING)


def meta(**changes: Any) -> Finding:
    return judged("13", page(**changes))


def error(*reasons: str) -> Finding:
    return Finding(Status.ERROR, Basis.FINDING, detail="; ".join(reasons))


def test_a1472_clean_page_is_ok() -> None:
    """A1472: title «Раз», description «Про раз», h1 «Заголовок», `same_*` — 0 — «ОК»,
    `finding`."""
    assert meta() == OK


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"titles": DROP}, "нет title"),
        ({"titles": ["  "]}, "нет title"),
        ({"titles": ["А", "Б"]}, "несколько title"),
        ({"same_title": 2}, "title у других страниц: 2"),
        ({"descriptions": DROP}, "нет description"),
        ({"descriptions": ["  "]}, "нет description"),
        ({"descriptions": ["А", "Б"]}, "несколько description"),
        ({"same_description": 2}, "description у других страниц: 2"),
        ({"headings": [[2, "Раздел"]]}, "нет h1"),
        ({"headings": [[1, ""]]}, "нет h1"),
        ({"headings": [[1, "А"], [1, "Б"]]}, "несколько h1"),
        ({"same_h1": 1}, "h1 у других страниц: 1"),
    ],
    ids=[
        "title_absent",
        "title_blank",
        "title_many",
        "title_repeated",
        "description_absent",
        "description_blank",
        "description_many",
        "description_repeated",
        "h1_absent",
        "h1_empty",
        "h1_many",
        "h1_repeated",
    ],
)
def test_a1473_each_tag_missing_empty_many_repeated(changes: dict[str, Any], reason: str) -> None:
    """A1473: страница A1472 с одной правкой — «Ошибка», `finding`, причина правки."""
    assert meta(**changes) == error(reason)


def test_a1474_pairs_and_order_of_reasons() -> None:
    """A1474: title « Раз  Два» и h1 «раз два» — «title совпадает с h1» (сведение: пробелы и
    регистр); title «Раз», description «РАЗ» — «description повторяет title»; всё сразу — одна
    «Ошибка», причины в порядке п. 4; title «  » и h1 «» — «нет title; нет h1», без «совпадает»."""
    assert meta(titles=[" Раз  Два"], headings=[[1, "раз два"]]) == error("title совпадает с h1")
    assert meta(descriptions=["РАЗ"]) == error("description повторяет title")
    every = meta(descriptions=DROP, headings=[[1, "Раз"], [1, "Другой"]])
    assert every == error("нет description", "несколько h1", "title совпадает с h1")
    assert meta(titles=["  "], headings=[[1, ""]]) == error("нет title", "нет h1")
