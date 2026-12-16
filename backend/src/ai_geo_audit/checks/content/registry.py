"""Правила содержания в реестре: код строки справочника, уровень и суждение (Ч5.5, п. 2). Порогов
и отметок у них нет. Каждое судит только прочитанную страницу — через `on_read`, одним местом на
все. Боевой реестр собирает `checks/registry.py`."""

from __future__ import annotations

from functools import partial
from typing import Final

from ai_geo_audit.checks.content import company, dates, headings, meta, people, text
from ai_geo_audit.checks.rules import Judge, Level, Rule, on_read

_JUDGES: Final[tuple[tuple[str, Judge], ...]] = (
    ("13", meta.judge),
    ("13.3", people.persons),
    ("15.1", headings.questions),
    ("15.2", headings.summaries),
    ("18", text.same_text),
    ("20", people.author),
    ("20.1", text.alt),
    ("21", dates.judge),
    ("22", company.contacts),
    ("23", company.policies),
    ("34", company.places),
)
RULES: Final[tuple[Rule, ...]] = tuple(
    Rule(code, Level.PAGE, partial(on_read, judge)) for code, judge in _JUDGES
)
