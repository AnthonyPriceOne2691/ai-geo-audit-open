"""ПРОБА, не сливать: исходы порч и статистика двух способов — поимённо.

    python3 scripts/probe_compare.py <артефакты probe> <артефакты quality> --count <долей>

Каталоги — как их кладёт `gh run download <прогон> -D <каталог>`. Прежний способ — `probe-old-K`
прогона `probe` (каждая доля снимает статистику сама), новый — планы долей в `mutation-shard-K` и
части статистики в `stats-shard-K` прогона `quality`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

#: Коды выхода ребёнка mutmut 3.8.1 с вердиктом; прочие — как есть.
STATUS = {0: "survived", 1: "killed", 3: "killed", 5: "no tests", 33: "no tests"} | dict.fromkeys(
    (-24, 24, 36, 152, 255), "timeout"
)


def read_old(root: Path, count: int) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Исходы порч всех долей прежнего способа и статистика каждой; доля без исходов — словами."""
    found: dict[str, str] = {}
    stats = []
    for number in range(1, count + 1):
        shard = root / f"probe-old-{number}"
        judged = 0
        for meta in sorted(shard.rglob("*.meta")):
            codes = json.loads(meta.read_text(encoding="utf-8"))["exit_code_by_key"]
            for name, code in codes.items():
                if code is None:
                    continue
                if name in found:
                    raise SystemExit(f"прежний способ: порча в двух долях — {name}")
                found[name], judged = STATUS.get(code, f"код {code}"), judged + 1
        counts = [p.read_text(encoding="utf-8").strip() for p in shard.rglob("*.counts")]
        print(f"прежний, доля {number}: исходов {judged}, счёт доли {counts or 'нет'}")
        stats += [
            json.loads(p.read_text("utf-8")) for p in sorted(shard.rglob("mutmut-stats.json"))
        ]
    return found, stats


def read_new(root: Path, count: int) -> tuple[dict[str, str], dict[str, set[str]]]:
    """Исходы порч из планов долей и тесты функций из частей статистики."""
    found: dict[str, str] = {}
    for number in range(1, count + 1):
        plans = sorted((root / f"mutation-shard-{number}").rglob("plan-*.json"))
        outcomes = {
            k: v for p in plans for k, v in json.loads(p.read_text("utf-8"))["outcomes"].items()
        }
        print(f"новый, доля {number}: исходов {len(outcomes) if plans else 'нет — плана нет'}")
        found |= outcomes
    used: dict[str, set[str]] = {}
    for part in sorted(root.glob("stats-shard-*/*.json")):
        for name, names in tests(json.loads(part.read_text("utf-8"))["stats"]).items():
            used.setdefault(name, set()).update(names)
    return found, used


def tests(stats: dict[str, Any]) -> dict[str, set[str]]:
    return {name: set(used) for name, used in stats["tests_by_mangled_function_name"].items()}


def compare_tests(title: str, one: dict[str, set[str]], two: dict[str, set[str]]) -> None:
    """Функции, у которых тестов стало меньше или больше."""
    lost = {n: one[n] - two.get(n, set()) for n in one if one[n] - two.get(n, set())}
    more = {n: two[n] - one.get(n, set()) for n in two if two[n] - one.get(n, set())}
    print(f"{title}: функций {len(one)} и {len(two)}")
    print(f"  тестов меньше у {len(lost)}, больше у {len(more)}")
    for sign, changed in (("-", lost), ("+", more)):
        for name in sorted(changed)[:60]:
            shown = sorted(changed[name])
            print(f"  {sign} {name}: {len(shown)} — {', '.join(shown[:3])}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--count", type=int, required=True)
    args = parser.parse_args()
    old, old_stats = read_old(args.old, args.count)
    new, new_tests = read_new(args.new, args.count)
    if not (old and old_stats and new and new_tests):
        print(f"✗ сверять нечего: исходов {len(old)} и {len(new)}, статистик {len(old_stats)}")
        return 1
    missing = [f"нет в новом: {n} ({old[n]})" for n in sorted(old.keys() - new.keys())]
    missing += [f"нет в прежнем: {n} ({new[n]})" for n in sorted(new.keys() - old.keys())]
    other = [
        f"{n}: {old[n]} → {new[n]}" for n in sorted(old.keys() & new.keys()) if old[n] != new[n]
    ]
    print(f"порч: прежний способ {len(old)}, новый {len(new)}; исход другой у {len(other)}")
    for way, found in (("прежний", old), ("новый", new)):
        alive = sorted(n for n, status in found.items() if status != "killed")
        print(f"не убиты, {way} способ: {len(alive)}")
        for name in alive:
            print(f"  {name}: {found[name]}")
    compare_tests("статистика, прежний → новый", tests(old_stats[0]), new_tests)
    compare_tests("шум: две доли прежнего способа", tests(old_stats[0]), tests(old_stats[-1]))
    for line in missing + other:
        print(f"✗ {line}")
    return 1 if missing or other else 0


if __name__ == "__main__":
    sys.exit(main())
