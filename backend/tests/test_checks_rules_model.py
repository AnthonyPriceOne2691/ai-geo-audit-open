"""Строка «правила + модель» с правилом в реестре (A1470, A1483): правило зовётся, как у строки
«правила»; «Ошибка» и «Внимание» правила — итог проверки, `finding`, основание правила словами;
«ОК» — «Нет данных», `model_part`; сбой правила — `failed`. Оценка до Части 6 — по `scored`.
Тексты — литералами спеки; пробел перед «%» и между числом и словом — неразрывный."""

from __future__ import annotations

import logging
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from checks_sample import Facts, Limits, StubSupplier, check_row, registry
from content_sample import DROP, page

from ai_geo_audit.checks.basis import NBSP, describe
from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.rules import Level, Rule
from ai_geo_audit.checks.score import Score, ScoreRule, score, scored
from ai_geo_audit.checks.verdict import (
    DETAIL_LIMIT,
    Basis,
    Finding,
    PageVerdict,
    Status,
    Tally,
    Verdict,
)
from ai_geo_audit.reference.models import Importance, Method

PAGES = ("/a", "/b", "/c")
MODEL_PART = Finding(Status.NO_DATA, Basis.MODEL_PART)
FAILED = Finding(Status.NO_DATA, Basis.FAILED)
ERROR = Finding(Status.ERROR, Basis.FINDING)
#: Строка A1470: «правила + модель», «приоритетные», доля 25; главной среди страниц нет.
ROW = check_row("96", scope="priority", share_percent=Decimal("25"))
SITE_ROW = check_row("96", scope="site", share_percent=None)
WEIGHTS = {Importance.CRITICAL: 3, Importance.IMPORTANT: 2, Importance.LOW: 1}


def _said(facts: Facts, limits: Limits) -> Finding:
    """Правило теста: факт `said` — вывод страницы или сайта; факт `fail` — бросить его."""
    if "fail" in facts:
        raise facts["fail"]
    found = facts["said"]
    assert isinstance(found, Finding)
    return found


def run(row: CheckRow, facts: StubSupplier, *, rule: bool = True) -> tuple[Verdict, int]:
    """`evaluate` с реестром Т, где у `96` — правило `_said` того же уровня, что строка; число
    вызовов правила."""
    rules, calls = registry()
    level = Level.SITE if row.scope == "site" else Level.PAGE

    def counted(facts: Facts, limits: Limits) -> Finding:
        calls["96"] += 1
        return _said(facts, limits)

    rules["96"] = Rule("96", level, counted)
    if not rule:
        del rules["96"]
    return evaluate(row, rules=rules, facts=facts, marks={}), calls["96"]


def pages(*said: Finding | Exception) -> StubSupplier:
    """Страницы `/a`, `/b`, `/c` с выводом правила или исключением."""
    stream = [
        (path, {"fail": item} if isinstance(item, Exception) else {"said": item})
        for path, item in zip(PAGES, said, strict=True)
    ]
    return StubSupplier(stream)


def shown(verdict: Verdict) -> list[Finding]:
    return [page.finding for page in verdict.pages]


OK = Finding(Status.OK, Basis.FINDING)


def test_a1470_rule_and_model(caplog: pytest.LogCaptureFixture) -> None:
    """A1470 (1)–(4), (8), (9): страницы правила — «Ошибка» на одной и «ОК» на двух; «ОК» на трёх;
    сбой на трёх; правила нет; сбой на одной; «Внимание» на одной."""
    one, called = run(ROW, pages(ERROR, OK, OK))
    detail = f"ошибка на 1 из 3{NBSP}страниц (33{NBSP}%); доля — 25{NBSP}%"
    assert one.finding == Finding(Status.ERROR, Basis.FINDING, detail=detail)
    assert describe(one.finding) == detail
    assert (one.tally, shown(one), called) == (
        Tally(0, 0, 1, 2),
        [ERROR, MODEL_PART, MODEL_PART],
        3,
    )

    calm, called = run(ROW, pages(OK, OK, OK))
    assert (calm.finding, calm.tally, shown(calm), called) == (
        MODEL_PART,
        Tally(0, 0, 0, 3),
        [MODEL_PART] * 3,
        3,
    )

    with caplog.at_level(logging.WARNING, logger="ai_geo_audit.checks"):
        broken, _ = run(ROW, pages(ValueError("x"), ValueError("x"), ValueError("x")))
    assert (broken.finding, shown(broken)) == (FAILED, [FAILED] * 3)
    lines = [(r.getMessage(), r.code, r.pages, r.failures) for r in caplog.records]
    assert lines == [("сбой правила проверки", "96", 3, {"ValueError": 3})]

    ruleless, called = run(ROW, pages(ERROR, OK, OK), rule=False)
    assert (ruleless, called) == (Verdict("96", MODEL_PART), 0)

    mixed, _ = run(ROW, pages(ValueError("x"), OK, OK))
    counts = "нет итога ИИ-части проверки — 2; сбой проверки — 1"
    assert mixed.finding == Finding(Status.NO_DATA, Basis.FAILED, detail=counts)
    assert shown(mixed) == [FAILED, MODEL_PART, MODEL_PART]

    attention = Finding(Status.ATTENTION, Basis.FINDING)
    warned, _ = run(ROW, pages(attention, OK, OK))
    words = f"ошибок нет; «Внимание» — 1 из 3{NBSP}страниц"
    assert (warned.finding, warned.tally) == (
        Finding(Status.ATTENTION, Basis.FINDING, detail=words),
        Tally(0, 1, 0, 2),
    )


