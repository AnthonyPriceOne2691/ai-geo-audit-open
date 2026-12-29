"""Индексируемая страница (A1149): причины по порядку — из исхода записи Ч4.4 и фактов `raw`,
собранных разбором тех же страниц (`facts_sample`: свои пути — домена `site.example`)."""

from __future__ import annotations

from facts_sample import facts

from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.facts.indexable import reasons

HEAD = "<head>{}</head><title>t</title>"


def page(head: str) -> dict[str, object]:
    """Факты страницы с разметкой головы `head`."""
    return facts(HEAD.format(head))


def test_a1149_reasons() -> None:
    """A1149: `/` с `noindex` — «noindex»; `/a` с canonical на `/b` — «canonical на другую
    страницу: /b»; `/b` — 404 — «не прочитана: ошибка ответа»; `/c` с canonical на себя —
    индексируемая; `/d` с canonical на `https://other.example/` — «canonical не на страницу
    сайта»."""
    found = [
        reasons("/", Outcome.READ, page('<meta name="robots" content="noindex">')),
        reasons("/a", Outcome.READ, page('<link rel="canonical" href="/b">')),
        reasons("/b", Outcome.ERROR, None),
        reasons("/c", Outcome.READ, page('<link rel="canonical" href="/c">')),
        reasons("/d", Outcome.READ, page('<link rel="canonical" href="https://other.example/">')),
    ]
    assert found == [
        ["noindex"],
        ["canonical на другую страницу: /b"],
        ["не прочитана: ошибка ответа"],
        [],
        ["canonical не на страницу сайта"],
    ]


def test_a1149_canonical_outside_head() -> None:
    """№2725. Внутренний и внешний canonical вне головы не исключают страницу."""
    internal = facts('<body><link rel="canonical" href="/other"></body>')
    external = facts('<body><link rel="canonical" href="https://other.example/"></body>')
    after_head = facts('</head><link rel="canonical" href="/other">')
    assert reasons("/p", Outcome.READ, internal) == []
    assert reasons("/p", Outcome.READ, external) == []
    assert reasons("/p", Outcome.READ, after_head) == []


def test_a1149_first_head_canonical_decides() -> None:
    """Первый canonical в голове определяет результат при нескольких ссылках."""
    body = '<body><link rel="canonical" href="/body"></body>'
    own = facts('<head><link rel="canonical" href="/p"></head>' + body)
    other = facts(
        '<head><link rel="canonical" href="/first"><link rel="canonical" href="/p"></head>'
        + body
    )
    foreign = facts('<head><link rel="canonical" href="https://other.example/"></head>' + body)
    assert reasons("/p", Outcome.READ, own) == []
    assert reasons("/p", Outcome.READ, other) == ["canonical на другую страницу: /first"]
    assert reasons("/p", Outcome.READ, foreign) == ["canonical не на страницу сайта"]


def test_a1149_noindex_with_body_canonical() -> None:
    """Директива noindex сохраняет силу при canonical вне головы."""
    parsed = facts(
        '<head><meta name="robots" content="noindex"></head>'
        '<body><link rel="canonical" href="/other"></body>'
    )
    assert reasons("/p", Outcome.READ, parsed) == ["noindex"]


def test_reasons_in_order_and_every_outcome_has_words() -> None:
    """Сверх примеров: `noindex` и canonical на другую страницу — обе причины по порядку; первый
    canonical в голове решает, второй — нет; без canonical и без фактов страница индексируема; у
    каждого исхода, кроме «прочитана», — свои слова."""
    both = page('<meta name="robots" content="noindex"><link rel="canonical" href="/b">')
    two = page('<link rel="canonical" href="/x"><link rel="canonical" href="/b">')
    assert reasons("/x", Outcome.READ, both) == ["noindex", "canonical на другую страницу: /b"]
    assert reasons("/x", Outcome.READ, two) == []
    assert (reasons("/x", Outcome.READ, page("")), reasons("/x", Outcome.READ, None)) == ([], [])
    words = {
        outcome: reasons("/x", outcome, None) for outcome in Outcome if outcome != Outcome.READ
    }
    assert words == {
        Outcome.NOT_HTML: ["не прочитана: не HTML"],
        Outcome.ERROR: ["не прочитана: ошибка ответа"],
        Outcome.REDIRECT: ["не прочитана: перенаправление"],
        Outcome.FAILED: ["не прочитана: запрос не удался"],
    }
