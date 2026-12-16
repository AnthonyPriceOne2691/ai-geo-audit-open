"""A289: доли мутационного гейта у python-половины и сумма долей — настоящими скриптами гейта.

Доля выбирает файлы `ts_shard` канона и только считает; порог 60 % судит сумма счёта всех долей;
доля без счёта — сумма «не судит» с номером доли; доле без файлов — счёт «0 0», сумма не красная.
mutmut здесь не запускается: доля с файлами проверяется до инструментов, в PATH гейта mutmut нет.
Доля TS-половины (A890) — с подставным Stryker, порч он не гоняет.
"""

from __future__ import annotations

import fnmatch
import json
import os
import shutil
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any

import envguard
import pytest

LINT = envguard.ROOT / "scripts" / "lint"
PARTS = (
    "check_mutation_gate.sh",
    "mutation_ts.sh",
    "mutation_shard.sh",
    "mutation_py.sh",
    "mutation_verdict.sh",
)
#: PATH гейта без каталогов с mutmut: доля с файлами доходит до проверки инструментов, не дальше.
PATH = os.pathsep.join(
    part
    for part in os.environ.get("PATH", "").split(os.pathsep)
    if part and not (Path(part) / "mutmut").exists()
)
#: Окружение git проб без `GIT_*`: под хуком git они смотрели бы в репозиторий проекта.
GIT_ENV = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def gate(lint: Path, **env: str) -> subprocess.CompletedProcess[str]:
    """Вход гейта отдельным процессом с окружением с нуля: PATH без mutmut и заданное."""
    return subprocess.run(
        ["bash", str(lint / "check_mutation_gate.sh")],
        env={"PATH": PATH, "HOME": os.environ.get("HOME", ""), **env},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def bash(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    command = ["bash", "-c", script, "probe", *args]
    return subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)


@pytest.mark.parametrize(
    ("lines", "code", "said"),
    [
        ({1: "30 40", 2: "10 40", 3: "20 20", 4: "0 0"}, 0, "убито 60 из 100 (60%)"),
        ({1: "30 40", 2: "9 40", 3: "20 20", 4: "0 0"}, 1, "ERROR"),
        ({1: "0 0", 2: "0 0", 3: "0 0", 4: "0 0"}, 0, "мутантов нет, судить нечего"),
        ({1: "30 40", 2: "10 40", 4: "0 0"}, 1, "нет счёта долей 3 "),
    ],
    ids=["total-60", "total-59", "all-empty", "shard-3-silent"],
)
def test_a289_sum_judges_the_total_and_names_a_silent_shard(
    tmp_path: Path, lines: dict[int, str], code: int, said: str
) -> None:
    """A289: порог — по сумме: доля с 25 % при общих 60 % — зелёное, общие 59 % — красное; все доли
    пусты — «судить нечего», не красное; доля без счёта — сумма не судит и называет её номер, а не
    считает по трём."""
    for shard, line in lines.items():
        (tmp_path / f"shard-{shard}-of-4.counts").write_text(f"{line}\n", encoding="utf-8")
    done = gate(LINT, MUTATION_SUM="4", MUTATION_COUNTS_DIR=str(tmp_path))
    out = done.stdout + done.stderr
    assert (done.returncode, said in out) == (code, True), out


@pytest.mark.parametrize("count", [1, 3, 4, 9])
def test_a289_each_file_goes_to_exactly_one_shard(count: int) -> None:
    """A289: доли покрывают изменённые файлы без пересечений — каждая порча файла ровно на одной
    машине; файлов меньше четырёх — лишние доли пусты, а не повтор чужих."""
    files = [f"backend/src/pkg/m{i}.py" for i in range(count)]
    script = 'green= yellow= reset=; not_judged() { exit 9; }; . "$1"; MUTATION_SHARD=$2; shift 2\n'
    script += 'changed=$(printf "%s\\n" "$@"); ts_shard && printf "%s\\n" "$changed"'
    shard = str(LINT / "mutation_shard.sh")
    picked = [
        [line for line in bash(script, shard, f"{k}/4", *files).stdout.splitlines() if "/m" in line]
        for k in range(1, 5)
    ]
    flat = [name for chosen in picked for name in chosen]
    empty = [chosen for chosen in picked if not chosen]
    assert (sorted(flat), len(set(flat)), len(empty)) == (files, len(flat), max(0, 4 - count))


def make_repo(root: Path, files: tuple[str, ...], src: str = "backend/src") -> Path:
    """Копия гейта и файлы в `src` (по умолчанию python), изменённые после базы `HEAD~1`."""
    lint = root / "scripts" / "lint"
    lint.mkdir(parents=True)
    for part in PARTS:
        shutil.copy(LINT / part, lint / part)
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    git += ["-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "init", "-q"], env=GIT_ENV, check=True)
    for text, message in (("X = 1\n", "база"), ("def f(x):\n    return x + 1\n", "правка")):
        for name in files:
            path = root / src / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        subprocess.run([*git, "add", "-A"], env=GIT_ENV, check=True)
        subprocess.run([*git, "commit", "-qm", message], env=GIT_ENV, check=True)
    return root


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path, ("pkg/a.py", "pkg/b.py"))


@pytest.mark.parametrize(
    ("shard", "base", "code", "said", "count"),
    [
        ("3/4", "HEAD~1", 0, "доля 3/4 — файлов на неё не пришлось", "0 0"),
        ("2/4", "HEAD", 0, "изменённых prod-файлов нет", "0 0"),
        ("1/4", "HEAD~1", 1, "mutmut не найден", None),
    ],
    ids=["no-files", "no-diff", "files"],
)
def test_a289_python_shard_counts_empty_and_judges_its_files(
    repo: Path, shard: str, base: str, code: int, said: str, count: str | None
) -> None:
    """A289: python-половина больше не отказывает доле; доле без файлов и запросу без python — счёт
    «0 0» и выход нулём без mutmut; доля с файлом идёт судить — до проверки инструментов, без
    счёта."""
    folder = repo / "counts"
    env = {"BASE": base, "LINT_PY_SRC": "backend/src", "MUTATION_SHARD": shard}
    done = gate(repo / "scripts" / "lint", MUTATION_COUNTS_DIR=str(folder), **env)
    out = done.stdout + done.stderr
    written = folder / f"shard-{shard[0]}-of-4.counts"
    found = written.read_text(encoding="utf-8").strip() if written.exists() else None
    assert (done.returncode, said in out, "только у TS-половины" in out) == (code, True, False), out
    assert found == count


@pytest.mark.parametrize(
    ("shard", "code", "said", "count"),
    [
        ("2/4", 0, "доля 2/4 — файлов на неё не пришлось", "0 0"),
        ("3/4", 0, "доля 3/4 — файлов на неё не пришлось", "0 0"),
        ("4/4", 0, "доля 4/4 — файлов на неё не пришлось", "0 0"),
        ("1/4", 1, "отчёт не найден", None),
    ],
    ids=["no-files-2", "no-files-3", "no-files-4", "file"],
)
def test_a890_ts_shard_counts_empty_and_goes_to_stryker_with_its_file(
    tmp_path: Path, shard: str, code: int, said: str, count: str | None
) -> None:
    """A890: TS-половина в доле — доле, на которую файл не пришёлся, слова деления, счёт «0 0» и
    выход нулём; доля с файлом идёт к Stryker: подставной молча падает без отчёта — гейт не судит,
    счёта и слов деления нет."""
    root = make_repo(tmp_path, ("app.ts",), src="frontend/src")
    config = {"testRunner": "vitest", "mutate": ["frontend/src/**/*.ts"]}
    (root / "stryker.config.json").write_text(json.dumps(config), encoding="utf-8")
    fake = root / "frontend" / "node_modules" / ".bin" / "stryker"
    fake.parent.mkdir(parents=True)
    fake.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
    fake.chmod(0o755)
    folder = root / "counts"
    env = {"BASE": "HEAD~1", "LINT_PY_SRC": "нет-такого-каталога", "MUTATION_SHARD": shard}
    done = gate(root / "scripts" / "lint", MUTATION_COUNTS_DIR=str(folder), **env)
    out = done.stdout + done.stderr
    written = folder / f"shard-{shard[0]}-of-4.counts"
    found = written.read_text(encoding="utf-8").strip() if written.exists() else None
    split = "файлов на неё не пришлось" in out
    assert (done.returncode, said in out, split, found) == (code, True, code == 0, count), out


#: Подделка mutmut: версия, а `run` пишет маски в файл `GLOBS_FILE` — порчи не гоняются.
FAKE_MUTMUT = """#!/usr/bin/env bash
case "$1" in
  --version) echo "mutmut, version 3.8.1" ;;
  run) shift; printf '%s\\n' "$@" >> "$GLOBS_FILE" ;;
esac
"""
#: Дифф: `__init__.py` пакета с модулем и модулем подпакета, и два модуля без изменённого пакета.
PACKAGE = ("pkg/__init__.py", "pkg/m.py", "pkg/sub/n.py", "other/a.py", "other/b.py")
#: Тот же дифф и изменённый `__init__.py` подпакета.
NESTED = (*PACKAGE, "pkg/sub/__init__.py")
#: Порчи по правилу имён mutmut 3.8.1: модуль, затем `x_функция__mutmut_N` или
#: `xǁКлассǁметод__mutmut_N`; у `pkg/__init__.py` модуль — `pkg` (`.__init__` mutmut срезает).
NAMES = (
    "pkg.x_f__mutmut_1",
    "pkg.xǁKǁm__mutmut_1",
    "pkg.m.x_g__mutmut_1",
    "pkg.sub.n.x_h__mutmut_1",
    "pkg.sub.x_s__mutmut_1",
    "pkg.sub.xǁLǁk__mutmut_1",
    "pkg.u.x_u__mutmut_1",
    "other.a.x_a__mutmut_1",
    "other.b.x_b__mutmut_1",
    "other.c.x_c__mutmut_1",
)
#: Свои порчи диффа `PACKAGE`: порчи нетронутых `pkg/u.py`, `pkg/sub/__init__.py` и `other/c.py` —
#: не его.
OWN = {
    "pkg.x_f__mutmut_1",
    "pkg.xǁKǁm__mutmut_1",
    "pkg.m.x_g__mutmut_1",
    "pkg.sub.n.x_h__mutmut_1",
    "other.a.x_a__mutmut_1",
    "other.b.x_b__mutmut_1",
}


@pytest.mark.parametrize(
    ("diff", "own"),
    [(PACKAGE, OWN), (NESTED, OWN | {"pkg.sub.x_s__mutmut_1", "pkg.sub.xǁLǁk__mutmut_1"})],
    ids=["package", "nested"],
)
def test_package_init_mask_picks_only_its_own_mutants(
    tmp_path: Path, diff: tuple[str, ...], own: set[str]
) -> None:
    """Находка ведущей 2026-12-09 (Ч3.2б: 316 чужих порч из 1103): маска изменённого
    `пакет/__init__.py` выбирает порчи только самого `__init__.py` — функции и методы, — а не
    модулей пакета и подпакетов, тронутых и нет. A289 (находки проверяющей 2026-11-23T12:16Z
    и 12:50Z): маски — из настоящего гейта, выбор — `fnmatch`, как у mutmut; каждую порчу
    выбирает не больше одной доли, а все доли вместе — то же, что одна машина."""
    root = make_repo(tmp_path / "repo", diff)
    fake = root / "backend" / ".venv" / "bin" / "mutmut"
    fake.parent.mkdir(parents=True)
    fake.write_text(FAKE_MUTMUT, encoding="utf-8")
    fake.chmod(0o755)
    picked: dict[str, set[str]] = {}
    for shard in ("", "1/4", "2/4", "3/4", "4/4"):
        globs = tmp_path / f"globs-{shard.replace('/', '-') or 'one'}.txt"
        globs.touch()
        env = {"BASE": "HEAD~1", "LINT_PY_SRC": "backend/src", "MUTATION_NO_BUDGET": "1"}
        env |= {"MUTATION_SHARD": shard, "GLOBS_FILE": str(globs)}
        gate(root / "scripts" / "lint", MUTATION_COUNTS_DIR=str(tmp_path / "counts"), **env)
        masks = globs.read_text(encoding="utf-8").split()
        picked[shard] = {name for name in NAMES if any(fnmatch.fnmatch(name, m) for m in masks)}
    shards = [picked[f"{k}/4"] for k in range(1, 5)]
    twice = sorted(name for name in NAMES if sum(name in chosen for chosen in shards) > 1)
    assert (twice, set().union(*shards)) == ([], picked[""])
    assert picked[""] == own


def block(start: str, part: str = "mutation_verdict.sh") -> str:
    """Кусок части гейта от строки `start` до закрывающей скобки или `fi` блока."""
    text = (LINT / part).read_text(encoding="utf-8")
    begin = text.index(start)
    ends = [text.find(mark, begin) + len(mark) for mark in ("\nfi\n", "\n}\n")]
    return text[begin : min(end for end in ends if end > begin + 4)]


@pytest.mark.parametrize("shard", ["2/4", ""], ids=["shard", "whole-run"])
def test_a289_python_shard_counts_after_its_recheck_and_skips_the_threshold(
    tmp_path: Path, shard: str
) -> None:
    """A289, находка проверяющей 2026-11-23T12:50Z (порча G11): доля python порог не судит —
    самопроверка, счёт «убито всего» в файл доли и выход нулём даже при 10 % убитых, до порога
    (здесь — строка «порог» после ветки) не доходит; вне долей ветка не срабатывает и счёта не
    пишет."""
    head = f'. "{LINT / "mutation_shard.sh"}"; py_recheck() {{ echo "самопроверка"; }}\n'
    head += f'MUTATION_COUNTS_DIR="{tmp_path}"; MUTATION_SHARD="{shard}"; killed=1; total=10\n'
    code = head + block('if [[ -n "${MUTATION_SHARD:-}" ]]; then\n  py_recheck') + "echo порог\n"
    done = bash(code)
    counts = sorted(path.read_text(encoding="utf-8") for path in tmp_path.glob("*.counts"))
    if shard:
        said = [
            "самопроверка",
            "mutation: доля 2/4 — убито 1 из 10; порог судит сумма долей (MUTATION_SUM)",
        ]
        assert (done.returncode, done.stdout.splitlines(), counts) == (0, said, ["1 10\n"])
    else:
        assert (done.stdout, counts) == ("порог\n", [])


def test_a1927_shard_without_named_outcomes_is_not_counted(tmp_path: Path) -> None:
    """A1927: mutmut не назвал исход порчи доли — гейт не судит и счёта не пишет: сумма сверяет
    исходы поимённо, а не числом."""
    fake = tmp_path / "mutmut"
    fake.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    fake.chmod(0o755)
    plan = tmp_path / "plan-2-of-4.json"
    plan.write_text(json.dumps({"mine": ["pkg.x_f__mutmut_1"], "outcomes": {}}), encoding="utf-8")
    head = f'. "{LINT / "mutation_shard.sh"}"; py_recheck() {{ :; }}; plan="{plan}"; MUT_CWD=.\n'
    head += f'REPO_ROOT="{envguard.ROOT}"; MUTMUT="{fake}"; killed=1; total=1\n'
    head += f'MUTATION_COUNTS_DIR="{tmp_path}"; MUTATION_SHARD=2/4; set -o pipefail\n'
    head += 'not_judged() { echo "не судил"; exit 7; }\n'
    done = bash(head + block('if [[ -n "${MUTATION_SHARD:-}" ]]; then\n  py_recheck'))
    named = "порча доли без исхода: pkg.x_f__mutmut_1" in done.stderr
    assert (done.returncode, named) == (7, True), done.stdout + done.stderr
    assert not list(tmp_path.glob("*.counts"))


def test_a289_honest_nothing_in_a_shard_writes_zero_count(tmp_path: Path) -> None:
    """A289: честное «изменённые файлы не дали мутантов» у доли — счёт «0 0» и выход нулём: сумма
    без файла доли не отличила бы «нечего судить» от «доля не отчиталась»."""
    out = tmp_path / "mutmut.out"
    out.write_text("Filtered for specific mutants, but nothing matches\n", encoding="utf-8")
    head = f'. "{LINT / "mutation_shard.sh"}"; py_population() {{ return 0; }}; out="{out}"\n'
    head += f'MUTATION_COUNTS_DIR="{tmp_path}"; MUTATION_SHARD="4/4"; mut_globs=(pkg.a.*)\n'
    head += 'not_judged() { echo "не судил"; exit 7; }; yellow= reset=\n'
    done = bash(head + block("undecided() {") + "undecided\n")
    found = (tmp_path / "shard-4-of-4.counts").read_text(encoding="utf-8")
    assert (done.returncode, found) == (0, "0 0\n"), done.stdout + done.stderr


#: Подделка mutmut для самопроверки: две убитые порчи; `run` при `MARK` кладёт метку сбоя копии.
FAKE_RECHECK = """#!/usr/bin/env bash
case "$1" in
  results) printf '    pkg.x_f__mutmut_1: killed\\n    pkg.x_g__mutmut_1: killed\\n' ;;
esac
"""
#: Подделка python venv рядом с mutmut — прогонщик самопроверки (A1808): исход каждой порчи в файл
#: `$2`; у `pkg.x_g__mutmut_1` — статус `OTHER`; `MARK` — метка сбоя копии базы, как у сессии.
FAKE_RUNNER = """#!/usr/bin/env bash
seen=$2; shift 2
for name in "$@"; do
  status=killed; [[ "$name" == pkg.x_g__mutmut_1 ]] && status=${OTHER:-killed}
  printf '%s\\t%s\\n' "$status" "$name" >> "$seen"
done
[[ -z "${MARK:-}" ]] || { mkdir -p "$MARK"; echo "копия базы не создана: проба" \\
  > "$MARK/pkg.x_f__mutmut_1.txt"; }
"""


def fake_tools(where: Path) -> Path:
    """Подставные mutmut и прогонщик в `where`; путь подставного mutmut."""
    for name, body in (("mutmut", FAKE_RECHECK), ("python", FAKE_RUNNER)):
        (where / name).write_text(body, encoding="utf-8")
        (where / name).chmod(0o755)
    return where / "mutmut"


@pytest.mark.parametrize("marked", [True, False], ids=["mark", "no-mark"])
def test_a285_a287_mark_written_during_recheck_stops_the_gate(tmp_path: Path, marked: bool) -> None:
    """A285, A287, находка проверяющей 2026-11-23T12:20Z: метки баз читаются и после самопроверки —
    сбой копии в её сессии даёт «гейт не просудил» с именем порчи, а не «живых нет» (код 3 упавшего
    начала сессии mutmut засчитывает убитым); без метки — прежний вердикт самопроверки."""
    fake = fake_tools(tmp_path)
    runs = tmp_path / "mutants" / "db-copies"
    head = f'. "{LINT / "mutation_shard.sh"}"; yellow= reset= red=; RECHECK=10; RECHECK_SEC=120\n'
    head += f'MUTMUT="{fake}"; REPO_ROOT="{tmp_path}"; MUT_CWD=.; out="{tmp_path / "out"}"\n'
    head += f'killed=2; MUTATION_WORKERS=4; TIMEOUT_BIN=; db_run="{runs}"\n'
    head += f'export MARK="{runs / "failed"}"\n' if marked else ""
    head += 'not_judged() { echo "не просудил"; exit 7; }\n'
    code = head + block("db_marks() {", "mutation_py.sh") + block("py_recheck() {") + "py_recheck\n"
    done = bash(code)
    out = done.stdout + done.stderr
    if marked:
        named = "pkg.x_f__mutmut_1 — копия базы не создана: проба"
        assert (done.returncode, named in out, "живых нет" in out) == (7, True, False), out
    else:
        assert (done.returncode, "2 убитых перепрогнаны последовательно, живых нет" in out) == (
            0,
            True,
        )


#: Подделка mutmut для итога против населения (урок L284): `export-cicd-stats` кладёт счёт из
#: `STATS_FILE`, `results` печатает `RESULTS_FILE` — порчи без убитых, как mutmut 3.8.1.
FAKE_RESULTS = """#!/usr/bin/env bash
case "$1" in
  export-cicd-stats) mkdir -p mutants && cp "$STATS_FILE" mutants/mutmut-cicd-stats.json ;;
  results) cat "$RESULTS_FILE" ;;
esac
"""
#: Исход порчи по коду выхода её ребёнка — `status_by_exit_code` mutmut 3.8.1 (`stats.py`).
STATUS: dict[int | None, str] = {
    1: "killed",
    0: "survived",
    -24: "timeout",
    35: "suspicious",
    -11: "segfault",
    33: "no tests",
    None: "not checked",
}
#: Поля счёта `mutmut-cicd-stats.json` (`save_cicd_stats` mutmut 3.8.1) кроме `total`.
FIELDS = ("killed", "survived", "no_tests", "skipped", "suspicious", "timeout", "segfault")
#: Строка гейта о шести порчах, у двух из которых вердикта нет.
UNJUDGED = "из 6 порч вердикт у 4, без вердикта 2"
#: Строка гейта об итоге 6 при населении 4: две порчи — не изменённых файлов.
FOREIGN = "вердикт у 6 порч, а у изменённых файлов их 4 — маски выбрали и чужие (2)"


@pytest.mark.parametrize(
    ("codes", "shard", "code", "said", "named", "foreign"),
    [
        ((1, 1, 1, 0, -24, 35), "", 7, UNJUDGED, "_5: timeout", 0),
        ((1, 1, 1, 0, -11, None), "1/2", 7, UNJUDGED, "_5: segfault", 0),
        ((1, 1, 1, 33, 33, 33), "", 1, "убито 3 из 6 (50%)", "_4: no tests", 0),
        ((1, 1, 1, 0), "1/2", 0, "доля 1/2 — убито 3 из 4;", "", 0),
        ((1, 1, 1, 0), "", 0, "убито 3 из 4 (75%)", "", 0),
        ((1, 1, 1, 0), "", 7, FOREIGN, "глобы: pkg.calc.*", 2),
        ((1, 1, 1, 0), "1/2", 7, FOREIGN, "глобы: pkg.calc.*", 2),
    ],
    ids=[
        "timeout-suspicious",
        "segfault-unchecked-shard",
        "no-tests",
        "clean-shard",
        "clean",
        "foreign",
        "foreign-shard",
    ],
)
def test_total_is_judged_against_the_population(
    tmp_path: Path,
    codes: tuple[int | None, ...],
    shard: str,
    code: int,
    said: str,
    named: str,
    foreign: int,
) -> None:
    """Урок L284, решение ведущей 2026-12-04: итог доли — против населения `.meta`, а не
    `killed + survived`. Срок, подозрительная, упавшая, не прогнанная — «не просудил» с числом и
    именем порчи, счёта доли нет; «нет тестов» — выжившая, как NoCoverage у TS-половины; без таких
    исходов — прежний вердикт и прежний счёт доли. Итог больше населения (находка ведущей
    2026-12-09) — маски выбрали и порчи нетронутых файлов: «не просудил» с числом и глобами, счёта
    доли нет."""
    keys = {f"pkg.calc.x_f__mutmut_{n}": status for n, status in enumerate(codes, 1)}
    meta = tmp_path / "backend" / "mutants" / "src" / "pkg" / "calc.py.meta"
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps({"exit_code_by_key": keys}), encoding="utf-8")
    stats = dict.fromkeys(FIELDS, 0) | {"total": len(codes) + foreign}
    for status in codes:
        if status is not None:
            stats[STATUS[status].replace(" ", "_")] += 1
    stats["killed"] += foreign
    (tmp_path / "stats.json").write_text(json.dumps(stats), encoding="utf-8")
    rows = "".join(f"    {key}: {STATUS[status]}\n" for key, status in keys.items() if status != 1)
    (tmp_path / "rows").write_text(rows, encoding="utf-8")
    fake = tmp_path / "mutmut"
    fake.write_text(FAKE_RESULTS, encoding="utf-8")
    fake.chmod(0o755)
    head = f'. "{LINT / "mutation_shard.sh"}"; yellow= red= green= reset=; STRICT=1\n'
    head += f'export STATS_FILE="{tmp_path / "stats.json"}" RESULTS_FILE="{tmp_path / "rows"}"\n'
    head += f'MUTMUT="{fake}"; REPO_ROOT="{tmp_path}"; MUT_CWD=backend; out="{tmp_path / "out"}"\n'
    head += f'MUTATION_COUNTS_DIR="{tmp_path}"; MUTATION_SHARD="{shard}"; MUTATION_WORKERS=1\n'
    head += f'stats="{tmp_path / "backend" / "mutants" / "mutmut-cicd-stats.json"}"; rc=0\n'
    head += 'mut_files=(backend/src/pkg/calc.py); mut_globs=("pkg.calc.*"); MIN_KILLED=60\n'
    head += 'killed=; survived=; not_judged() { echo "не просудил"; exit 7; }; db_marks() { :; }\n'
    done = bash(head + f'. "{LINT / "mutation_verdict.sh"}"\n')
    out = done.stdout + done.stderr
    counts = sorted(path.read_text(encoding="utf-8") for path in tmp_path.glob("*.counts"))
    assert (done.returncode, said in out, named in out) == (code, True, True), out
    assert counts == (["3 4\n"] if shard and code == 0 else []), out


