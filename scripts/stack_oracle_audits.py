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


def at_once(found: dict[str, Any]) -> object:
    """Предел очереди из ответа, если он возможен: меньшее из N стека и живых копий воркера, а пока
    сторож копий не видел — `null` (Ч3.4). Которое из них — зависит от мига прохода сторожа, раз в
    минуту. Иной — N стека: с ним ответ и разойдётся."""
    most = int(AUDIT_PARAMS["AUDIT_PARALLEL_DEFAULT"])
    listed = found.get("list")
    answered = isinstance(listed, list) and listed[:1] == [200] and len(listed) > 3
    shown = listed[3] if answered else most
    return shown if shown is None or shown in range(1, most + 1) else most


def wanted(number: object, limit: object) -> dict[str, object]:
    """Ответы web на один аудит «в очереди»: список с ним на первом месте и пределом `limit`, его
    карточка, 404 у номера следом и 403 без пропуска; `no-store` — один, от api."""
    return {
        "list": [200, 1, [[number, 1]], limit, ["no-store"]],
        "card": [200, number, "queued", ["no-store"]],
        "stranger": [404, "not-found"],
        "signed-out": [403, "signed-out"],
    }


def step_audits(run: Run) -> str:
    """Список и карточка через web: код 200, один аудит, место 1, предел — не больше N, статус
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
        for name, want in wanted(number, at_once(found)).items()
        if found.get(name) != want
    ]
    if problems:
        raise StepError("; ".join(problems))
    return f"аудит № {number}: список 200, место 1; карточка 200; чужой номер 404"


#: Шаг аудитов — на живом стеке, после шагов worker и до поиска секретов.
AUDIT_STEPS: list[tuple[str, str, Callable[[Run], str], bool]] = [
    ("A950 A962 A963", "список и карточка аудита через web", step_audits, False),
]
