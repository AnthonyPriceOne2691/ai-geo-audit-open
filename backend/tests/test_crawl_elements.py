"""Открытые элементы разбора HTML (`crawl/elements.py`) против наивной стопки имён."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from ai_geo_audit.crawl.elements import OpenElements

TAGS = ("div", "p", "template", "br")


@given(steps=st.lists(st.tuples(st.booleans(), st.sampled_from(TAGS)), max_size=60))
def test_open_elements_match_a_plain_stack(steps: list[tuple[bool, str]]) -> None:
    """Любая последовательность начал и концов: глубины, закрытое и открытое — как у списка имён,
    где конец ищет своё имя с конца; `<br>` не открывается."""
    elements, plain = OpenElements(), list[str]()
    for start, tag in steps:
        if start:
            depth = None if tag == "br" else len(plain)
            plain += [] if tag == "br" else [tag]
            assert elements.push(tag) == depth
        else:
            found = max((at for at, name in enumerate(plain) if name == tag), default=None)
            plain = plain if found is None else plain[:found]
            assert elements.close(tag) == found
        assert [elements.inside(name) for name in TAGS] == [name in plain for name in TAGS]
        assert len(elements.stack) == len(plain)
