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
#: Предел ожидания подпроцесса, с: сторож — полсекунды, остальное — старт pytest.
LIMIT = 30


def test_a535_hanging_worker_test_dumps_stacks_and_exits_past_the_watch(tmp_path: Path) -> None:
    """A535 (2): висящий тест под сторожем — стеки в поток ошибок с именем висящей функции, код
    выхода 1, процесс кончился за пределом сторожа, а не по концу ожидания. Вывод pytest
    подпроцесса перехвачен, как обычно: стеки идут мимо перехвата."""
    module = tmp_path / "test_hangs.py"
    module.write_text(HANGING, encoding="utf-8")
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONUTF8": "1", "PYTHONPATH": str(TESTS)}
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
    assert "Timeout (0:00:00.500000)!" in done.stderr, done.stderr
    assert re.search(r'test_hangs\.py", line \d+ in wait_forever', done.stderr), done.stderr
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
