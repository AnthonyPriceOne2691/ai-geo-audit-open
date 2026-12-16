"""Сторож модулей тестов воркера (A535 (2), `hang_guard.hang_dump`): висящий тест печатает стеки в
настоящий поток ошибок и роняет процесс за предел сторожа, а не держит прогон до срока порчи."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace

import hang_guard
import pytest

TESTS = Path(__file__).resolve().parent
#: Висящий тест модуля воркера: сторож подключён строкой `pytestmark`, срок — полсекунды.
HANGING = """
import time

import hang_guard
import pytest

hang_guard.WORKER_WATCH = 0.5
pytestmark = pytest.mark.usefixtures("hang_dump")


def wait_forever() -> None:
    time.sleep(60)


def test_hangs() -> None:
    wait_forever()
"""
#: Висящий тест обычного модуля под порчей: сторожа он не называет, замер теста есть у mutmut.
MUTANT_HANGING = """
import re
import time

import hang_guard
from mutmut.state import state

hang_guard.WATCH = 0.5
state().duration_by_test["test_hangs.py::test_hangs"] = 0.01


def wait_forever() -> None:
    BODY


def test_hangs() -> None:
    wait_forever()
"""
#: Предел ожидания подпроцесса, с: сторож — полсекунды, остальное — старт pytest.
LIMIT = 30


MUTANT = {"MUTANT_UNDER_TEST": "a.x_f__mutmut_1"}


@pytest.mark.parametrize(
    ("text", "extra", "timeout"),
    [
        (HANGING, {}, "0:00:00.500000"),
        (MUTANT_HANGING.replace("BODY", "time.sleep(60)"), MUTANT, "0.5 с"),
        (MUTANT_HANGING.replace("BODY", "while True: pass"), MUTANT, "0.5 с"),
        (
            MUTANT_HANGING.replace("BODY", 're.match(r"(a+)+$", "a" * 60 + "b")'),
            MUTANT,
            "0:00:02.500000",
        ),
    ],
    ids=["worker", "mutant-waits", "mutant-loops", "mutant-holds-the-gil"],
)
def test_a535_hanging_worker_test_dumps_stacks_and_exits_past_the_watch(
    tmp_path: Path, text: str, extra: dict[str, str], timeout: str
) -> None:
    """A535 (2): висящий тест под сторожем — стеки в поток ошибок с именем висящей функции, код
    выхода 1, процесс кончился за пределом сторожа, а не по концу ожидания. Вывод pytest
    подпроцесса перехвачен, как обычно: стеки идут мимо перехвата. Под порчей так же кончается
    висящий тест любого модуля: ждёт или крутит цикл — своим потоком сторожа, не отпускает GIL —
    запасным."""
    module = tmp_path / "test_hangs.py"
    module.write_text(text, encoding="utf-8")
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONUTF8": "1", "PYTHONPATH": str(TESTS), **extra}
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "hang_guard"]
    started = time.monotonic()
    done = subprocess.run(
        [*command, "--noconftest", str(module)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=LIMIT,
        check=False,
    )
    took = time.monotonic() - started
    assert done.returncode == 1, done.stdout + done.stderr
    assert f"Timeout ({timeout})!" in done.stderr, done.stderr
    assert re.search(r'test_hangs\.py", line \d+,? in wait_forever', done.stderr), done.stderr
    assert 0.5 < took < LIMIT / 2


def guarded(path: Path) -> bool:
    """`pytestmark` верхнего уровня модуля называет фикстуру `hang_dump`."""
    return any(
        isinstance(node, ast.Assign)
        and any(isinstance(name, ast.Name) and name.id == "pytestmark" for name in node.targets)
        and "hang_dump" in ast.unparse(node.value)
        for node in ast.parse(path.read_text(encoding="utf-8")).body
    )


def test_every_worker_test_module_uses_the_hang_dump_guard() -> None:
    """Каждый модуль тестов воркера — `test_*worker*.py` — подключает сторожа: новый модуль без
    строки `pytestmark` краснеет здесь, а не висит в доле порч."""
    modules = sorted(TESTS.glob("test_*worker*.py"))
    assert modules, "модулей тестов воркера не нашлось — правило отбора устарело"
    assert [path.name for path in modules if not guarded(path)] == []


@pytest.mark.parametrize(
    ("name", "measured", "limit"),
    [
        ("a.x_f__mutmut_1", 0.2, 10),
        ("a.x_f__mutmut_1", 4.0, 20.0),
        ("a.x_f__mutmut_1", None, None),
        ("stats", 4.0, None),
        ("fail", 4.0, None),
        ("", 4.0, None),
    ],
)
def test_only_a_measured_test_under_a_mutant_is_watched(
    monkeypatch: pytest.MonkeyPatch, name: str, measured: float | None, limit: float | None
) -> None:
    """Срок под порчей — пять замеров теста, но не меньше 10 с. Без замера и в фазах самого mutmut
    сторожа нет: ложное «убит» хуже срока."""
    module = ModuleType("mutmut.state")
    durations = {} if measured is None else {"tests/test_a.py::test_b": measured}
    monkeypatch.setattr(module, "state", lambda: SimpleNamespace(duration_by_test=durations), False)
    monkeypatch.setitem(sys.modules, "mutmut.state", module)
    environ = {"MUTANT_UNDER_TEST": name}
    assert hang_guard.mutant_limit("tests/test_a.py::test_b", environ) == limit


def test_outside_mutmut_no_test_is_watched() -> None:
    """Обычный прогон: имени порчи нет — сторожа нет."""
    assert hang_guard.mutant_limit("tests/test_a.py::test_b", {}) is None
