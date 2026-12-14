"""Список томов живого шага (A401; находка к срезу 3 6в-4в): `docker volume ls` с кодом не 0 до
шага и у уборки — красное, а не пустое множество. С пустым списком до шага уборка сняла бы все
тома машины, а пустой у уборки — «тома сняты» при сбое. Машина, фикстуры и шаг — в
`test_stack_oracle_up.py`; тесты — своим файлом: у того файла предел длины."""

from __future__ import annotations

from types import ModuleType

import pytest
import test_stack_oracle_up as up
from test_stack_oracle_up import Machine, compose_mod, live

#: Фикстуры шага — ответы ядра, машина и шаг — те же, что у прочих `up`: pytest берёт их по именам
#: этого модуля.
answers, machine, step = up.answers, up.machine, up.step


def test_a401_volume_list_failed_before_the_step_is_red(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """`volume ls` до шага с кодом не 0 — красное до корней: с пустым списком уборка сняла бы все
    тома машины, а не только тома шага."""
    machine.listings = [1]
    with pytest.raises(compose_mod.StepError, match=r"^тома до шага: docker volume — код 1: x$"):
        live(step, monkeypatch, machine)
    assert "roots" not in machine.modes()


@pytest.mark.parametrize("at", [3, 4], ids=["до-снятия", "после-снятия"])
def test_a401_volume_list_failed_at_teardown_is_named(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine, at: int
) -> None:
    """`volume ls` уборки с кодом не 0 — до снятия томов шага или после — «не снято» с причиной, а
    не «тома сняты»; корни уборка снимает и тогда. До уборки `volume ls` — один до шага и два у
    пересоздания api."""
    machine.listings = [0] * at + [1]
    why = r"^уборка: не снято — тома: docker volume — код 1: x$"
    with pytest.raises(compose_mod.StepError, match=why):
        live(step, monkeypatch, machine)
    assert machine.modes()[-1] == "clean"
