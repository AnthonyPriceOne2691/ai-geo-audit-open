"""A1920–A1927: статистика порч Python один раз на запрос и доли по весу порч.

Судятся `scripts/mutation_stats.py` и гейт, который его зовёт.

Слияние и отказы — на подставных частях; сбор частей и гейт с готовой статистикой
(`scripts/mutation_run.py`) — настоящим mutmut на игрушечном проекте из двух модулей. Базы нет: у
игрушечного проекта своя папка тестов.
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


def run(*args: object, cwd: Path | None = None, said: str = "") -> subprocess.CompletedProcess[str]:
    """Сценарий отдельным процессом питоном venv, с окружением с нуля; `said` — его stdin."""
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *map(str, args)],
        env={"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")},
        cwd=cwd,
        input=said,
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
    assert (done.returncode, said in done.stderr, out.exists()) == (1, True, False), done.stderr


def test_a1921_torn_part_is_named(tmp_path: Path) -> None:
    """A1921: часть не читается — отказ с именем файла, а не разбор без неё."""
    merge(tmp_path, parts())
    (tmp_path / "parts" / "stats-2.json").write_text('{"part": 2', encoding="utf-8")
    done, _ = merge(tmp_path, parts()[:1])
    assert done.returncode == 1
    assert "stats-2.json не читается" in done.stderr, done.stderr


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
    assert (done.returncode, said in done.stderr, out.exists()) == (1, True, False), done.stderr


def test_a1922_parts_without_tests_are_refused(tmp_path: Path) -> None:
    """A1922: частей две, а тестов в них нет — отказ: mutmut снял бы статистику сам."""
    done, _ = merge(tmp_path, [part(1, {}, {}), part(2, {}, {})])
    assert (done.returncode, "нет ни одного теста" in done.stderr) == (1, True), done.stderr


#: Порчи двух файлов: у `x_slow` тест на 10 с, у `x_fast` — на 0,1 с, у `x_bare` тестов нет.
SLOW, FAST, BARE = "pkg.a.x_slow", "pkg.b.x_fast", "pkg.b.x_bare"
MUTANTS = {
    "src/pkg/a.py": [f"{SLOW}__mutmut_{n}" for n in (1, 2, 3)],
    "src/pkg/b.py": [f"{FAST}__mutmut_{n}" for n in (1, 2, 3, 4, 5)] + [f"{BARE}__mutmut_1"],
    "src/pkg/const.py": [],
}


def shares(
    where: Path, files: tuple[str, ...], count: int = 2
) -> list[subprocess.CompletedProcess[str]]:
    """Деление порч `files` на `count` долей: планы — в `where/shares`."""
    bodies = [part(1, {SLOW: [A]}, {}), part(2, {FAST: [B]}, {})]
    bodies[0]["stats"]["duration_by_test"] = {A: 10.0}
    bodies[1]["stats"]["duration_by_test"] = {B: 0.1}
    done, stats = merge(where, [body | {"mutants": MUTANTS} for body in bodies])
    assert done.returncode == 0, done.stderr
    ready = ["--parts", where / "parts", "--head", HEAD, "--stats", stats]
    plans = [where / "shares" / f"plan-{k}-of-{count}.json" for k in range(1, count + 1)]
    return [
        run("share", f"{k}/{count}", *ready, "--plan", plan, said="\n".join(files))
        for k, plan in enumerate(plans, 1)
    ]


def plan(where: Path, number: int) -> Body:
    body: Body = json.loads((where / "shares" / f"plan-{number}-of-2.json").read_text("utf-8"))
    return body


def test_a1926_mutants_are_divided_by_weight(tmp_path: Path) -> None:
    """A1926: вес порчи — секунды её тестов и запуск сессии: три тяжёлых порчи одного файла идут в
    обе доли, лёгкие выравнивают; каждая порча ровно в одной доле, полный список у долей один."""
    done = shares(tmp_path, ("src/pkg/a.py", "src/pkg/b.py"))
    assert [one.returncode for one in done] == [0, 0], done[0].stderr
    first, second = plan(tmp_path, 1), plan(tmp_path, 2)
    everything = sorted(MUTANTS["src/pkg/a.py"] + MUTANTS["src/pkg/b.py"])
    assert first["full"] == second["full"] == everything
    assert sorted(first["mine"] + second["mine"]) == everything
    assert [sum(SLOW in name for name in own["mine"]) for own in (first, second)] == [2, 1]
    assert [sum(FAST in name for name in own["mine"]) for own in (first, second)] == [0, 5]
    assert done[0].stdout.splitlines() == ["9", *first["mine"]]
    assert "доля 1/2 — порч 3 из 9, вес 24 с из 46" in done[0].stderr


def test_a1926_untested_mutants_never_make_a_share_of_their_own(tmp_path: Path) -> None:
    """A1926: порчи без тестов весят ноль и идут в первую долю, к самой тяжёлой порче. Порч с
    тестами пять, а долей семь: доля из одних «no tests» гейту нечего судить — он был бы красным."""
    done = shares(tmp_path, ("src/pkg/b.py",), count=7)
    assert [one.returncode for one in done] == [0] * 7, done[0].stderr
    mine = [one.stdout.splitlines()[1:] for one in done]
    fast = [[f"{FAST}__mutmut_{n}"] for n in (1, 2, 3, 4, 5)]
    assert mine == [[f"{BARE}__mutmut_1", *fast[0]], *fast[1:], [], []]


def test_a1926_only_changed_files_are_divided(tmp_path: Path) -> None:
    """A1926: в доли идут порчи изменённых файлов; файл из одних констант — честный ноль."""
    shares(tmp_path, ("src/pkg/b.py",))
    assert plan(tmp_path, 1)["full"] == sorted(MUTANTS["src/pkg/b.py"])
    done = shares(tmp_path, ("src/pkg/const.py",))
    assert [(one.returncode, one.stdout) for one in done] == [(0, "0\n")] * 2
    assert "файлов без порч 1: src/pkg/const.py" in done[0].stderr


@pytest.mark.parametrize(
    ("files", "said"),
    [((), "список изменённых файлов пуст"), (("src/pkg/new.py",), "src/pkg/new.py: в частях")],
    ids=["no-files", "unknown-file"],
)
def test_a1927_unknown_or_empty_list_is_refused(
    tmp_path: Path, files: tuple[str, ...], said: str
) -> None:
    """A1927: файлов нет или части о файле не знают — отказ, а не «порч нет»."""
    done = shares(tmp_path, files)[0]
    assert (done.returncode, done.stdout, said in done.stderr) == (1, "", True), done.stderr


def judged(where: Path) -> Path:
    """Две доли с исходами и счётом: живая одна — порча без тестов."""
    shares(where, ("src/pkg/a.py", "src/pkg/b.py", "src/pkg/const.py"))
    folder = where / "shares"
    for number in (1, 2):
        mine = plan(where, number)["mine"]
        status = {name: "no tests" if BARE in name else "killed" for name in mine}
        rows = "".join(f"    {name}: {said}\n" for name, said in status.items())
        rows += "    pkg.c.x_other__mutmut_1: not checked\n"
        done = run("outcomes", "--plan", folder / f"plan-{number}-of-2.json", said=rows)
        assert done.returncode == 0, done.stderr
        killed = list(status.values()).count("killed")
        (folder / f"shard-{number}-of-2.counts").write_text(f"{killed} {len(mine)}\n", "utf-8")
    return folder


def test_a1927_sum_counts_every_mutant_once_and_names_the_living(tmp_path: Path) -> None:
    """A1927: доли вместе — полный список, каждая порча один раз; живые — поимённо со статусом."""
    done = run("sum", "--dir", judged(tmp_path), "--count", 2)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "mutation: порч 9, по долям 3 + 6; каждая ровно в одной",
        "mutation: файлов без порч 1: src/pkg/const.py",
        f"  {BARE}__mutmut_1: no tests",
    ]


def test_a1927_request_without_python_is_green(tmp_path: Path) -> None:
    """A1927: кода Python в запросе нет — у долей счёт «0 0» без планов, сумма зелёная."""
    for number in (1, 2):
        (tmp_path / f"shard-{number}-of-2.counts").write_text("0 0\n", encoding="utf-8")
    done = run("sum", "--dir", tmp_path, "--count", 2)
    assert (done.returncode, "порч 0, по долям 0 + 0" in done.stdout) == (0, True), done.stderr


def change(folder: Path, edit: Callable[[Body], None]) -> None:
    """Правка плана второй доли."""
    target = folder / "plan-2-of-2.json"
    body = json.loads(target.read_text(encoding="utf-8"))
    edit(body)
    target.write_text(json.dumps(body), encoding="utf-8")


def drop(body: Body) -> None:
    body["outcomes"].pop(body["mine"].pop())


def twice(body: Body) -> None:
    body["mine"].append(f"{SLOW}__mutmut_1")
    body["outcomes"][f"{SLOW}__mutmut_1"] = "killed"


LOSSES: list[tuple[str, Callable[[Path], object], str]] = [
    ("no-counts", lambda d: (d / "shard-2-of-2.counts").unlink(), "доля 2: счёта нет"),
    ("no-plan", lambda d: (d / "plan-2-of-2.json").unlink(), "доля 2: счёт есть, а плана"),
    ("counts", lambda d: (d / "shard-2-of-2.counts").write_text("5 6"), "счёт 5 из 6, а по"),
    (
        "outcome",
        lambda d: change(d, lambda body: body["outcomes"].popitem()),
        "доля 2: исходы не у всех порч — 5 из 6",
    ),
    (
        "full",
        lambda d: change(d, lambda body: body["full"].pop()),
        "доля 2: полный список не как у доли 1 — порч 8 и 9",
    ),
    ("lost", lambda d: change(d, drop), "порчи нет ни в одной доле: "),
    ("twice", lambda d: change(d, twice), f"порча в двух долях: {SLOW}__mutmut_1"),
]


@pytest.mark.parametrize(("case", "spoil", "said"), LOSSES, ids=[c[0] for c in LOSSES])
def test_a1927_sum_is_red_when_a_mutant_is_lost(
    tmp_path: Path, case: str, spoil: Callable[[Path], object], said: str
) -> None:
    """A1927: нет счёта, плана или исхода, списки разные, порча потеряна или взята дважды — красное
    с номером доли или именем порчи."""
    folder = judged(tmp_path)
    spoil(folder)
    if case in {"lost", "twice"}:  # счёт — по исходам доли: беда только в делении
        status = list(plan(tmp_path, 2)["outcomes"].values())
        line = f"{status.count('killed')} {len(status)}\n"
        (folder / "shard-2-of-2.counts").write_text(line, encoding="utf-8")
    done = run("sum", "--dir", folder, "--count", 2)
    assert (done.returncode, said in done.stderr) == (1, True), done.stdout + done.stderr


def test_a1927_mutant_without_an_outcome_stops_the_shard(tmp_path: Path) -> None:
    """A1927: mutmut не назвал исход порчи доли — отказ с её именем, план остаётся без исходов."""
    shares(tmp_path, ("src/pkg/a.py",))
    target = tmp_path / "shares" / "plan-1-of-2.json"
    done = run("outcomes", "--plan", target, said=f"    {SLOW}__mutmut_9: killed\n")
    assert (done.returncode, f"без исхода: {SLOW}__mutmut_" in done.stderr) == (1, True)
    assert plan(tmp_path, 1)["outcomes"] == {}


@pytest.mark.parametrize(
    ("name", "src", "python"),
    [
        ("pkg/a.py", "backend/src", True),
        ("pkg/a.py pkg/test_a.py", "backend/src", True),
        ("pkg/имя~с~пробелом.py", "backend/src", True),
        ("pkg/test_a.py", "backend/src", False),
        ("pkg/tests/a.py", "backend/src", False),
        ("tests/a.py", "backend", False),
        ("app.ts", "frontend/src", False),
    ],
    ids=[
        "code",
        "code-and-test",
        "cyrillic-space",
        "test-file",
        "tests-folder",
        "outside-src",
        "ts",
    ],
)
def test_a1925_question_about_python_is_the_gate_rule(
    tmp_path: Path, name: str, src: str, python: bool
) -> None:
    """A1925: `changed` и гейт отвечают об одном диффе одинаково — иначе джоба промолчала бы там,
    где доле нужна статистика, или сняла бы её зря."""
    (tmp_path / "backend" / "src").mkdir(parents=True)  # код есть, но не изменён
    (tmp_path / "backend" / "src" / "keep.py").write_text("X = 1\n", encoding="utf-8")
    files = tuple(one.replace("~", " ") for one in name.split())
    root = make_repo(tmp_path, files, src=src)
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


#: Журнал тестов игрушечного проекта по фазам mutmut и сбои по слову из `TOY_STATE/mode`: `fail` и
#: `skip` — «служба умерла»: без порчи тест не проходит, если файл `dead` уже есть, а кладёт его
#: первая же порча; `crash` — сессия порчи падает до первого теста; `exit` — процесс порчи выходит
#: посреди теста, как у сторожа зависаний.
CONFTEST = """import os
from pathlib import Path

