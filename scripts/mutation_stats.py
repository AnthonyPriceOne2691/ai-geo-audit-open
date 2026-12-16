"""Статистика порч Python — один раз на запрос, частями: джоба `stats-shard` и доли порч.

    python3 scripts/mutation_stats.py changed --base <ref>
    .venv/bin/python ../scripts/mutation_stats.py collect <k>/<N> --tests <файл> --out <каталог>
    python3 scripts/mutation_stats.py merge --parts <каталог> --head <коммит> --out <файл>
    python3 scripts/mutation_stats.py share <k>/<N> --parts <каталог> --head <коммит>
        --stats <файл> --plan <файл> < <изменённые файлы>
    mutmut results --all true | python3 scripts/mutation_stats.py outcomes --plan <файл>
    python3 scripts/mutation_stats.py sum --dir <каталог> --count <N>

Статистика mutmut — «какой тест зовёт какую функцию» и секунды тестов; без готовой каждая доля
снимала её сама, гоняя весь набор. `changed` — есть ли в запросе код Python, по правилу гейта
(`scripts/lint/mutation_py.sh`). `collect` — из `backend/`, питоном venv: порчи всего `src`, как у
`mutmut run`, и статистика файлов тестов из списка (его пишет `scripts/tests_shards.py files`).
`merge` — из частей один `mutmut-stats.json`: тесты функции — объединением, секунды теста — из его
части. Части обязаны быть все и от одного дерева: чужой коммит, другие хеши функций, настройки или
порчи — отказ.

Деление порч по весу: `share` берёт порчи изменённых файлов, вес порчи — секунды её тестов и запуск
сессии, и кладёт каждую, от тяжёлых к лёгким, в самую лёгкую долю; порча без тестов весит ноль и
идёт в первую. Все доли считают одно деление;
план доли — полный список и своя часть. `outcomes` дописывает в план исходы, `sum` сверяет: полный
список у долей один, каждая порча в одной доле, исход есть у каждой, счёт доли — по её исходам.

Кроме `collect` — только stdlib. Выход: 0 — готово; 1 — отказ с причиной и номером части.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SOURCES = "backend/src"
STATS = Path("mutants") / "mutmut-stats.json"
#: Файлы тестов в `src` гейт не судит — то же правило, что у `grep -vE` в `mutation_py.sh`.
TEST_FILE = re.compile(r"/tests/|/test_[^/]*\.py$")
#: Поля статистики, равные у всех частей одного дерева.
SAME = ("function_hashes", "config_fingerprint", "watched_file_hashes", "git_commit")
#: Поля, что складываются или берутся у первой части.
SUMMED = ("tests_by_mangled_function_name", "duration_by_test", "function_dependencies")

#: Запуск сессии pytest на порчу сверх секунд её тестов (урок L101): без него порчи с быстрыми
#: тестами весили бы ноль и собрались бы в одной доле.
SESSION_SEC = 1.9
COUNTS = re.compile(r"(\d+) (\d+)\s*")


def changed_code(base: str, root: Path = ROOT) -> list[str]:
    """Изменённые файлы кода Python — правилом гейта: `git diff -z база...HEAD`, без тестов."""
    git = ["git", "-C", str(root), "diff", "--name-only", "-z", "--end-of-options"]
    done = subprocess.run(  # noqa: S603 -- git без оболочки; база — после --end-of-options
        [*git, f"{base}...HEAD", "--", f"{SOURCES}/*.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise SystemExit(f"дифф с {base} не прочитан: {done.stderr.strip()}")
    return [name for name in done.stdout.split("\0") if name and not TEST_FILE.search(name)]


def say_changed(args: argparse.Namespace) -> int:
    files = changed_code(args.base)
    print(f"python={'true' if files else 'false'}")
    print(f"mutation_stats: файлов кода Python в запросе {len(files)}", file=sys.stderr)
    return 0


def generate() -> dict[str, list[str]]:
    """Порчи всего `src` в `mutants/` — шагами `_run` mutmut 3.8.1 до статистики; имена порч по
    файлам — из `.meta`."""
    from mutmut.__main__ import create_mutants
    from mutmut.mutation.data import SourceFileMutationData
    from mutmut.mutation.trampoline import set_mutant_under_test
    from mutmut.utils.file_utils import (
        copy_also_copy_files,
        copy_src_dir,
        setup_source_paths,
        walk_mutatable_files,
    )

    set_mutant_under_test("mutant_generation")
    Path("mutants").mkdir()  # тёплый каталог — чужая статистика: отказ, а не дополнение
    copy_src_dir()
    copy_also_copy_files()
    setup_source_paths()
    create_mutants(os.cpu_count() or 4)
    names = {}
    for path in walk_mutatable_files():
        data = SourceFileMutationData(path=path)
        data.load()
        names[path.as_posix()] = sorted(data.exit_code_by_key)
    return names


def collect(args: argparse.Namespace) -> int:
    number, _, count = args.shard.partition("/")
    files = args.tests.read_text(encoding="utf-8").split()
    if not files:
        raise SystemExit(f"часть {args.shard}: список тестов пуст — pytest погнал бы весь набор")
    out = args.out.absolute()
    here = Path(__file__).resolve().parent
    if sys.path and Path(sys.path[0]).resolve() == here:
        del sys.path[0]  # каталог скриптов тестам не виден, как у mutmut
    import mutmut.__main__ as engine  # процесс mutmut: шаблон базы строит он (A281)
    from mutmut.workers.isolation import get_mutant_runner

    mutants = generate()
    print(f"часть {args.shard}: порч {sum(map(len, mutants.values()))}, файлов тестов {len(files)}")
    engine._refresh_change_detection_baseline()
    engine.run_stats_collection(get_mutant_runner(1), tests=files)
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    part = {
        "part": int(number),
        "of": int(count),
        "head": head.stdout.strip(),
        "mutants": mutants,
        "stats": json.loads(STATS.read_text(encoding="utf-8")),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / f"stats-{number}.json").write_text(json.dumps(part), encoding="utf-8")
    return 0


def read_parts(where: Path, head: str) -> list[dict[str, Any]]:
    """Все части одного дерева по порядку — или отказ со всеми бедами сразу."""
    found: dict[int, dict[str, Any]] = {}
    problems = []
    for path in sorted(where.glob("stats-*.json")):
        try:
            body = json.loads(path.read_text(encoding="utf-8"))
            found[int(body["part"])] = body
        except (ValueError, KeyError, TypeError) as error:
            problems.append(f"{path.name} не читается — {type(error).__name__}: {error}")
    count = max((int(body["of"]) for body in found.values()), default=0)
    if not count:
        problems.append(f"частей статистики в {where} нет — джоба `stats-shard` упала или не шла")
    parts = [found[number] for number in sorted(found)]
    problems += [
        f"нет части {number} из {count}" for number in range(1, count + 1) if number not in found
    ]
    for body in parts:
        name = f"часть {body['part']}"
        if body["head"] != head:
            problems.append(f"{name}: коммит {body['head']}, а доля идёт на {head}")
        if body["of"] != count:
            problems.append(f"{name}: делений {body['of']}, а у других {count}")
        if body["mutants"] != parts[0]["mutants"]:
            problems.append(f"{name}: порчи не те, что у части {parts[0]['part']}")
        problems += [
            f"{name}: {field} не тот, что у части {parts[0]['part']}"
            for field in SAME
            if body["stats"].get(field) != parts[0]["stats"].get(field)
        ]
    refuse(problems)
    return parts


def refuse(problems: Iterable[str]) -> None:
    listed = list(problems)
    for problem in listed:
        print(f"✗ {problem}", file=sys.stderr)
    if listed:
        raise SystemExit(1)


def merged(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """Статистика всего набора: формат — `save_stats` mutmut 3.8.1, лишних полей он не терпит."""
    tests: dict[str, set[str]] = {}
    callers: dict[str, set[str]] = {}
    seconds: dict[str, float] = {}
    twice = []
    for body in parts:
        stats = body["stats"]
        for name, found in stats["tests_by_mangled_function_name"].items():
            tests.setdefault(name, set()).update(found)
        for name, found in stats["function_dependencies"].items():
            callers.setdefault(name, set()).update(found)
        twice += [
            f"тест в двух частях: {test}" for test in stats["duration_by_test"] if test in seconds
        ]
        seconds |= stats["duration_by_test"]
    if not seconds or not tests:
        twice.append("в частях нет ни одного теста с вызовами функций")
    refuse(twice)
    first = {key: value for key, value in parts[0]["stats"].items() if key not in SUMMED}
    return first | {
        "tests_by_mangled_function_name": {name: sorted(tests[name]) for name in sorted(tests)},
        "duration_by_test": seconds,
        "function_dependencies": {name: sorted(callers[name]) for name in sorted(callers)},
    }


def merge(args: argparse.Namespace) -> int:
    stats = merged(read_parts(args.parts, args.head))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(stats), encoding="utf-8")
    functions, tests = stats["tests_by_mangled_function_name"], stats["duration_by_test"]
    print(f"mutation: готовая статистика — тестов {len(tests)}, функций с тестами {len(functions)}")
    return 0


def weights(names: list[str], stats: dict[str, Any]) -> dict[str, float]:
    """Вес порчи — секунды тестов её функции и запуск сессии; порчу без тестов mutmut не гонит."""
    tests, seconds = stats["tests_by_mangled_function_name"], stats["duration_by_test"]
    found = {name: tests.get(name.partition("__mutmut_")[0], ()) for name in names}
    return {
        name: SESSION_SEC + sum(seconds[test] for test in used) if used else 0.0
        for name, used in found.items()
    }


def divided(weight: dict[str, float], count: int) -> list[list[str]]:
    """Порчи по долям: от тяжёлых к лёгким, каждая — в самую лёгкую, при равенстве — в первую.

    Порча без тестов весит ноль и идёт в первую долю, где самая тяжёлая: доля из одних таких порч
    ничего не судит, и гейт назвал бы её красной."""
    shares: list[list[str]] = [[] for _ in range(count)]
    loads = [0.0] * count
    for name in sorted(weight, key=lambda name: (-weight[name], name)):
        lightest = loads.index(min(loads)) if weight[name] else 0
        shares[lightest].append(name)
        loads[lightest] += weight[name]
    return shares


def without(empty: list[str]) -> str:
    """Файлы без порч — строкой: зелёное «судить нечего» видно в журнале поимённо."""
    return f"mutation: файлов без порч {len(empty)}{': ' if empty else ''}{', '.join(empty)}"


def share(args: argparse.Namespace) -> int:
    number, count = (int(half) for half in args.shard.split("/"))
    known = read_parts(args.parts, args.head)[0]["mutants"]
    files = sys.stdin.read().splitlines()
    refuse([] if files else ["список изменённых файлов пуст — делить нечего"])
    refuse(f"{name}: в частях статистики файла нет" for name in files if name not in known)
    full = sorted(name for path in files for name in known[path])
    empty = sorted(path for path in files if not known[path])
    weight = weights(full, json.loads(args.stats.read_text(encoding="utf-8")))
    mine = sorted(divided(weight, count)[number - 1])
    plan = {"shard": number, "of": count, "empty": empty, "full": full, "mine": mine}
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    args.plan.write_text(json.dumps(plan | {"outcomes": {}}, ensure_ascii=False), encoding="utf-8")
    print(without(empty), file=sys.stderr)
    loads = f"{sum(weight[name] for name in mine):.0f} с из {sum(weight.values()):.0f}"
    print(
        f"mutation: доля {args.shard} — порч {len(mine)} из {len(full)}, вес {loads}",
        file=sys.stderr,
    )
    print(len(full), *mine, sep="\n")
    return 0


def outcomes(args: argparse.Namespace) -> int:
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    rows = (line.strip().rpartition(": ") for line in sys.stdin)
    said = {name: status for name, _, status in rows}
    refuse(f"порча доли без исхода: {name}" for name in plan["mine"] if name not in said)
    plan["outcomes"] = {name: said[name] for name in plan["mine"]}
    args.plan.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    return 0


def read_share(where: Path, number: int, count: int) -> tuple[dict[str, Any], list[str]]:
    """План доли и беды с ним; доля со счётом «0 0» без плана — запрос без кода Python."""
    tail, name = f"{number}-of-{count}", f"доля {number}"
    empty: dict[str, Any] = {"empty": [], "full": [], "mine": [], "outcomes": {}}
    counts, plan = where / f"shard-{tail}.counts", where / f"plan-{tail}.json"
    found = COUNTS.fullmatch(counts.read_text(encoding="utf-8")) if counts.exists() else None
    if found is None:
        return empty, [f"{name}: счёта нет — она упала или не судила"]
    said = (int(found[1]), int(found[2]))
    if not plan.exists():
        return empty, [] if said == (0, 0) else [f"{name}: счёт есть, а плана порч нет"]
    body: dict[str, Any] = json.loads(plan.read_text(encoding="utf-8"))
    results = list(body["outcomes"].values())
    problems = []
    if sorted(body["outcomes"]) != sorted(body["mine"]):
        problems.append(f"{name}: исходы не у всех порч — {len(results)} из {len(body['mine'])}")
    if said != (killed := results.count("killed"), len(results)):
        by_name = f"{killed} из {len(results)}"
        problems.append(f"{name}: счёт {said[0]} из {said[1]}, а по исходам {by_name}")
    return body, problems


def total(args: argparse.Namespace) -> int:
    shares, problems = [], []
    for number in range(1, args.count + 1):
        body, found = read_share(args.dir, number, args.count)
        shares.append(body)
        problems += found
    refuse(problems)
    full = shares[0]["full"]
    problems = [
        f"доля {number}: полный список не как у доли 1 — порч {len(body['full'])} и {len(full)}"
        for number, body in enumerate(shares, 1)
        if body["full"] != full
    ]
    taken = [name for body in shares for name in body["mine"]]
    problems += [
        f"порча в двух долях: {name}" for name in sorted(set(taken)) if taken.count(name) > 1
    ]
    problems += [f"порчи нет ни в одной доле: {name}" for name in sorted(set(full) - set(taken))]
    refuse(problems)
    split = " + ".join(str(len(body["mine"])) for body in shares)
    print(f"mutation: порч {len(full)}, по долям {split}; каждая ровно в одной")
    print(without(shares[0]["empty"]))
    for name, status in sorted(pair for body in shares for pair in body["outcomes"].items()):
        if status != "killed":
            print(f"  {name}: {status}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Статистика порч Python частями")
    commands = parser.add_subparsers(required=True)
    diff = commands.add_parser("changed")
    diff.add_argument("--base", required=True)
    diff.set_defaults(call=say_changed)
    part = commands.add_parser("collect")
    part.add_argument("shard")
    part.add_argument("--tests", type=Path, required=True)
    part.add_argument("--out", type=Path, required=True)
    part.set_defaults(call=collect)
    whole = commands.add_parser("merge")
    whole.add_argument("--parts", type=Path, required=True)
    whole.add_argument("--head", required=True)
    whole.add_argument("--out", type=Path, required=True)
    whole.set_defaults(call=merge)
    own = commands.add_parser("share")
    own.add_argument("shard")
    own.add_argument("--parts", type=Path, required=True)
    own.add_argument("--head", required=True)
    own.add_argument("--stats", type=Path, required=True)
    own.add_argument("--plan", type=Path, required=True)
    own.set_defaults(call=share)
    said = commands.add_parser("outcomes")
    said.add_argument("--plan", type=Path, required=True)
    said.set_defaults(call=outcomes)
    summed = commands.add_parser("sum")
    summed.add_argument("--dir", type=Path, required=True)
    summed.add_argument("--count", type=int, required=True)
    summed.set_defaults(call=total)
    args = parser.parse_args(argv)
    code: int = args.call(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