#: Раскодирование адреса отчёта в самопроверке TS-половины — адаптация, починка дефекта канона.
DECODE = (
    " | python3 -c 'import sys, urllib.parse;"
    " print(urllib.parse.unquote(sys.stdin.read().strip()))'"
)
#: Отчёт Stryker на одну убитую порчу: файл, место, мутатор, замена и статус — как в отчёте 10.1.
STRYKER_REPORT = {
    "files": {
        "frontend/src/x.ts": {
            "mutants": [
                {
                    "location": {
                        "start": {"line": 1, "column": 7},
                        "end": {"line": 1, "column": 9},
                    },
                    "mutatorName": "StringLiteral",
                    "replacement": '""',
                    "status": "Killed",
                }
            ]
        }
    }
}


@pytest.mark.parametrize("decoded", [True, False], ids=["unquote", "canon-line"])
def test_ts_recheck_reads_its_report_from_a_path_with_a_space(
    tmp_path: Path, decoded: bool
) -> None:
    """A386, находка проверяющих 2026-11-26: Stryker печатает адрес отчёта URL-ом, пробел — `%20`.
    С раскодированием самопроверка TS-половины находит отчёт в каталоге с пробелом и судит; копия
    со строкой канона без раскодирования — «названо 0 из 1», гейт не просудил."""
    spaced = tmp_path / "a b"
    spaced.mkdir()
    (spaced / "mutation.json").write_text(json.dumps(STRYKER_REPORT), encoding="utf-8")
    main = tmp_path / "main.json"
    main.write_text(json.dumps(STRYKER_REPORT), encoding="utf-8")
    url = "file://" + urllib.parse.quote(str(spaced / "mutation.json"))
    fake = tmp_path / "stryker"
    fake.write_text(f'#!/usr/bin/env bash\necho "INFO JsonReporter at: {url}"\n', encoding="utf-8")
    fake.chmod(0o755)
    shard = LINT / "mutation_shard.sh"
    if not decoded:
        text = shard.read_text(encoding="utf-8")
        assert text.count(DECODE) == 1
        shard = tmp_path / "mutation_shard.sh"
        shard.write_text(text.replace(DECODE, ""), encoding="utf-8")
    head = f'. "{shard}"; yellow= reset= red=; RECHECK=10; RECHECK_SEC=120; TIMEOUT_BIN=\n'
    head += f'STRYKER="{fake}"; cfg=; runner=; MUTATION_WORKERS=4; report="{main}"\n'
    head += 'not_judged() { echo "не просудил"; exit 7; }\n'
    done = bash(head + "ts_recheck 1 1\n")
    out = done.stdout + done.stderr
    if decoded:
        assert (done.returncode, "1 убитых перепрогнаны последовательно, живых нет" in out) == (
            0,
            True,
        ), out
    else:
        assert (done.returncode, "названо 0 из 1" in out) == (7, True), out


