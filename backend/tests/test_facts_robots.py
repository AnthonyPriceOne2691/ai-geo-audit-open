"""Директивы индексации и canonical (Ч5.2а1): A1132, A1133 и случаи сверх примеров без номера."""

from __future__ import annotations

import pytest
from facts_sample import URL, UTF8, facts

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
