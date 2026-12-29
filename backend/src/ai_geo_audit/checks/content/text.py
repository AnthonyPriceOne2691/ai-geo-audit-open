"""Массовая генерация, код 18, и alt-тексты, код 20.1 (спека Ч5.5, п. 5–6).

Текст страницы совпадает с текстом других индексируемых страниц — «Ошибка». Картинки без `alt` —
«Ошибка» со счётом; картинок нет — странице проверка не подходит. `alt=""` — с `alt`, как в Ч5.2.
Вида `measure` правила не дают: порогов у них нет.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from ai_geo_audit.checks.basis import number
from ai_geo_audit.checks.content.markup import count
from ai_geo_audit.checks.verdict import Basis, Finding, Status


def same_text(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Правило 18. Без счётчика — «Нет данных», ноль — «ОК», есть повторы — «Ошибка»."""
    same = count(facts.get("same_text"))
    if same is None:
        return Finding(Status.NO_DATA, Basis.EMPTY)
    if same:
        return Finding(
            Status.ERROR, Basis.FINDING, detail=f"тот же текст у других страниц: {number(same)}"
        )
    return Finding(Status.OK, Basis.FINDING)


def alt(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Вывод правила 20.1: значение — картинок без `alt`, деталь «без alt: N из M»."""
    images = facts.get("images")
    found = images if isinstance(images, Mapping) else {}
    total, missing = count(found.get("count")), count(found.get("no_alt"))
    if not total or missing is None:
        return Finding(Status.NO_DATA, Basis.EMPTY)
    status = Status.ERROR if missing else Status.OK
    detail = f"без alt: {number(missing)} из {number(total)}"
    return Finding(status, Basis.FINDING, Decimal(missing), detail=detail)