TS_RUN_CASES = [
    ("space-unquote", "a b", True, False),
    ("space-canon-line", "a b", False, False),
    ("space-stryker-fails", "a b", True, True),
    ("plain-unquote", "ab", True, False),
    ("plain-stryker-fails", "ab", True, True),
]


@pytest.mark.parametrize(
    ("case", "folder", "decoded", "crash"), TS_RUN_CASES, ids=[c[0] for c in TS_RUN_CASES]
)
def test_ts_run_reads_only_the_fresh_report(
    tmp_path: Path, case: str, folder: str, decoded: bool, crash: bool
) -> None:
    """A386, находки проверяющих 2026-11-26: адрес основного отчёта Stryker — URL, пробел — `%20`.
    С раскодированием гейт читает свежий отчёт и в каталоге с пробелом, и без; копия со строкой
    канона в каталоге с пробелом — «отчёт не найден»; Stryker упал без отчёта — «НЕ судит», а
    прошлый отчёт в каталоге проекта запасным путём не читается."""
    reports = tmp_path / folder
    reports.mkdir()
    previous = reports / "mutation.json"
    previous.write_text(json.dumps(STRYKER_REPORT), encoding="utf-8")
    url = "file://" + urllib.parse.quote(str(previous))
    said = "echo 'ERROR initial test run failed'; exit 1" if crash else f'echo "INFO at: {url}"'
    fake = tmp_path / "stryker"
    fake.write_text(f"#!/usr/bin/env bash\n{said}\n", encoding="utf-8")
    fake.chmod(0o755)
    part = LINT / "mutation_ts.sh"
    if not decoded:
        text = part.read_text(encoding="utf-8")
        assert text.count(DECODE) == 1
        part = tmp_path / "mutation_ts.sh"
        part.write_text(text.replace(DECODE, ""), encoding="utf-8")
    head = f'cd "{tmp_path}"; . "{part}"; yellow= reset= green=; TIMEOUT_BIN=; BUDGET_SEC=300\n'
    head += f'STRYKER="{fake}"; cfg=; runner=; MUTATION_WORKERS=4; changed=frontend/src/x.ts\n'
    head += 'not_judged() { echo "не просудил"; exit 7; }; ts_counts() { :; }\n'
    done = bash(head + 'ts_run && echo "отчёт: $report"\n')
    out = done.stdout + done.stderr
    if decoded and not crash:
        assert (done.returncode, f"отчёт: {previous}" in out) == (0, True), (case, out)
    else:
        assert (done.returncode, "отчёт не найден" in out) == (7, True), (case, out)