import pytest

PHASE = "MUTANT_UNDER_TEST"


def mode():
    said = Path(os.environ.get("TOY_STATE", "/нет")) / "mode"
    return said.read_text() if said.exists() else ""


def pytest_collection_modifyitems():
    if mode() == "crash" and "__mutmut_" in os.environ.get(PHASE, ""):
        raise RuntimeError("сессия порчи не началась")


@pytest.fixture(autouse=True)
def journal(request):
    if "TOY_STATE" not in os.environ:
        return
    state, phase = Path(os.environ["TOY_STATE"]), os.environ.get(PHASE, "-")
    with (state / "journal").open("a") as out:
        out.write(f"{phase}|{request.node.name}\\n")
    if mode() == "exit" and "__mutmut_" in phase:
        os._exit(1)
    if mode() in ("fail", "skip"):
        if phase == "" and (state / "dead").exists():
            getattr(pytest, mode())("служба не отвечает")
        if "__mutmut_" in phase:
            (state / "dead").touch()
"""


@pytest.fixture(scope="module")
def toy(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Игрушечный проект: `a` проверяют быстрый тест и медленный, `b` тест только зовёт; две
    настоящие части статистики."""
    root = tmp_path_factory.mktemp("toy")
    backend = root / "backend"
    (backend / "tests").mkdir(parents=True)
    (backend / "pyproject.toml").write_text(
        '[tool.mutmut]\nsource_paths = ["src"]\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\npythonpath = ["."]\n',
        encoding="utf-8",
    )
    for name, line in (("a", "assert a.f(1) == 2"), ("b", "b.f(1)")):
        text = f"import time\n\nfrom pkg import {name}\n\n\ndef test_{name}():\n    {line}\n"
        (backend / "tests" / f"test_{name}.py").write_text(text, encoding="utf-8")
    with (backend / "tests" / "test_a.py").open("a", encoding="utf-8") as out:
        out.write("\n\ndef test_a_slow():\n    time.sleep(0.1)\n    assert a.f(1) == 2\n")
    (backend / "tests" / "conftest.py").write_text(CONFTEST, encoding="utf-8")
    (root / ".gitignore").write_text("mutants/\n.venv\nparts/\n*.args\n", encoding="utf-8")
    make_repo(root, ("pkg/a.py", "pkg/b.py"))
    for name in (SCRIPT.name, "mutation_recheck.py", "mutation_run.py"):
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
    said = "готовая статистика — тестов 3, функций с тестами 2"
    assert (own.returncode, said in own.stdout) == (0, False), own.stdout + own.stderr
    assert (ready.returncode, said in ready.stdout) == (0, True), ready.stdout + ready.stderr
    assert codes == expected
    assert sorted(set(codes.values())) == [0, 1]
    assert sorted(merged["duration_by_test"]) == [
        "tests/test_a.py::test_a",
        "tests/test_a.py::test_a_slow",
        "tests/test_b.py::test_b",
    ]


