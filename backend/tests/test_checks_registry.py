"""Боевой реестр правил (A1471): сверка строк кодов Ч5.5а, уровень и пороги её правил, отказ
сборки на повторе кода. Строки — построителем Ф5 Ч5.1а с нужным кодом."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from types import ModuleType

import pytest
from checks_sample import Facts, Limits, check_row
from content_sample import DROP, article, judged, ld, page

from ai_geo_audit.checks.registry import REPEAT, RULES, build
from ai_geo_audit.checks.rules import Level, Rule, on_read, reconcile
from ai_geo_audit.checks.verdict import Basis, CheckRefusedError, Finding, Status

#: Коды правил Ч5.5а — явным набором: выпавший из списка модуль виден (A1471).
CODES = ("13", "18", "20.1", "21")

#: Страница, о которой каждое правило Ч5.5а говорит по существу: теги, текст, картинки, статья.
SEEN = page(
    **ld(article(datePublished="2026-03-01")), same_text=2, images={"count": 3, "no_alt": 1}
)


def _ok(facts: Facts, limits: Limits) -> Finding:
    return Finding(Status.OK, Basis.FINDING)


def module(name: str, *rules: Rule) -> ModuleType:
    """Модуль правил теста: кортеж `RULES`, как у модулей боевого реестра."""
    made = ModuleType(name)
    made.RULES = rules  # type: ignore[attr-defined]
    return made


def test_a1471_reconcile_has_no_rows_for_the_codes() -> None:
    """A1471: `reconcile` боевого `RULES` над строками кодов 13, 18, 20.1, 21 способа «правила +
    модель» — строк сверки об этих кодах нет."""
    rows = [replace(check_row("96", params=[]), code=code) for code in CODES]
    lines = reconcile(rows, RULES)
    assert [line for line in lines if line.rsplit(": ", 1)[1].split(" · ")[0] in CODES] == []


def test_a1471_rules_are_page_level_without_thresholds() -> None:
    """A1471: у каждого правила Ч5.5а — уровень страницы, порогов и отметки нет."""
    assert set(CODES) <= set(RULES)
    assert [(RULES[c].code, RULES[c].level, RULES[c].thresholds, RULES[c].mark) for c in CODES] == [
        (code, Level.PAGE, (), None) for code in CODES
    ]


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("outcome", ["redirect", "error", "failed", "not_html"])
def test_a1471_unread_page_is_not_collected(code: str, outcome: str) -> None:
    """A1471: у страницы с исходом обхода не `read` поставщик отдаёт запись без фактов разбора —
    каждое правило Ч5.5а даёт «Нет данных», `not_collected`, и «нет title» о ней не говорит; то
    же при фактах в словаре."""
    expected = Finding(Status.NO_DATA, Basis.NOT_COLLECTED)
    assert judged(code, {"outcome": outcome, "depth": 1, "inbound": 2}) == expected
    assert judged(code, SEEN | {"outcome": outcome}) == expected


def test_a1471_read_page_is_judged() -> None:
    """A1471: исход `read` — правило судит: без title — «нет title», прочие — свой вывод; он
    тот же, что без ключа `outcome`."""
    untitled = judged("13", page(titles=DROP, outcome="read"))
    assert untitled == Finding(Status.ERROR, Basis.FINDING, detail="нет title")
    for code in CODES:
        found = judged(code, SEEN | {"outcome": "read"})
        assert found.basis is Basis.FINDING
        assert found == judged(code, SEEN)


def test_read_page_rule_gets_facts_and_thresholds() -> None:
    """Без номера: у прочитанной страницы правило получает те же факты и пороги, что пришли."""
    given: list[tuple[Facts, Limits]] = []

    def judge(facts: Facts, limits: Limits) -> Finding:
        given.append((facts, limits))
        return Finding(Status.OK, Basis.FINDING)

    facts, limits = {"outcome": "read"}, {"max_days": Decimal(30)}
    assert on_read(judge, facts, limits) == Finding(Status.OK, Basis.FINDING)
    assert given == [(facts, limits)]


def test_a1471_repeated_code_refuses_the_build() -> None:
    """A1471: сборка реестра из двух модулей теста с правилом кода 13 в каждом — отказ «повтор
    кода правила: 13»; без повтора — оба правила по своим кодам."""
    one = module("one", Rule("13", Level.PAGE, _ok))
    two = module("two", Rule("13", Level.PAGE, _ok))
    with pytest.raises(CheckRefusedError) as caught:
        build((one, two))
    assert str(caught.value) == "повтор кода правила: 13" == REPEAT.format("13")
    other = module("other", Rule("18", Level.PAGE, _ok))
    assert list(build((one, other))) == ["13", "18"]
