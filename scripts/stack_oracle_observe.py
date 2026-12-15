"""Шаг живого подъёма «восстановление и разовые наблюдения» (6в-5; A213; план 6в, срез 5 —
вторая часть «Исполнения рисковых путей» до слияния): проверочная строка после первого `up`; после
четвёртого — копия, снос базы и восстановление по рецепту памятки выката, `up` того же SHA и та же
строка; затем команды разовых наблюдений памятки — суд по ожидаемому выводу (`deploy_memo`).
Команды шаг берёт из памятки, а не копией: правка памятки — правка шага. От root — `sudo -n bash
-c`; вывод красного — под маской помощника, весь вывод — в `said` для поиска значений.
"""

from __future__ import annotations

import json
from types import ModuleType
from typing import TYPE_CHECKING

import deploy_memo as memo
from stack_oracle_check import DEPLOY, HELPER, root, sudo
from stack_oracle_compose import StepError

if TYPE_CHECKING:
    from stack_oracle import Run

PROJECT = "ai-geo-audit"
#: Проверочная строка — в своей схеме: с ней `alembic check` — код 0 и до копии, и после
#: восстановления (проба 2026-12-14T08:48Z на образе db по дайджесту compose).
ROW = "проверочная-строка-репетиции"
PLANT_ROW = (
    "CREATE SCHEMA rehearsal; CREATE TABLE rehearsal.probe (v text); "
    "INSERT INTO rehearsal.probe VALUES ('проверочная-строка-репетиции')"
)
READ_ROW = "SELECT v FROM rehearsal.probe"
#: Суперпользователь через сокет db — как `up` читает ревизию рядом с копией.
SQL = 'psql -X -At -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c'
#: Конец удачного `up` (6в-3) и пределы: `up` — как у живого подъёма, шаг памятки — свой.
UP_DONE, UP_LIMIT, STEP_LIMIT = "стек поднят, сверка — ок", 1200, 600
#: Хвост вывода в строке красного — после маски.
TAIL = 300


def database_sql(query: str) -> str:
    return f'{SQL} "{query}"'


def database(run: Run, query: str) -> str:
    """Запрос суперпользователем через сокет db."""
    command = ("exec", f"{PROJECT}-db-1", "sh", "-c", database_sql(query))
    return str(run.docker(*command, limit="docker")).strip()


def masked(text: str, prior: dict[str, str] | None = None) -> str:
    """Вывод для строки красного — значения файла сервера под маской помощника, хвост; после
    смены пароля роли сервиса — и прежняя пара окружением `prior`: в файле её уже нет."""
    done = sudo(HELPER, "mask", data=text, env=prior)
    if done.returncode:
        return f"вывод не показан: код {done.returncode}"
    return done.stdout.strip()[-TAIL:]


def plant(run: Run) -> None:
    """После первого `up`: проверочная строка — копии следующих `up` несут её."""
    database(run, PLANT_ROW)


def latest_copy() -> str:
    """Каталог копии последней строки «выкат» истории — копия до последнего удачного `up`: ревизия
    в ней из образа, проверочная строка есть. Строки «отказ» после неё не в счёт."""
    done = sudo(HELPER, "read")
    if done.returncode:
        raise StepError(f"чтение истории и копий: код {done.returncode}")
    history = [json.loads(row) for row in json.loads(done.stdout)["history"]]
    copies = [row["copy"] for row in history if row.get("outcome") == "выкат" and row.get("copy")]
    if not copies:
        raise StepError("восстановление: в истории нет строки «выкат» с копией")
    return str(copies[-1])


def last_line(stdout: str, stderr: str) -> str:
    """Строка итога вывода скрипта выката без времени; нет её — последняя строка stderr."""
    rows = [line.split(" ", 1)[-1] for line in stdout.splitlines()]
    found = next((row for row in reversed(rows) if row.startswith("итог: ")), "")
    return found or (stderr.strip().splitlines() or ["вывода нет"])[-1]


def restore(
    run: Run,
    core: ModuleType,
    up_args: tuple[str, ...],
    said: list[str],
    prior: dict[str, str] | None = None,
) -> str:
    """Рецепт памятки на копии последнего удачного `up`: каждый шаг — `set -e` и вступление
    памятки, код не 0 — красное с именем шага; затем `up` того же SHA с аргументами `up_args`
    (живой подъём — `--rehearsal`, репетиция по реестру — дайджесты) — скрипт ролей, migrate и
    сверка — его шаги; проверочная строка — та же. Маска красного — и с `prior`."""
    text = memo.MEMO.read_text(encoding="utf-8")
    copy = latest_copy()
    if not core.COPY_RE.fullmatch(copy):
        raise StepError("восстановление: имя копии в истории — не по образцу копии")
    where = f"{core.Paths().backups}/{core.PREDEPLOY}/{copy}"
    steps = memo.recipe(text, {"копия": where})
    preamble = memo.command(text, memo.PREAMBLE)
    for name, body in steps:
        done = root("bash", "-c", f"set -eu -o pipefail\n{preamble}{body}", limit=STEP_LIMIT)
        said.append(done.stdout + done.stderr)
        if done.returncode:
            out = masked(done.stdout + done.stderr, prior)
            raise StepError(f"восстановление, {name}: код {done.returncode}; {out}")
    done = sudo(DEPLOY, "up", *up_args, limit=UP_LIMIT)
    said.append(done.stdout + done.stderr)
    if done.returncode or UP_DONE not in done.stdout:
        last = masked(last_line(done.stdout, done.stderr), prior)
        raise StepError(f"восстановление: up — код {done.returncode}; {last}")
    if database(run, READ_ROW) != ROW:
        raise StepError("восстановление: проверочной строки нет")
    return f"копия {copy}, шагов {len(steps)}, up — сверка ок, проверочная строка та же"


def observe(said: list[str], prior: dict[str, str] | None = None) -> str:
    """Каждое наблюдение памятки — её сценарием от root; суд — `deploy_memo.judge`. Красные —
    все разом, с именами, причинами и выводом под маской, и с `prior`."""
    text = memo.MEMO.read_text(encoding="utf-8")
    seen, wrong = memo.observations(text), list[str]()
    for obs in seen:
        done = root("bash", "-c", memo.script(text, obs.command), limit=STEP_LIMIT)
        out = done.stdout + done.stderr
        said.append(out)
        if problems := memo.judge(obs, done.returncode, out):
            wrong.append(f"{obs.name}: {'; '.join(problems)}; {masked(out, prior)}")
    if wrong:
        raise StepError("наблюдения памятки: " + " | ".join(wrong))
    return f"наблюдений памятки {len(seen)} — по ожидаемому"
