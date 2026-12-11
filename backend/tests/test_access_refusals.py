"""Отказы доступа: вид договора и слова (`access/refusals.py`).

Без базы и без сети. Строк примеров у отказов нет: вид `signed-out` у отказа пропуска держит A146
в `test_access_passes.py`; здесь — сами классы.
"""

from __future__ import annotations

import pytest

from ai_geo_audit.access.refusals import AccessRefusal, NoRightError, SignedOutError


@pytest.mark.parametrize(
    ("refusal", "kind"), [(SignedOutError, "signed-out"), (NoRightError, "permission")]
)
def test_refusal_kind_and_words(refusal: type[AccessRefusal], kind: str) -> None:
    """Вид — полем класса: `signed-out` из таблицы видов Ч1.3, `permission` — строкой до Ч1.9;
    `str()` — слова для человека; отказ доступа — `PermissionError`."""
    error = refusal("слова для человека")
    assert (error.kind, str(error)) == (kind, "слова для человека")
    assert isinstance(error, PermissionError)
