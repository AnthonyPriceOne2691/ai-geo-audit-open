"""Страж названий этапов (Ч3.9а; A960): у каждого этапа списка воркера название равно
`TITLES[имя]`, лишних имён в `TITLES` нет. `api` не читает `worker` (слои), поэтому названия для
показа лежат в `audits/stage_names.py`, а сверку с воркером держит этот тест. Подставные списки —
параметром сверки, модуль воркера не портится."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol

import pytest

from ai_geo_audit.audits.stage_names import TITLES
from ai_geo_audit.worker.stage_list import STAGES


class Named(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def title(self) -> str: ...


class Fake:
    """Этап для подстановки: имя и название, функции этапа сверке не нужно."""

    def __init__(self, name: str, title: str) -> None:
        self.name = name
        self.title = title


def problems(stages: Sequence[Named], titles: Mapping[str, str]) -> list[str]:
    """Расхождения: имя этапа, чьё название не равно `titles[имя]` или которого там нет; затем
    «лишнее имя: …» — по именам `titles` без этапа, по алфавиту."""
    found = [stage.name for stage in stages if titles.get(stage.name) != stage.title]
    names = {stage.name for stage in stages}
    return found + [f"лишнее имя: {name}" for name in sorted(set(titles) - names)]


def test_a960_worker_stages_and_titles_agree() -> None:
    """A960: настоящий список этапов воркера против настоящих `TITLES` — расхождений нет."""
    assert problems(STAGES, TITLES) == []


@pytest.mark.parametrize(
    ("stages", "titles", "expected"),
    [
        pytest.param([], {}, [], id="empty"),
        pytest.param([Fake("crawl", "Обход сайта")], {"crawl": "Обход сайта"}, [], id="same"),
        pytest.param([Fake("crawl", "Обход сайта")], {}, ["crawl"], id="title-missing"),
        pytest.param(
            [Fake("crawl", "Обход")], {"crawl": "Обход сайта"}, ["crawl"], id="title-differs"
        ),
        pytest.param([], {"crawl": "Обход сайта"}, ["лишнее имя: crawl"], id="extra-name"),
        pytest.param(
            [Fake("crawl", "Обход сайта"), Fake("check", "Проверки")],
            {"crawl": "Обход", "zeta": "Z", "alpha": "A"},
            ["crawl", "check", "лишнее имя: alpha", "лишнее имя: zeta"],
            id="all-at-once",
        ),
    ],
)
def test_a960_guard_names_each_mismatch(
    stages: list[Fake], titles: dict[str, str], expected: list[str]
) -> None:
    """A960: пустой список — зелёный; название не из `TITLES` — красный с именем этапа; имя в
    `TITLES` без этапа — красный «лишнее имя»."""
    assert problems(stages, titles) == expected
