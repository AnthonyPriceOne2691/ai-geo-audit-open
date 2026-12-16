"""Мета-теги, код 13 (спека Ч5.5, п. 4): title, description и h1 страницы.

Причины по порядку: «нет», «несколько», «у других страниц: N» — для title, description и h1;
«title совпадает с h1»; «description повторяет title». Пустой после сведения — «нет»; сравнение —
сведённых первых непустых значений. Есть причина — «Ошибка», `finding`; нет — «ОК», `finding`.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from decimal import Decimal

from ai_geo_audit.checks.basis import number
from ai_geo_audit.checks.content.markup import count, fold
from ai_geo_audit.checks.verdict import Basis, Finding, Status


def judge(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Вывод правила 13 над фактами страницы; пороги правило не читает."""
    tags = {
        "title": _strings(facts.get("titles")),
        "description": _strings(facts.get("descriptions")),
        "h1": _h1(facts.get("headings")),
    }
    reasons = [line for tag, found in tags.items() for line in _tag(tag, found, facts)]
    first = {tag: next((one for one in map(fold, found) if one), "") for tag, found in tags.items()}
    if first["title"] and first["title"] == first["h1"]:
        reasons.append("title совпадает с h1")
    if first["description"] and first["description"] == first["title"]:
        reasons.append("description повторяет title")
    if reasons:
        return Finding(Status.ERROR, Basis.FINDING, detail="; ".join(reasons))
    return Finding(Status.OK, Basis.FINDING)


def _tag(tag: str, found: list[str], facts: Mapping[str, object]) -> Iterator[str]:
    if not any(map(fold, found)):
        yield f"нет {tag}"
    elif len(found) > 1:
        yield f"несколько {tag}"
    same = count(facts.get(f"same_{tag}"))
    if same:
        yield f"{tag} у других страниц: {number(same)}"


def _strings(value: object) -> list[str]:
    return [one for one in value if isinstance(one, str)] if isinstance(value, list) else []


def _h1(value: object) -> list[str]:
    """Тексты заголовков первого уровня из пар «уровень, текст»."""
    pairs = value if isinstance(value, list) else []
    return [
        pair[1]
        for pair in pairs
        if isinstance(pair, list) and len(pair) == 2 and count(pair[0]) == 1
        if isinstance(pair[1], str)
    ]
