"""Оценка блока и сайта (A735) по правилу оценки набора условных значений: «ОК» — весь вес,
«Внимание» — доля, «Ошибка» — ноль, «Нет данных» вне расчёта; половина — вверх; «проверено N из M»;
ни одной проверенной — оценки нет. Ожидания посчитаны руками точной дробью по весам и доле
наборов `params_sample`, а не вызовом `score`."""

from __future__ import annotations

import params_sample
import pytest

from ai_geo_audit.checks.score import RULE_LEVELS, ScoreRule, score
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reference.models import Importance

CRITICAL, IMPORTANT, LOW = Importance.CRITICAL, Importance.IMPORTANT, Importance.LOW
FIRST = [
    (CRITICAL, Status.OK),
    (CRITICAL, Status.ATTENTION),
    (IMPORTANT, Status.ERROR),
    (IMPORTANT, Status.OK),
    (LOW, Status.OK),
    (LOW, Status.NO_DATA),
]
#: Ровно половина процента: «Внимание» и две «Ошибки» у одного уровня.
HALF = [(CRITICAL, Status.ATTENTION), (CRITICAL, Status.ERROR), (CRITICAL, Status.ERROR)]
NOTHING = [(CRITICAL, Status.NO_DATA), (IMPORTANT, Status.NO_DATA), (LOW, Status.NO_DATA)]


def rule(sample: params_sample.Sample) -> ScoreRule:
    """Правило оценки набора — как его отдаёт запись реестра."""
    return ScoreRule.of(
        {"weights": sample.score_weights, "middle_share": sample.score_middle_share}
    )


@pytest.mark.parametrize(
    ("pairs", "value", "words"),
    [
        (FIRST, 67, "проверено 5 из 6"),
        (HALF, 13, "проверено 3 из 3"),
        (NOTHING, None, "проверено 0 из 3"),
        (FIRST + HALF, 42, "проверено 8 из 9"),
    ],
)
def test_a735_score(pairs: list[tuple[Importance, Status]], value: int | None, words: str) -> None:
    """A735, первый набор: (9 + 9 × доля + 5 + 4) / 32 — 66,8 — 67, «проверено 5 из 6»;
    9 × доля / 27 — 12,5 — 13, половина вверх (`round` дал бы 12); три «Нет данных» — оценки нет,
    «проверено 0 из 3»; два блока вместе — (21,375 + 3,375) / (32 + 27) — 42, «проверено 8 из 9»."""
    result = score(pairs, rule(params_sample.ONE))
    assert (result.value, result.words) == (value, words)


def test_a735_the_second_set_gives_another_score() -> None:
    """A735, второй набор — разный исход: те же пары первого случая — (8 + 8 × доля + 7 + 5) / 35 —
    71, а не 67; правило читается из набора, а не из кода."""
    two, one = score(FIRST, rule(params_sample.TWO)), score(FIRST, rule(params_sample.ONE))
    assert (two.value, one.value) == (71, 67)


@pytest.mark.parametrize(
    "weights",
    [
        {"critical": 9, "important": 5},
        {"critical": 9, "important": 5, "low": 4, "extra": 1},
    ],
    ids=["level-missing", "level-extra"],
)
def test_rule_must_name_every_importance_level_and_nothing_else(weights: dict[str, int]) -> None:
    """Без номера: веса без одного уровня или с лишним — отказ «не по уровням важности», без
    значений: у словаря, собранного мимо реестра настроек, уровни судит сама оценка."""
    with pytest.raises(ValueError, match=RULE_LEVELS):
        ScoreRule.of({"weights": weights, "middle_share": params_sample.ONE.score_middle_share})