# A1791–A1795: суд самопроверки подтверждает только убитый — по правилу основного счёта своей
# половины (у Python `killed`, у TS `Killed` и `Timeout`); живой — выживший того же счёта
# (`survived`, `no tests`, `Survived`, `NoCoverage`); прочие статусы перепрогона — «не судит».
#: Порчи Python и TS для суда: имя mutmut и строка отчёта Stryker (`ts_rows`, табуляцией).
PY_KILLED, PY_OTHER = "pkg.x_f__mutmut_1", "pkg.x_g__mutmut_1"
TS_KILLED = 'frontend/src/x.ts\t1\t7\t1\t9\tStringLiteral\t"\\"\\""'
TS_OTHER = 'frontend/src/x.ts\t2\t3\t2\t8\tBooleanLiteral\t"true"'
#: Статусы mutmut 3.8.1 без вердикта основного счёта (`mutmut/stats.py`, `status_by_exit_code`).
PY_UNJUDGED = [
    "timeout",
    "suspicious",
    "segfault",
    "check was interrupted by user",
    "skipped",
    "not checked",
    "caught by type check",
]
#: Статусы Stryker без вердикта основного счёта (`mutation_ts.sh`: счёт — Killed, Timeout,
#: Survived, NoCoverage).
TS_UNJUDGED = ["CompileError", "RuntimeError", "Ignored", "Pending"]


