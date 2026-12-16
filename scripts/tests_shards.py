"""Доли джобы `tests`: деление файлов тестов по таблице времён и сверка суммы долей.

    python3 scripts/tests_shards.py files <k>/<N> --args <файл>
    python3 scripts/tests_shards.py sum --full <отчёт> --shards <каталог> --count <N>
        --result <исход долей> --head <коммит>
    python3 scripts/tests_shards.py weigh --shards <каталог>

`files` пишет список файлов доли для `pytest @<файл>`. Файлы таблицы — от долгих к быстрым, каждый
в самую лёгкую долю; файл вне таблицы — после них, с медианой таблицы: новый тест не двигает
остальные. Доля без файлов — отказ: с пустым списком pytest гонит весь набор.

`sum` сверяет отчёты долей (`--tests-report`, `backend/tests/run_summary.py`) с полным списком,
который сумма собрала сама, без деления. `weigh` пишет новую таблицу из отчётов — запускает человек.
Только stdlib. Выход: 0 — сошлось; 1 — отказ с причиной, долей и тестом.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "scripts" / "tests_shards.json"
#: Вес файла, пока таблица пуста: все файлы равны.
NO_TABLE = 1.0


def split(files: list[str], table: dict[str, float], count: int) -> list[list[str]]:
    """Файлы по долям. Файлы таблицы раскладываются и без файлов, которых уже нет в дереве: те вес
    сохраняют, поэтому удаление, как и новый файл, остальных не двигает."""
    weight = statistics.median(table.values()) if table else NO_TABLE
    known = sorted(table, key=lambda name: (-table[name], name))
    fresh = sorted(set(files) - table.keys())
    loads, shards = [0.0] * count, [[] for _ in range(count)]  # type: list[float], list[list[str]]
    for name in [*known, *fresh]:
        lightest = loads.index(min(loads))
        loads[lightest] += table.get(name, weight)
        shards[lightest].append(name)
    present = set(files)
    return [sorted(present.intersection(shard)) for shard in shards]


def parse_shard(text: str) -> tuple[int, int]:
    number, _, count = text.partition("/")
    if not (number.isdecimal() and count.isdecimal() and 1 <= int(number) <= int(count)):
        raise SystemExit(f"доля {text}: нужен номер k/N, где k от 1 до N")
    return int(number), int(count)


def write_files(args: argparse.Namespace) -> int:
    number, count = parse_shard(args.shard)
    table: dict[str, float] = json.loads(args.table.read_text(encoding="utf-8"))
    files = [p.relative_to(args.root).as_posix() for p in args.root.glob("tests/**/test_*.py")]
    mine = split(files, table, count)[number - 1]
    if not mine:
        raise SystemExit(
            f"доля {args.shard}: файлов нет — с пустым списком pytest гонит весь набор"
        )
    for name in sorted(table.keys() - set(files)):
        print(f"в таблице времён есть, в дереве нет: {name}")
    fresh = sorted(set(mine) - table.keys())
    print(f"доля {args.shard}: файлов {len(mine)} из {len(files)}, вне таблицы {len(fresh)}")
    args.args.write_text("".join(f"{name}\n" for name in mine), encoding="utf-8")
    return 0


def read_shard(where: Path, number: int, head: str) -> tuple[dict[str, Any], list[str]]:
    """Отчёт доли и её беды: нет отчёта, данных покрытия или привязки, коммит чужой."""
    problems = []
    body: dict[str, Any] = {"collected": [], "ran": [], "skipped": [], "seconds": {}}
    try:
        body |= json.loads((where / f"report-{number}.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        problems.append(f"доля {number}: нет отчёта — упала, отменена или не шла")
    except ValueError as error:
        problems.append(f"доля {number}: отчёт не читается — {error}")
    if not (where / f"coverage-{number}").is_file():
        problems.append(f"доля {number}: нет данных покрытия")
    mark = where / f"head-{number}"
    found = mark.read_text(encoding="utf-8").strip() if mark.is_file() else "нет"
    if found != head:
        problems.append(f"доля {number}: коммит {found}, а сумма идёт на {head}")
    return body, problems


def list_problems(full: list[str], shards: dict[int, dict[str, Any]]) -> list[str]:
    """Доли против полного списка: потерянные, повторённые, лишние, пропущенные, не исполненные."""
    owners: dict[str, list[int]] = {}
    problems = []
    for number, body in shards.items():
        for node in body["collected"]:
            owners.setdefault(node, []).append(number)
        done = {*body["ran"], *body["skipped"]}
        problems += [f"доля {number}: пропущен {node}" for node in body["skipped"]]
        problems += [
            f"доля {number}: собран, но не исполнен {node}"
            for node in body["collected"]
            if node not in done
        ]
    everything = set(full)
    problems += [f"потерян — ни в одной доле: {node}" for node in full if node not in owners]
    for node, numbers in owners.items():
        if node not in everything:
            problems.append(f"доля {numbers[0]}: лишний тест, в полном списке его нет: {node}")
        if len(numbers) > 1:
            problems.append(f"в двух долях {', '.join(map(str, numbers))}: {node}")
    return problems


def judge(args: argparse.Namespace) -> int:
    full: list[str] = json.loads(args.full.read_text(encoding="utf-8"))["collected"]
    problems = [] if args.result == "success" else [f"исход долей {args.result!r}, ждём 'success'"]
    if not full:
        problems.append("полный список пуст — сверять не с чем")
    numbers = range(1, args.count + 1)
    expected = {f"{kind}-{n}{end}" for n in numbers for kind, end in KINDS}
    present = {path.name for path in args.shards.iterdir()} if args.shards.is_dir() else set()
    problems += [f"лишний файл среди артефактов: {name}" for name in sorted(present - expected)]
    shards = {}
    for number in numbers:
        shards[number], found = read_shard(args.shards, number, args.head)
        problems += found
    problems += list_problems(full, shards)
    for number, body in shards.items():
        seconds = sum(body["seconds"].values())
        print(f"доля {number}/{args.count}: тестов {len(body['collected'])}, {seconds:.0f} с")
    ran = sum(len(body["ran"]) for body in shards.values())
    skipped = sum(len(body["skipped"]) for body in shards.values())
    print(f"собрано {len(full)}, прошло {ran}, пропущено {skipped}")
    for problem in problems:
        print(f"✗ {problem}")
    return 1 if problems else 0


#: Файлы артефакта доли: начало имени и окончание.
KINDS = (("report", ".json"), ("coverage", ""), ("head", ""))


def weigh(args: argparse.Namespace) -> int:
    table: dict[str, float] = {}
    for path in sorted(args.shards.glob("report-*.json")):
        table |= json.loads(path.read_text(encoding="utf-8"))["seconds"]
    if not table:
        raise SystemExit(f"отчётов долей нет в {args.shards}")
    rounded = {name: round(table[name], 1) for name in sorted(table)}
    args.table.write_text(json.dumps(rounded, indent=2) + "\n", encoding="utf-8")
    print(f"таблица: файлов {len(rounded)}, {sum(rounded.values()):.0f} с")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Доли джобы tests")
    commands = parser.add_subparsers(required=True)
    files = commands.add_parser("files")
    files.add_argument("shard")
    files.add_argument("--args", type=Path, required=True)
    files.add_argument("--root", type=Path, default=ROOT / "backend")
    files.add_argument("--table", type=Path, default=TABLE)
    files.set_defaults(call=write_files)
    total = commands.add_parser("sum")
    total.add_argument("--full", type=Path, required=True)
    total.add_argument("--shards", type=Path, required=True)
    total.add_argument("--count", type=int, required=True)
    total.add_argument("--result", required=True)
    total.add_argument("--head", required=True)
    total.set_defaults(call=judge)
    table = commands.add_parser("weigh")
    table.add_argument("--shards", type=Path, required=True)
    table.add_argument("--table", type=Path, default=TABLE)
    table.set_defaults(call=weigh)
    args = parser.parse_args(argv)
    code: int = args.call(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
