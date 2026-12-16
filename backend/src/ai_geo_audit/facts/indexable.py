"""Индексируемая страница (Ч5.2б): исход записи «прочитана», нет `noindex` в директивах, canonical
пуст или первый ведёт на свой путь. Иначе — причины по порядку: «не прочитана: <исход>»,
«noindex», «canonical на другую страницу: <путь>», «canonical не на страницу сайта». Прочитанная
страница без фактов — без причин: данных о директивах и canonical нет.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from ai_geo_audit.crawl.page_fetch import Outcome

NOT_READ: Final = "не прочитана: {}"
NOINDEX: Final = "noindex"
ELSEWHERE: Final = "canonical на другую страницу: {}"
FOREIGN: Final = "canonical не на страницу сайта"
#: Слова исходов записи страниц, кроме «прочитана».
OUTCOMES: Final = {
    Outcome.NOT_HTML: "не HTML",
    Outcome.ERROR: "ошибка ответа",
    Outcome.REDIRECT: "перенаправление",
    Outcome.FAILED: "запрос не удался",
}


def reasons(path: str, outcome: Outcome, facts: Mapping[str, Any] | None) -> list[str]:
    """Причины неиндексируемой страницы по порядку; индексируемая — пусто."""
    if outcome != Outcome.READ:
        return [NOT_READ.format(OUTCOMES[outcome])]
    if facts is None:
        return []
    found = [NOINDEX] if facts.get("robots", {}).get("noindex") else []
    canonicals = facts.get("canonicals", [])
    if canonicals:
        target = canonicals[0].get("path")
        if target is None:
            found.append(FOREIGN)
        elif target != path:
            found.append(ELSEWHERE.format(target))
    return found
