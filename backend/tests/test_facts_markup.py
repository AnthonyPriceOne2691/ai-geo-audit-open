"""Разметка страницы: JSON-LD (Ч5.2а1, A1136) и Microdata (Ч5.2а2, A1137)."""

from __future__ import annotations

import pytest
from facts_sample import facts

LD = '<script type="application/ld+json">{}</script>'


@pytest.mark.parametrize(
    ("text", "types", "items", "broken"),
    [
        (
            '{"@graph": [{"@type": "Organization"}, {"@type": "WebPage"}]}',
            ["Organization", "WebPage"],
            2,
            0,
        ),
        ('[{"@type": "A"}, {"@type": "B"}]', ["A", "B"], 2, 0),
        ('{"@type": "A",', [], 0, 1),
        ('{"@type": ["A", "B"]}', ["A", "B"], 1, 0),
        ("[" * 1100 + "]" * 1100, [], 0, 1),
    ],
)
def test_a1136_json_ld(text: str, types: list[str], items: int, broken: int) -> None:
    """A1136: `@graph` раскрыт, верхний массив — объекты, битый и глубокий — `broken`."""
    ld = facts(LD.format(text))["json_ld"]
    found = (ld.get("types", []), len(ld.get("items", [])), ld.get("broken", 0))
    assert found == (types, items, broken)


def test_a1136_large_script_skipped() -> None:
    """A1136: скрипт в 300 КиБ пропущен, признак «JSON-LD»."""
    f = facts(LD.format('{"@type": "A", "x": "' + "я" * 300 * 1024 + '"}'))
    assert (f.get("json_ld", {}).get("types", []), "JSON-LD" in f["cut"]) == ([], True)


PRODUCT = (
    '<div itemscope itemtype="https://schema.org/Product">'
    '<span itemprop="name">Чайник</span>'
    '<div itemprop="offers" itemscope itemtype="https://schema.org/Offer">'
    '<span itemprop="price">1200</span></div></div>'
)


def test_a1137_microdata_nested_itemscope() -> None:
    """A1137: свойства — своему `itemscope`; вложенный `itemscope` — свой элемент, его имя
    свойства (`offers`) — у внешнего."""
    assert facts(PRODUCT)["microdata"] == [
        {"type": "Product", "props": ["name", "offers"]},
        {"type": "Offer", "props": ["price"]},
    ]


@pytest.mark.parametrize(
    ("page", "items"),
    [
        (
            '<p itemscope itemtype="https://example.org/T"><b itemprop="a b a"></b></p>'
            '<i itemprop="outside"></i>',
            [{"type": "https://example.org/T", "props": ["a", "b"]}],
        ),
        (
            '<div itemscope><meta itemprop="sku" content="1"><link itemprop="url" href="/x"></div>',
            [{"props": ["sku", "url"]}],
        ),
        (
            '<div itemscope itemtype="http://www.schema.org/Book">'
            '<section itemscope itemtype="https://schema.org/Person"></div>'
            '<b itemprop="late"></b>',
            [{"type": "Book", "props": []}, {"type": "Person", "props": []}],
        ),
        ('<template><div itemscope itemtype="https://schema.org/X"></div></template>', None),
    ],
    ids=["names-and-outside", "void-props-no-type", "close-ends-inner", "template"],
)
def test_microdata_scopes(page: str, items: list[dict[str, object]] | None) -> None:
    """Имена `itemprop` через пробел — без повторов; свойство вне `itemscope` и `<template>` — не
    взяты; конец внешнего элемента кончает и внутренний `itemscope`; тип не schema.org — как дан."""
    assert facts(page).get("microdata") == items


def test_microdata_limit() -> None:
    """Сверх 100 элементов — первые 100 и признак «Microdata»."""
    found = facts('<i itemscope itemtype="https://schema.org/T"></i>' * 150)
    assert (len(found["microdata"]), found["cut"]) == (100, ["Microdata"])
