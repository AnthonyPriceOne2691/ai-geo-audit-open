"""Образ browser в прогоне публикации (Ч4.7а3; A1913) без Docker и сети: сборка из копии прогона с
профилем seccomp клона джобы, на том же образе — тесты Chromium с ограничениями службы; красное —
до первой отправки. Ограничения и команда тестов — те же, что у шага `quality.yml`: иначе
публикация проверяла бы образ не так, как запрос. Модули `scripts/` лежат вне пакета."""

from __future__ import annotations

import importlib
import shlex
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import dbtools
import pytest
import test_ci_contract as contract

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
compose_mod = importlib.import_module("stack_oracle_compose")

NAME = "oracle-x"
IMAGE, TESTS = f"{NAME}-browser:oracle", f"{NAME}-browser-test:oracle"
CONTAINER = f"{NAME}-browser-test"
PROFILE = "deploy/browser/seccomp.json"
BUILT = '{"defaultAction": "SCMP_ACT_ERRNO", "syscalls": []}\n'
STEP = "Тесты chromium (A1434, A1435)"


class Docker:
    """Подставной `docker` прогона: сборки — в запись, `result` — код и вывод прогона тестов."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.limits: list[str] = []
        self.images: list[str] = []
        self.containers: list[str] = []
        self.code, self.out = 0, "собрано 9, прошло 9, пропущено 0\n"
        self.fail_build = ""

    def __call__(self, *args: str, limit: str = "run", **_kw: Any) -> str:
        self.calls.append(args)
        self.limits.append(limit)
        if self.fail_build and self.fail_build in args:
            raise compose_mod.StepError("docker build — код 1: x")
        return ""

    def result(self, *args: str, limit: str = "run") -> subprocess.CompletedProcess[bytes]:
        self.calls.append(args)
        self.limits.append(limit)
        return subprocess.CompletedProcess(list(args), self.code, self.out.encode(), b"")


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    """Модуль образа browser; профиль seccomp клона собран — условный текст."""
    module = importlib.import_module("stack_oracle_browser")
    (tmp_path / "profile.json").write_text(BUILT, encoding="utf-8")
    monkeypatch.setattr(module, "SECCOMP", tmp_path / "profile.json")
    return module


@pytest.fixture
def run(tmp_path: Path) -> SimpleNamespace:
    copy = tmp_path / "copy"
    (copy / "deploy" / "browser").mkdir(parents=True)
    return SimpleNamespace(docker=Docker(), name=NAME, copy=copy)


def test_a1913_image_is_built_and_the_chromium_tests_run_on_it(
    browser: ModuleType, run: SimpleNamespace
) -> None:
    """A1913: сборка образа из копии прогона с профилем клона, образ тестов — поверх него же,
    прогон тестов — с ограничениями службы и её профилем; ответ — метка проверенного образа; оба
    образа и контейнер — в уборке прогона."""
    assert browser.checked_browser(run) == IMAGE
    copy = str(run.copy)
    service = str(run.copy / "deploy" / "browser" / "Dockerfile")
    tests = str(run.copy / "backend" / "tests" / "browser" / "Dockerfile")
    seccomp = ("--security-opt", f"seccomp={run.copy / PROFILE}")
    assert run.docker.calls == [
        ("build", "--file", service, "--tag", IMAGE, copy),
        ("build", "--file", tests, "--build-arg", f"BROWSER_IMAGE={IMAGE}", "--tag", TESTS, copy),
        ("run", "--rm", "--name", CONTAINER, *seccomp, *browser.FLAGS, TESTS, *browser.COMMAND),
    ]
    assert run.docker.limits == ["build", "build", "chromium"]
    assert (run.copy / PROFILE).read_text(encoding="utf-8") == BUILT
    assert (run.docker.images, run.docker.containers) == ([IMAGE, TESTS], [CONTAINER])


def test_a1913_the_limit_of_the_tests_is_a_known_one() -> None:
    """Предел прогона тестов Chromium — свой у исполнителя docker: без него зависший Chromium
    держал бы джобу до её таймаута."""
    limits = importlib.import_module("stack_oracle_docker").LIMITS
    assert limits["chromium"] == 300


def test_a1913_red_chromium_tests_are_red_with_the_last_lines(
    browser: ModuleType, run: SimpleNamespace
) -> None:
    """A1913: тесты Chromium красные — красное с кодом и последними строками их вывода."""
    run.docker.code = 1
    run.docker.out = "шум\n" * 9 + "FAILED tests/test_render_service.py::test_x\n1 failed\n"
    with pytest.raises(compose_mod.StepError) as red:
        browser.checked_browser(run)
    said = str(red.value)
    assert said.startswith("образ browser: тесты Chromium — код 1: ")
    assert said.endswith("FAILED tests/test_render_service.py::test_x | 1 failed")
    assert said.count("шум") == 4


def test_a1913_failed_build_stops_before_the_tests(
    browser: ModuleType, run: SimpleNamespace
) -> None:
    """A1913: образ не собрался — красное причиной docker, тесты не идут."""
    run.docker.fail_build = IMAGE
    with pytest.raises(compose_mod.StepError, match=r"^docker build — код 1: x$"):
        browser.checked_browser(run)
    assert len(run.docker.calls) == 1


def test_a1913_without_the_built_profile_red_before_any_command(
    browser: ModuleType, run: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A1912, A1913: профиль seccomp клона не собран — красное с именем шага джобы, что его
    собирает; ни одной команды docker."""
    monkeypatch.setattr(browser, "SECCOMP", tmp_path / "absent.json")
    with pytest.raises(compose_mod.StepError) as red:
        browser.checked_browser(run)
    assert str(red.value) == (
        f"нет {PROFILE} клона — профиль собирает шаг джобы «Профиль seccomp службы browser (К6)» "
        "до оракула"
    )
    assert (run.docker.calls, run.docker.images) == ([], [])


def pairs(words: list[str]) -> list[tuple[str, str]]:
    """Ключи `docker run` парами «ключ, значение» по порядку имён; ключ без значения — пустое."""
    found = []
    for at, word in enumerate(words):
        if word.startswith("--"):
            after = words[at + 1] if at + 1 < len(words) else "--"
            found.append((word, "" if after.startswith("--") else after))
    return sorted(found)


def test_a1913_flags_and_command_are_those_of_the_quality_step(browser: ModuleType) -> None:
    """A1913: ограничения контейнера и команда тестов — те же, что у шага `quality.yml`: правка
    одного места без другого — красное здесь."""
    steps = contract.placed_steps(contract.load(contract.QUALITY))
    text = next(str(step["run"]) for _, step in steps if step.get("name") == STEP)
    words = shlex.split(text.replace("\\\n", " "))
    at = words.index("ai-geo-audit-browser-test:ci")
    assert words[:3] == ["docker", "run", "--rm"]
    given = ["--security-opt", f"seccomp={PROFILE}", *browser.FLAGS]
    assert pairs(words[3:at]) == pairs(given)
    assert words[at + 1 :] == list(browser.COMMAND)
