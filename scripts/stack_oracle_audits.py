"""Шаг оракула стека: вход, создание, список и карточка аудита через web (Ч3.9в1; список — Ч3.9а,
карточка — Ч3.9б). Проба — `scripts/oracle_audits_probe.py` на входе `python -` в контейнере api:
засев — там же, запросы — через web, наружу — коды и номера без пароля и пропуска. Импорт в одну
сторону: `stack_oracle.py` ставит шаг после шагов worker — копии worker к нему снова здоровы, и
аудит берёт одна из них по звонку создания.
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
    shown = found.get("limit", most)
    return shown if shown is None or shown in range(1, most + 1) else most


def wanted(number: object, limit: object) -> dict[str, object]:
    """Ответы web: вход; создание и повтор тем же ключом — один номер; воркер взял аудит; он —
    единственный в двух видах списка, предел очереди — `limit`; его карточка, 404 у номера следом и
    403 без пропуска. `no-store` — один, от api."""
    cache = ["no-store"]
    return {
        "login": [200, cache],
        "created": [[201, cache, number]] * 2,
        "taken": True,
        "list": [[200, cache]] * 2,
        "items": [number],
        "limit": limit,
        "card": [200, number, cache],
        "stranger": [404, "not-found"],
        "signed-out": [403, "signed-out"],
    }


def step_audits(run: Run) -> str:
    """Вход, создание дважды одним ключом, взятие воркером, список и карточка через web; чужой
    номер — 404, без пропуска — 403."""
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
    return f"аудит № {number}: вход 200, создание и повтор 201, воркер взял; список, карточка 200"


#: Шаг аудитов — на живом стеке, после шагов worker и до поиска секретов.
AUDIT_STEPS: list[tuple[str, str, Callable[[Run], str], bool]] = [
    (
        "A950 A962 A963 A971 A972",
        "вход, создание, список и карточка аудита через web",
        step_audits,
        False,
    ),
]
