"""Движок проверок (A734 — случаи `91`, A737–A740, A1155): `evaluate` над строками Ф5 с реестром Т и
поставщиком П, сверка `reconcile`. «Правило не звалось» — ноль счёта вызовов реестра Т. Сбой
правила — обёрткой `failing`: факты с ключом `fail` бросают его значение. Тексты — литералами спеки
(L36). Сверх примеров — строка журнала: без сбоя правила нет, со сбоем правила сайта есть;
негодный вывод: строка вместо члена `Status` или `Basis`, порог `NaN`, «Нет данных» с решающим
видом, у правила с отметкой — вид не `mark`; изоляция — исключение любого класса; вывод страницы
держит значение и порог; охват и способ — раньше порогов; единица итога правила сайта;
приоритетные страницы поставщика; страница без фактов; сверка строк без правила."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal

import pytest
from checks_sample import BY_CODE, Facts, Limits, StubSupplier, check_row, registry
from envguard import ROOT
from reference_sample import SECONDS
from rq.timeouts import JobTimeoutException
from sqlalchemy.exc import OperationalError

from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.rules import Level, PageSet, Rule, reconcile
from ai_geo_audit.checks.verdict import Basis, Finding, Status, Tally, Verdict

#: Маркер текста исключения правила: его нет ни в выводе, ни в журнале (L57).
MARKER = "marker-5-1-a740"
FAILED = (Status.NO_DATA, Basis.FAILED)
LOG = "сбой правила проверки"


def failing(rule: Rule) -> Rule:
    """Правило, которое бросает `facts["fail"]`, если ключ есть, иначе судит как `rule`."""

    def judge(facts: Facts, limits: Limits) -> Finding:
        if "fail" in facts:
            raise facts["fail"]
        return rule.judge(facts, limits)

    return Rule(rule.code, rule.level, judge, rule.thresholds, rule.mark)


def run(row: CheckRow, facts: StubSupplier, **marks: object) -> tuple[Verdict, int]:
    """`evaluate` с реестром Т: итог и число вызовов правил."""
    rules, calls = registry()
    return evaluate(row, rules=rules, facts=facts, marks=marks), calls.total()


def lcp(seconds: str) -> Facts:
    return {"lcp": Decimal(seconds)}


def said(verdict: Verdict) -> tuple[Status, Basis]:
    """Статус и вид основания итога."""
    return verdict.finding.status, verdict.finding.basis


def test_a734_site_rule_91() -> None:
    """A734 (`91`, шаг 5 `evaluate`): факт `broken` — «Ошибка», `finding`, счёта нет; фактов сайта
    нет — «Нет данных», `not_collected`, правило не звалось."""
    broken, called = run(check_row("91"), StubSupplier(site_facts={"robots": "broken"}))
    absent, idle = run(check_row("91"), StubSupplier())
    assert (said(broken), broken.tally, called) == ((Status.ERROR, Basis.FINDING), None, 1)
    assert (said(absent), idle) == ((Status.NO_DATA, Basis.NOT_COLLECTED), 0)


@pytest.mark.parametrize(
    ("row", "basis", "calls"),
    [
        (check_row("94.2"), Basis.NO_SOURCE, 0),
        (check_row("95"), Basis.MODEL, 0),
        (check_row("96"), Basis.MODEL_PART, 1),
        (check_row("97"), Basis.PLATFORMS, 0),
        (check_row("95", coverage="no_data"), Basis.NO_SOURCE, 0),
    ],
    ids=["no_data", "model", "rules_model", "platforms", "no_data_and_model"],
)
def test_a737_no_data_by_coverage_and_method(row: CheckRow, basis: Basis, calls: int) -> None:
    """A737: `94.2` — `no_source`; `95` — `model`; `96` — `model_part`: правило реестра Т даёт
    «ОК» — правило звалось, итог «Нет данных» (Ч5.5а); `97` — `platforms`; охват `no_data` и
    способ `model` — `no_source`: охват первым."""
    facts = StubSupplier([("/p1", {"ok": True})], site_facts={"robots": "ok"})
    verdict, called = run(row, facts)
    assert (said(verdict), called) == ((Status.NO_DATA, basis), calls)


def test_a737_dead_code_lines_of_the_methods_are_gone() -> None:
    """A737: строк `RULES_MODEL`, `MODEL`, `PLATFORMS` в `dead-code-allowed.json` нет — движок
    зовёт члены способа по имени; строку `EXTERNAL` судит сам гейт мёртвого кода."""
    allowed = json.loads((ROOT / "scripts/lint/dead-code-allowed.json").read_text("utf-8"))
    prefix = "backend/src/ai_geo_audit/reference/models.py::"
    named = {f"{prefix}{name}" for name in ("RULES_MODEL", "MODEL", "PLATFORMS")}
    assert sorted(named & set(allowed)) == []


@pytest.mark.parametrize(
    ("code", "mark", "expected"),
    [
        ("99", None, (Status.NO_DATA, Basis.NO_MARK, None)),
        ("99", True, (Status.OK, Basis.MARK, "отмечено: да")),
        ("99", False, (Status.ERROR, Basis.MARK, "отмечено: нет")),
        ("99.1", None, (Status.NO_DATA, Basis.NO_MARK, None)),
        ("99.1", "served", (Status.OK, Basis.MARK, "ИИ-боты получают страницы")),
        ("99.1", "blocked", (Status.ERROR, Basis.MARK, "ИИ-боты получают отказ")),
    ],
    ids=["sitemap_none", "sitemap_yes", "sitemap_no", "bots_none", "served", "blocked"],
)
def test_a738_specialist_marks(code: str, mark: object, expected: tuple[object, ...]) -> None:
    """A738: `99` — отметки нет — `no_mark`; да — «ОК», `mark`, «отмечено: да»; нет — «Ошибка»,
    «отмечено: нет». `99.1` — нет — `no_mark`; `served` — «ОК», `blocked` — «Ошибка»."""
    marks = {"sc_sitemap_submitted": mark} if code == "99" else {"logs_ai_bots": mark}
    verdict, _ = run(check_row(code), StubSupplier(site_facts={"robots": "ok"}), **marks)
    found = verdict.finding
    assert (found.status, found.basis, found.detail) == expected


def test_a739_reconcile_names_the_three_kinds() -> None:
    """A739: реестр Т с правилом `50` без строки и Ф5, у `92` лишний порог `min_seconds`, —
    «пока не участвует: 92 · min_seconds», «правило без строки: 50»; Ф5 без порога `max_mb` у `98`
    — «правило ждёт порог: 98 · max_mb»."""
    rules, _ = registry()
    extra = {"name": "min_seconds", "value": Decimal("1"), "unit": "s"}
    wide = [*BY_CODE["92"]["params"], extra]
    rows = [check_row(code, params=wide) if code == "92" else check_row(code) for code in BY_CODE]
    short = [item for item in BY_CODE["98"]["params"] if item["name"] != "max_mb"]
    lacking = [
        check_row(code, params=short) if code == "98" else check_row(code) for code in BY_CODE
    ]
    with_50 = rules | {"50": Rule("50", Level.SITE, rules["91"].judge)}
    assert reconcile(rows, with_50) == [
        "пока не участвует: 92 · min_seconds",
        "правило без строки: 50",
    ]
    assert reconcile(lacking, rules) == ["правило ждёт порог: 98 · max_mb"]


def test_a739_setup_without_a_threshold_or_a_rule() -> None:
    """A739: `98` без порога `max_mb` — «Нет данных», `setup`, «в справочнике нет порога max_mb»;
    `93` при реестре без правила `93` — `setup`, «правила проверки в сервисе нет»; правила не
    звались."""
    short = [item for item in BY_CODE["98"]["params"] if item["name"] != "max_mb"]
    rules, calls = registry()
    del rules["93"]
    facts = StubSupplier([("/p1", {"ok": True, "mb": Decimal("1")})])
    lacking = evaluate(check_row("98", params=short), rules=rules, facts=facts, marks={})
    ruleless = evaluate(check_row("93"), rules=rules, facts=facts, marks={})
    assert [(v.finding.status, v.finding.basis, v.finding.detail) for v in (lacking, ruleless)] == [
        (Status.NO_DATA, Basis.SETUP, "в справочнике нет порога max_mb"),
        (Status.NO_DATA, Basis.SETUP, "правила проверки в сервисе нет"),
    ]
    assert calls.total() == 0


def test_a739_live_registry_over_f5() -> None:
    """A739: боевой `RULES` над Ф5 — у строк со способом `rules` и полным охватом `setup`, у
    прочих — вид охвата и способа."""
    facts = StubSupplier([("/p1", {"ok": True})], site_facts={"robots": "ok"})
    found = {
        code: evaluate(check_row(code), rules=RULES, facts=facts, marks={}).finding.basis
        for code in BY_CODE
    }
    setup = {"91", "92", "92.1", "93", "94", "98", "99", "99.1"}
    assert found == dict.fromkeys(setup, Basis.SETUP) | {
        "94.2": Basis.NO_SOURCE,
        "95": Basis.MODEL,
        "96": Basis.MODEL_PART,
        "97": Basis.PLATFORMS,
    }


def pages_failing(*failures: Exception | None) -> StubSupplier:
    """Страницы `/p1`…`/pN`: у страницы с исключением — факты, что его бросают, у прочих — 1 с."""
    stream = [
        (f"/p{n}", lcp("1") if failure is None else {"fail": failure})
        for n, failure in enumerate(failures, 1)
    ]
    return StubSupplier(stream)


def judged(row: CheckRow, facts: StubSupplier) -> Verdict:
    rules, _ = registry()
    return evaluate(row, rules={**rules, "92": failing(rules["92"])}, facts=facts, marks={})


def logged(caplog: pytest.LogCaptureFixture) -> list[tuple[object, ...]]:
    return [(r.getMessage(), r.code, r.pages, r.failures) for r in caplog.records]


def test_a740_a_page_failure_is_isolated(caplog: pytest.LogCaptureFixture) -> None:
    """A740: `92`, три страницы, правило бросает `ValueError(<маркер>)` на `/p2` — `/p2` «Нет
    данных», `failed`; `/p1`, `/p3` — по правилу; итог — по двум; строка журнала одна: `92`,
    страниц 1, `ValueError` 1; маркера нет ни в выводе, ни в журнале."""
    with caplog.at_level(logging.WARNING, logger="ai_geo_audit.checks"):
        verdict = judged(check_row("92"), pages_failing(None, ValueError(MARKER), None))
    seen = [(p.page, p.finding.status, p.finding.basis) for p in verdict.pages]
    assert seen == [
        ("/p1", Status.OK, Basis.MEASURE),
        ("/p2", *FAILED),
        ("/p3", Status.OK, Basis.MEASURE),
    ]
    assert (verdict.finding.status, verdict.tally) == (Status.OK, Tally(2, 0, 0, 1))
    assert logged(caplog) == [(LOG, "92", 1, {"ValueError": 1})]
    assert MARKER not in repr(verdict)
    assert all(MARKER not in repr(vars(record)) for record in caplog.records)


def test_a740_failures_are_counted_by_class(caplog: pytest.LogCaptureFixture) -> None:
    """A740: `92`, четыре страницы: `ValueError` на `/p2` и `/p4`, `KeyError` на `/p3` — строка
    журнала одна: `92`, страниц 3, `KeyError` 1, `ValueError` 2 — по имени класса."""
    failures = (None, ValueError(MARKER), KeyError(MARKER), ValueError(MARKER))
    with caplog.at_level(logging.WARNING, logger="ai_geo_audit.checks"):
        judged(check_row("92"), pages_failing(*failures))
    assert logged(caplog) == [(LOG, "92", 3, {"KeyError": 1, "ValueError": 2})]
    assert list(caplog.records[0].failures) == ["KeyError", "ValueError"]


def test_a740_a_site_rule_failure() -> None:
    """A740: `91` — правило бросает `KeyError` — «Нет данных», `failed`."""
    rules, _ = registry()
    rules["91"] = failing(rules["91"])
    facts = StubSupplier(site_facts={"fail": KeyError(MARKER)})
    verdict = evaluate(check_row("91"), rules=rules, facts=facts, marks={})
    assert said(verdict) == FAILED


DATABASE = OperationalError("SELECT 1", {}, Exception(MARKER))


@pytest.mark.parametrize(
    ("facts", "escaped"),
    [
        (StubSupplier([("/p1", {"fail": JobTimeoutException(MARKER)})]), JobTimeoutException),
        (StubSupplier([("/p1", {"fail": DATABASE})]), OperationalError),
        (StubSupplier([DATABASE]), OperationalError),
        (StubSupplier([("/p1", lcp("1")), ValueError(MARKER)]), ValueError),
    ],
    ids=["rule_job_timeout", "rule_database", "supplier_database", "supplier_second_page"],
)
def test_a740_escapes(facts: StubSupplier, escaped: type[Exception]) -> None:
    """A740: срок задачи rq и ошибка базы из правила, ошибка базы и `ValueError` поставщика на
    второй странице выходят из `evaluate`."""
    with pytest.raises(escaped):
        judged(check_row("92"), facts)


@pytest.mark.parametrize(
    "finding",
    [Finding(Status.OK, Basis.EMPTY), Finding(Status.OK, Basis.MEASURE, Decimal("NaN"))],
    ids=["ok_with_empty", "nan"],
)
def test_a740_an_unfit_finding_is_a_failure(finding: Finding) -> None:
    """A740: правило вернуло «ОК» с видом `empty`; значение `NaN` — «Нет данных», `failed`."""
    rules = {"91": Rule("91", Level.SITE, lambda facts, limits: finding)}
    facts = StubSupplier(site_facts={"robots": "ok"})
    verdict = evaluate(check_row("91"), rules=rules, facts=facts, marks={})
    assert said(verdict) == FAILED


def test_no_failure_no_log_line(caplog: pytest.LogCaptureFixture) -> None:
    """Сверх примеров: `92`, одна страница 1 с, правило без сбоя — строки «сбой правила проверки»
    нет: записей логгера `ai_geo_audit.checks` нет."""
    with caplog.at_level(logging.WARNING, logger="ai_geo_audit.checks"):
        verdict = judged(check_row("92"), pages_failing(None))
    assert verdict.tally == Tally(1, 0, 0, 0)
    assert logged(caplog) == []


@pytest.mark.parametrize(
    "finding",
    [
        Finding("ok", "measure"),
        Finding("ok", Basis.MEASURE),
        Finding(Status.OK, "measure"),
        Finding(Status.OK, Basis.MEASURE, Decimal(1), Decimal("NaN")),
        Finding(Status.NO_DATA, Basis.MEASURE),
    ],
    ids=["str_kinds", "str_status", "str_basis", "nan_threshold", "no_data_with_measure"],
)
def test_unfit_kinds_and_threshold_are_failures(finding: Finding) -> None:
    """Сверх примеров: правило вернуло вывод со строкой вместо члена `Status` или `Basis` (равной
    ему по значению), «ОК» с порогом `NaN` или «Нет данных» с решающим видом `measure` — «Нет
    данных», `failed`: порог сверяется на конечность, как и значение, вид — с родом статуса."""
    rules = {"91": Rule("91", Level.SITE, lambda facts, limits: finding)}
    facts = StubSupplier(site_facts={"robots": "ok"})
    verdict = evaluate(check_row("91"), rules=rules, facts=facts, marks={})
    assert said(verdict) == FAILED


def test_mark_rule_output_of_another_kind_is_a_failure() -> None:
    """Сверх примеров: правило с отметкой `99` при отметке «да» вернуло «ОК» с видом `finding` —
    «Нет данных», `failed`: вывод правила с отметкой — вида `mark` (спека, движок, шаг 4)."""
    finding = Finding(Status.OK, Basis.FINDING)
    rule = Rule("99", Level.SITE, lambda facts, limits: finding, mark="sc_sitemap_submitted")
    marks = {"sc_sitemap_submitted": True}
    verdict = evaluate(check_row("99"), rules={"99": rule}, facts=StubSupplier(), marks=marks)
    assert said(verdict) == FAILED


def test_page_finding_keeps_value_and_threshold() -> None:
    """Сверх примеров: `92`, страница с LCP 3,5 с выше порога образца — вывод страницы «Ошибка»,
    `measure`, со значением 3,5 и порогом образца после проверки годности."""
    verdict, _ = run(check_row("92"), StubSupplier([("/p1", lcp("3.5"))]))
    expected = Finding(Status.ERROR, Basis.MEASURE, Decimal("3.5"), SECONDS)
    assert verdict.pages[0].finding == expected


def test_reconcile_names_thresholds_of_rows_without_a_rule() -> None:
    """Сверх примеров: Ф5 при пустом реестре — «пока не участвует» у каждого порога каждой
    строки, в порядке строк и порогов."""
    assert reconcile([check_row(code) for code in BY_CODE], {}) == [
        "пока не участвует: 92 · max_seconds",
        "пока не участвует: 98 · attention_mb",
        "пока не участвует: 98 · max_mb",
    ]


@pytest.mark.parametrize(
    ("changes", "basis"),
    [({"coverage": "no_data"}, Basis.NO_SOURCE), ({"method": "model"}, Basis.MODEL)],
    ids=["coverage", "method"],
)
def test_unjudged_before_missing_threshold(changes: dict[str, str], basis: Basis) -> None:
    """Сверх примеров: у `92` нет порога `max_seconds`, который читает правило, но охват
    `no_data` или способ `model` решает раньше — `no_source` или `model`, не `setup`."""
    verdict, called = run(check_row("92", params=[], **changes), StubSupplier())
    assert (said(verdict), called) == ((Status.NO_DATA, basis), 0)


def test_rules_and_model_with_a_rule_reads_thresholds_first() -> None:
    """Сверх примеров: у «правила + модель» с правилом в реестре порядок — как у «правил» (Ч5.5а):
    нет порога `max_seconds` — `setup` с его именем, правило не звалось."""
    verdict, called = run(check_row("92", params=[], method="rules_model"), StubSupplier())
    missing = Finding(Status.NO_DATA, Basis.SETUP, detail="в справочнике нет порога max_seconds")
    assert (verdict, called) == (Verdict("92", missing), 0)


def test_site_rule_verdict_has_the_unit() -> None:
    """Сверх примеров: правило сайта `91` читает порог `max_seconds` строки — единица итога
    «секунды», как у правила страницы."""
    rules, _ = registry()
    rules["91"] = Rule("91", Level.SITE, rules["91"].judge, ("max_seconds",))
    row = check_row("91", params=BY_CODE["92"]["params"])
    facts = StubSupplier(site_facts={"robots": "ok"})
    verdict = evaluate(row, rules=rules, facts=facts, marks={})
    assert (verdict.unit, said(verdict)) == ("s", (Status.OK, Basis.FINDING))
    assert verdict.code == "91"


def test_verdict_names_the_code_and_the_unit() -> None:
    """Сверх примеров: у итога — код строки и единица её порога: у правила страниц `92` и у правила
    с отметкой `99`, когда оно читает порог; страницы поставщик даёт по этой же строке."""
    asked: list[CheckRow] = []

    class Asked(StubSupplier):
        def pages(self, row: CheckRow, pages: PageSet) -> Iterator[tuple[str, Facts | None]]:
            asked.append(row)
            return super().pages(row, pages)

    row = check_row("92")
    verdict, _ = run(row, Asked([("/p1", lcp("1"))]))
    assert (verdict.code, verdict.unit, asked) == ("92", "s", [row])
    rules, _ = registry()
    mark = rules["99"].mark
    rules["99"] = Rule("99", Level.SITE, rules["99"].judge, ("max_seconds",), mark)
    marked = evaluate(
        check_row("99", params=BY_CODE["92"]["params"]),
        rules=rules,
        facts=StubSupplier(),
        marks={"sc_sitemap_submitted": True},
    )
    assert (marked.code, marked.unit, said(marked)) == ("99", "s", (Status.OK, Basis.MARK))


@pytest.mark.parametrize(
    ("slow", "expected"),
    [
        ("/p1", (Status.ERROR, Basis.KEY_PAGE, "/p1")),
        ("/p2", (Status.ATTENTION, Basis.SHARE, None)),
    ],
    ids=["priority_page", "other_page"],
)
def test_priority_pages_of_the_supplier(slow: str, expected: tuple[object, ...]) -> None:
    """Сверх примеров: `92`, 11 страниц, приоритетная у поставщика — `/p1`; одна медленная: на
    `/p1` — «Ошибка», `key_page`; на `/p2` доля 1 из 11 ниже доли строки — «Внимание», `share`."""
    stream = [(f"/p{n}", lcp("4" if f"/p{n}" == slow else "1")) for n in range(1, 12)]
    verdict, _ = run(check_row("92"), StubSupplier(stream, priority_pages=("/p1",)))
    found = verdict.finding
    assert (found.status, found.basis, found.detail) == expected


def test_page_without_facts_is_not_collected() -> None:
    """Сверх примеров: `92`, у второй из трёх страниц фактов нет — её вывод «Нет данных»,
    `not_collected`, и счёт «Нет данных» её считает."""
    stream = [("/p1", lcp("1")), ("/p2", None), ("/p3", lcp("1"))]
    verdict, _ = run(check_row("92"), StubSupplier(stream))
    page = verdict.pages[1]
    absent = Finding(Status.NO_DATA, Basis.NOT_COLLECTED)
    assert (page.page, page.finding, verdict.tally) == ("/p2", absent, Tally(2, 0, 0, 1))


def site_failed(failure: Exception) -> Verdict:
    """Итог `91`, чьё правило бросает `failure`."""
    rules, _ = registry()
    rules["91"] = failing(rules["91"])
    facts = StubSupplier(site_facts={"fail": failure})
    return evaluate(check_row("91"), rules=rules, facts=facts, marks={})


def test_site_rule_failure_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    """Сверх примеров: правило сайта `91` бросает `KeyError` — строка журнала одна, как у правила
    страницы: `91`, сбоев 1, `KeyError` 1."""
    with caplog.at_level(logging.WARNING, logger="ai_geo_audit.checks"):
        site_failed(KeyError(MARKER))
    assert logged(caplog) == [(LOG, "91", 1, {"KeyError": 1})]


def test_any_rule_exception_is_isolated() -> None:
    """Сверх примеров: правило бросает `ZeroDivisionError` — не из «ожидаемых» классов, — «Нет
    данных», `failed`, исключение из `evaluate` не выходит."""
    assert said(site_failed(ZeroDivisionError(MARKER))) == FAILED


def test_a1155_engine_passes_page_set() -> None:
    """A1155: набор страниц правила получает поставщик — без поля `pages` `indexable`, затем
    `recorded`; у правила сайта страниц не просят."""
    rules, _ = registry()
    recorded = replace(rules["93"], pages=PageSet.RECORDED)
    facts = StubSupplier([("/a", {"ok": True})], site_facts={"robots": "ok"})
    for row, rule in (("93", rules["93"]), ("93", recorded), ("91", rules["91"])):
        assert said(evaluate(check_row(row), rules={row: rule}, facts=facts, marks={}))[0] is (
            Status.OK
        )
    assert facts.asked == [PageSet.INDEXABLE, PageSet.RECORDED]
