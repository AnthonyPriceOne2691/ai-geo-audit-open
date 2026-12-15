"""A1920–A1925: статистика порч Python один раз на запрос — `scripts/mutation_stats.py` и гейт.

Слияние и отказы — на подставных частях; сбор частей и гейт с готовой статистикой — настоящим
mutmut на игрушечном проекте из двух модулей. Базы нет: у игрушечного проекта своя папка тестов.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import envguard
import pytest
from test_mutation_shards import GIT_ENV, gate, make_repo

SCRIPT = envguard.ROOT / "scripts" / "mutation_stats.py"
HEAD = "a" * 40
A, B = "tests/test_a.py::test_a", "tests/test_b.py::test_b[x y]"
Body = dict[str, Any]


def run(*args: object, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Сценарий отдельным процессом питоном venv, с окружением с нуля."""
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *map(str, args)],
        env={"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")},
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def part(number: int, tests: dict[str, list[str]], callers: dict[str, list[str]]) -> Body:
    """Часть статистики: `tests` — функция и её тесты; секунды теста — номер части."""
    names = sorted({name for found in tests.values() for name in found})
    stats = {
        "tests_by_mangled_function_name": tests,
        "duration_by_test": dict.fromkeys(names, float(number)),
        "stats_time": None,
        "function_hashes": {"pkg.a.x_f": "h1"},
        "function_dependencies": callers,
        "config_fingerprint": {"timeout": "t1"},
        "watched_file_hashes": {"pyproject.toml": "w1"},
        "git_commit": HEAD,
    }
    mutants = {"src/pkg/a.py": ["pkg.a.x_f__mutmut_1"]}
    return {"part": number, "of": 2, "head": HEAD, "mutants": mutants, "stats": stats}


def parts() -> list[Body]:
    return [
        part(1, {"pkg.a.x_f": [A]}, {"pkg.a.x_f": ["pkg.a.x_g"]}),
        part(2, {"pkg.a.x_f": [B], "pkg.a.x_g": [B]}, {"pkg.a.x_f": ["pkg.b.x_h"]}),
    ]


def merge(where: Path, bodies: list[Body]) -> tuple[subprocess.CompletedProcess[str], Path]:
    folder = where / "parts"
    folder.mkdir(exist_ok=True)
    for body in bodies:
        (folder / f"stats-{body['part']}.json").write_text(json.dumps(body), encoding="utf-8")
    out = where / "mutants" / "mutmut-stats.json"
    return run("merge", "--parts", folder, "--head", HEAD, "--out", out), out


def test_a1920_merged_stats_are_the_union_of_the_parts(tmp_path: Path) -> None:
    """A1920: тесты функции и зовущие её — объединением частей, секунды теста — из его части,
    прочие поля — как у частей; лишних полей нет: mutmut их не терпит."""
    done, out = merge(tmp_path, parts())
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(out.read_text(encoding="utf-8")) == {
        **parts()[0]["stats"],
        "tests_by_mangled_function_name": {"pkg.a.x_f": [A, B], "pkg.a.x_g": [B]},
        "duration_by_test": {A: 1.0, B: 2.0},
        "function_dependencies": {"pkg.a.x_f": ["pkg.a.x_g", "pkg.b.x_h"]},
    }
    assert "готовая статистика — тестов 2, функций с тестами 2" in done.stdout


@pytest.mark.parametrize(
    ("lost", "said"),
    [((1,), "нет части 1 из 2"), ((2,), "нет части 2 из 2"), ((1, 2), "частей статистики в")],
    ids=["first", "last", "all"],
)
def test_a1921_lost_part_is_named(tmp_path: Path, lost: tuple[int, ...], said: str) -> None:
    """A1921: части нет — отказ с её номером; нет ни одной — отказ с именем джобы."""
    done, out = merge(tmp_path, [body for body in parts() if body["part"] not in lost])
    assert (done.returncode, said in done.stdout, out.exists()) == (1, True, False), done.stdout


def test_a1921_torn_part_is_named(tmp_path: Path) -> None:
    """A1921: часть не читается — отказ с именем файла, а не разбор без неё."""
    merge(tmp_path, parts())
    (tmp_path / "parts" / "stats-2.json").write_text('{"part": 2', encoding="utf-8")
    done, _ = merge(tmp_path, parts()[:1])
    assert done.returncode == 1
    assert "stats-2.json не читается" in done.stdout, done.stdout


def stats_field(name: str) -> Callable[[Body], None]:
    return lambda body: body["stats"].update({name: {"pkg.a.x_f": "чужое"}})


