"""Признаки заголовков: разговорные запросы, код 15.1, и блоки резюме, код 15.2 (спека Ч5.5, п. 12).

Сравнение — словами целиком после сведения регистра: «Какао» — не вопрос, «Итоговая цена» — не
вывод. Решающих причин нет: вывод — «ОК» со счётом.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Final

from ai_geo_audit.checks.basis import number
from ai_geo_audit.checks.content.markup import fold, headings
from ai_geo_audit.checks.verdict import Basis, Finding, Status

QUESTION_WORDS: Final = (
    "где",
    "зачем",
    "как",
    "какая",
    "какие",
    "каким",
    "какого",
    "какое",
    "какой",
    "когда",
    "кто",
    "куда",
    "можно",
    "откуда",
    "почему",
    "сколько",
    "чем",
    "что",
    "can",
    "how",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
)
SUMMARY_WORDS: Final = (
    "в двух словах",
    "вывод",
    "выводы",
    "главное",
    "заключение",
    "итог",
    "итоги",
    "коротко",
    "кратко",
    "резюме",
    "conclusion",
    "in short",
    "key takeaways",
    "summary",
    "takeaways",
    "tl;dr",
)
_WORD: Final = re.compile(r"\w+")


def questions(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Признак кода 15.1: h2, что кончаются на «?» или начинаются вопросительным словом."""
    second = [text for level, text in headings(facts) if level == 2]
    found = sum(fold(text).endswith("?") or _opens(text, QUESTION_WORDS) for text in second)
    detail = f"вопросов среди h2: {number(found)} из {number(len(second))}"
    return Finding(Status.OK, Basis.FINDING, Decimal(found), detail=detail)


def summaries(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Признак кода 15.2: заголовки любого уровня, что начинаются словом или оборотом вывода."""
    found = sum(_opens(text, SUMMARY_WORDS) for _, text in headings(facts))
    detail = f"заголовков с выводом: {number(found)}"
    return Finding(Status.OK, Basis.FINDING, Decimal(found), detail=detail)


def _opens(text: str, phrases: tuple[str, ...]) -> bool:
    """Первые слова текста — оборот из списка; знаки между словами не в счёт."""
    words = _WORD.findall(fold(text))
    wanted = map(_WORD.findall, phrases)
    return any(words[: len(phrase)] == phrase for phrase in wanted)
