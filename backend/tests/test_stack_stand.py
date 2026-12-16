"""Шаг стенда службы browser в джобе `stack` (Ч4.7а2, К7): `scripts/stack_stand.py` без root и без
Docker. Обёртка гоняет команду стенда настоящим подпроцессом на стеке, что оставил живой подъём
оракула (`BROWSER_STAND` — имя проекта стека), и убирает этот стек функцией `teardown` шага
оракула: команды от root, docker и помощник — подставные. Только на запросе на слияние, как живой
подъём: вне запроса и вне машины CI — пропуск словами, команда стенда не зовётся. Место шага в
джобе — между оракулом и живыми прогонами `deploy_live.py`: тем нужна чистая машина."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import dbtools
import pytest
import wall_fakes
from test_oracle_jobs import QUALITY, load, soft_exit

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
#: Обёртка — грузится в фикстуре: до кода тесты краснеют на утверждении, а не на импорте (L199).
SCRIPT = dbtools.ROOT / "scripts" / "stack_stand.py"
PROJECT = "ai-geo-audit"
#: Передача живого подъёма: метки образов прогона и тома машины до шага оракула.
IMAGES = {
    "BACKEND_IMAGE": "ghcr.io/example-owner/ai-geo-audit-backend:" + "a" * 40,
    "WEB_IMAGE": "ghcr.io/example-owner/ai-geo-audit-web:" + "a" * 40,
    "BROWSER_IMAGE": "ghcr.io/example-owner/ai-geo-audit-browser:" + "a" * 40,
}
START = ["ai-geo-audit-oracle-0123456789_db-data"]
#: Безымянный том redis живого стека — без метки проекта, `down -v` его не снимает (проба В).
LEFT = "0" * 64
DOWN = (
    "docker",
    "compose",
    "--project-name",
    PROJECT,
    "--file",
    "/srv/ai-geo-audit/docker-compose.yml",
    "--file",
    "/srv/ai-geo-audit/docker-compose.prod.yml",
    "down",
    "-v",
    "--remove-orphans",
)
#: Команда стенда — настоящий подпроцесс: печатает имя стенда из окружения и выходит кодом.
SAYS = "import os, sys; print('стенд', os.environ['BROWSER_STAND']); sys.exit({})"
SKIP_REQUEST = (
    "пропуск: не запрос на слияние — стенд службы browser идёт на стеке живого подъёма оракула, "
    "а он — только на запросе"
)
SKIP_CI = "пропуск: не машина CI — уборка стенда пишет в /srv и /etc от root"
CLEANED = "уборка стенда: стек, тома, корни и метки образов (3) сняты"


class Machine:
    """Подставные docker, `root` и помощник уборки: команды по порядку — в `calls`, окружение
    команд от root — в `envs`; `volume ls` — до уборки томов и после; метки образов снимает
    `cleanup` исполнителя."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.envs: list[dict[str, str]] = []
        self.volumes = [[*START, LEFT], START]
        self.codes = {"down": 0, "clean": 0}
        self.kept: list[str] = []

    def docker(self, images: list[str]) -> Any:
        machine = self

        class Docker:
            def __init__(self) -> None:
                self.images = list(images)
                self.mask: list[str] = []

            def __call__(self, *args: str, limit: str, check: bool = True) -> str:
                machine.calls.append(("docker", *args))
                if args[:2] == ("volume", "ls"):
                    return "".join(f"{name}\n" for name in machine.volumes.pop(0))
                return ""

            def cleanup(self) -> list[str]:
                machine.calls.append(("cleanup", *self.images))
                return list(machine.kept)

        return Docker()

    def root(self, *argv: str, env: dict[str, str] | None = None, **_kw: Any) -> Any:
        self.calls.append(("root", *argv))
        self.envs.append(dict(env or {}))
        return subprocess.CompletedProcess(list(argv), self.codes["down"], "", "")

    def sudo(self, *argv: str, **_kw: Any) -> Any:
        self.calls.append(("sudo", *argv))
        return subprocess.CompletedProcess(list(argv), self.codes["clean"], "", "")


