"""Реестр правил и сверка «порог — правило» (Ч2.1:203–205; Ч5.1, A739).

Правило — код, уровень (страница или сайт), суждение «факты, пороги → вывод», имена порогов, которые
оно читает, и необязательная отметка специалиста (колонка аудита Ч3.1в). Боевой реестр `RULES`
пуст: правила — Ч5.3–Ч5.5; тесты дают свой.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.verdict import Finding

#: Строки сверки (Ч2.1:203–205): «пока не участвует» — метка экрана Ч2.4.
IDLE: Final = "пока не участвует"
WAITS: Final = "правило ждёт порог"
ORPHAN: Final = "правило без строки"

#: Суждение: факты страницы или сайта (у правила с отметкой — её значение) и пороги → вывод.
Judge = Callable[[Mapping[str, object], Mapping[str, Decimal]], Finding]


class Level(StrEnum):
    PAGE = "page"
    SITE = "site"


@dataclass(frozen=True, slots=True)
class Rule:
    """Правило: код, уровень, суждение, пороги, которые оно читает, и отметка аудита."""

    code: str
    level: Level
    judge: Judge
    thresholds: tuple[str, ...] = ()
    mark: str | None = None


#: Боевой реестр: правила кладут Ч5.3–Ч5.5.
RULES: Final[Mapping[str, Rule]] = MappingProxyType({})


def reconcile(rows: Iterable[CheckRow], rules: Mapping[str, Rule]) -> list[str]:
    """Сверка (A739): порог, который правило не читает; порог, которого правило ждёт, а строка
    не даёт; правило без строки."""
    lines: list[str] = []
    codes: set[str] = set()
    for row in rows:
        codes.add(row.code)
        rule = rules.get(row.code)
        wanted = () if rule is None else rule.thresholds
        lines += [f"{IDLE}: {row.code} · {name}" for name in row.thresholds if name not in wanted]
        lines += [f"{WAITS}: {row.code} · {name}" for name in wanted if name not in row.thresholds]
    return lines + [f"{ORPHAN}: {code}" for code in rules if code not in codes]
