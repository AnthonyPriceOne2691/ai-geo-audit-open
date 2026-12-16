"""Мета-теги, код 13 (спека Ч5.5, п. 4): title, description и h1 страницы.

Причины по порядку: «нет», «несколько», «у других страниц: N» — для title, description и h1;
«title совпадает с h1»; «description повторяет title». Пустой после сведения — «нет»; сравнение —
сведённых первых непустых значений. Есть причина — «Ошибка», `finding`; нет — «ОК», `finding`.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from decimal import Decimal

from ai_geo_audit.checks.basis import number
from ai_geo_audit.checks.content.markup import count, fold, headings, texts
from ai_geo_audit.checks.verdict import Basis, Finding, Status


def judge(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Вывод правила 13 над фактами страницы; пороги правило не читает."""
    tags = {
        "title": texts(facts.get("titles")),
        "description": texts(facts.get("descriptions")),
        "h1": [text for level, text in headings(facts) if level == 1],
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