@pytest.fixture
def machine() -> Machine:
    return Machine()


@pytest.fixture
def wrapper(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, machine: Machine) -> ModuleType | None:
    """Обёртка на запросе на слияние машины CI, передача живого подъёма — в своём `RUNNER_TEMP`;
    docker, `root` и помощник — подставные. Файла обёртки нет — `None`."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.delenv("BROWSER_STAND", raising=False)
    given = {"images": IMAGES, "start": START}
    (tmp_path / "live-up.json").write_text(json.dumps(given), encoding="utf-8")
    if not SCRIPT.is_file():
        return None
    module = importlib.import_module("stack_stand")
    step = importlib.import_module("stack_oracle_up")
    monkeypatch.setattr(module, "Docker", lambda images: machine.docker(images))
    monkeypatch.setattr(step, "root", machine.root)
    monkeypatch.setattr(step, "sudo", machine.sudo)
    wall_fakes.patch(monkeypatch, machine.calls, step)
    return module


def stand(wrapper: ModuleType | None, code: int) -> int:
    assert wrapper is not None, SCRIPT
    result: int = wrapper.main([sys.executable, "-c", SAYS.format(code)])
    return result


@pytest.mark.parametrize("code", [0, 1])
def test_k7_the_stand_runs_on_the_left_stack_and_its_teardown_follows(
    wrapper: ModuleType | None,
    machine: Machine,
    capfd: pytest.CaptureFixture[str],
    code: int,
) -> None:
    """К7: команда стенда — с `BROWSER_STAND` имени проекта живого стека; итог шага — её код;
    после неё уборка шага оракула по передаче: `down -v` от root с метками окружением, стена хоста
    (Ч4.1в), тома сверх тех, что были до шага оракула, корни помощником, затем метки образов."""
    assert stand(wrapper, code) == code
    said = capfd.readouterr().out.splitlines()
    assert said == [f"стенд {PROJECT}", CLEANED]
    helper = str(dbtools.ROOT / "scripts" / "deploy_check_live.py")
    assert machine.calls == [
        ("root", *DOWN),
        ("wall", "wall_dropped"),
        ("docker", "volume", "ls", "-q"),
        ("docker", "volume", "rm", LEFT),
        ("docker", "volume", "ls", "-q"),
        ("sudo", helper, "clean"),
        ("cleanup", *IMAGES.values()),
    ]
    assert machine.envs == [IMAGES]


@pytest.mark.parametrize(
    ("spoil", "left"),
    [
        (lambda machine: machine.codes.__setitem__("down", 1), "стек"),
        (lambda machine: machine.volumes.__setitem__(1, [*START, LEFT]), "тома"),
        (lambda machine: machine.codes.__setitem__("clean", 2), "корни"),
        (lambda machine: machine.kept.append(IMAGES["WEB_IMAGE"]), IMAGES["WEB_IMAGE"]),
    ],
    ids=["стек", "тома", "корни", "метка"],
)
def test_k7_teardown_left_behind_is_red_after_a_green_stand(
    wrapper: ModuleType | None,
    machine: Machine,
    capfd: pytest.CaptureFixture[str],
    spoil: Any,
    left: str,
) -> None:
    """К7: уборка не снята — красное с именем неснятого и при зелёном стенде: иначе
    `deploy_live.py` следом откажет «машина не чистая»."""
    spoil(machine)
    assert stand(wrapper, 0) == 1
    err = capfd.readouterr().err.splitlines()
    assert err == [f"КРАСНОЕ: уборка стенда: не снято — {left}"]


def test_k7_without_the_handoff_red_without_the_stand(
    wrapper: ModuleType | None, machine: Machine, capfd: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """К7: передачи живого подъёма нет — стенду нечего судить: красное словами, команда стенда
    не зовётся, убирать нечего."""
    (tmp_path / "live-up.json").unlink()
    assert stand(wrapper, 0) == 1
    said = capfd.readouterr()
    assert said.out == ""
    assert said.err.splitlines() == [
        "КРАСНОЕ: передачи живого подъёма нет — FileNotFoundError: стек стенду не оставлен"
    ]
    assert machine.calls == []


def test_k7_a_late_stand_is_red_and_the_teardown_still_runs(
    wrapper: ModuleType | None,
    machine: Machine,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """К7: стенд не уложился в свой предел — красное с пределом, уборка — всё равно."""
    assert wrapper is not None, SCRIPT
    monkeypatch.setattr(wrapper, "LIMIT", 0.5)
    assert wrapper.main([sys.executable, "-c", "import time; time.sleep(30)"]) == 1
    said = capfd.readouterr()
    assert said.err.splitlines() == ["КРАСНОЕ: стенд не уложился в 0.5 с"]
    assert said.out.splitlines() == [CLEANED]
    assert machine.calls[-1] == ("cleanup", *IMAGES.values())


@pytest.mark.parametrize(
    ("env", "said"),
    [
        ({"GITHUB_EVENT_NAME": "push"}, SKIP_REQUEST),
        ({"GITHUB_ACTIONS": None}, SKIP_CI),
    ],
    ids=["не-запрос", "не-CI"],
)
def test_k7_outside_a_pull_request_the_stand_is_skipped_in_words(
    wrapper: ModuleType | None,
    machine: Machine,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    env: dict[str, str | None],
    said: str,
) -> None:
    """К7, решение ведущей 2026-12-15: стенд — только на запросе, как отказы `up` A187; вид события
    судит обёртка, в YAML условия нет; вне запроса — строка причины и код 0, команда стенда не
    зовётся, уборки нет."""
    for name, value in env.items():
        if value is None:
            monkeypatch.delenv(name)
        else:
            monkeypatch.setenv(name, value)
    assert stand(wrapper, 1) == 0
    assert capfd.readouterr().out.splitlines() == [said]
    assert machine.calls == []


def test_k7_without_a_command_the_wrapper_refuses(
    wrapper: ModuleType | None, machine: Machine, capfd: pytest.CaptureFixture[str]
) -> None:
    """Вызов без команды стенда — отказ с кодом 2 и строкой вызова, ничего не тронуто."""
    assert wrapper is not None, SCRIPT
    assert wrapper.main([]) == 2
    assert capfd.readouterr().err.splitlines() == ["вызов: stack_stand.py <команда стенда>"]
    assert machine.calls == []


#: Тело шага стенда — целиком: с `--collect-only`, `-k` или «| cat» шаг зелёный, а стенд не шёл.
STAND_RUN = (
    "python3 ../scripts/stack_stand.py .venv/bin/python -m pytest -p no:cacheprovider"
    " --noconftest -p run_summary -m stand tests/test_stack_browser_stand.py"
)


def test_k7_the_stand_step_stands_between_the_oracle_and_the_live_runs() -> None:
    """К7: в джобе `stack` профиль seccomp — до оракула (образ browser живого подъёма), стенд —
    после оракула и до живых прогонов `deploy_live.py`, последнего шага: тем нужна чистая машина.
    Шаг стенда — из `backend/`, плагин итога A106 — с пути `tests`; тело шага — целиком, итог не
    глушится, условия нет."""
    job = load(QUALITY)["jobs"]["stack"]
    runs = [str(step.get("run", "")) for step in job["steps"]]
    markers = (
        "deploy/browser/seccomp.sh",
        "scripts/stack_oracle.py",
        "scripts/stack_stand.py",
        "scripts/deploy_live.py",
    )
    places = [next((n for n, run in enumerate(runs) if marker in run), -1) for marker in markers]
    assert places == sorted(places) and places[0] >= 0 and places[-1] == len(runs) - 1
    assert soft_exit("stack", job, "scripts/stack_stand.py") == []
    step = job["steps"][places[2]]
    assert (step.get("working-directory"), step.get("env")) == ("backend", {"PYTHONPATH": "tests"})
    assert step["run"] == STAND_RUN
