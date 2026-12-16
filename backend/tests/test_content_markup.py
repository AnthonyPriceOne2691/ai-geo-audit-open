"""Чтение разметки для правил содержания (без номера, спека Ч5.5, п. 3): имя типа, вложенность на
один уровень, сведение строк и счёт из фактов."""

from __future__ import annotations

import pytest
from content_sample import ld

from ai_geo_audit.checks.content.markup import count, fold, microdata_types, objects

WANTED = frozenset({"Article"})


@pytest.mark.parametrize(
    ("kind", "found"),
    [
        ("Article", True),
        ("https://schema.org/Article", True),
        ("http://example.org/terms#Article", True),
        (["WebPage", "Article"], True),
        ("article", False),
        ("https://schema.org/Article/", False),
        (None, False),
    ],
)
def test_type_name_is_after_the_last_slash_or_hash(kind: object, found: bool) -> None:
    """Имя типа JSON-LD и Microdata — после последнего `/` или `#`, регистр значим; список типов —
    любой из них."""
    item = {"@type": kind}
    assert objects(ld(item), WANTED) == ([item] if found else [])
    if isinstance(kind, str):
        seen = microdata_types({"microdata": [{"type": kind, "props": []}]})
        assert (not seen.isdisjoint(WANTED)) is found


def test_nested_objects_on_one_level_in_order() -> None:
    """Вложенный объект берётся сам и в списке, на один уровень; порядок — объект, затем его
    вложенные; глубже — нет."""
    inner, listed, deep = ({"@type": "Article", "name": name} for name in ("a", "b", "c"))
    outer = {"@type": "WebPage", "mainEntity": inner, "hasPart": [listed, "строка"]}
    top = {"@type": "Article", "name": "d"}
    buried = {"@type": "WebPage", "isPartOf": {"@type": "WebSite", "hasPart": deep}}
    assert objects(ld(outer, buried, top), WANTED) == [inner, listed, top]


def test_fold_collapses_spaces_edges_and_case() -> None:
    """Сведение: любые пробелы — один, края сняты, регистр — `casefold`."""
    assert fold("\t Раз  \n ДВА ") == "раз два"
    assert fold("STRASSE") == fold("straße")


@pytest.mark.parametrize(
    ("value", "expected"), [(0, 0), (3, 3), (-1, None), (True, None), ("3", None), (None, None)]
)
def test_count_is_a_whole_number_from_zero(value: object, expected: int | None) -> None:
    """Счёт — целое от нуля; `bool`, строка и меньше нуля — нет счёта."""
    assert count(value) == expected
