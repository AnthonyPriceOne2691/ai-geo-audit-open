"""Боевой реестр правил: модули правил — списком в коде, один код — одно правило (спека Ч5.5,
п. 2; спека Ч5.4, вопрос 9).

Модуль правил отдаёт кортеж `RULES`; модуль по имени из данных или окружения не ищется. Повтор
кода — отказ сборки при импорте, тихой перезаписи нет.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from types import MappingProxyType, ModuleType
from typing import Final

from ai_geo_audit.checks import navigation
from ai_geo_audit.checks.content import registry as content
from ai_geo_audit.checks.rules import Rule
from ai_geo_audit.checks.rules_tech import registry as tech
from ai_geo_audit.checks.verdict import CheckRefusedError

REPEAT: Final = "повтор кода правила: {}"


def build(modules: Iterable[ModuleType]) -> Mapping[str, Rule]:
    """Словарь «код → правило» по `RULES` модулей в их порядке; повтор кода — отказ."""
    rules: dict[str, Rule] = {}
    for module in modules:
        for rule in module.RULES:
            if rule.code in rules:
                raise CheckRefusedError(REPEAT.format(rule.code))
            rules[rule.code] = rule
    return MappingProxyType(rules)


MODULES: Final = (content, navigation, tech)
RULES: Final[Mapping[str, Rule]] = build(MODULES)
