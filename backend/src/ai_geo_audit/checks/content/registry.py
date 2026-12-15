"""Правила содержания в реестре: код строки справочника, уровень и суждение (Ч5.5, п. 2). Порогов
и отметок у них нет. Каждое судит только прочитанную страницу — через `on_read`, одним местом на
все. Боевой реестр собирает `checks/registry.py`."""

from __future__ import annotations

from functools import partial
from typing import Final

from ai_geo_audit.checks.content import dates, meta, text
from ai_geo_audit.checks.rules import Judge, Level, Rule, on_read

_JUDGES: Final[tuple[tuple[str, Judge], ...]] = (
    ("13", meta.judge),
    ("18", text.same_text),
    ("20.1", text.alt),
    ("21", dates.judge),
)
RULES: Final[tuple[Rule, ...]] = tuple(
    Rule(code, Level.PAGE, partial(on_read, judge)) for code, judge in _JUDGES
)
