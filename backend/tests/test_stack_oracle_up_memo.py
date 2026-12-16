"""Команды памятки в живом подъёме (6в-5; A213): проверочная строка — после первого `up`;
восстановление по рецепту и разовые наблюдения — после четвёртого и счёта сверок, до поиска
значений; их красное — красное шага, уборка — и на нём. Команды — подставные (`memo_fakes.py`),
сами они и их суд — в `test_stack_oracle_observe.py`. Машина, фикстуры и шаг — в
`test_stack_oracle_up.py`; тесты — своим файлом: у того файла предел длины."""

from __future__ import annotations

from types import ModuleType

import deploy_records as rec
import memo_fakes
import pytest
import test_stack_oracle_up as up
from test_stack_oracle_up import Machine, compose_mod, live

#: Фикстуры шага — ответы ядра, машина и шаг — те же, что у прочих `up`: pytest берёт их по именам
#: этого модуля.
answers, machine, step = up.answers, up.machine, up.step


def test_a213_check_row_after_the_first_up_restore_and_observations_before_the_search(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """Проверочная строка — сразу после первого `up`, его чтения и `verify`: копии следующих `up`
    несут её. Восстановление — `up` того же SHA с `--rehearsal`, наблюдения — после него; оба —
    после четвёртого `up` и до поиска значений, их вывод — в поиске; маска их красного — и с
    прежней парой роли сервиса окружением: смена пароля была до них (L339). Стенд прокси — после
    `verify --journal` и до четвёртого `up`: тот оставляет базу красной; вывод — своим списком, в
    счёт сверок не идёт, но в поиске есть."""
    assert live(step, monkeypatch, machine) == up.LINE
    order = machine.order()
    first, fourth = order.index("verify") + 1, order.index("leaks")
    prior = {f"PRIOR_{name}": value for name, value in up.PRIOR.items()}
    restore = ("restore", fourth, ("--rehearsal", rec.SHA), prior)
    proxied = ("proxied", order.index("recreate") + 2, prior)
    assert order[proxied[1] - 1] == "verify"
    assert machine.memo.calls == [("plant", first), proxied, restore, ("observe", fourth, prior)]
    data = machine.given[machine.modes().index("leaks")][1] or ""
    assert memo_fakes.RECIPE_OUT in data and memo_fakes.SEEN_OUT in data
    assert memo_fakes.PROXY_OUT in data


@pytest.mark.parametrize(
    ("red", "called"),
    [
        ("plant", ["plant"]),
        ("proxied", ["plant", "proxied"]),
        ("restore", ["plant", "proxied", "restore"]),
        ("observe", ["plant", "proxied", "restore", "observe"]),
    ],
)
def test_a213_red_memo_command_is_red_of_the_step_and_teardown_runs(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    red: str,
    called: list[str],
) -> None:
    """Красное проверочной строки, стенда прокси, восстановления или наблюдений — красное шага со
    своей причиной: дальше шаг не идёт, поиска значений нет; снятие заглушки и уборка — есть."""
    machine.memo.red[red] = f"{red}: красное"
    with pytest.raises(compose_mod.StepError, match=f"^{red}: красное$"):
        live(step, monkeypatch, machine)
    assert [call[0] for call in machine.memo.calls] == called
    assert "leaks" not in machine.modes()
    assert (machine.modes()[-1], ("stub", "close") in machine.calls) == ("clean", True)
