"""Необязательный секрет worker в правилах стека (A1062): ключ замера скорости `${ИМЯ:-}` — только у
worker и только этой формой. Стек — верный `test_stack_rules.valid()`."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from test_stack_rules import SPEED_KEY, Found, drop, env, found, put, valid

SPEED_LINES: dict[str, tuple[Callable, Found]] = {
    "worker-as-is": (lambda config: None, set()),
    "worker-without-the-line": (drop(env("worker"), SPEED_KEY), set()),
    "worker-strict": (put(env("worker"), SPEED_KEY, f"${{{SPEED_KEY}:?ключ}}"), set()),
    "api": (
        put(env("api"), SPEED_KEY, f"${{{SPEED_KEY}:-}}"),
        {("foreign-secret", "api", SPEED_KEY)},
    ),
    "db": (
        put(env("db"), SPEED_KEY, f"${{{SPEED_KEY}:-}}"),
        {("foreign-secret", "db", SPEED_KEY)},
    ),
    "worker-literal": (
        put(env("worker"), SPEED_KEY, "speed-label-literal"),
        {("secret-form", "worker", SPEED_KEY)},
    ),
    "worker-default": (
        put(env("worker"), SPEED_KEY, f"${{{SPEED_KEY}:-x}}"),
        {("secret-form", "worker", SPEED_KEY)},
    ),
    "worker-other-name": (
        put(env("worker"), SPEED_KEY, "${OTHER_KEY:-}"),
        {("secret-form", "worker", SPEED_KEY)},
    ),
    "required-secret-blank": (
        put(env("worker"), "DATABASE_URL", "${DATABASE_URL:-}"),
        {("secret-form", "worker", "DATABASE_URL")},
    ),
}


@pytest.mark.parametrize(("spoil", "expected"), list(SPEED_LINES.values()), ids=list(SPEED_LINES))
@pytest.mark.parametrize("as_list", [False, True], ids=["mapping", "list"])
def test_a1062_optional_secret_of_the_worker(
    spoil: Callable, expected: Found, as_list: bool
) -> None:
    """A1062: ключ замера скорости — необязательный секрет worker: `${ИМЯ:-}` того же имени и строки
    нет вовсе — нарушений нет; у другого сервиса — чужой секрет; литерал, умолчание и чужое имя —
    негодная форма; обязательный секрет пустой подстановкой — по-прежнему нарушение. Окружение
    отображением и списком — одинаково."""
    config = valid()
    spoil(config)
    if as_list:
        for service in config["services"].values():
            if "environment" in service:
                pairs = service["environment"].items()
                service["environment"] = [f"{name}={value}" for name, value in pairs]
    assert found(config) == expected
