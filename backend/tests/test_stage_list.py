"""Страж боевого списка этапов воркера (Ч4.5, К1, Р17): аудит не станет «готов» без итогов
проверок, а файл не соберётся раньше них. Подставные списки — параметром сверки, модуль воркера не
портится."""

from __future__ import annotations

import pytest

from ai_geo_audit.worker import crawl
from ai_geo_audit.worker.stage_list import STAGES

#: Имена этапов. Своё имя «проверок» этап получит со своей поставкой: назовут иначе — страж красный,
#: пока «обход» или «файл» в списке, и имя правится здесь.
CRAWL, CHECKS, FILE = crawl.STAGE.name, "checks", "file"
NO_CHECKS_AFTER = "обход без проверок после него"
NO_CHECKS_BEFORE = "файл без проверок перед ним"


def problems(names: list[str]) -> list[str]:
    """Нарушения порядка: у «обхода» где-то после него — «проверки», у «файла» они уже были. Между
    «обходом» и «проверками» могут стоять другие этапы."""
    found = []
    if CRAWL in names and CHECKS not in names[names.index(CRAWL) :]:
        found.append(NO_CHECKS_AFTER)
    if FILE in names and CHECKS not in names[: names.index(FILE)]:
        found.append(NO_CHECKS_BEFORE)
    return found


def test_the_production_list_keeps_checks_after_crawl_before_file() -> None:
    """К1, без номера: настоящий список воркера — нарушений нет; пустой — тоже."""
    assert problems([stage.name for stage in STAGES]) == []


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        pytest.param([], [], id="empty"),
        pytest.param(["crawl", "checks"], [], id="crawl-checks"),
        pytest.param(["crawl", "speed", "checks", "file"], [], id="others-between"),
        pytest.param(["crawl"], [NO_CHECKS_AFTER], id="crawl-alone"),
        pytest.param(["checks", "crawl"], [NO_CHECKS_AFTER], id="checks-first"),
        pytest.param(["crawl", "file", "checks"], [NO_CHECKS_BEFORE], id="file-before-checks"),
        pytest.param(["crawl", "file"], [NO_CHECKS_AFTER, NO_CHECKS_BEFORE], id="no-checks"),
        pytest.param(["file"], [NO_CHECKS_BEFORE], id="file-alone"),
    ],
)
def test_the_guard_names_each_broken_order(names: list[str], expected: list[str]) -> None:
    """К1, без номера: каждый негодный порядок назван, годный — нет."""
    assert problems(names) == expected
