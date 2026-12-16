"""Сверка «правило — область строки» (A763): `reconcile` над строками образца и реестром со
смещёнными правилами. Без базы. Тексты строк сверки — литералами спеки (L36)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from checks_sample import check_row

from ai_geo_audit.checks.rules import Level, Rule, reconcile
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.reference.models import Scope


def judge(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    return Finding(Status.OK, Basis.FINDING)


def test_a763_a_rule_off_the_area_of_its_row_is_named() -> None:
    """A763: реестр Т' — правило сайта для `93` (приоритетные страницы), правило с отметкой для
    `94` (все страницы), правило страницы для `91` (сайт); правило страницы для `92` — по области.
    Строки сверки — у `91`, `93` и `94`; у `92` такой строки нет."""
    rows = [check_row("91"), check_row("92"), check_row("93"), check_row("94", scope=Scope.PAGES)]
    rules = {
        "91": Rule("91", Level.PAGE, judge),
        "92": Rule("92", Level.PAGE, judge, ("max_seconds",)),
        "93": Rule("93", Level.SITE, judge),
        "94": Rule("94", Level.PAGE, judge, mark="sc_sitemap_submitted"),
    }
    assert reconcile(rows, rules) == [
        "правило не по области строки: 91",
        "правило не по области строки: 93",
        "правило не по области строки: 94",
    ]


def test_rules_by_the_area_of_their_rows_give_no_line() -> None:
    """Сверх примеров: правило сайта и правило с отметкой у строки «сайт», правило страницы у
    каждой области страниц — строк сверки нет."""
    rows = [
        check_row("91"),
        check_row("99"),
        *(check_row("93", scope=scope) for scope in (Scope.PAGES, Scope.SAMPLE, Scope.PRIORITY)),
    ]
    rules = {
        "91": Rule("91", Level.SITE, judge),
        "99": Rule("99", Level.SITE, judge, mark="sc_sitemap_submitted"),
        "93": Rule("93", Level.PAGE, judge),
    }
    assert reconcile(rows, rules) == []
