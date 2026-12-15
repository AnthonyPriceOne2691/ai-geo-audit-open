"""ПРОБА, в main не идёт: доли против набора подряд — тесты, строки покрытия, секунды по файлам."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def load(path: Path) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return body


def main(where: Path) -> int:
    serial = load(where / "serial.json")
    print(f"подряд: {sum(serial['seconds'].values()):.1f} с")
    for name, seconds in sorted(serial["seconds"].items()):
        print(f"секунды подряд {name} {seconds:.1f}")
    shards = [load(path) for path in sorted(where.glob("report-*.json"))]
    nodes = sorted(node for body in shards for node in body["ran"])
    print(f"тесты: подряд {len(serial['ran'])}, долями {len(nodes)}, долей {len(shards)}")
    same = nodes == sorted(serial["ran"])
    print(f"тесты те же: {same}")
    one = load(where / "coverage-serial.json")["files"]
    many = load(where / "coverage.json")["files"]
    print(f"файлов в покрытии: подряд {len(one)}, долями {len(many)}")
    differ = 0
    for name in sorted(one.keys() | many.keys()):
        a = set(one.get(name, {}).get("executed_lines", []))
        b = set(many.get(name, {}).get("executed_lines", []))
        if a != b:
            differ += 1
            print(f"строки: {name} только подряд {sorted(a - b)}, только долями {sorted(b - a)}")
    print(f"файлов с разными строками: {differ}")
    for number, body in enumerate(shards, 1):
        print(f"доля {number}: {sum(body['seconds'].values()):.1f} с")
    return 0 if same and not differ else 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