def test_a1470_site_rule_coverage_and_method() -> None:
    """A1470 (5)–(7): строка области «сайт», правило сайта — «Ошибка» «нет X», затем «ОК» —
    `model_part`; охват «нет данных» — `no_source`, способ «модель» — `model`: правило не
    звалось."""
    missing = Finding(Status.ERROR, Basis.FINDING, detail="нет X")
    found, called = run(SITE_ROW, StubSupplier(site_facts={"said": missing}))
    assert (found.finding, found.tally, called) == (
        Finding(Status.ERROR, Basis.FINDING, detail="нет X"),
        None,
        1,
    )
    calm, _ = run(SITE_ROW, StubSupplier(site_facts={"said": OK}))
    assert calm.finding == MODEL_PART
    facts = StubSupplier(site_facts={"said": missing})
    no_source, idle = run(
        check_row("96", scope="site", share_percent=None, coverage="no_data"), facts
    )
    model, quiet = run(check_row("96", scope="site", share_percent=None, method="model"), facts)
    assert (no_source.finding.basis, idle, model.finding.basis, quiet) == (
        Basis.NO_SOURCE,
        0,
        Basis.MODEL,
        0,
    )


def test_a1483_engine_and_score() -> None:
    """A1483: строка 13 «правила + модель» (боевое правило мета-тегов), «приоритетные», доля 25, и
    строка 28 «правила» (правило теста «тупик»), «все страницы», доля 20, — те же три страницы; у
    `/b` нет title, `/c` — тупик. Затем `score` над `scored`: оценка по одной строке 28."""
    facts = StubSupplier([("/a", page()), ("/b", page(titles=DROP)), ("/c", page(dead_end=True))])

    def dead_end(seen: Facts, limits: Limits) -> Finding:
        return Finding(Status.ERROR if seen.get("dead_end") else Status.OK, Basis.FINDING)

    rules = {**RULES, "28": Rule("28", Level.PAGE, dead_end)}
    meta_row = replace(check_row("96", scope="priority", share_percent=Decimal("25")), code="13")
    links_row = replace(check_row("93", share_percent=Decimal("20")), code="28")
    meta = evaluate(meta_row, rules=rules, facts=facts, marks={})
    links = evaluate(links_row, rules=rules, facts=facts, marks={})
    detail = f"ошибка на 1 из 3{NBSP}страниц (33{NBSP}%); доля — 25{NBSP}%"
    assert meta.finding == Finding(Status.ERROR, Basis.FINDING, detail=detail)
    assert [(p.page, p.finding.status, p.finding.basis) for p in meta.pages] == [
        ("/a", Status.NO_DATA, Basis.MODEL_PART),
        ("/b", Status.ERROR, Basis.FINDING),
        ("/c", Status.NO_DATA, Basis.MODEL_PART),
    ]
    assert (links.finding.status, links.tally) == (Status.ERROR, Tally(2, 0, 1, 0))
    pairs = [
        (meta_row.importance, scored(meta_row.method, meta.finding.status)),
        (links_row.importance, scored(links_row.method, links.finding.status)),
    ]
    found = score(pairs, ScoreRule(WEIGHTS, Fraction(1, 2)))
    assert (found, found.words) == (Score(0, 1, 2), "проверено 1 из 2")


@pytest.mark.parametrize("method", list(Method))
@pytest.mark.parametrize("status", list(Status))
def test_scored_hides_only_rules_and_model(method: Method, status: Status) -> None:
    """Без номера: `scored` — у «правила + модель» «Нет данных» при любом статусе, у прочих
    способов — свой статус."""
    expected = Status.NO_DATA if method is Method.RULES_MODEL else status
    assert scored(method, status) is expected


def test_rule_finding_on_page_keeps_its_own_basis() -> None:
    """Без номера: страница с «Ошибкой» правила у «правила + модель» — вывод правила как есть,
    с его значением и порогом; итог — без значения и порога правила."""
    measured = Finding(Status.ERROR, Basis.MEASURE, Decimal(3), Decimal(2))
    verdict, _ = run(ROW, pages(measured, measured, OK))
    assert shown(verdict) == [measured, measured, MODEL_PART]
    assert (verdict.finding.value, verdict.finding.threshold) == (None, None)
    assert verdict.pages[0] == PageVerdict("/a", measured)


def test_measure_of_the_site_rule_keeps_the_unit_in_words() -> None:
    """Без номера: замер правила сайта у «правила + модель» — словами итога, с единицей порога
    строки."""
    measured = Finding(Status.ERROR, Basis.MEASURE, Decimal(3), Decimal(2))
    limits = [{"name": "max_seconds", "value": Decimal(2), "unit": "s"}]
    row = check_row("96", scope="site", share_percent=None, params=limits)
    rules = {"96": Rule("96", Level.SITE, _said, ("max_seconds",))}
    facts = StubSupplier(site_facts={"said": measured})
    verdict = evaluate(row, rules=rules, facts=facts, marks={})
    words = f"3{NBSP}с; порог — 2{NBSP}с"
    assert verdict.finding == Finding(Status.ERROR, Basis.FINDING, detail=words)


def test_long_key_page_path_fits_the_detail_limit() -> None:
    """Без номера: ошибка на ключевой странице с путём у предела базы — слова движка и путь
    вместе не длиннее предела детали: запись итога не откажет."""
    path = "/" + "a" * (DETAIL_LIMIT - 1)
    facts = StubSupplier([(path, {"said": ERROR})], priority_pages=(path,))
    verdict, _ = run(check_row("96", scope="pages", share_percent=Decimal("25")), facts)
    words = f"ошибка на ключевой странице {path}"
    assert verdict.finding.detail == words[: DETAIL_LIMIT - 1] + "…"