def clean(state: Path) -> list[str]:
    """Тесты, что шли без порчи, по порядку: чистый прогон и проверка убивших."""
    rows = (state / "journal").read_text(encoding="utf-8").splitlines()
    return [row.removeprefix("|") for row in rows if row.startswith("|")]


def test_a1924_clean_run_is_short_and_the_killers_pass_after(toy: Path, tmp_path: Path) -> None:
    """A1924: своя статистика — чистым прогоном идут все тесты порч; готовая — по быстрому тесту на
    функцию, а после порч — убившие тесты, каждый раз."""
    own, ready = tmp_path / "own", tmp_path / "ready"
    own.mkdir()
    ready.mkdir()
    judge(toy, TOY_STATE=str(own))
    done, _ = judge(toy, MUTATION_STATS=str(toy / "parts"), TOY_STATE=str(ready))
    assert sorted(clean(own)) == ["test_a", "test_a_slow", "test_b"]
    assert (done.returncode, clean(ready)) == (0, ["test_a", "test_b", "test_a"]), done.stdout
    said = "до порч быстрых тестов 2 вместо 3"
    assert (said in done.stdout, "убивших тестов 1 у порч 2" in done.stdout) == (True, True)


def test_a1924_process_that_left_amid_a_test_names_the_killer(toy: Path, tmp_path: Path) -> None:
    """A1924: процесс порчи вышел посреди теста, мимо pytest, — убивший назван: это начатый тест."""
    (tmp_path / "mode").write_text("exit", encoding="utf-8")
    done, _ = judge(toy, MUTATION_STATS=str(toy / "parts"), TOY_STATE=str(tmp_path))
    ran = ["test_a", "test_b"]
    assert (done.returncode, clean(tmp_path)) == (0, ran + ran), done.stdout + done.stderr
    assert "убивших тестов 2 у порч 4" in done.stdout


