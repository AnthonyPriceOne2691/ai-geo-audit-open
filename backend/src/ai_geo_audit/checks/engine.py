"""Движок: итог одной проверки по строке редакции, правилам, фактам и отметкам (Ч5.1).

Порядок, первое совпадение решает: охват «Нет данных»; способ строки; правило и его пороги;
отметка специалиста; правило сайта; правило страницы. Сбой правила изолирован:
страница — «Нет данных», `failed`, прочие идут; строка журнала — одна на проверку, без текста
исключения (L57). Срок задачи rq, ошибки базы (L9) и исключение поставщика выходят наружу.

У строки «правила + модель» с правилом в реестре правило зовётся, как у строки «правила»; его
«Ошибка» и «Внимание» — итог проверки, прочее — «Нет данных»: «ОК» по одной половине не бывает
до Части 6 (Ч5.5а, пара (б)).
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Final, Protocol

from rq.timeouts import BaseTimeoutException
from sqlalchemy.exc import SQLAlchemyError

from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.rules import Level, PageSet, Rule, unit_errors
from ai_geo_audit.checks.site import site_verdict, tally
from ai_geo_audit.checks.verdict import (
    WORDS,
    Basis,
    Finding,
    PageVerdict,
    Status,
    Verdict,
    clean,
    fitting,
)
from ai_geo_audit.reference.models import Coverage, Method

log = logging.getLogger("ai_geo_audit.checks")

NO_RULE: Final = "правила проверки в сервисе нет"
NO_THRESHOLD: Final = "в справочнике нет порога {}"
#: Способ строки, при котором правило не зовётся (решение ведущей 2026-12-09); у «правила +
#: модель» — только без правила в реестре (Ч5.5а).
_BY_METHOD: Final[dict[str, Basis]] = {
    Method.MODEL: Basis.MODEL,
    Method.RULES_MODEL: Basis.MODEL_PART,
    Method.PLATFORMS: Basis.PLATFORMS,
}

Facts = Mapping[str, object]


class Supplier(Protocol):
    """Поставщик фактов: страницы области из набора правила потоком, факты сайта, приоритетные
    страницы аудита.

    Что значит «собрано» и какие страницы «индексируемые» по ТЗ, решает поставщик; его
    исключение не изолируется — поток страниц после него не продолжить (A740). Пути в потоке —
    без повторов: повтор упрётся в первичный ключ вывода страницы. Базу поставщик ждёт своей
    сессией через `await_only` и строку аудита не запирает: запись этапа ждёт её замок без своего
    предела, до срока задачи.
    """

    def pages(self, row: CheckRow, pages: PageSet) -> Iterable[tuple[str, Facts | None]]: ...

    def site(self) -> Facts | None: ...

    def priority(self) -> Collection[str]: ...


def evaluate(
    row: CheckRow, *, rules: Mapping[str, Rule], facts: Supplier, marks: Mapping[str, object]
) -> Verdict:
    """Итог одной проверки: «Нет данных» с причиной или вывод правила (A734, A737–A740, A1470)."""
    rule = rules.get(row.code)
    if rule is None:
        return Verdict(row.code, _unjudged(row, rule) or _no_data(Basis.SETUP, NO_RULE))
    reason = _unjudged(row, rule) or _threshold_error(row, rule)
    if reason is not None:
        return Verdict(row.code, reason)
    judge = _Judge(rule, {name: row.thresholds[name].value for name in rule.thresholds})
    verdict = _judged(row, rule, judge, facts, marks)
    if judge.failures:
        failures = dict(sorted(judge.failures.items()))
        log.warning(
            "сбой правила проверки",
            extra={"code": row.code, "pages": judge.failures.total(), "failures": failures},
        )
    return _model_part(verdict) if row.method is Method.RULES_MODEL else verdict


def _judged(
    row: CheckRow, rule: Rule, judge: _Judge, facts: Supplier, marks: Mapping[str, object]
) -> Verdict:
    """Вывод правила: отметка специалиста, правило сайта или страницы области."""
    unit = row.thresholds[rule.thresholds[0]].unit if rule.thresholds else None
    if rule.mark is not None:
        mark = marks.get(rule.mark)
        found = judge(None if mark is None else {rule.mark: mark}, absent=Basis.NO_MARK)
        return Verdict(row.code, found, unit=unit)
    if rule.level is Level.SITE:
        return Verdict(row.code, judge(facts.site()), unit=unit)
    pages = tuple(PageVerdict(page, judge(seen)) for page, seen in facts.pages(row, rule.pages))
    found, counts = site_verdict(row.scope, row.share_percent, pages, priority=facts.priority())
    return Verdict(row.code, found, unit=unit, tally=counts, pages=pages)


def _unjudged(row: CheckRow, rule: Rule | None) -> Finding | None:
    """Охват «Нет данных» и способ строки, при котором правило не зовётся, — оба по ТЗ; у
    «правила + модель» с правилом в реестре оно зовётся (A1470)."""
    if row.coverage is Coverage.NO_DATA:
        return _no_data(Basis.NO_SOURCE)
    if row.method is Method.RULES_MODEL and rule is not None:
        return None
    basis = _BY_METHOD.get(row.method)
    return None if basis is None else _no_data(basis)


def _model_part(verdict: Verdict) -> Verdict:
    """Вывод правила у «правила + модель» (A1470): «ОК» страницы — `model_part`, прочие — как
    дало правило, счёт — по ним; «Ошибка» и «Внимание» итога — `finding` с основанием правила
    словами (до предела детали), без значения и порога; иное — «Нет данных» без «ОК»."""
    pages = tuple(PageVerdict(page.page, _half(page.finding)) for page in verdict.pages)
    found = verdict.finding
    if found.status in (Status.ERROR, Status.ATTENTION):
        words = describe(found, unit=verdict.unit, tally=verdict.tally)
        found = Finding(found.status, Basis.FINDING, detail=clean(words))
    elif verdict.tally is None or pages:
        found = _rest(found, pages)
    counts = None if verdict.tally is None else tally(pages)
    return replace(verdict, finding=found, tally=counts, pages=pages)


def _half(finding: Finding) -> Finding:
    """«ОК» правила — одна половина проверки: «Нет данных», `model_part`."""
    return _no_data(Basis.MODEL_PART) if finding.status is Status.OK else finding


def _rest(found: Finding, pages: tuple[PageVerdict, ...]) -> Finding:
    """Итог без «Ошибки» и «Внимания»: сбой правила хоть на одной странице или у сайта —
    `failed`, иначе — `model_part`; при разных видах страниц — их счёт в детали, как у Ч5.1."""
    kinds = Counter(page.finding.basis for page in pages) if pages else Counter([found.basis])
    basis = Basis.FAILED if Basis.FAILED in kinds else Basis.MODEL_PART
    if len(kinds) == 1:
        return _no_data(basis)
    return _no_data(
        basis, "; ".join(f"{WORDS[kind]} — {kinds[kind]}" for kind in Basis if kind in kinds)
    )


def _threshold_error(row: CheckRow, rule: Rule) -> Finding | None:
    """Сначала отсутствие порога (A739), затем неверная единица до вызова правила (№2480)."""
    for name in rule.thresholds:
        if name not in row.thresholds:
            return _no_data(Basis.SETUP, NO_THRESHOLD.format(name))
    for detail in unit_errors(row, rule.thresholds):
        return _no_data(Basis.SETUP, detail)
    return None


@dataclass(slots=True)
class _Judge:
    """Вызов правила с изоляцией сбоя: класс исключения — в счёт, его текст — никуда (L57)."""

    rule: Rule
    thresholds: Mapping[str, Decimal]
    failures: Counter[str] = field(default_factory=Counter)

    def __call__(self, facts: Facts | None, *, absent: Basis = Basis.NOT_COLLECTED) -> Finding:
        if facts is None:
            return _no_data(absent)
        try:
            return fitting(self.rule.judge(facts, self.thresholds), mark=self.rule.mark is not None)
        except (BaseTimeoutException, SQLAlchemyError):
            raise
        except Exception as failure:  # silent-ok: сбой правила — класс в строке журнала проверки
            self.failures[type(failure).__name__] += 1
            return _no_data(Basis.FAILED)


def _no_data(basis: Basis, detail: str | None = None) -> Finding:
    return Finding(Status.NO_DATA, basis, detail=detail)
