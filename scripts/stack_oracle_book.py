"""Шаг оракула книги отчёта (Ч5.6б, A1012): память копии worker держит книгу у предела размера.

Свежий разовый контейнер сервиса `book` (`scripts/oracle_book/compose.yaml`) — worker с пределом
памяти его копии из боевого наложения: сборка, проверка собранного и запись тела в базу одним
процессом. Пик — `memory.peak` cgroup контейнера без кэша файлов; красное — выше половины предела.
Нет пика, предела или книги у предела — тоже красное своими словами: судить не по чему.

Кэш файлов ядро отдаёт само, копию он не убивает, а в счёт идёт той группе, что первой прочла файл
образа: у свежего контейнера он то ноль, то весь вес библиотек, и пик скакал со 100–108 до 134–136
МиБ (прогоны 49799970727 и 49837740519, 2026-12-16).

Шаг стоит за шагами worker, до поиска секретов: `stack_oracle.py` берёт их одним списком.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from stack_oracle_compose import COMPOSE, PROD, StepError, compose_base, stack_env
from stack_oracle_worker import WORKER_STEPS

if TYPE_CHECKING:
    from stack_oracle import Run

SERVICE, BOOK, BOOK_FILE = "worker", "book", "scripts/oracle_book/compose.yaml"
MIB = 2**20
#: Доля предела размера, ниже которой книга — не у предела.
FULL = 0.95


def mib(size: int) -> str:
    return f"{size / MIB:.1f} МиБ"


def own_peak(found: dict[str, Any]) -> str:
    """Пик без кэша файлов и сам кэш — словами."""
    return f"{mib(found['peak'] - found['cache'])} без кэша файлов {mib(found['cache'])}"


def book_problems(found: dict[str, Any], limit: int) -> list[str]:
    """A1012: ответ замера против предела памяти копии `limit`, байт."""
    size, target, peak = found["size"], found["target"], found["peak"]
    own = found["limit"]
    problems = [f"предел памяти контейнера — {own}, а не {limit}"] * (own != limit)
    problems += ["memory.peak не прочитан — судить не по чему"] * (peak is None)
    small = size < FULL * target
    problems += [f"книга {mib(size)} — не у предела {mib(target)}: судить не по чему"] * small
    lost = found["stored"] != size
    problems += [f"в базу дошло {found['stored']} байт, а не {size}"] * lost
    problems += [f"книга не годна: {found['reason']}"] * (found["reason"] is not None)
    if peak is not None and (peak - found["cache"]) * 2 > limit:
        half = f"выше половины предела копии {limit // MIB} МиБ"
        problems.append(f"пик {own_peak(found)} {half}: книга {mib(size)}")
    return problems


def limit_bytes(raw: object) -> int:
    """Предел памяти из вывода compose, байт: без подстановки он стоит, как в файле, — `256m`."""
    text = str(raw).strip().lower().removesuffix("b")
    shift = {"k": 10, "m": 20, "g": 30}.get(text[-1:], 0)
    return int(text[:-1] if shift else text) << shift


def copy_limit(run: Run) -> int:
    """Предел памяти копии worker, байт, — из боевого наложения: второго числа в оракуле нет."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
    files = [part for file in (COMPOSE, PROD) for part in ("-f", str(run.copy / file))]
    shown = ["config", "--no-interpolate", "--format", "json"]
    raw = run.docker("compose", *files, "--env-file", os.devnull, *shown, env=env)
    return limit_bytes(json.loads(raw)["services"][SERVICE]["mem_limit"])


def step_book(run: Run) -> str:
    """A1012: пик свежего контейнера с пределом копии worker — не выше половины предела: книга у
    предела размера собрана, проверена и отдана базе одним значением."""
    limit, container = copy_limit(run), f"{run.name}-book"
    run.docker.containers.append(container)
    base = compose_base(run)
    at = base.index("--env-file")
    files = [*base[:at], "-f", str(run.copy / BOOK_FILE), *base[at:]]
    flags = ["--rm", "-T", "--no-deps", "--name", container]
    env = stack_env(run) | {"BOOK_MEM_LIMIT": str(limit)}
    said = run.docker(*files, "run", *flags, BOOK, env=env).strip().splitlines()
    if not said:
        raise StepError("замер книги не ответил")
    found = json.loads(said[-1])
    if problems := book_problems(found, limit):
        raise StepError("; ".join(problems))
    return f"книга {mib(found['size'])}: пик {own_peak(found)}, допустимо {limit // 2 // MIB} МиБ"


#: После шагов worker: копии уже подняты и здоровы, журналы судит поиск секретов следом.
BOOK_STEPS: list[tuple[str, str, Callable[[Run], str], bool]] = [
    ("A1012", "книга отчёта: пик памяти у предела размера", step_book, False),
]
#: Шаги worker и за ними книга — одним списком: `stack_oracle.py` стоит у предела длины.
WORKER_AND_BOOK_STEPS = [*WORKER_STEPS, *BOOK_STEPS]
