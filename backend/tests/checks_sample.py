"""Ф5 спеки Ч5.1 — выдуманный справочник тестов движка проверок: строки Ф формата 2 (`SAMPLE_V2`
Ч2.1в) и строки `95`–`99.1`; реестр Т и поставщик П. Без утверждений (L249): строки, правила и
поставщика берут тесты пакета `checks`.

`reference_sample` не правится (L381): Ф5 — свой модуль. Тексты — слова-заглушки.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from reference_sample import SAMPLE_V2, row

from ai_geo_audit.checks.grade import Bound, grade
from ai_geo_audit.checks.rows import CheckRow, Threshold
from ai_geo_audit.checks.rules import Judge, Level, PageSet, Rule
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.reference.models import Coverage, Importance, Method, Scope, Unit

Facts = Mapping[str, object]
Limits = Mapping[str, Decimal]

#: Ф5: Ф формата 2 и строки `95` — способ `model`; `96` — `rules_model`; `97` — `platforms`,
#: «сайт»; `98` — «все страницы» с долей `row()`, «Низкий приоритет», условные пороги
#: `attention_mb` 7 и `max_mb` 9 МБ; `99` и `99.1` — «сайт», отметки специалиста.
F5: list[dict[str, Any]] = [
    *SAMPLE_V2,
    row("95", method="model"),
    row("96", method="rules_model"),
    row("97", method="platforms", scope="site", share_percent=None),
    row(
        "98",
        importance="low",
        params=[
            {"name": "attention_mb", "value": Decimal("7"), "unit": "mb"},
            {"name": "max_mb", "value": Decimal("9"), "unit": "mb"},
        ],
    ),
    row("99", scope="site", share_percent=None),
    row("99.1", scope="site", share_percent=None),
]
BY_CODE: dict[str, dict[str, Any]] = {item["code"]: item for item in F5}


def scope(code: str) -> Scope:
    """Область строки Ф5."""
    return Scope(BY_CODE[code]["scope"])


def share(code: str) -> Decimal | None:
    """Доля строки Ф5, у «сайта» — нет."""
    share_percent: Decimal | None = BY_CODE[code]["share_percent"]
    return share_percent


def threshold(code: str, name: str) -> Decimal:
    """Значение порога строки Ф5 по имени."""
    value: Decimal = next(item["value"] for item in BY_CODE[code]["params"] if item["name"] == name)
    return value


def unit(code: str) -> Unit:
    """Единица порогов строки Ф5: у `92` — секунды, у `98` — мегабайты."""
    return Unit(BY_CODE[code]["params"][0]["unit"])


def check_row(code: str, **changes: Any) -> CheckRow:
    """Строка Ф5 `code` для движка — с правками `changes` полей строки; пороги — по имени."""
    item = BY_CODE[code] | changes
    return CheckRow(
        code=item["code"],
        block=item["block"],
        method=Method(item["method"]),
        coverage=Coverage(item["coverage"]),
        importance=Importance(item["importance"]),
        scope=Scope(item["scope"]),
        share_percent=item["share_percent"],
        thresholds={p["name"]: Threshold(p["value"], Unit(p["unit"])) for p in item["params"]},
        recommendation=item["recommendation"],
    )


def registry() -> tuple[dict[str, Rule], Counter[str]]:
    """Реестр Т — свежий, и счёт вызовов его правил по коду: «правило не звалось» — ноль счёта."""
    calls: Counter[str] = Counter()

    def rule(code: str, level: Level, judge: Judge, *names: str, mark: str | None = None) -> Rule:
        def counted(facts: Facts, limits: Limits) -> Finding:
            calls[code] += 1
            return judge(facts, limits)

        return Rule(code, level, counted, names, mark)

    rules = {
        "91": rule("91", Level.SITE, _robots),
        "92": rule("92", Level.PAGE, _lcp, "max_seconds"),
        **{code: rule(code, Level.PAGE, _found) for code in ("92.1", "93", "94", "96")},
        "98": rule("98", Level.PAGE, _mb, "attention_mb", "max_mb"),
        "99": rule("99", Level.SITE, _sitemap, mark="sc_sitemap_submitted"),
        "99.1": rule("99.1", Level.SITE, _bots, mark="logs_ai_bots"),
    }
    return rules, calls


def _robots(facts: Facts, _: Limits) -> Finding:
    """`91`: факт `robots` — `ok` или `broken`."""
    return Finding(Status.OK if facts["robots"] == "ok" else Status.ERROR, Basis.FINDING)


def _lcp(facts: Facts, limits: Limits) -> Finding:
    """`92`: `grade(lcp, error=max_seconds не включая)`."""
    lcp, limit = facts["lcp"], limits["max_seconds"]
    return Finding(grade(lcp, error=Bound(limit)), Basis.MEASURE, lcp, limit)


def _found(facts: Facts, _: Limits) -> Finding:
    """`92.1`, `93`, `94`, `96`: факт `ok` — «ОК» или «Ошибка»."""
    return Finding(Status.OK if facts["ok"] else Status.ERROR, Basis.FINDING)


def _mb(facts: Facts, limits: Limits) -> Finding:
    """`98`: `grade(mb, attention=attention_mb не включая, error=max_mb включая)`; порог — зоны
    значения."""
    mb, attention, error = facts["mb"], limits["attention_mb"], limits["max_mb"]
    status = grade(mb, error=Bound(error, inclusive=True), attention=Bound(attention))
    return Finding(status, Basis.MEASURE, mb, attention if status is Status.ATTENTION else error)


def _sitemap(facts: Facts, _: Limits) -> Finding:
    """`99`: отметка `sc_sitemap_submitted` — да «ОК», нет «Ошибка»."""
    yes = facts["sc_sitemap_submitted"]
    detail = "отмечено: да" if yes else "отмечено: нет"
    return Finding(Status.OK if yes else Status.ERROR, Basis.MARK, detail=detail)


def _bots(facts: Facts, _: Limits) -> Finding:
    """`99.1`: отметка `logs_ai_bots` — `served` «ОК», `blocked` «Ошибка»."""
    served = facts["logs_ai_bots"] == "served"
    detail = "ИИ-боты получают " + ("страницы" if served else "отказ")
    return Finding(Status.OK if served else Status.ERROR, Basis.MARK, detail=detail)


@dataclass(frozen=True, slots=True)
class StubSupplier:
    """Поставщик П: страницы области потоком — пары «страница — факты или None», исключение в
    потоке бросается на своём месте; факты сайта; приоритетные страницы. `asked` — наборы страниц,
    которые у него просили, по порядку (A1155)."""

    stream: Sequence[tuple[str, Facts | None] | Exception] = ()
    site_facts: Facts | None = None
    priority_pages: tuple[str, ...] = ()
    asked: list[PageSet] = field(default_factory=list)

    def pages(self, row: CheckRow, pages: PageSet) -> Iterator[tuple[str, Facts | None]]:
        self.asked.append(pages)
        for item in self.stream:
            if isinstance(item, Exception):
                raise item
            yield item

    def site(self) -> Facts | None:
        return self.site_facts

    def priority(self) -> Collection[str]:
        return self.priority_pages
