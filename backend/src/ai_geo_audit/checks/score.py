"""Оценка блока и сайта по парам «важность — статус» и правилу оценки (Ч5.1).

Правило — веса уровней важности и доля веса у «Внимания» (`ScoreRule`; запись «Правило оценки»
реестра настроек, версия 0 — из окружения): «ОК» — весь вес, «Внимание» — доля, «Ошибка» — ноль;
«Нет данных» в расчёт не входит. Счёт — точной дробью; оценка — целое 0–100, половина — вверх:
`round` Python округляет её к чётному (A735). Блок — проверки одного `block` редакции, сайт — все.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import Final, NamedTuple

from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reference.models import Importance, Method

#: Правило не по уровням важности. Значение реестра уже сверено при разборе
#: (`audit_params.weights_of`); здесь — граница словаря, собранного мимо реестра.
RULE_LEVELS: Final = "правило оценки — веса не по уровням важности"
_LEVELS: Final = frozenset(level.value for level in Importance)


@dataclass(frozen=True, slots=True)
class ScoreRule:
    """Веса уровней важности и доля веса у «Внимания» — строго между нулём и единицей."""

    weights: Mapping[Importance, int]
    middle: Fraction

    @classmethod
    def of(cls, value: Mapping[str, object]) -> ScoreRule:
        """Правило из значения записи реестра (`settings.values.current`, «score_rule»): веса — по
        каждому уровню важности, без лишних; иначе `ValueError` без значений."""
        weights, share = value["weights"], value["middle_share"]
        if not isinstance(weights, Mapping) or set(weights) != _LEVELS:
            raise ValueError(RULE_LEVELS)
        return cls(
            {Importance(level): int(weights[level]) for level in _LEVELS}, Fraction(str(share))
        )


class Score(NamedTuple):
    """Оценка 0–100 (нет — проверенных нет) и «проверено N из M»."""

    value: int | None
    checked: int
    total: int

    @property
    def words(self) -> str:
        """«проверено N из M»: N — с «ОК», «Внимание» или «Ошибкой», M — все."""
        return f"проверено {self.checked} из {self.total}"


def score(pairs: Iterable[tuple[Importance, Status]], rule: ScoreRule) -> Score:
    """Оценка по парам «важность — статус» и правилу; ни одной проверенной — оценки нет."""
    share = {Status.OK: Fraction(1), Status.ATTENTION: rule.middle, Status.ERROR: Fraction(0)}
    earned, possible, checked, total = Fraction(0), 0, 0, 0
    for importance, status in pairs:
        total += 1
        if status is Status.NO_DATA:
            continue
        checked += 1
        weight = rule.weights[importance]
        earned += weight * share[status]
        possible += weight
    if not checked:
        return Score(None, checked, total)
    return Score(math.floor(100 * earned / possible + Fraction(1, 2)), checked, total)


def scored(method: Method, status: Status) -> Status:
    """Статус строки для оценки: у «правила + модель» до Части 6 — «Нет данных», у прочих —
    свой (Ч5.5а): иначе оценка брала бы у таких строк одни неудачи — их «ОК» не бывает."""
    return Status.NO_DATA if method is Method.RULES_MODEL else status
