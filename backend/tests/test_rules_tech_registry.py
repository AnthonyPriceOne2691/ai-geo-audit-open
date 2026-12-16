"""Боевой реестр правил и правила техники в нём (Ч5.4а: A1310, A1340, A1341). Коды Ч5.4а —
явно: модули прочих частей реестр дописывают, тест от порядка слияний не зависит. Сверх
примеров — без номера: сборка в порядке модулей и только для чтения. Повтор кода у Ч5.5а (A1471)
— в `test_checks_registry.py`."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from types import ModuleType

import pytest
from checks_sample import StubSupplier
from speed_facts import measured, speed, speed_row

from ai_geo_audit.checks import registry
from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.rules import WAITS, Level, Rule, reconcile
from ai_geo_audit.checks.rules_tech import registry as tech
from ai_geo_audit.checks.verdict import Basis, CheckRefusedError, Finding, Status

#: Коды и пороги Ч5.4а — таблица «Правила» спеки.
TECH = {
    "9": ("lcp_error_s", "cls_error", "inp_error_ms"),
    "10": ("ttfb_error_s",),
    "11": ("weight_norm_mb", "weight_error_mb"),
    "8.4": ("tbt_error_ms", "scripts_error_mb"),
}
#: Годные факты страницы: одна стратегия со всеми метриками.
GOOD = speed(
    mobile=measured(
        page={"lcp": 2000, "cls": 0.01, "inp": 100, "ttfb": 500},
        lab={"weight": 1_000_000, "tbt": 100, "script_weight": 100_000, "long_tasks": 1},
    )
)


def module(name: str, *rules: Rule) -> ModuleType:
    """Модуль правил теста: кортеж `RULES`."""
    made = ModuleType(name)
    made.RULES = rules
    return made


def judge(_: Mapping[str, object], __: Mapping[str, object]) -> Finding:
    return Finding(Status.OK, Basis.FINDING)


def test_a1310_tech_rules_in_registry() -> None:
    """A1310: коды таблицы — в боевом реестре, уровень «страница», пороги по именам таблицы;
    набор `indexable` — умолчание правила Ч5.2б: проверка `pages` — у поздней из двух сдач."""
    assert {rule.code: rule.thresholds for rule in tech.RULES} == TECH
    for rule in tech.RULES:
        assert registry.RULES[rule.code] is rule
        assert rule.level is Level.PAGE


def test_a1310_waits_for_thresholds() -> None:
    """A1310: редакция без порогов `8.4` — сверка ждёт оба, итог — «Нет данных», `setup`."""
    row = replace(speed_row("8.4"), thresholds={})
    lines = reconcile([row], registry.RULES)
    assert f"{WAITS}: 8.4 · tbt_error_ms" in lines
    assert f"{WAITS}: 8.4 · scripts_error_mb" in lines
    found = evaluate(row, rules=registry.RULES, facts=StubSupplier([("/p", GOOD)]), marks={})
    assert (found.finding.status, found.finding.basis) == (Status.NO_DATA, Basis.SETUP)


def test_a1310_repeated_code_refused() -> None:
    """A1310: сборка из двух модулей с правилом `9` в каждом — отказ «повтор кода правила: 9»."""
    nine = Rule("9", Level.PAGE, judge)
    with pytest.raises(CheckRefusedError) as refused:
        registry.build([module("a", nine), module("b", nine)])
    assert str(refused.value) == "повтор кода правила: 9"


def test_build_keeps_module_order_and_reads_only() -> None:
    """Сборка — по порядку модулей; реестр только для чтения."""
    rules = [Rule(code, Level.PAGE, judge) for code in ("2", "1", "3")]
    built = registry.build([module("a", *rules[:2]), module("b", rules[2])])
    assert list(built) == ["2", "1", "3"]
    with pytest.raises(TypeError):
        built["4"] = rules[0]  # type: ignore[index]


@pytest.mark.parametrize("code", list(TECH))
def test_a1340_each_rule_judges_good_facts(code: str) -> None:
    """A1340: каждое правило Ч5.4а над `StubSupplier` с одной страницей годных фактов — вывод без
    исключения."""
    verdict = evaluate(
        speed_row(code), rules=registry.RULES, facts=StubSupplier([("/p", GOOD)]), marks={}
    )
    assert [page.finding.status for page in verdict.pages] == [Status.OK]


class Exploding(Mapping[str, object]):
    """Строки скорости, чтение которых бросает исключение (подмена)."""

    def __getitem__(self, key: str) -> object:
        raise RuntimeError(key)

    def __iter__(self) -> Iterator[str]:
        raise RuntimeError("iter")

    def __len__(self) -> int:
        return 1


def test_a1341_rule_failure_isolated() -> None:
    """A1341: правило бросает исключение на одной странице — у неё «Нет данных», `failed`, прочие
    судятся; правило своих исключений не ловит."""
    stream = [("/a", {"speed": Exploding()}), ("/b", GOOD)]
    verdict = evaluate(speed_row("9"), rules=registry.RULES, facts=StubSupplier(stream), marks={})
    found = [(page.page, page.finding.status, page.finding.basis) for page in verdict.pages]
    assert found == [("/a", Status.NO_DATA, Basis.FAILED), ("/b", Status.OK, Basis.MEASURE)]
