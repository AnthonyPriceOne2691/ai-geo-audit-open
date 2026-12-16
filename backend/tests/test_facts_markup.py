"""JSON-LD страницы (Ч5.2а1): A1136 — `@graph`, массив, битый текст, `@type` списком, пределы."""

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
