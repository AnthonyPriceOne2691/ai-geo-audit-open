"""Стенд службы browser (Ч4.7а2, К7; A1437–A1439, A1469) — шаг джобы `stack` после оракула: команда
стенда из доводов — на стеке, что оставил живой подъём оракула (`BROWSER_STAND` — имя проекта
стека), затем уборка этого стека функцией `teardown` шага оракула по передаче живого подъёма
(метки образов и тома машины до шага): стек, тома, корни, — и метки образов. Шаг живых прогонов
`deploy_live.py` идёт следом и ждёт чистую машину.

Только на запросе на слияние, как живой подъём (решение ведущей 2026-12-15): вид события судит
обёртка, в YAML условия нет; вне запроса и вне машины CI — строка причины и код 0, команда стенда
не зовётся.

Шаг джобы из `backend/`: `python3 ../scripts/stack_stand.py <команда стенда>`. Итог — код команды
стенда; несъятая уборка, поздний стенд и нет передачи — код 1 и строка «КРАСНОЕ».
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from stack_oracle import Run
from stack_oracle_browser import HANDOFF
from stack_oracle_compose import StepError
from stack_oracle_docker import Docker
from stack_oracle_up import CLONE, PROJECT, teardown

SKIP_REQUEST = (
    "пропуск: не запрос на слияние — стенд службы browser идёт на стеке живого подъёма оракула, "
    "а он — только на запросе"
)
SKIP_CI = "пропуск: не машина CI — уборка стенда пишет в /srv и /etc от root"
USAGE = "вызов: stack_stand.py <команда стенда>"
#: Предел команды стенда, секунд: пять тестов, у каждого свой сброс службы до 120 с (тест
#: стенда, `RESET_LIMIT`), — с запасом; предел джобы — выше.
LIMIT = 900.0


def red(text: str) -> None:
    print(f"КРАСНОЕ: {text}", file=sys.stderr, flush=True)


def handoff() -> tuple[dict[str, str], set[str]]:
    """Передача живого подъёма из `RUNNER_TEMP`: метки образов по именам строк и тома до шага."""
    given = json.loads(Path(os.environ.get("RUNNER_TEMP", ""), HANDOFF).read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in given["images"].items()}, {str(v) for v in given["start"]}


def stand(argv: list[str]) -> int:
    """Команда стенда под пределом, вывод — в журнал шага; не уложилась — код 1 и строка."""
    try:
        env = os.environ | {"BROWSER_STAND": PROJECT}
        done = subprocess.run(argv, env=env, timeout=LIMIT, check=False)  # noqa: S603 — доводы шага
        return done.returncode
    except subprocess.TimeoutExpired:
        red(f"стенд не уложился в {LIMIT:g} с")
    except OSError as failure:
        red(f"стенд не запустился: {type(failure).__name__}")
    return 1


def clean(images: dict[str, str], start: set[str]) -> list[str]:
    """Уборка шага оракула — стек, тома, корни, — затем метки образов; не снятое — имена."""
    docker = Docker(images=list(images.values()))
    try:
        return teardown(Run(docker, CLONE, PROJECT, "stand", {}), images, start) + docker.cleanup()
    except StepError as failure:
        return [str(failure)]


def main(argv: list[str]) -> int:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print(SKIP_CI)
        return 0
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        print(SKIP_REQUEST)
        return 0
    if not argv:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        images, start = handoff()
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as failure:
        red(f"передачи живого подъёма нет — {type(failure).__name__}: стек стенду не оставлен")
        return 1
    code = stand(argv)
    if left := clean(images, start):
        red(f"уборка стенда: не снято — {', '.join(left)}")
        return 1
    print(f"уборка стенда: стек, тома, корни и метки образов ({len(images)}) сняты", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
