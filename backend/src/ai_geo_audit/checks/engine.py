"""Движок: итог одной проверки по строке редакции, правилам, фактам и отметкам (Ч5.1).

Порядок, первое совпадение решает: охват «Нет данных»; способ строки; правило и его пороги;
отметка специалиста; правило сайта; правило страницы. Сбой правила изолирован:
страница — «Нет данных», `failed`, прочие идут; строка журнала — одна на проверку, без текста
исключения (L57). Срок задачи rq, ошибки базы (L9) и исключение поставщика выходят наружу.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final, Protocol

from rq.timeouts import BaseTimeoutException
from sqlalchemy.exc import SQLAlchemyError

from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.rules import Level, Rule
from ai_geo_audit.checks.site import site_verdict
from ai_geo_audit.checks.verdict import Basis, Finding, PageVerdict, Status, Verdict, fitting
from ai_geo_audit.reference.models import Coverage, Method

log = logging.getLogger("ai_geo_audit.checks")

NO_RULE: Final = "правила проверки в сервисе нет"
NO_THRESHOLD: Final = "в справочнике нет порога {}"
#: Способ строки, при котором правило не зовётся (решение ведущей 2026-12-09).
_BY_METHOD: Final[dict[str, Basis]] = {
    Method.MODEL: Basis.MODEL,
    Method.RULES_MODEL: Basis.MODEL_PART,
    Method.PLATFORMS: Basis.PLATFORMS,
}

Facts = Mapping[str, object]


class Supplier(Protocol):
    """Поставщик фактов: страницы области потоком, факты сайта, приоритетные страницы аудита.

    Что значит «собрано» и какие страницы «индексируемые» по ТЗ, решает поставщик; его
    исключение не изолируется — поток страниц после него не продолжить (A740). Пути в потоке —
    без повторов: повтор упрётся в первичный ключ вывода страницы. Базу поставщик ждёт своей
    сессией через `await_only` и строку аудита не запирает: запись этапа ждёт её замок без своего
    предела, до срока задачи.
    """

    def pages(self, row: CheckRow) -> Iterable[tuple[str, Facts | None]]: ...

    def site(self) -> Facts | None: ...

    def priority(self) -> Collection[str]: ...


def evaluate(
    row: CheckRow, *, rules: Mapping[str, Rule], facts: Supplier, marks: Mapping[str, object]
) -> Verdict:
    """Итог одной проверки: «Нет данных» с причиной или вывод правила (A734, A737–A740)."""
    rule = rules.get(row.code)
    if rule is None:
        return Verdict(row.code, _unjudged(row) or _no_data(Basis.SETUP, NO_RULE))
    reason = _unjudged(row) or _missing(row, rule)
    if reason is not None:
        return Verdict(row.code, reason)
    judge = _Judge(rule, {name: row.thresholds[name].value for name in rule.thresholds})
    unit = row.thresholds[rule.thresholds[0]].unit if rule.thresholds else None
    if rule.mark is not None:
        mark = marks.get(rule.mark)
        found = judge(None if mark is None else {rule.mark: mark}, absent=Basis.NO_MARK)
        verdict = Verdict(row.code, found, unit=unit)
    elif rule.level is Level.SITE:
        verdict = Verdict(row.code, judge(facts.site()), unit=unit)
    else:
        pages = tuple(PageVerdict(page, judge(seen)) for page, seen in facts.pages(row))
        found, counts = site_verdict(row.scope, row.share_percent, pages, priority=facts.priority())
        verdict = Verdict(row.code, found, unit=unit, tally=counts, pages=pages)
    if judge.failures:
        failures = dict(sorted(judge.failures.items()))
        log.warning(
            "сбой правила проверки",
            extra={"code": row.code, "pages": judge.failures.total(), "failures": failures},
        )
    return verdict


def _unjudged(row: CheckRow) -> Finding | None:
    """Охват «Нет данных» и способ строки, при котором правило не зовётся, — оба по ТЗ."""
    if row.coverage is Coverage.NO_DATA:
        return _no_data(Basis.NO_SOURCE)
    basis = _BY_METHOD.get(row.method)
    return None if basis is None else _no_data(basis)


def _missing(row: CheckRow, rule: Rule) -> Finding | None:
    """Первый порог, который читает правило, а строка не даёт (A739)."""
    for name in rule.thresholds:
        if name not in row.thresholds:
            return _no_data(Basis.SETUP, NO_THRESHOLD.format(name))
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


# проба: файл в диффе, не сливать