def judge(size: int, code: int, seen: list[tuple[str, str]]) -> subprocess.CompletedProcess[str]:
    """`recheck_judge` гейта: размер выборки, код перепрогона и строки «статус<TAB>порча»."""
    head = f'. "{LINT / "mutation_shard.sh"}"; yellow= reset= red=; RECHECK_SEC=240\n'
    head += 'not_judged() { echo "не просудил"; exit 7; }\n'
    lines = "\n".join(f"{status}\t{name}" for status, name in seen)
    return bash(head + 'recheck_judge "$1" "$2" "$3"\n', str(size), str(code), lines)


def shown(name: str) -> str:
    """Порча в выводе суда: строка отчёта Stryker — пробелами, имя mutmut — как есть."""
    return name.replace("\t", " ")


@pytest.mark.parametrize("status", PY_UNJUDGED)
def test_a1791_python_recheck_without_kill_is_not_judged(status: str) -> None:
    """A1791: Python — перепрогон с кодом 0 назвал обе порчи, одна `killed`, у другой статус без
    вердикта основного счёта: гейт не судит, порча названа со статусом, «живых нет» не сказано."""
    done = judge(2, 0, [("killed", PY_KILLED), (status, PY_OTHER)])
    out = done.stdout + done.stderr
    named = f"{PY_OTHER} — {status}" in out
    assert (done.returncode, named, "живых нет" in out) == (7, True, False), out


