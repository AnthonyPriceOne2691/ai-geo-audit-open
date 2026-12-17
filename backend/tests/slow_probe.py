"""Отбор долгих проб (Ч4.5, A1728): тест с меткой `slow` идёт, только если метку назвали в `-m`.
Хуком, а не `-m 'not slow'` в `addopts`: своё `-m` командной строки — у CI и mutmut это
`not chromium` — отбор из `addopts` отменяет, и проба пошла бы там."""

from __future__ import annotations

import pytest

MARK = "slow"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Метки в выражении нет — долгие пробы отобраны прочь и стоят в итоге сбора."""
    if MARK in str(config.getoption("markexpr")):
        return
    slow = [item for item in items if item.get_closest_marker(MARK) is not None]
    if slow:
        config.hook.pytest_deselected(items=slow)
        items[:] = [item for item in items if item not in slow]
