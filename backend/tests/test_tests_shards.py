"""Доли джобы `tests` (A1889, A1892–A1894): деление файлов по таблице времён и сверка суммы —
`scripts/tests_shards.py` командной строкой, на подставных каталогах, без базы."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import envguard
import pytest

SCRIPT = envguard.ROOT / "scripts" / "tests_shards.py"
TABLE = envguard.ROOT / "scripts" / "tests_shards.json"
HEAD = "a" * 40
#: Полный список: у каждой из двух долей — свой файл.
FULL = {
    1: ["tests/test_a.py::test_one", "tests/test_a.py::test_два[x y]"],
    2: ["tests/test_b.py::test_three"],
}


def run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), *map(str, args)],
        check=False,  # код выхода сверяет сам тест
        capture_output=True,
        text=True,
        timeout=30,
    )


def tree(tmp_path: Path, names: list[str], table: dict[str, float]) -> list[object]:
    """Каталог backend с файлами тестов и таблицей; ответ — доводы сценария о них."""
    (tmp_path / "tests").mkdir(exist_ok=True)
    for name in names:
        (tmp_path / "tests" / name).write_text("", encoding="utf-8")
    (tmp_path / "table.json").write_text(json.dumps(table), encoding="utf-8")
    return ["--root", tmp_path, "--table", tmp_path / "table.json"]


def division(tmp_path: Path, where: list[object], count: int) -> list[list[str]]:
    """Файлы каждой доли из `@`-файла, который получит pytest."""
    out = []
    for number in range(1, count + 1):
        target = tmp_path / f"shard-{number}.args"
        done = run("files", f"{number}/{count}", "--args", target, *where)
        assert done.returncode == 0, done.stdout + done.stderr
        out.append(target.read_text(encoding="utf-8").splitlines())
    return out


def test_a1889_each_file_is_in_one_shard_and_the_split_repeats(tmp_path: Path) -> None:
    """A1889: каждый файл ровно в одной доле, от долгих к быстрым в самую лёгкую; повтор — то же."""
    names = ["test_a.py", "test_b.py", "test_c.py", "test_d.py"]
    table = {"tests/test_a.py": 9.0, "tests/test_b.py": 5.0, "tests/test_c.py": 4.0}
    where = tree(tmp_path, names, {**table, "tests/test_d.py": 1.0})
    first = division(tmp_path, where, 2)
    assert first == [
        ["tests/test_a.py", "tests/test_d.py"],
        ["tests/test_b.py", "tests/test_c.py"],
    ]
    assert division(tmp_path, where, 2) == first


def test_a1889_new_file_moves_no_file_of_the_table(tmp_path: Path) -> None:
    """A1889: файл вне таблицы встаёт в самую лёгкую долю, файлы таблицы остаются на местах."""
    table = {"tests/test_a.py": 9.0, "tests/test_b.py": 2.0}
    before = division(tmp_path, tree(tmp_path, ["test_a.py", "test_b.py"], table), 2)
    after = division(tmp_path, tree(tmp_path, ["test_0new.py"], table), 2)
    assert before == [["tests/test_a.py"], ["tests/test_b.py"]]
    assert after == [["tests/test_a.py"], ["tests/test_0new.py", "tests/test_b.py"]]


def test_a1889_deleted_file_moves_no_other_file(tmp_path: Path) -> None:
    """A1889: файл таблицы удалён из дерева — остальные остаются в своих долях."""
    weights = {"tests/test_a.py": 5.0, "tests/test_b.py": 4.0, "tests/test_c.py": 3.0}
    table = {**weights, "tests/test_d.py": 2.0}
    names = ["test_a.py", "test_b.py", "test_c.py", "test_d.py"]
    where = tree(tmp_path, names, table)
    before = division(tmp_path, where, 2)
    (tmp_path / "tests" / "test_a.py").unlink()
    assert before == [
        ["tests/test_a.py", "tests/test_d.py"],
        ["tests/test_b.py", "tests/test_c.py"],
    ]
    assert division(tmp_path, where, 2) == [["tests/test_d.py"], before[1]]


def test_a1889_new_file_weighs_the_median_of_the_table(tmp_path: Path) -> None:
    """A1889: вес нового файла — медиана таблицы: второй новый файл идёт уже в другую долю."""
    table = {"tests/test_a.py": 10.0, "tests/test_b.py": 7.0}
    names = ["test_a.py", "test_b.py", "test_new1.py", "test_new2.py"]
    assert division(tmp_path, tree(tmp_path, names, table), 2) == [
        ["tests/test_a.py", "tests/test_new2.py"],
        ["tests/test_b.py", "tests/test_new1.py"],
    ]


def test_a1889_file_gone_from_the_tree_is_named_not_run(tmp_path: Path) -> None:
    """A1889: файл таблицы, которого в дереве нет, в долю не идёт и назван строкой."""
    where = tree(tmp_path, ["test_a.py"], {"tests/test_a.py": 2.0, "tests/test_gone.py": 1.0})
    done = run("files", "1/1", "--args", tmp_path / "out.args", *where)
    assert (tmp_path / "out.args").read_text(encoding="utf-8") == "tests/test_a.py\n"
    assert "tests/test_gone.py" in done.stdout, done.stdout + done.stderr


@pytest.mark.parametrize(
    ("shard", "named"), [("2/2", "файлов нет"), ("3/2", "нужен номер"), ("0/2", "нужен номер")]
)
def test_a1889_shard_without_files_is_refused(tmp_path: Path, shard: str, named: str) -> None:
    """A1889: доля без файлов и неверный номер — отказ словами, а не `@`-файл: с пустым списком
    pytest гонит весь набор."""
    target = tmp_path / "out.args"
    done = run("files", shard, "--args", target, *tree(tmp_path, ["test_a.py"], {}))
    assert done.returncode != 0
    assert named in done.stdout + done.stderr
    assert not target.exists()


def test_a1889_the_real_table_divides_the_real_tree_into_five(tmp_path: Path) -> None:
    """A1889: настоящая таблица и дерево тестов — пять непустых долей, все файлы по одному разу."""
    backend = envguard.ROOT / "backend"
    shards = division(tmp_path, ["--root", backend, "--table", TABLE], 5)
    found = sorted(p.relative_to(backend).as_posix() for p in backend.glob("tests/**/test_*.py"))
    assert sorted(name for shard in shards for name in shard) == found


def report(nodes: list[str]) -> dict[str, Any]:
    seconds = {node.split("::")[0]: 1.5 for node in nodes}
    return {"collected": nodes, "ran": nodes, "skipped": [], "seconds": seconds}


def shards_dir(tmp_path: Path) -> Path:
    """Полный список и каталог артефактов двух зелёных долей."""
    where = tmp_path / "shards"
    where.mkdir()
    everything = [node for nodes in FULL.values() for node in nodes]
    full = {"collected": everything, "ran": [], "skipped": [], "seconds": {}}
    (tmp_path / "full.json").write_text(json.dumps(full), encoding="utf-8")
    for number, nodes in FULL.items():
        (where / f"report-{number}.json").write_text(json.dumps(report(nodes)), encoding="utf-8")
        (where / f"head-{number}").write_text(f"{HEAD}\n", encoding="utf-8")
        (where / f"coverage-{number}").write_bytes(b"data")
    return where


def total(tmp_path: Path, result: str = "success") -> subprocess.CompletedProcess[str]:
    args = ["--full", tmp_path / "full.json", "--shards", tmp_path / "shards", "--count", 2]
    return run("sum", *args, "--result", result, "--head", HEAD)


def test_a1891_green_shards_equal_to_the_full_list_are_green(tmp_path: Path) -> None:
    """A1891: доли вместе — полный список без повторов: код 0, строка итога и секунды долей."""
    shards_dir(tmp_path)
    done = total(tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "собрано 3, прошло 3, пропущено 0" in done.stdout
    assert "доля 2/2" in done.stdout


def edit(number: int, **change: Any) -> Callable[[Path], None]:
    def spoil(where: Path) -> None:
        path = where / f"report-{number}.json"
        body = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**body, **change}), encoding="utf-8")

    return spoil


def drop(name: str) -> Callable[[Path], None]:
    return lambda where: (where / name).unlink()


def write(name: str, text: str) -> Callable[[Path], None]:
    def spoil(where: Path) -> None:
        (where / name).write_text(text, encoding="utf-8")

    return spoil


ONE, TWO = FULL[1]
THREE = FULL[2][0]
EXTRA = "tests/test_b.py::test_x"
SPOILED: dict[str, tuple[Callable[[Path], None], list[str]]] = {
    "тест потерян": (edit(1, collected=[ONE], ran=[ONE]), ["потерян", TWO]),
    "тест в двух долях": (
        edit(2, collected=[THREE, ONE], ran=[THREE, ONE]),
        ["в двух долях", ONE, "1", "2"],
    ),
    "лишний тест": (
        edit(2, collected=[THREE, EXTRA], ran=[THREE, EXTRA]),
        ["лишний", EXTRA, "доля 2"],
    ),
    "пропуск": (edit(1, skipped=[TWO]), ["пропущен", TWO, "доля 1"]),
    "собран, но не исполнен": (edit(1, ran=[ONE]), ["не исполнен", TWO, "доля 1"]),
    "нет отчёта": (drop("report-2.json"), ["доля 2", "нет отчёта"]),
    "нет покрытия": (drop("coverage-1"), ["доля 1", "нет данных покрытия"]),
    "нет коммита": (drop("head-1"), ["доля 1", "коммит"]),
    "чужой коммит": (
        write("head-2", "b" * 40),
        ["доля 2", "коммит", "b" * 40],
    ),
    "чужой номер": (
        write("report-3.json", "{}"),
        ["report-3.json", "лишний файл"],
    ),
    "отчёт не читается": (
        write("report-1.json", "{"),
        ["доля 1", "не читается"],
    ),
}


@pytest.mark.parametrize("case", list(SPOILED))
def test_a1892_a1893_spoiled_shards_are_red_and_named(tmp_path: Path, case: str) -> None:
    """A1892, A1893: потерянный, повторённый, лишний, пропущенный или не исполненный тест, доля без
    отчёта, покрытия или с чужого коммита — красное, доля и тест названы."""
    spoil, named = SPOILED[case]
    spoil(shards_dir(tmp_path))
    done = total(tmp_path)
    assert done.returncode == 1, done.stdout + done.stderr
    assert [word for word in named if word not in done.stdout] == [], done.stdout


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped", ""])
def test_a1893_shards_not_green_are_red_with_full_reports(tmp_path: Path, result: str) -> None:
    """A1893: доли упали, отменены или пропущены — красное, даже когда все отчёты на месте."""
    shards_dir(tmp_path)
    done = total(tmp_path, result)
    assert done.returncode == 1, done.stdout + done.stderr
    assert f"исход долей {result!r}" in done.stdout


def test_a1893_empty_full_list_is_red(tmp_path: Path) -> None:
    """A1893: пустой полный список — красное: сверять не с чем, а не «всё сошлось»."""
    where = shards_dir(tmp_path)
    for number in FULL:
        edit(number, collected=[], ran=[])(where)
    (tmp_path / "full.json").write_text(json.dumps(report([])), encoding="utf-8")
    done = total(tmp_path)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "полный список пуст" in done.stdout


COVERED = {
    "src/pkg/__init__.py": (
        "def a(x):\n    if x:\n        return 1\n    return 2\n\n\ndef b():\n    return 3\n"
    ),
    "tests/test_one.py": "from pkg import a\n\n\ndef test_a():\n    assert a(1) == 1\n",
    "tests/test_two.py": "from pkg import a\n\n\ndef test_a():\n    assert a(0) == 2\n",
    "pyproject.toml": (
        '[tool.pytest.ini_options]\npythonpath = ["src"]\n\n'
        '[tool.coverage.run]\nsource = ["src"]\npatch = ["subprocess"]\n'
        'concurrency = ["greenlet", "thread"]\n'
    ),
}


def lines(root: Path, name: str) -> dict[str, Any]:
    files = json.loads((root / name).read_text(encoding="utf-8"))["files"]
    return {path: (body["executed_lines"], body["missing_lines"]) for path, body in files.items()}


def test_a1894_combined_coverage_equals_one_run(tmp_path: Path) -> None:
    """A1894: сведённое покрытие двух долей — те же исполненные и пропущенные строки, что у прогона
    подряд; каждая доля одна покрывает меньше."""

    def tool(*args: str) -> None:
        command = [sys.executable, "-m", *args]
        subprocess.run(command, cwd=tmp_path, check=True, capture_output=True, timeout=60)

    for name, body in COVERED.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(body, encoding="utf-8")
    suite = ["pytest", "-p", "no:cacheprovider", "--cov"]
    tool(*suite, "--cov-report=json:full.json")
    for number, name in enumerate(("test_one.py", "test_two.py"), 1):
        (tmp_path / "shard.args").write_text(f"tests/{name}\n", encoding="utf-8")
        tool(*suite, f"--cov-report=json:shard-{number}.json", "@shard.args")
        (tmp_path / ".coverage").rename(tmp_path / f"coverage-{number}")
    tool("coverage", "combine", "--keep", "coverage-1", "coverage-2")
    tool("coverage", "json", "-o", "sum.json")
    assert lines(tmp_path, "sum.json") == lines(tmp_path, "full.json")
    assert lines(tmp_path, "shard-1.json") != lines(tmp_path, "full.json")


def test_weigh_writes_the_table_from_the_reports(tmp_path: Path) -> None:
    """Новая таблица — секунды файлов из отчётов долей, по имени файла."""
    where = shards_dir(tmp_path)
    done = run("weigh", "--shards", where, "--table", tmp_path / "new.json")
    assert done.returncode == 0, done.stdout + done.stderr
    written = json.loads((tmp_path / "new.json").read_text(encoding="utf-8"))
    assert written == {"tests/test_a.py": 1.5, "tests/test_b.py": 1.5}
