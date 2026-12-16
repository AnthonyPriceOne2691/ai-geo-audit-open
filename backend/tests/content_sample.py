"""Факты страницы и статья для тестов правил Ч5.5а: словари по набору фактов Ч5.2 (версия 1) с
ключами поставщика Ч5.2б (`same_*`). Без утверждений (L249). Тексты и даты — условные.

Оснастку Ч5.1а (`checks_sample`) не правим (L381): у правил содержания — свой модуль.
"""

from __future__ import annotations

from typing import Any, Final

from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.verdict import Finding, fitting

#: Значение правки «ключа нет»: `page(titles=DROP)` — страница без `titles`.
DROP: Final = object()


def page(**changes: Any) -> dict[str, Any]:
    """Страница A1472: title «Раз», description «Про раз», h1 «Заголовок», повторов нет; правки
    `changes` — поверх, `DROP` снимает ключ."""
    facts: dict[str, Any] = {
        "titles": ["Раз"],
        "descriptions": ["Про раз"],
        "headings": [[1, "Заголовок"], [2, "Раздел"]],
        "same_title": 0,
        "same_description": 0,
        "same_h1": 0,
    }
    facts.update(changes)
    return {key: value for key, value in facts.items() if value is not DROP}


def ld(*items: object, **facts: Any) -> dict[str, Any]:
    """Страница с объектами JSON-LD `items` в факте `json_ld` и прочими фактами `facts`."""
    return {**facts, "json_ld": {"items": list(items), "types": [], "broken": 0}}


def article(**props: object) -> dict[str, object]:
    """Объект JSON-LD типа `Article` со свойствами `props`."""
    return {"@type": "Article", **props}


def judged(code: str, facts: dict[str, Any]) -> Finding:
    """Вывод правила боевого реестра над фактами, через проверку годности движка (`fitting`):
    статус и вид — члены перечислений, числа — конечные (L407)."""
    return fitting(RULES[code].judge(facts, {}))