@pytest.mark.parametrize(
    ("mode", "dead", "said"),
    [
        ("fail", True, "Failed to run clean test"),
        ("fail", False, "без порчи упал tests/test_a.py::test_a, а им убито порч 2"),
        ("skip", False, "без порчи не прошёл tests/test_a.py::test_a, а им убито порч 2"),
        ("crash", False, "убита, а убившего теста нет: pkg.a.x_f__mutmut_1"),
    ],
    ids=["dead-before", "died-amid", "skipped", "no-killer"],
)
def test_a1924_kill_without_a_clean_killer_is_not_judged(
    toy: Path, tmp_path: Path, mode: str, dead: bool, said: str
) -> None:
    """A1924: служба умерла до порч или посреди них, убивший тест без порчи пропущен или не назван —
    «убита» не доказана: доля не судит, счёта не пишет и говорит почему."""
    (tmp_path / "mode").write_text(mode, encoding="utf-8")
    if dead:
        (tmp_path / "dead").touch()
    env = {"MUTATION_SHARD": "1/1", "MUTATION_COUNTS_DIR": str(tmp_path / "counts")}
    done, _ = judge(toy, MUTATION_STATS=str(toy / "parts"), TOY_STATE=str(tmp_path), **env)
    out = done.stdout + done.stderr
    assert (done.returncode, said in out) == (1, True), out
    assert not list(tmp_path.rglob("*.counts"))


