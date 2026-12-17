"""Подставная стена хоста для шагов живого подъёма (Ч4.1в, A538): место её вызовов в ходе шага —
записью `("wall", имя)` среди команд подставной машины. Сам модуль стены — в
`test_stack_oracle_wall.py`."""

from __future__ import annotations

from collections.abc import Callable
from types import ModuleType
from typing import Any

import pytest

#: Слова стены в строке шага — с пробой из worker, чьей подсети правил нет.
HELD = "стена хоста стоит, без правил проба красная"
ANSWERS: dict[str, Any] = {"wall_raised": None, "wall_holds": HELD, "wall_dropped": []}


def patch(monkeypatch: pytest.MonkeyPatch, calls: list[Any], *modules: ModuleType) -> None:
    """Вызовы стены — подставные у каждого модуля шага, что их зовёт."""

    def marked(name: str) -> Callable[..., Any]:
        def call(*args: str) -> Any:
            calls.append(("wall", name, *args))
            return ANSWERS[name]

        return call

    for module in modules:
        for name in filter(module.__dict__.__contains__, ANSWERS):
            monkeypatch.setattr(module, name, marked(name))
