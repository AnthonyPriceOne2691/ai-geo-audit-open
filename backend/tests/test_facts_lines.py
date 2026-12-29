"""№2468, п. 2. Видимые границы строк в заголовках и выводы правил содержания."""

from __future__ import annotations

import hashlib
from decimal import Decimal

import pytest
from content_sample import judged
from facts_sample import facts

from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.facts.collect import collect, squeezed
from ai_geo_audit.facts.page import FACTS_VERSION


@pytest.mark.parametrize("level", range(1, 7))
def test_break_separates_words_at_every_heading_level(level: int) -> None:
    html = f"<h{level}>Купить дом<br>в Москве</h{level}>"
    found = facts(html)
    assert found["headings"] == [[level, "Купить дом в Москве"]]
    assert found["words"] == 4
    assert FACTS_VERSION == 1


@pytest.mark.parametrize("tag", ["p", "div", "li"])
def test_both_edges_of_a_nested_block_separate_words(tag: str) -> None:
    html = f"<h2>Как<{tag}>выбрать</{tag}>дом</h2>"
    assert collect(html).headings == [(2, "Как выбрать дом")]


def test_repeated_boundaries_and_whitespace_collapse() -> None:
    html = "<h3><br>Раз<br/><BR>два<div><p>три</p></div>четыре&nbsp;<br> пять<br></h3>"
    assert collect(html).headings == [(3, "Раз два три четыре пять")]


@pytest.mark.parametrize("tag", ["span", "b", "a"])
def test_inline_markup_keeps_the_word_whole_and_page_text_unchanged(tag: str) -> None:
    html = f"До<h1>Ку<{tag}>пи</{tag}>ть дом<br>в Москве</h1>После"
    raw = collect(html)
    found = facts(html)
    visible = "До Ку пи ть дом в Москве После"
    assert raw.headings == [(1, "Купить дом в Москве")]
    assert raw.text.getvalue() == visible + " "
    assert squeezed(raw.text.getvalue()) == visible
    assert found["words"] == 8
    assert found["text_digest"] == hashlib.sha256(visible.lower().encode()).hexdigest()[:16]


@pytest.mark.parametrize("tag", ["template", "noscript", "svg", "script", "style"])
def test_hidden_breaks_and_blocks_do_not_split_a_word(tag: str) -> None:
    hidden = f"<{tag}><br><div>лишнее</div><p>текст</p><li>ещё</li></{tag}>"
    html = f"<h4>Ку{hidden}пить<br>дом</h4>"
    raw = collect(html)
    assert raw.headings == [(4, "Купить дом")]
    assert squeezed(raw.text.getvalue()) == "Ку пить дом"


def test_unmatched_end_and_title_do_not_gain_heading_spaces() -> None:
    raw = collect("<title>Ра<br>з</title><h5>Ра</div>з<br>два</h5>")
    assert raw.titles == ["Ра<br>з"]
    assert raw.headings == [(5, "Раз два")]


def test_rule_13_compares_title_with_the_complete_heading() -> None:
    html = (
        "<title>Раз два</title>"
        '<meta name="description" content="Описание страницы">'
        "<h1>Раз<br>два</h1>"
    )
    found = facts(html)
    expected = Finding(Status.ERROR, Basis.FINDING, detail="title совпадает с h1")
    assert judged("13", found) == expected
    assert found["headings"] == [[1, "Раз два"]]


def test_rule_15_1_recognizes_the_first_word_before_a_break() -> None:
    found = facts("<h2>Как<br>выбрать</h2><h2>Как<span>ао</span></h2>")
    expected = Finding(Status.OK, Basis.FINDING, Decimal(1), detail="вопросов среди h2: 1 из 2")
    assert judged("15.1", found) == expected
    assert found["headings"] == [[2, "Как выбрать"], [2, "Какао"]]
