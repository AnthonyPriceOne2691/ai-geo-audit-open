"""Массовая генерация, код 18 (A1475), и alt-тексты, код 20.1 (A1476): правила боевого реестра
над фактами страницы. Тексты — литералами спеки."""

from __future__ import annotations

from decimal import Decimal

import pytest
from content_sample import judged

from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.verdict import Basis, Finding, Status

OK = Finding(Status.OK, Basis.FINDING)
EMPTY = Finding(Status.NO_DATA, Basis.EMPTY)


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"same_text": 0}, OK),
        (
            {"same_text": 3},
            Finding(Status.ERROR, Basis.FINDING, detail="тот же текст у других страниц: 3"),
        ),
        ({}, EMPTY),
        ({"same_text": None}, EMPTY),
    ],
    ids=["unique", "repeated", "no_key", "empty_count"],
)
def test_a1475_same_text(facts: dict[str, object], expected: Finding) -> None:
    """A1475. Ноль повторов — «ОК», три — «Ошибка», без счётчика — «Нет данных», `empty`."""
    found = judged("18", facts)
    assert found == expected
    if expected == EMPTY:
        assert describe(found) == "у источника нет данных"


@pytest.mark.parametrize(
    ("images", "expected"),
    [
        (
            {"count": 3, "no_alt": 1},
            Finding(Status.ERROR, Basis.FINDING, Decimal(1), detail="без alt: 1 из 3"),
        ),
        (
            {"count": 3, "no_alt": 0},
            Finding(Status.OK, Basis.FINDING, Decimal(0), detail="без alt: 0 из 3"),
        ),
        ({"count": 0, "no_alt": 0}, EMPTY),
        (None, EMPTY),
    ],
    ids=["one_without_alt", "all_with_alt", "no_images", "no_key"],
)
def test_a1476_images_without_alt(images: dict[str, int] | None, expected: Finding) -> None:
    """A1476: картинок 3, без `alt` 1 — «Ошибка», `finding`, 1, деталь и текст `describe` — «без
    alt: 1 из 3»; 3 и 0 — «ОК», 0, «без alt: 0 из 3»; картинок 0 и ключа нет — «Нет данных»,
    `empty`."""
    found = judged("20.1", {} if images is None else {"images": images})
    assert found == expected
    assert describe(found) == (expected.detail or "у источника нет данных")
