"""Тесты выката собираются в раскладке mutmut: тесты лежат в `backend/mutants/tests/`, и корень
копии там на уровень выше, чем в `backend/tests/`.

Помощник тестов выката обязан найти корень по меткам, как `envguard.repo_root()`, а не по
глубине: иначе шаг статистики mutmut падает на сборе тестов выката (прогон CI закрытого репозитория
2026-11-23). То же — у каждого файла тестов: с корнем по глубине доли порч не судят ничего.
"""

from __future__ import annotations

import ast
import shutil
import subprocess
import sys
from pathlib import Path

import envguard
import pytest

HERE = Path(__file__).resolve().parent
#: Помощники, которые грузит `deploy_fakes` при импорте.
HELPERS = (
    "deploy_fakes.py",
    "deploy_records.py",
    "envguard.py",
    "iptables_model.py",
    "params_sample.py",
)
LOAD = (
    "import sys; sys.path.insert(0, sys.argv[1]); import deploy_fakes; print(deploy_fakes.SCRIPT)"
)


def test_deploy_fakes_load_script_from_mutants_layout(tmp_path: Path) -> None:
    """Копия помощников в `<корень>/backend/mutants/tests/` грузит `<корень>/deploy/deploy.py`."""
    root = tmp_path / "copy"
    tests = root / "backend" / "mutants" / "tests"
    tests.mkdir(parents=True)
    (root / "docker-compose.dev.yml").write_text("", encoding="utf-8")
    # основной файл compose: из worker в нём помощник при импорте берёт срок ожидания стека
    shutil.copy(envguard.ROOT / "docker-compose.yml", root / "docker-compose.yml")
    (root / "deploy").mkdir()
    for script in (envguard.ROOT / "deploy").glob("*.py"):  # свои модули скрипт берёт из папки
        shutil.copy(script, root / "deploy" / script.name)
    for name in HELPERS:
        shutil.copy(HERE / name, tests / name)
    argv = [sys.executable, "-I", "-c", LOAD, str(tests)]
    done = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=60)
    assert done.returncode == 0, done.stderr[-600:]
    assert Path(done.stdout.strip()) == (root / "deploy" / "deploy.py").resolve()


def _height(node: ast.AST, names: dict[str, int]) -> int | None:
    """На сколько папок выражение выше файла теста: `.parent` — на одну, `.parents[N]` — на N + 1;
    не путь от своего `__file__` — `None`. Путь пакета (`service.__file__`) — не он."""
    match node:
        case ast.Name(id=name):
            return names.get(name)
        case ast.Call(func=ast.Name(id="Path"), args=[inner]):
            return _height(inner, names)
        case ast.Call(func=ast.Attribute(value=inner, attr="resolve" | "absolute")):
            return _height(inner, names)
        case ast.Attribute(value=inner, attr="parent"):
            below, step = _height(inner, names), 1
        case ast.Subscript(
            value=ast.Attribute(value=inner, attr="parents"), slice=ast.Constant(value=int(number))
        ):
            below, step = _height(inner, names), number + 1
        case _:
            return None
    return None if below is None else below + step


def _by_depth(source: str, root: int) -> list[int]:
    """Строки, где путь от `__file__` поднят на `root` папок и выше, — и через имя модуля."""
    tree = ast.parse(source)
    names = {"__file__": 0}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            height = _height(node.value, names)
            if height is not None:
                names[node.targets[0].id] = height
    found = {
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute | ast.Subscript) and (_height(node, names) or 0) >= root
    }
    return sorted(found)


def test_no_test_file_finds_the_root_by_depth() -> None:
    """Без номера: ни один файл `backend/tests` не ищет корень копии по глубине от своего
    `__file__` — под mutmut он съезжает на уровень; корень — `envguard.ROOT`."""
    found = [
        f"{path.relative_to(HERE)}:{line}"
        for path in sorted(HERE.rglob("*.py"))
        for line in _by_depth(
            path.read_text(encoding="utf-8"), len(path.relative_to(HERE).parts) + 2
        )
    ]
    assert found == [], "корень по глубине — взять envguard.ROOT"


@pytest.mark.parametrize(
    ("source", "lines"),
    [
        ("ROOT = Path(__file__).resolve().parents[2]", [1]),
        ("ROOT = Path(__file__).parent.parent.parent", [1]),
        ("HERE = Path(__file__).parent\nROOT = HERE.parents[1]", [2]),
        ("BACKEND = Path(__file__).resolve().parents[1]", []),
        ("SRC = Path(service.__file__).resolve().parents[2]", []),
    ],
    ids=["parents", "parent_chain", "through_a_name", "backend_folder", "package_file"],
)
def test_root_by_depth_is_seen(source: str, lines: list[int]) -> None:
    """Без номера: правило видит корень по глубине — сразу, цепочкой `parent` и через имя; папку
    `backend` и путь пакета не трогает."""
    assert _by_depth(source, 3) == lines