def test_a1926_gate_shards_judge_every_mutant_once(toy: Path, tmp_path: Path) -> None:
    """A1926, A1927: доли гейта с готовой статистикой делят порчи одного диффа по весу; вместе —
    исходы одной машины поимённо, доле без порч — счёт «0 0»; сумма сходится."""
    _, expected = judge(toy)
    found: dict[str, str] = {}
    sizes = []
    ran = []
    for number in range(1, 6):
        state = tmp_path / str(number)
        state.mkdir()
        (state / "journal").touch()
        env = {"MUTATION_SHARD": f"{number}/5", "MUTATION_COUNTS_DIR": str(tmp_path)}
        done, _ = judge(toy, MUTATION_STATS=str(toy / "parts"), TOY_STATE=str(state), **env)
        assert done.returncode == 0, done.stdout + done.stderr
        ran.append(clean(state))
        body = json.loads((tmp_path / f"plan-{number}-of-5.json").read_text(encoding="utf-8"))
        found |= body["outcomes"]
        sizes.append(len(body["mine"]))
    done = run("sum", "--dir", tmp_path, "--count", 5)
    assert (done.returncode, sizes) == (0, [1, 1, 1, 1, 0]), done.stderr
    assert found == {name: {0: "survived", 1: "killed"}[code] for name, code in expected.items()}
    assert ran == [["test_a"] * 2, ["test_a"] * 2, ["test_b"], ["test_b"], []]


