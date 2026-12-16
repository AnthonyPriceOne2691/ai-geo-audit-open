"""Слова пути страниц «О компании» и «Контакты» — договор с видом страницы Ч5.4 (A1486)."""

from __future__ import annotations

import pytest

from ai_geo_audit.checks.content.company import (
    ABOUT_WORDS,
    CONTACT_WORDS,
    has_words,
    path_words,
)


@pytest.mark.parametrize(
    ("path", "words"),
    [
        ("/About-Us/", ("about", "us")),
        ("/about.html", ("about", "html")),
        ("/aboutblank", ("aboutblank",)),
        ("/", ()),
    ],
    ids=["case", "extension", "glued", "root"],
)
def test_a1486_path_words(path: str, words: tuple[str, ...]) -> None:
    """A1486: путь режется по `/`, `-`, `_` и `.`, регистр сводится, пустых частей нет."""
    assert path_words(path) == words


@pytest.mark.parametrize(
    ("path", "element", "start", "found"),
    [
        ("/company/about-us", "about-us", False, True),
        ("/company/about-us", "about-us", True, False),
        ("/company/about-us", "us-about", False, False),
        ("/about.html", "about", True, True),
        ("/aboutblank", "about", False, False),
    ],
    ids=["inside", "not_first", "order", "first", "glued"],
)
def test_a1486_has_words(path: str, element: str, start: bool, found: bool) -> None:
    """A1486: слова элемента идут подряд среди слов пути, с `start=True` — с первого слова."""
    assert has_words(path_words(path), element, start=start) is found


def test_a1486_has_words_looks_inside_the_path_by_default() -> None:
    """A1486: элемент `about-us` в `/company/about-us` без `start` — да, хотя он не с первого
    слова."""
    assert has_words(path_words("/company/about-us"), "about-us") is True


@pytest.mark.parametrize(
    ("path", "words"),
    [
        ("/o_nas", ("o", "nas")),
        ("/catalog?page=about", ("catalog",)),
        ("/contacts?from=menu-top", ("contacts",)),
    ],
    ids=["underscore", "word_in_query", "query_after_word"],
)
def test_path_words_read_the_path_without_its_query(path: str, words: tuple[str, ...]) -> None:
    """Сверх примеров: «_» — граница слова; запрос ссылки (у пути страницы он есть) слов не даёт и
    к последнему слову не липнет."""
    assert path_words(path) == words


@pytest.mark.parametrize(
    ("path", "element"),
    [("/about", "about-us"), ("/about-the-us", "about-us"), ("/", "about"), ("/about", "")],
    ids=["shorter", "with_a_gap", "no_words", "empty_element"],
)
def test_has_words_needs_the_whole_element_in_a_row(path: str, element: str) -> None:
    """Сверх примеров: слов пути меньше, между словами элемента — чужое, слов нет, элемент пуст —
    совпадения нет ни внутри, ни с первого слова."""
    words = path_words(path)
    assert (has_words(words, element), has_words(words, element, start=True)) == (False, False)


@pytest.mark.parametrize("element", [*ABOUT_WORDS, *CONTACT_WORDS])
def test_each_listed_element_is_found_by_its_own_path(element: str) -> None:
    """Сверх примеров: элемент списка записан словами пути — своя страница `/<элемент>` находится
    с первого слова."""
    assert has_words(path_words(f"/{element}"), element, start=True) is True


def test_the_lists_do_not_share_an_element() -> None:
    """Сверх примеров: один путь — один вид страницы: общих элементов у списков нет."""
    assert set(ABOUT_WORDS) & set(CONTACT_WORDS) == set()