@pytest.mark.parametrize("status", TS_UNJUDGED)
def test_a1792_ts_recheck_without_kill_is_not_judged(status: str) -> None:
    """A1792: TS — то же для статусов Stryker без вердикта основного счёта."""
    done = judge(2, 0, [("Killed", TS_KILLED), (status, TS_OTHER)])
    out = done.stdout + done.stderr
    named = f"{shown(TS_OTHER)} — {status}" in out
    assert (done.returncode, named, "живых нет" in out) == (7, True, False), out


@pytest.mark.parametrize(
    "seen",
    [
        [("killed", PY_KILLED), ("killed", PY_OTHER)],
        [("Killed", TS_KILLED), ("Timeout", TS_OTHER)],
    ],
    ids=["python-killed", "ts-killed-timeout"],
)
def test_a1793_recheck_confirms_only_kills_of_its_half(seen: list[tuple[str, str]]) -> None:
    """A1793: убитые по правилу основного счёта своей половины — «живых нет», код 0; `Timeout`
    у TS засчитан, как в `ts_rows detected`."""
    done = judge(2, 0, seen)
    said = "самопроверка — 2 убитых перепрогнаны последовательно, живых нет" in done.stdout
    assert (done.returncode, said) == (0, True), done.stdout + done.stderr


@pytest.mark.parametrize(
    ("seen", "alive"),
    [
        ([("killed", PY_KILLED), ("no tests", PY_OTHER)], PY_OTHER),
        ([("survived", PY_KILLED), ("timeout", PY_OTHER)], PY_KILLED),
    ],
    ids=["no-tests-alive", "alive-beats-unjudged"],
)
def test_a1794_recheck_alive_by_the_main_count(seen: list[tuple[str, str]], alive: str) -> None:
    """A1794: `no tests` — живой, как в основном счёте Python («нет тестов» — в выживших); живой
    бьёт неподтверждённого: «ПРИБОР ВРЁТ» с именем живого, без строки «не подтвердила»."""
    done = judge(2, 0, seen)
    out = done.stdout + done.stderr
    said = ("ПРИБОР ВРЁТ" in out, f"  {alive}" in out, "не подтвердила" in out)
    assert (done.returncode, said) == (7, (True, True, False)), out