FOREIGN: list[tuple[str, Callable[[Body], None], str]] = [
    ("head", lambda body: body.update(head="b" * 40), "часть 2: коммит bbbb"),
    ("of", lambda body: body.update(of=1), "часть 2: делений 1, а у других 2"),
    ("mutants", lambda body: body.update(mutants={}), "часть 2: порчи не те, что у части 1"),
    ("hashes", stats_field("function_hashes"), "часть 2: function_hashes не тот"),
    ("config", stats_field("config_fingerprint"), "часть 2: config_fingerprint не тот"),
    ("watched", stats_field("watched_file_hashes"), "часть 2: watched_file_hashes не тот"),
    ("commit", stats_field("git_commit"), "часть 2: git_commit не тот"),
    (
        "twice",
        lambda body: body["stats"]["duration_by_test"].update({A: 1.0}),
        f"тест в двух частях: {A}",
    ),
]


@pytest.mark.parametrize(("case", "spoil", "said"), FOREIGN, ids=[c[0] for c in FOREIGN])
def test_a1922_part_of_another_tree_is_refused(
    tmp_path: Path, case: str, spoil: Callable[[Body], None], said: str
) -> None:
    """A1922: часть от другого коммита, деления, порч, хешей или настроек — отказ с её номером."""
    bodies = parts()
    spoil(bodies[1])
    done, out = merge(tmp_path, bodies)
    assert (done.returncode, said in done.stdout, out.exists()) == (1, True, False), done.stdout


def test_a1922_parts_without_tests_are_refused(tmp_path: Path) -> None:
    """A1922: частей две, а тестов в них нет — отказ: mutmut снял бы статистику сам."""
    done, _ = merge(tmp_path, [part(1, {}, {}), part(2, {}, {})])
    assert (done.returncode, "нет ни одного теста" in done.stdout) == (1, True), done.stdout


@pytest.mark.parametrize(
    ("name", "src", "python"),
    [
        ("pkg/a.py", "backend/src", True),
        ("pkg/имя с пробелом.py", "backend/src", True),
        ("pkg/test_a.py", "backend/src", False),
        ("pkg/tests/a.py", "backend/src", False),
        ("tests/a.py", "backend", False),
        ("app.ts", "frontend/src", False),
    ],
    ids=["code", "cyrillic-space", "test-file", "tests-folder", "outside-src", "ts"],
)
def test_a1925_question_about_python_is_the_gate_rule(
    tmp_path: Path, name: str, src: str, python: bool
) -> None:
    """A1925: `changed` и гейт отвечают об одном диффе одинаково — иначе джоба промолчала бы там,
    где доле нужна статистика, или сняла бы её зря."""
    (tmp_path / "backend" / "src").mkdir(parents=True)  # код есть, но не изменён
    (tmp_path / "backend" / "src" / "keep.py").write_text("X = 1\n", encoding="utf-8")
    root = make_repo(tmp_path, (name,), src=src)
    (root / "scripts" / SCRIPT.name).write_bytes(SCRIPT.read_bytes())
    script = [sys.executable, "-B", str(root / "scripts" / SCRIPT.name)]
    asked = subprocess.run(
        [*script, "changed", "--base", "HEAD~1"],
        env=GIT_ENV,
        capture_output=True,
        text=True,
        check=True,
    )
    judged = gate(root / "scripts" / "lint", BASE="HEAD~1", LINT_PY_SRC="backend/src")
    nothing = "изменённых prod-файлов нет" in judged.stdout
    assert (asked.stdout, nothing) == (f"python={str(python).lower()}\n", not python)


