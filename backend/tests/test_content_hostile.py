"""Вредная разметка (A1482) правилам Ч5.5а — 13, 18, 20.1, 21: вывод — годный `Finding` без
исключения, строк страницы в детали нет. Шаг по `@id` правилам Ч5.5а не нужен: случай «`@id` по
кругу» судит только, что исключения нет. Время правила на странице — проба, не тест."""

from __future__ import annotations

from typing import Any

import pytest
from content_sample import article, judged, ld, page

from ai_geo_audit.checks.verdict import Finding

#: Строка страницы, которой не место в детали.
MARKER = "marker-5-5-a1482"
CODES = ("13", "18", "20.1", "21")
PEOPLE = [{"@type": "Person", "name": f"{MARKER} {n}"} for n in range(100)]
HOSTILE: dict[str, dict[str, Any]] = {
    "type_number": ld({"@type": 5, "datePublished": MARKER}),
    "type_list_of_lists": ld({"@type": [["Article"]], "datePublished": MARKER}),
    "type_object": ld({"@type": {"name": "Article"}, "datePublished": MARKER}),
    "author_hundred": ld(article(author=PEOPLE, datePublished="2026-03-01")),
    "date_list": ld(article(datePublished=["2026-03-01", MARKER])),
    "same_as_object": ld(article(sameAs={"url": MARKER})),
    "heading_nul": page(titles=[f"{MARKER}\x00"], headings=[[1, f"{MARKER}\x00"]]),
    "graph_hundred": ld(
        *(article(headline=MARKER, datePublished="2026-03-01") for _ in range(100))
    ),
    "id_loop": ld(
        article(**{"@id": "#a", "author": {"@id": "#p"}, "datePublished": MARKER}),
        {"@type": "Person", "@id": "#p", "author": {"@id": "#a"}},
    ),
    "facts_wrong_kinds": {
        "titles": MARKER,
        "headings": [MARKER, [1], [MARKER, 1]],
        "images": {"count": MARKER, "no_alt": [1]},
        "same_text": "3",
        "json_ld": {"items": MARKER},
        "microdata": [MARKER, {"type": 5}],
        "meta": [MARKER],
    },
}


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("name", list(HOSTILE))
def test_a1482_hostile_markup_never_raises(code: str, name: str) -> None:
    """A1482: `@type` числом, списком списков и объектом; сто авторов; дата списком; `sameAs`
    объектом; заголовок с NUL; сто объектов; `@id` по кругу; факты не своего вида — вывод
    годный, без исключения; строк страницы в детали нет."""
    found = judged(code, HOSTILE[name])
    assert isinstance(found, Finding)
    assert MARKER not in (found.detail or "")
