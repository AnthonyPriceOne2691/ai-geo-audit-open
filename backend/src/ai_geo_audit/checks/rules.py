"""Реестр правил и сверка «порог — правило» и «правило — область» (Ч2.1:203–205; Ч5.1, A739, A763).

Правило — код, уровень (страница или сайт), суждение «факты, пороги → вывод», имена порогов, которые
оно читает, необязательная отметка специалиста (колонка аудита Ч3.1в) и набор страниц правила
страницы: индексируемые или все записанные (Ч5.2б). Боевой реестр `RULES` — в `checks/registry.py`:
правила — Ч5.3–Ч5.5; тесты дают свой.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.reference.models import UNIT_WORDS, Scope, Unit

#: Строки сверки (Ч2.1:203–205): «пока не участвует» — метка экрана Ч2.4.
IDLE: Final = "пока не участвует"
WAITS: Final = "правило ждёт порог"
ORPHAN: Final = "правило без строки"
#: Правило не по области строки (A763): у строки «сайт» — правило страницы; у строки области
#: страниц — правило сайта или с отметкой: такой итог не несёт счёта страниц.
OFF_AREA: Final = "правило не по области строки"

#: Суждение: факты страницы или сайта (у правила с отметкой — её значение) и пороги → вывод.
Judge = Callable[[Mapping[str, object], Mapping[str, Decimal]], Finding]

#: Факт `outcome` у страницы, которую обход прочитал; прочие исходы — запись без фактов разбора.
READ: Final = "read"


class Level(StrEnum):
    PAGE = "page"
    SITE = "site"


class PageSet(StrEnum):
    """Какие страницы области судит правило страницы: содержание — у индексируемых; коды, `noindex`
    и canonical — у всех записанных, иначе своего дефекта правило не увидит."""

    INDEXABLE = "indexable"
    RECORDED = "recorded"


@dataclass(frozen=True, slots=True)
class Rule:
    """Правило: код, уровень, суждение, пороги, которые оно читает, отметка аудита и набор страниц
    (у правила страницы)."""

    code: str
    level: Level
    judge: Judge
    thresholds: tuple[str, ...] = ()
    mark: str | None = None
    pages: PageSet = PageSet.INDEXABLE


def on_read(judge: Judge, facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Суждение только о прочитанной странице: исход обхода есть и не `read` — «Нет данных»,
    `not_collected`: тегов и текста такой страницы никто не видел (Ч5.5, п. 2)."""
    if facts.get("outcome", READ) != READ:
        return Finding(Status.NO_DATA, Basis.NOT_COLLECTED)
    return judge(facts, limits)


_SUFFIX_UNITS: Final = {
    "_s": Unit.SECONDS,
    "_ms": Unit.MILLISECONDS,
    "_mb": Unit.MEGABYTES,
}


def _expected_unit(name: str) -> Unit:
    """Единица по имени порога. В образце Ф5 Ч5.1 секунды названы `max_seconds`."""
    if name == "max_seconds":
        return Unit.SECONDS
    for suffix, unit in _SUFFIX_UNITS.items():
        if name.endswith(suffix):
            return unit
    return Unit.NUMBER


def unit_errors(row: CheckRow, names: tuple[str, ...]) -> Iterable[str]:
    """№2480. Несовпадения единиц в порядке порогов правила. Пропуски сверяются отдельно."""
    for name in names:
        threshold = row.thresholds.get(name)
        if threshold is None:
            continue
        expected = _expected_unit(name)
        if threshold.unit != expected:
            wanted = UNIT_WORDS[expected] or "число"
            actual = UNIT_WORDS[threshold.unit] or "число"
            yield f"порог {name} — ожидается {wanted}, в справочнике {actual}"


def reconcile(rows: Iterable[CheckRow], rules: Mapping[str, Rule]) -> list[str]:
    """Сверка (A739, A763): порог, который правило не читает; порог, которого правило ждёт, а
    строка не даёт; неверная единица порога; правило не по области строки; правило без строки."""
    lines: list[str] = []
    codes: set[str] = set()
    for row in rows:
        codes.add(row.code)
        rule = rules.get(row.code)
        wanted = () if rule is None else rule.thresholds
        lines += [f"{IDLE}: {row.code} · {name}" for name in row.thresholds if name not in wanted]
        lines += [f"{WAITS}: {row.code} · {name}" for name in wanted if name not in row.thresholds]
        lines += [f"{row.code} · {detail}" for detail in unit_errors(row, wanted)]
        if rule is not None and _by_pages(rule) != (row.scope is not Scope.SITE):
            lines.append(f"{OFF_AREA}: {row.code}")
    return lines + [f"{ORPHAN}: {code}" for code in rules if code not in codes]


def _by_pages(rule: Rule) -> bool:
    """Правило страниц: уровень «страница» и без отметки — его итог несёт счёт страниц."""
    return rule.level is Level.PAGE and rule.mark is None