def test_a1925_unread_base_is_red(tmp_path: Path) -> None:
    """A1925: база диффа не читается — отказ, а не «кода Python нет»."""
    root = make_repo(tmp_path, ("pkg/a.py",))
    script = root / "scripts" / SCRIPT.name
    script.write_bytes(SCRIPT.read_bytes())
    done = subprocess.run(
        [sys.executable, "-B", str(script), "changed", "--base", "нет-такой"],
        env=GIT_ENV,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (done.returncode, done.stdout, "не прочитан" in done.stderr) == (1, "", True)


def test_empty_list_of_tests_is_refused(tmp_path: Path) -> None:
    """Часть без файлов тестов — отказ: с пустым списком pytest погнал бы весь набор."""
    (tmp_path / "files.args").write_text("\n", encoding="utf-8")
    done = run("collect", "1/2", "--tests", tmp_path / "files.args", "--out", tmp_path / "out")
    assert (done.returncode, "список тестов пуст" in done.stderr) == (1, True), done.stderr


@pytest.fixture(scope="module")
def toy(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Игрушечный проект: `a` тест проверяет, `b` — только зовёт; две настоящие части статистики."""
    root = tmp_path_factory.mktemp("toy")
    backend = root / "backend"
    (backend / "tests").mkdir(parents=True)
    (backend / "pyproject.toml").write_text(
        '[tool.mutmut]\nsource_paths = ["src"]\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\npythonpath = ["."]\n',
        encoding="utf-8",
    )
    for name, line in (("a", "assert a.f(1) == 2"), ("b", "b.f(1)")):
        text = f"from pkg import {name}\n\n\ndef test_{name}():\n    {line}\n"
        (backend / "tests" / f"test_{name}.py").write_text(text, encoding="utf-8")
    (root / ".gitignore").write_text("mutants/\n.venv\nparts/\n*.args\n", encoding="utf-8")
    make_repo(root, ("pkg/a.py", "pkg/b.py"))
    for name in (SCRIPT.name, "mutation_recheck.py"):
        shutil.copy(SCRIPT.with_name(name), root / "scripts" / name)
    (backend / ".venv").symlink_to(sys.prefix)
    for number, name in ((1, "a"), (2, "b")):
        listed = root / f"{number}.args"
        listed.write_text(f"tests/test_{name}.py\n", encoding="utf-8")
        where = ["--tests", listed, "--out", root / "parts"]
        done = run("collect", f"{number}/2", *where, cwd=backend)
        assert done.returncode == 0, done.stdout + done.stderr
        shutil.rmtree(backend / "mutants")
    return root


def judge(root: Path, **env: str) -> tuple[subprocess.CompletedProcess[str], dict[str, int]]:
    """Гейт с настоящим mutmut на игрушечном проекте; коды порч — из `.meta` прогона."""
    base = {"BASE": "HEAD~1", "LINT_PY_SRC": "backend/src", "MUTATION_WORKERS": "1"}
    base |= {"MUTATION_NO_BUDGET": "1", "MIN_KILLED": "50"}
    done = gate(root / "scripts" / "lint", **base, **env)
    codes: dict[str, int] = {}
    for meta in sorted((root / "backend" / "mutants").rglob("*.meta")):
        codes |= json.loads(meta.read_text(encoding="utf-8"))["exit_code_by_key"]
    return done, codes


def test_a1924_gate_with_ready_stats_judges_the_same_without_the_suite(toy: Path) -> None:
    """A1924: с готовой статистикой гейт судит те же порчи с теми же исходами, что со своей;
    статистика прошлого прогона в `mutants/` не доживает — её место занимает готовая."""
    own, expected = judge(toy)
    stale = toy / "backend" / "mutants" / "mutmut-stats.json"
    stale.write_text("{}", encoding="utf-8")
    ready, codes = judge(toy, MUTATION_STATS=str(toy / "parts"))
    merged = json.loads(stale.read_text(encoding="utf-8"))
    said = "готовая статистика — тестов 2, функций с тестами 2"
    assert (own.returncode, said in own.stdout) == (0, False), own.stdout + own.stderr
    assert (ready.returncode, said in ready.stdout) == (0, True), ready.stdout + ready.stderr
    assert codes == expected
    assert sorted(set(codes.values())) == [0, 1]
    assert sorted(merged["duration_by_test"]) == [
        "tests/test_a.py::test_a",
        "tests/test_b.py::test_b",
    ]


def test_a1921_gate_does_not_judge_without_a_part(toy: Path, tmp_path: Path) -> None:
    """A1921: части нет — гейт не судит, называет её номер, mutmut не запускает."""
    shutil.copy(toy / "parts" / "stats-1.json", tmp_path)
    done, codes = judge(toy, MUTATION_STATS=str(tmp_path))
    assert (done.returncode, "нет части 2 из 2" in done.stdout, codes) == (1, True, {}), done.stdout


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        ("test_b.py::test_b", "test_b.py::test_gone", "Found 1 new tests"),
        ("test_b.py::test_b", "test_b.py::test_gone", "Removed 1 obsolete test names"),
        ('"test_selection": "', '"test_selection": "чужое-', "Running stats"),
    ],
    ids=["new", "obsolete", "config"],
)
def test_a1923_stats_of_another_suite_do_not_judge(
    toy: Path, tmp_path: Path, old: str, new: str, said: str
) -> None:
    """A1923: теста нет в статистике, в ней лишний или настройки другие — mutmut молча догоняет
    сам; гейт не судит и называет, что именно разошлось."""
    for number in (1, 2):
        text = (toy / "parts" / f"stats-{number}.json").read_text(encoding="utf-8")
        target = tmp_path / f"stats-{number}.json"
        target.write_text(text.replace(old, new), encoding="utf-8")
    done, _ = judge(toy, MUTATION_STATS=str(tmp_path))
    out = done.stdout + done.stderr
    assert (done.returncode, "набор тестов разошлись" in out, said in out) == (1, True, True), out