#: Подделка mutmut: до `run` обе порчи убиты, после — вторая со сроком (метка `RAN`).
def stryker_report(*statuses: str) -> dict[str, Any]:
    """Отчёт Stryker на две порчи `frontend/src/x.ts` (места TS_KILLED и TS_OTHER) со статусами."""
    places = [((1, 7), (1, 9), "StringLiteral", '""'), ((2, 3), (2, 8), "BooleanLiteral", "true")]
    mutants = [
        {
            "location": {
                "start": {"line": start[0], "column": start[1]},
                "end": {"line": end[0], "column": end[1]},
            },
            "mutatorName": mutator,
            "replacement": replacement,
            "status": status,
        }
        for (start, end, mutator, replacement), status in zip(places, statuses, strict=True)
    ]
    return {"files": {"frontend/src/x.ts": {"mutants": mutants}}}


@pytest.mark.parametrize("half", ["python", "ts"])
def test_a1795_recheck_functions_do_not_confirm_a_timeout_or_compile_error(
    tmp_path: Path, half: str
) -> None:
    """A1795: настоящие `py_recheck` и `ts_recheck` с подставными инструментами — перепрогон дал
    вторую порчу со сроком mutmut или `CompileError` Stryker: гейт не судит, порча названа."""
    head = f'. "{LINT / "mutation_shard.sh"}"; yellow= reset= red=; RECHECK=10; RECHECK_SEC=120\n'
    head += 'TIMEOUT_BIN=; MUTATION_WORKERS=4; not_judged() { echo "не просудил"; exit 7; }\n'
    if half == "python":
        fake = fake_tools(tmp_path)
        head += f'MUTMUT="{fake}"; REPO_ROOT="{tmp_path}"; MUT_CWD=.; out="{tmp_path / "out"}"\n'
        head += f'killed=2; db_run="{tmp_path / "db-copies"}"; export OTHER=timeout\n'
        code = head + block("db_marks() {", "mutation_py.sh") + block("py_recheck() {")
        code += "py_recheck\n"
        named = f"{PY_OTHER} — timeout"
    else:
        main = tmp_path / "main.json"
        main.write_text(json.dumps(stryker_report("Killed", "Killed")), encoding="utf-8")
        again = tmp_path / "again.json"
        again.write_text(json.dumps(stryker_report("Killed", "CompileError")), encoding="utf-8")
        fake = tmp_path / "stryker"
        fake.write_text(f'#!/usr/bin/env bash\necho "INFO at: file://{again}"\n', encoding="utf-8")
        fake.chmod(0o755)
        head += f'STRYKER="{fake}"; cfg=; runner=; report="{main}"\n'
        code = head + "ts_recheck 2 2\n"
        named = f"{shown(TS_OTHER)} — CompileError"
    fake.chmod(0o755)
    done = bash(code)
    out = done.stdout + done.stderr
    assert (done.returncode, named in out, "живых нет" in out) == (7, True, False), out


