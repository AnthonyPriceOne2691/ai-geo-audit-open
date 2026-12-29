"""Директивы индексации и canonical (Ч5.2а1): A1132, A1133 и случаи сверх примеров без номера."""

from __future__ import annotations

import pytest
from facts_sample import URL, UTF8, facts

from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.facts.indexable import reasons

META = '<meta name="{}" content="{}">'


@pytest.mark.parametrize(
    ("page", "header", "expected"),
    [
        (META.format("ROBOTS", "NoIndex, Follow"), None, {"noindex": True, "nofollow": False}),
        (META.format("googlebot", "nosnippet"), None, {"nosnippet": True}),
        ("", "googlebot: noindex", {"noindex": True}),
        ("", "max-snippet:0", {"max_snippet": 0}),
        ("", "otherbot: noindex", {"noindex": False, "nofollow": False, "nosnippet": False}),
        (META.format("robots", "none"), None, {"noindex": True, "nofollow": True}),
    ],
)
def test_a1132_directives(page: str, header: str | None, expected: dict[str, object]) -> None:
    """A1132: регистр не важен, `googlebot` — в флаги, иной бот — только в сыром, `none`."""
    headers = UTF8 + ([("X-Robots-Tag", header)] if header else [])
    robots = facts(page, headers)["robots"]
    assert {key: robots.get(key) for key in expected} == expected


@pytest.mark.parametrize(
    ("header", "noindex", "limit"),
    [
        ("noindex, max-snippet:0", True, 0),
        ("max-snippet:0, noindex", True, 0),
        ("googlebot: noindex", True, None),
        ("otherbot: noindex", False, None),
        ("GoogleBot: noindex, max-snippet:0", True, 0),
        ("otherbot: noindex, max-snippet:0", False, None),
        ("unavailable_after: 25 Jun 2030 15:00:00 GMT, noindex", True, None),
        ("noindex, unavailable_after: 25 Jun 2030 15:00:00 GMT", True, None),
    ],
)
def test_a1132_header_bot_prefix_before_first_comma(
    header: str, noindex: bool, limit: int | None
) -> None:
    """№2411. Двоеточие следующей директивы не меняет область действия заголовка."""
    page = facts("", [*UTF8, ("X-Robots-Tag", header)])
    robots = page["robots"]
    assert robots["raw"] == [["X-Robots-Tag", header]]
    assert robots["noindex"] is noindex
    assert robots["nofollow"] is False
    assert robots["nosnippet"] is (limit == 0)
    assert robots.get("max_snippet") == limit
    assert reasons("/", Outcome.READ, page) == (["noindex"] if noindex else [])


def test_a1132_other_bot_in_raw() -> None:
    """A1132: директива иного бота — пара в сыром списке."""
    raw = facts("", [*UTF8, ("X-Robots-Tag", "otherbot: noindex")])["robots"]["raw"]
    assert ["X-Robots-Tag", "otherbot: noindex"] in raw


def test_directive_with_colon_is_not_a_bot() -> None:
    """`max-image-preview:large` — директива, не имя бота: `noindex` за ней не теряется."""
    headers = [*UTF8, ("X-Robots-Tag", "max-image-preview:large, noindex")]
    assert facts("", headers)["robots"]["noindex"] is True


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        ('<head><base href="/b/"><link rel="canonical" href="c"></head>', [("/b/c", True)]),
        (
            '<link rel="canonical" href="/1"><link rel="canonical" href="/2">',
            [("/1", True), ("/2", True)],
        ),
        ('<body><link rel="canonical" href="/p"></body>', [("/p", False)]),
        ('<link rel="canonical" href="https://other.example/x">', [(None, True)]),
        ('раз<link rel="canonical" href="/p">', [("/p", False)]),
        ('<div></div><link rel="canonical" href="/p">', [("/p", False)]),
    ],
)
def test_a1133_canonicals(page: str, expected: list[tuple[str | None, bool]]) -> None:
    """A1133 и сверх: основа, порядок, `in_head` — голова кончается на теле, тексте, `<div>`."""
    found = [(c.get("path"), c["in_head"]) for c in facts(page)["canonicals"]]
    assert found == expected


def test_a1133_body_canonical_is_kept_without_excluding_page() -> None:
    """№2725. Адрес вне головы остаётся в фактах и не исключает страницу из проверок."""
    page = facts('<body><link rel="canonical" href="/other"></body>')
    assert reasons("/p", Outcome.READ, page) == []
    assert [(c["path"], c["in_head"]) for c in page["canonicals"]] == [("/other", False)]


def test_a1133_link_header_after_body_canonical() -> None:
    """№2725. После ссылки из тела учитывается canonical из HTTP Link."""
    body = '<body><link rel="canonical" href="/body"></body>'
    headers = [*UTF8, ("Link", '<https://site.example/header>; rel="canonical"')]
    page = facts(body, headers)
    assert [(c["path"], c["in_head"]) for c in page["canonicals"]] == [
        ("/body", False),
        ("/header", True),
    ]
    assert reasons("/p", Outcome.READ, page) == ["canonical на другую страницу: /header"]


def test_canonical_ampersand_stays_text() -> None:
    """`&section` в `href` canonical — текст, как у ссылок Ч4.3в, а не знак «§»."""
    page = '<link rel="canonical" href="/p?a=1&section=2">'
    assert facts(page)["canonicals"][0]["address"] == URL + "?a=1&section=2"


def test_a1133_link_header_and_refresh() -> None:
    """A1133: canonical из заголовка `Link`; `refresh` — секунды и адрес от адреса страницы."""
    page = '<meta http-equiv="refresh" content="0; url=/new">'
    f = facts(page, [*UTF8, ("Link", '<https://site.example/p>; rel="canonical"')])
    assert [c.get("path") for c in f["canonicals"]] == ["/p"]
    assert f["refresh"] == {"seconds": 0, "address": "https://site.example/new"}
