"""Подставные команды памятки для шага живого подъёма (6в-5; A213): проверочная строка,
восстановление по рецепту, разовые наблюдения и стенд прокси хоста (6б-2). Сами команды и их суд —
в `test_stack_oracle_observe.py` и `test_stack_oracle_proxy.py`; здесь — их место в ходе шага:
позиция среди команд подставной машины, аргументы `up` восстановления, вывод — в `said` шага,
красное — по имени."""

from __future__ import annotations

from collections.abc import Callable
from types import ModuleType
from typing import Any

import pytest

#: Строки команд памятки в строке шага; числа — как у памятки: шагов рецепта 4, наблюдений 7; имя
#: копии — по образцу копии скрипта выката.
RESTORED = (
    "копия 20261215T080000000000Z-0123456789ab, шагов 4, up — сверка ок, проверочная строка та же"
)
OBSERVED = "наблюдений памятки 10 — по ожидаемому"
#: Вывод рецепта и наблюдений — в `said`: его ищет поиск значений.
RECIPE_OUT, SEEN_OUT = "вывод рецепта памятки\n", "вывод наблюдений памятки\n"
PROXY, PROXY_OUT = "прокси: стенд — ок", "вывод стенда прокси\n"
NAMES = ("plant", "proxied", "restore", "observe")


class Memo:
    """Вызовы — `(имя, команд машины до него, аргументы up, окружение маски)`; имя из `red` —
    красное с его причиной. Восстановление пишет в `said` и вывод `up` того же SHA — со сверкой и
    строкой хранилища, как у настоящего: до счёта сверок шага он дал бы лишнюю."""

    def __init__(self, order: Callable[[], list[str]], error: type[Exception], up_out: str) -> None:
        self.order, self.error, self.up_out = order, error, up_out
        self.calls: list[tuple[Any, ...]] = []
        self.red: dict[str, str] = {}

    def mark(self, name: str, *rest: Any) -> None:
        self.calls.append((name, len(self.order()), *rest))
        if name in self.red:
            raise self.error(self.red[name])

    def plant(self, _run: Any) -> None:
        self.mark("plant")

    def proxied(self, _run: Any, said: list[str], prior: dict[str, str]) -> str:
        """Стенд прокси зовёт и `verify --proxy` — со строкой хранилища: в общем `said` она сбила бы
        счёт сверок шага."""
        said.append(PROXY_OUT + self.up_out)
        self.mark("proxied", prior)
        return PROXY

    def restore(
        self,
        _run: Any,
        _core: Any,
        up_args: tuple[str, ...],
        said: list[str],
        prior: dict[str, str] | None = None,
    ) -> str:
        said.append(RECIPE_OUT + self.up_out)
        self.mark("restore", up_args, prior)
        return RESTORED

    def observe(self, said: list[str], prior: dict[str, str] | None = None) -> str:
        said.append(SEEN_OUT)
        self.mark("observe", prior)
        return OBSERVED

    def patch(self, step: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
        """Команды памятки шага — эти; до кода 6в-5 у шага их нет."""
        for name in NAMES:
            monkeypatch.setattr(step, name, getattr(self, name), raising=False)