def nested_report(inner: int, status: str = "Killed") -> dict[str, Any]:
    """Отчёт Stryker: убитый блок на весь файл и `inner` порч внутри него, по одной на строку."""
    places = [((1, 1), (99, 2), "BlockStatement", "{}", "Killed")]
    places += [((n, 5), (n, 9), "StringLiteral", '""', status) for n in range(2, inner + 2)]
    mutants = [
        {
            "location": {
                "start": {"line": start[0], "column": start[1]},
                "end": {"line": end[0], "column": end[1]},
            },
            "mutatorName": mutator,
            "replacement": replacement,
            "status": said,
        }
        for start, end, mutator, replacement, said in places
    ]
    return {"files": {"frontend/src/x.ts": {"mutants": mutants}}}


@pytest.mark.parametrize(
    ("report", "ranges", "wide"),
    [
        (nested_report(12), 10, False),
        (nested_report(4), 5, True),
        (nested_report(1, "Survived"), 1, True),
    ],
    ids=["enough-narrow", "too-few-narrow", "only-the-block-is-killed"],
)
def test_ts_recheck_takes_the_places_with_the_fewest_mutants_inside(
    tmp_path: Path, report: dict[str, Any], ranges: int, wide: bool
) -> None:
    """Сверх примеров: Stryker гонит все порчи внутри места `--mutate`, и блок функции стоил бы
    самопроверке десятков прогонов вместо одного. Узких мест хватает на выборку — блок в неё не
    идёт; не хватает — выборка прежнего размера, с ним; убит один блок — судят его, а не молчат."""
    main, args = tmp_path / "main.json", tmp_path / "args"
    main.write_text(json.dumps(report), encoding="utf-8")
    fake = tmp_path / "stryker"
    said = f'printf "%s\\n" "$@" >"{args}"; echo "INFO at: file://{tmp_path / "again.json"}"'
    fake.write_text(f"#!/usr/bin/env bash\n{said}\n", encoding="utf-8")
    fake.chmod(0o755)
    (tmp_path / "again.json").write_text(json.dumps(report), encoding="utf-8")
    head = f'. "{LINT / "mutation_shard.sh"}"; yellow= reset= red=; RECHECK=10; RECHECK_SEC=120\n'
    head += f'TIMEOUT_BIN=; STRYKER="{fake}"; cfg=; runner=; MUTATION_WORKERS=4; report="{main}"\n'
    head += 'not_judged() { echo "не просудил"; exit 7; }\n'
    done = bash(head + "ts_recheck 13 13\n")
    out = done.stdout + done.stderr
    assert (done.returncode, f"самопроверка — {ranges} убитых" in out) == (0, True), out
    asked = args.read_text(encoding="utf-8").splitlines()
    places = asked[asked.index("--mutate") + 1].split(",")
    assert (len(places), "frontend/src/x.ts:1:0-99:1" in places) == (ranges, wide), places
