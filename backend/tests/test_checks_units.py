"""№2480, п. 3. Единицы порогов Ч5.4 в движке и сверке справочника Ч5.1."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from checks_sample import Facts, Limits, StubSupplier
from speed_facts import NAMES, measured, speed, speed_row

from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.rows import CheckRow, Threshold
from ai_geo_audit.checks.rules import reconcile
from ai_geo_audit.checks.verdict import Basis, Finding, Status, Verdict
from ai_geo_audit.reference.models import Unit

UNITS = {
    "lcp_error_s": Unit.SECONDS,
    "cls_error": Unit.NUMBER,
    "inp_error_ms": Unit.MILLISECONDS,
    "ttfb_error_s": Unit.SECONDS,
    "weight_norm_mb": Unit.MEGABYTES,
    "weight_error_mb": Unit.MEGABYTES,
    "tbt_error_ms": Unit.MILLISECONDS,
    "scripts_error_mb": Unit.MEGABYTES,
}


def supplier() -> StubSupplier:
    """Одна страница. TTFB 1000 мс, вес 7 МБ, TBT выше границы на 1 мс."""
    page = {"lcp": 3200, "cls": 0.07, "inp": 270, "ttfb": 1000}
    lab = {"weight": 7 * 1_048_576, "tbt": 371, "script_weight": 1_048_576}
    return StubSupplier([("/p", speed(mobile=measured(page=page, lab=lab)))])


def changed(row: CheckRow, name: str, value: str, unit: Unit) -> CheckRow:
    thresholds = {**row.thresholds, name: Threshold(Decimal(value), unit)}
    return replace(row, thresholds=thresholds)


def test_all_registered_thresholds_keep_their_units_and_statuses() -> None:
    """Все пороги реестра сверяются с независимой таблицей единиц и фактами Ч5.4."""
    rules = {code: rule for code, rule in RULES.items() if rule.thresholds}
    assert {code: rule.thresholds for code, rule in rules.items()} == NAMES
    rows = [speed_row(code) for code in NAMES]
    units = {name: limit.unit for row in rows for name, limit in row.thresholds.items()}
    assert units == UNITS
    assert reconcile(rows, rules) == []
    expected = {
        "9": Status.OK,
        "10": Status.OK,
        "11": Status.ATTENTION,
        "8.4": Status.ERROR,
    }
    for row in rows:
        verdict = evaluate(row, rules=rules, facts=supplier(), marks={})
        assert verdict.pages[0].finding.status is expected[row.code]
        assert verdict.pages[0].finding.basis is Basis.MEASURE
    wrong = changed(rows[0], "inp_error_ms", "1", Unit.SECONDS)
    assert reconcile([wrong], {"9": rules["9"]}) == [
        "9 · порог inp_error_ms — ожидается мс, в справочнике с"
    ]


@pytest.mark.parametrize(
    ("code", "name", "value", "unit", "detail"),
    [
        (
            "10",
            "ttfb_error_s",
            "800",
            Unit.MILLISECONDS,
            "порог ttfb_error_s — ожидается с, в справочнике мс",
        ),
        (
            "9",
            "cls_error",
            "0.15",
            Unit.PERCENT,
            "порог cls_error — ожидается число, в справочнике %",
        ),
        (
            "8.4",
            "scripts_error_mb",
            "1",
            Unit.NUMBER,
            "порог scripts_error_mb — ожидается МБ, в справочнике число",
        ),
    ],
    ids=["ttfb-milliseconds", "cls-percent", "scripts-number"],
)
def test_wrong_unit_stops_only_its_rule(
    code: str, name: str, value: str, unit: Unit, detail: str
) -> None:
    """Неверная единица исключает вызов правила и чтение страниц. Следующая строка судится."""
    original = RULES[code]
    calls: list[Limits] = []

    def counted(facts: Facts, limits: Limits) -> Finding:
        calls.append(limits)
        return original.judge(facts, limits)

    rules = {code: replace(original, judge=counted), "11": RULES["11"]}
    row = changed(speed_row(code), name, value, unit)
    following = speed_row("11")
    facts = supplier()
    verdict = evaluate(row, rules=rules, facts=facts, marks={})
    assert verdict == Verdict(code, Finding(Status.NO_DATA, Basis.SETUP, detail=detail))
    assert calls == []
    assert facts.asked == []
    assert reconcile([row, following], rules) == [f"{code} · {detail}"]
    other = evaluate(following, rules=rules, facts=facts, marks={})
    assert other.pages[0].finding.status is Status.ATTENTION
    assert facts.asked == [rules["11"].pages]


def test_one_second_against_eight_tenths_and_wrong_milliseconds() -> None:
    """1 с больше 0,8 с. Подмена порога на 800 мс раньше давала ложное «ОК»."""
    row = speed_row("10", ttfb_error_s="0.8")
    right = evaluate(row, rules=RULES, facts=supplier(), marks={})
    measured_page = right.pages[0].finding
    assert measured_page.status is Status.ERROR
    assert measured_page.value == Decimal(1)
    assert measured_page.threshold == Decimal("0.8")
    assert measured_page.unit is Unit.SECONDS
    wrong = changed(row, "ttfb_error_s", "800", Unit.MILLISECONDS)
    refused = evaluate(wrong, rules=RULES, facts=supplier(), marks={})
    detail = "порог ttfb_error_s — ожидается с, в справочнике мс"
    assert refused == Verdict("10", Finding(Status.NO_DATA, Basis.SETUP, detail=detail))


def test_missing_threshold_precedes_another_threshold_with_wrong_unit() -> None:
    """№2480. У CLS неверная единица, следующий порог INP отсутствует. Сверка называет оба."""
    original = RULES["9"]
    calls: list[Limits] = []

    def counted(facts: Facts, limits: Limits) -> Finding:
        calls.append(limits)
        return original.judge(facts, limits)

    rules = {"9": replace(original, judge=counted)}
    wrong = changed(speed_row("9"), "cls_error", "0.15", Unit.PERCENT)
    thresholds = dict(wrong.thresholds)
    del thresholds["inp_error_ms"]
    row = replace(wrong, thresholds=thresholds)
    assert reconcile([row], rules) == [
        "правило ждёт порог: 9 · inp_error_ms",
        "9 · порог cls_error — ожидается число, в справочнике %",
    ]
    facts = supplier()
    verdict = evaluate(row, rules=rules, facts=facts, marks={})
    detail = "в справочнике нет порога inp_error_ms"
    assert verdict == Verdict("9", Finding(Status.NO_DATA, Basis.SETUP, detail=detail))
    assert calls == []
    assert facts.asked == []
