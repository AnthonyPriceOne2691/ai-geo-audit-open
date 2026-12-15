"""Шаг оракула стека Ч3.9б: список и карточка аудита через web с пропуском (долг Ч3.9а). Проба —
`scripts/oracle_audits_probe.py` на входе `python -` в контейнере api: засев и пропуск — там же,
запросы — через web, наружу — коды и номера без пропуска. Импорт в одну сторону: `stack_oracle.py`
ставит шаг после шагов worker — аудит остаётся «в очереди» до конца прогона.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from stack_oracle_compose import AUDIT_PARAMS, StepError, compose_base, stack_env

if TYPE_CHECKING:
    from stack_oracle import Run

PROBE = "scripts/oracle_audits_probe.py"


def wanted(number: object) -> dict[str, object]:
    """Ответы web на один аудит «в очереди»: список с ним на первом месте и N стека, его карточка,
    404 у номера следом и 403 без пропуска; `no-store` — один, от api."""
    limit = int(AUDIT_PARAMS["AUDIT_PARALLEL_DEFAULT"])
    return {
        "list": [200, 1, [[number, 1]], limit, ["no-store"]],
        "card": [200, number, "queued", ["no-store"]],
        "stranger": [404, "not-found"],
        "signed-out": [403, "signed-out"],
    }


def step_audits(run: Run) -> str:
    """Список и карточка через web: код 200, один аудит, место 1, N из настройки, статус
    «в очереди»; чужой номер — 404, без пропуска — 403."""
    script = (run.copy / PROBE).read_bytes()
    once = ("exec", "-T", "api", "python", "-")
    done = run.docker.result(*compose_base(run), *once, env=stack_env(run), stdin=script)
    lines = done.stdout.decode("utf-8", "replace").strip().splitlines()
    if done.returncode or not lines:
        tail = " | ".join(done.stderr.decode("utf-8", "replace").strip().splitlines()[-3:])
        raise StepError(f"проба аудитов — код {done.returncode}: {tail or 'ответа нет'}")
    found: dict[str, Any] = json.loads(lines[-1])
    number = found.get("audit")
    problems = [
        f"{name} — {found.get(name)}, а не {want}"
        for name, want in wanted(number).items()
        if found.get(name) != want
    ]
    if problems:
        raise StepError("; ".join(problems))
    return f"аудит № {number}: список 200, место 1; карточка 200; чужой номер 404"


#: Шаг аудитов — на живом стеке, после шагов worker и до поиска секретов.
AUDIT_STEPS: list[tuple[str, str, Callable[[Run], str], bool]] = [
    ("A950 A962 A963", "список и карточка аудита через web", step_audits, False),
]
