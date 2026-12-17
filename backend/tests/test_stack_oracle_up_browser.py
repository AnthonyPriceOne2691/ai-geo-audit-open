"""Служба browser в живом подъёме (Ч4.7а2, К7): образ — с профилем seccomp клона джобы, суд её
контейнера у первого и второго `up`, стек — стенду службы на зелёном и уборка шага на красном.
Машина, фикстуры и шаг — в `test_stack_oracle_up.py`; тесты — своим файлом: у того файла предел
длины."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
import test_stack_oracle_up as up
from deploy_fakes import tool
from test_stack_oracle_up import (
    BROWSER,
    DOWN,
    LABELS,
    LEFT,
    LINE,
    NAME,
    ORACLE_VOLUME,
    PROFILE,
    STEP,
    Machine,
    compose_mod,
    live,
    put,
    state,
)

#: Фикстуры шага — ответы ядра, машина и шаг — те же, что у прочих `up`: pytest берёт их по именам
#: этого модуля.
answers, machine, step = up.answers, up.machine, up.step
PROFILE_PATH = "deploy/browser/seccomp.json"
#: Передача стенду: метки образов и тома машины до шага — уборка после стенда.
HANDOFF = "live-up.json"


#: К7: служба браузера у первого и второго `up` — на наложении, здорова, у второго Id новый.
BROWSER_REDS = [
    (put("states", 0, state(bare=(BROWSER,))), f"первый up: {BROWSER}: не на наложении"),
    (put("states", 0, state(browser="starting")), "первый up: browser не здоров"),
    (
        put("states", 0, state(missing=(BROWSER,))),
        f"первый up: {BROWSER}: нет контейнера; browser не здоров",
    ),
    (
        put("states", 1, state()),
        f"второй up: {BROWSER}: Id прежний — у каждого up ключ поколения новый",
    ),
    (
        put("states", 1, state(missing=(BROWSER,))),
        f"второй up: {BROWSER}: нет контейнера",
    ),
]


def red_with_teardown(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    spoil: Callable[[Machine], None],
    why: str,
) -> None:
    """Порча — красное словами; уборка — и на красном: `down -v` с метками окружением, том сверх
    начала шага, корни; передачи стенду нет."""
    assert step is not None, STEP
    spoil(machine)
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == why
    assert (machine.modes()[-1], ("stub", "close") in machine.calls) == ("clean", True)
    down = next((argv, env) for argv, env in machine.rooted if "down" in argv)
    assert down == (DOWN, LABELS)
    removed = [call for call in machine.calls if call[1:3] == ("volume", "rm")]
    assert removed == [("docker", "volume", "rm", LEFT)]
    assert not Path(os.environ["RUNNER_TEMP"], HANDOFF).exists()


def test_k7_the_browser_image_is_built_and_the_stack_is_left_to_the_stand(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """К7: образ browser собран из копии прогона с профилем seccomp клона до меток образов; на
    зелёном стек и корни остаются стенду — `down` и снятия томов нет, метки не в уборке оракула,
    передача в `RUNNER_TEMP` — метки и тома машины до шага."""
    assert live(step, monkeypatch, machine) == LINE
    sources = tuple(f"{NAME}-{role}:oracle" for role in tool.ROLES.values())
    dockerfile = str(machine.copy / "deploy" / "browser" / "Dockerfile")
    build = ("docker", "build", "--file", dockerfile, "--tag", sources[-1], str(machine.copy))
    kinds = [call[1:3] for call in machine.calls]
    assert machine.calls.index(build) < kinds.index(("image", "tag"))
    assert (machine.copy / PROFILE_PATH).read_text(encoding="utf-8") == PROFILE
    assert machine.images == [sources[-1]]
    handoff = Path(os.environ["RUNNER_TEMP"], HANDOFF).read_text(encoding="utf-8")
    assert json.loads(handoff) == {"images": LABELS, "start": [ORACLE_VOLUME]}
    assert machine.modes()[-1] == "leaks"


@pytest.mark.parametrize(("spoil", "why"), BROWSER_REDS)
def test_k7_the_browser_of_the_first_and_second_up_is_judged(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    spoil: Callable[[Machine], None],
    why: str,
) -> None:
    """К7: browser первого `up` — на наложении и здоров, у второго — Id новый (ключ поколения у
    каждого `up` новый); расхождение — красное словами, уборка — и на красном."""
    red_with_teardown(step, monkeypatch, machine, spoil, why)


def test_k7_without_the_runner_temp_the_stack_is_not_left(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """К7: передачу стенду писать некуда — красное, и стек убран: уборки после стенда не будет."""
    monkeypatch.delenv("RUNNER_TEMP")
    with pytest.raises(compose_mod.StepError, match=r"^передача стенду: нет RUNNER_TEMP$"):
        live(step, monkeypatch, machine)
    assert machine.modes()[-2:] == ["leaks", "clean"]


def test_k7_without_the_built_profile_red_before_any_command(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine, tmp_path: Path
) -> None:
    """К7: профиль seccomp клона не собран — красное с именем шага джобы, что его собирает, до
    сборки, меток и корней: шаг ничего не тронул."""
    assert step is not None, STEP
    monkeypatch.setattr(sys.modules["stack_oracle_browser"], "SECCOMP", tmp_path / "absent.json")
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == (
        f"нет {PROFILE_PATH} клона — профиль собирает шаг джобы «Профиль seccomp службы browser "
        "(К6)» до оракула"
    )
    assert (machine.calls, machine.images) == ([], [])


def test_k7_a_stub_left_at_the_end_is_red_and_the_stack_is_not_left(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """Заглушка канарейки не снята в самом конце зелёного шага — красное, и стек убран: стенд на
    красном оракуле не идёт, и убрать за шагом больше некому."""
    machine.stub.lefts.extend([[], ["поток жив"]])
    why = r"^уборка: не снято — заглушка — поток жив$"
    with pytest.raises(compose_mod.StepError, match=why):
        live(step, monkeypatch, machine)
    assert machine.modes()[-2:] == ["leaks", "clean"]