def test_a1924_clean_run_never_asks_for_the_whole_suite() -> None:
    """A1924: у функций порч тестов нет — чистым прогоном идёт самый быстрый тест набора: пустой
    список тестов pytest понял бы как весь набор."""
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import mutation_run as m; "
        "m.state().duration_by_test.update({'slow': 2.0, 'quick': 1.0}); "
        "print(m.quickest(['pkg.a.x_f__mutmut_1']), m.quickest(['pkg.a.*']))"
    )
    asked = [sys.executable, "-B", "-c", code, str(SCRIPT.parent)]
    done = subprocess.run(asked, capture_output=True, text=True, timeout=60, check=False)
    assert done.stdout == "['quick'] ['quick']\n", done.stderr


def test_a1921_gate_does_not_judge_without_a_part(toy: Path, tmp_path: Path) -> None:
    """A1921: части нет — гейт не судит, называет её номер, mutmut не запускает."""
    shutil.copy(toy / "parts" / "stats-1.json", tmp_path)
    done, codes = judge(toy, MUTATION_STATS=str(tmp_path))
    assert (done.returncode, "нет части 2 из 2" in done.stderr, codes) == (1, True, {}), done.stderr


@pytest.mark.parametrize(
    ("spoil", "said"),
    [
        (lambda found: found.pop("src/pkg/b.py"), "src/pkg/b.py: в частях статистики файла нет"),
        (
            lambda found: found["src/pkg/b.py"].pop(),
            "порч у изменённых файлов 4, а в плане долей 3",
        ),
    ],
    ids=["file", "mutant"],
)
def test_a1927_gate_refuses_a_list_that_is_not_the_diff(
    toy: Path, tmp_path: Path, spoil: Callable[[dict[str, list[str]]], object], said: str
) -> None:
    """A1927: в частях нет изменённого файла или его порчи — доля не судит и счёта не пишет, а не
    «порч на неё не пришлось»."""
    for number in (1, 2):
        body = json.loads((toy / "parts" / f"stats-{number}.json").read_text(encoding="utf-8"))
        spoil(body["mutants"])
        (tmp_path / f"stats-{number}.json").write_text(json.dumps(body), encoding="utf-8")
    env = {"MUTATION_SHARD": "1/2", "MUTATION_COUNTS_DIR": str(tmp_path / "counts")}
    done, _ = judge(toy, MUTATION_STATS=str(tmp_path), **env)
    out = done.stdout + done.stderr
    assert (done.returncode, said in out) == (1, True), out
    assert not list(tmp_path.rglob("*.counts"))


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
