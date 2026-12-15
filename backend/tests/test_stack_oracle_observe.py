"""Разовые наблюдения памятки выката (A213; A195, вторая строка) без Docker: блоки памятки с
меткой `id=` разбираются в команду и ожидаемый вывод, суд — код, ожидаемые строки подряд, ни
`Traceback`, ни подменённого значения. `psql` в команде наблюдения — отказ разбора. Модули
`scripts/` лежат вне пакета."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import dbtools
import pytest
from deploy_fakes import tool

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
memo = importlib.import_module("deploy_memo")

#: Наблюдения подписанной строки — по порядку памятки.
WANTED = (
    "observe-api-stub",
    "observe-migrate-stub",
    "observe-migrate-lock-wait",
    "observe-migrate-short-password",
    "observe-migrate-twice",
    "observe-alembic-check",
    "observe-database",
)
#: Адрес роли миграций из памятки без пароля — пароль подставляет тест.
URL_HEAD, URL_TAIL = "postgresql+asyncpg://audit_migrate:", "@db:5432/audit"
#: Шум докера вокруг вывода процесса: суд его не считает.
NOISE = " Container ai-geo-audit-migrate-run-3abc12  Creating\n"


def real() -> str:
    return memo.MEMO.read_text(encoding="utf-8")


def found(name: str) -> Any:
    return next(o for o in memo.observations(real()) if o.name == name)


def test_a213_memo_has_every_observation_in_order() -> None:
    """A213: в памятке — каждое разовое наблюдение строки, по порядку, у каждого — код и
    ожидаемые строки."""
    seen = memo.observations(real())
    assert tuple(o.name for o in seen) == WANTED
    assert all(o.expected and o.code for o in seen)


def test_a213_no_observation_command_runs_psql() -> None:
    """A213: `psql` нет ни в одной команде наблюдения; база — движком сервиса из api."""
    seen = memo.observations(real())
    assert not [o.name for o in seen if "psql" in o.command]
    assert "build_engine" in found("observe-database").command
    assert "dc exec -T api python" in found("observe-database").command


def test_a213_psql_in_observation_is_refused() -> None:
    """Порча «`psql` в команде памятки»: разбор отказывает с именем наблюдения."""
    spoiled = real().replace(
        "dc run --rm -T --no-deps migrate alembic check",
        "dc exec -T db psql -X -U audit -d audit -c 'SELECT 1'",
    )
    with pytest.raises(memo.MemoError, match="psql в команде наблюдения: observe-alembic-check"):
        memo.observations(spoiled)


def test_a213_observation_without_expected_output_is_refused() -> None:
    """Команда без блока ожидаемого вывода — отказ разбора, а не наблюдение без суда."""
    spoiled = real().replace("```text id=observe-alembic-check code=0", "```text")
    with pytest.raises(memo.MemoError, match="нет ожидаемого вывода: observe-alembic-check"):
        memo.observations(spoiled)


def test_a195_refusal_output_as_expected_is_green_with_noise() -> None:
    """A195, вторая строка: отказ migrate — код 1, ожидаемые строки подряд среди шума докера —
    зелёно."""
    obs = found("observe-migrate-lock-wait")
    out = NOISE + "\n".join(obs.expected) + "\n"
    assert memo.judge(obs, 1, out) == []


@pytest.mark.parametrize(
    ("name", "code", "why"),
    [
        ("observe-migrate-lock-wait", 0, "код 0, ждали не 0"),
        ("observe-alembic-check", 1, "код 1, ждали 0"),
        ("observe-database", 1, "код 1, ждали 0"),
    ],
)
def test_a213_wrong_exit_code_is_red(name: str, code: int, why: str) -> None:
    """Код выхода не тот, что в памятке, — красное с кодом."""
    obs = found(name)
    assert memo.judge(obs, code, "\n".join(obs.expected)) == [why]


def test_a213_expected_lines_apart_are_red() -> None:
    """Ожидаемые строки не подряд — красное: причина отказа не та или их несколько."""
    obs = found("observe-api-stub")
    head, reason = obs.expected
    out = f"{head}\n  REDIS_URL — пароль очереди короче 12 знаков\n{reason}\n"
    assert memo.judge(obs, 1, out) == ["ожидаемых строк подряд нет"]


def test_a195_traceback_and_injected_value_are_red() -> None:
    """A195, вторая строка: `Traceback` и подменённое значение в выводе — красное, каждое своей
    строкой; значение — словом целиком, а не куском имени контейнера."""
    obs = found("observe-migrate-short-password")
    out = "\n".join(obs.expected) + "\n"
    leaked = out + "Traceback (most recent call last):\n  url short-pw-11 rejected\n"
    assert memo.judge(obs, 1, leaked) == [
        "Traceback в выводе",
        "подменённое значение в выводе",
    ]
    lock = found("observe-migrate-lock-wait")
    tail = "\n".join(lock.expected)
    assert memo.judge(lock, 1, NOISE + tail) == []
    assert memo.judge(lock, 1, f"{tail}\n  got abc\n") == ["подменённое значение в выводе"]


def test_a213_injected_values_are_the_quoted_assignments() -> None:
    """Подменённые значения — присваивания `имя='значение'` в команде: заглушка секрета подписи
    у api, адреса с заглушкой и с коротким паролем у migrate и пароли в них, `abc` у ожидания
    замка."""
    assert memo.injected(found("observe-api-stub").command) == ["CHANGE_ME"]
    assert memo.injected(found("observe-migrate-lock-wait").command) == ["abc"]
    short = memo.injected(found("observe-migrate-short-password").command)
    assert short == [URL_HEAD + "short-pw-11" + URL_TAIL, "short-pw-11"]
    stub = memo.injected(found("observe-migrate-stub").command)
    assert stub == [URL_HEAD + "CHANGE_ME" + URL_TAIL, "CHANGE_ME"]
    assert memo.injected(found("observe-database").command) == []


def test_a213_script_runs_command_after_compose_preamble() -> None:
    """Сценарий наблюдения — вступление памятки с `dc` и команда наблюдения, без `set -e`: отказ
    — ожидаемый код, а не обрыв сценария."""
    obs = found("observe-alembic-check")
    text = memo.script(real(), obs.command)
    assert text.startswith("set -u\nexec 2>&1\ncd /srv/ai-geo-audit\ndc() {")
    assert text.endswith("dc run --rm -T --no-deps migrate alembic check\n")
    assert "set -e" not in text


# Шаг оракула (К7): восстановление по рецепту памятки и наблюдения в живом подъёме.

step = importlib.import_module("stack_oracle_observe")
check = importlib.import_module("stack_oracle_check")
compose_mod = importlib.import_module("stack_oracle_compose")

SHA = "a" * 40
#: Аргументы `up` живого подъёма: репетиция по метке прогона.
LIVE = ("--rehearsal", SHA)
SERVER_VALUE = "server-value-1234567890"
#: История живого подъёма к восстановлению: первый выкат без копии, два «выкат» с копиями и
#: «отказ» четвёртого `up` с копией на выдуманной ревизии.
COPIES = [f"20261214T0900{n:02d}000000Z-{str(n) * 12}" for n in (2, 3, 4)]
HISTORY = [
    {"outcome": "выкат", "copy": None},
    {"outcome": "выкат", "copy": COPIES[0]},
    {"outcome": "выкат", "copy": COPIES[1]},
    {"outcome": "отказ", "copy": COPIES[2]},
]


class Machine:
    """Подставные `root` и `sudo` шага: сценарии `bash -c` — в запись, ответы — по куску
    сценария; помощник читает историю и прячет значения, `up` — строкой конца."""

    def __init__(self, history: list[dict[str, Any]] = HISTORY) -> None:
        self.history, self.scripts, self.ups = history, list[str](), list[tuple[str, ...]]()
        self.answers: dict[str, tuple[int, str]] = {}
        self.up_answer = (0, "10:00:00 стек поднят, сверка — ок\n")

    def root(self, *argv: str, **_kw: Any) -> subprocess.CompletedProcess[str]:
        assert argv[:2] == ("bash", "-c")
        self.scripts.append(argv[2])
        code, out = next((a for k, a in self.answers.items() if k in argv[2]), (0, ""))
        return subprocess.CompletedProcess(list(argv), code, out, "")

    def sudo(
        self, *argv: str, data: str | None = None, env: dict[str, str] | None = None, **_kw: Any
    ) -> subprocess.CompletedProcess[str]:
        if argv == (check.HELPER, "read"):
            rows = [json.dumps(row) for row in self.history]
            return subprocess.CompletedProcess(list(argv), 0, json.dumps({"history": rows}), "")
        if argv == (check.HELPER, "mask"):  # как помощник: значения файла и окружения
            shown = (data or "").replace(SERVER_VALUE, "<значение>")
            for value in (env or {}).values():
                shown = shown.replace(value, "<значение>")
            return subprocess.CompletedProcess(list(argv), 0, shown, "")
        assert argv[:2] == (check.DEPLOY, "up")
        self.ups.append(argv[2:])
        return subprocess.CompletedProcess(list(argv), *self.up_answer, "")


class Db:
    """Подставной `docker` прогона: запросы суперпользователем к db — в запись; проверочная
    строка — та, что дана."""

    def __init__(self, row: str = step.ROW) -> None:
        self.row, self.queries = row, list[str]()

    def __call__(self, *argv: str, **_kw: Any) -> str:
        assert argv[:3] == ("exec", "ai-geo-audit-db-1", "sh")
        self.queries.append(argv[-1])
        return f"{self.row}\n" if step.READ_ROW in argv[-1] else ""


@pytest.fixture
def machine(monkeypatch: pytest.MonkeyPatch) -> Machine:
    fake = Machine()
    monkeypatch.setattr(step, "root", fake.root)
    monkeypatch.setattr(step, "sudo", fake.sudo)
    return fake


def run_with(db: Db) -> SimpleNamespace:
    return SimpleNamespace(docker=db)


def edited(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: str, new: str) -> str:
    """Памятка с правкой одной команды — шагу вместо настоящей."""
    text = real().replace(old, new)
    assert text != real()
    copy = tmp_path / "README.md"
    copy.write_text(text, encoding="utf-8")
    monkeypatch.setattr(memo, "MEMO", copy)
    return text


def test_k7_plant_puts_check_row_in_own_schema() -> None:
    """Проверочная строка — суперпользователем в своей схеме `rehearsal`: копии следующих `up`
    несут её, `alembic check` её не сравнивает (проба, decisions)."""
    db = Db()
    step.plant(run_with(db))
    assert len(db.queries) == 1
    assert "CREATE SCHEMA rehearsal" in db.queries[0] and step.ROW in db.queries[0]


def test_k7_restore_runs_memo_recipe_then_up_and_finds_row(machine: Machine) -> None:
    """К7: копия последней строки «выкат» истории, шаги рецепта памятки по порядку — `set -e` и
    вступление памятки, `up --rehearsal` того же SHA, проверочная строка та же."""
    db, said = Db(), list[str]()
    said_line = step.restore(run_with(db), tool, LIVE, said)
    where = f"{tool.Paths().backups}/{tool.PREDEPLOY}/{COPIES[1]}"
    steps = memo.recipe(real(), {"копия": where})
    preamble = memo.command(real(), memo.PREAMBLE)
    assert machine.scripts == [f"set -eu -o pipefail\n{preamble}{body}" for _, body in steps]
    assert machine.ups == [("--rehearsal", SHA)]
    assert db.queries == [step.database_sql(step.READ_ROW)]
    assert said_line == (
        f"копия {COPIES[1]}, шагов {len(steps)}, up — сверка ок, проверочная строка та же"
    )
    assert "стек поднят, сверка — ок" in said[-1]


def test_k7_restore_takes_commands_from_memo_not_a_copy(
    machine: Machine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Порча «команда копией, а не из памятки»: правка команды в памятке — правка шага."""
    edited(tmp_path, monkeypatch, "dc stop api worker\n", "dc stop api worker  # правка памятки\n")
    step.restore(run_with(Db()), tool, LIVE, [])
    assert any("# правка памятки" in script for script in machine.scripts)


def test_k7_restore_red_on_failed_recipe_step_masks_output(machine: Machine) -> None:
    """Шаг рецепта с кодом не 0 — красное с именем шага, кодом и выводом под маской; дальше
    шаги и `up` не идут."""
    machine.answers["docker volume rm"] = (1, f"Error: volume in use {SERVER_VALUE}\n")
    with pytest.raises(compose_mod.StepError) as red:
        step.restore(run_with(Db()), tool, LIVE, [])
    assert str(red.value).startswith("восстановление, restore-stop: код 1; ")
    assert "<значение>" in str(red.value) and SERVER_VALUE not in str(red.value)
    assert len(machine.scripts) == 2 and machine.ups == []


def test_k7_restore_red_without_copy_in_history(machine: Machine) -> None:
    """В истории нет строки «выкат» с копией — красное до любого шага."""
    machine.history = HISTORY[:1]
    with pytest.raises(compose_mod.StepError, match="в истории нет строки «выкат» с копией"):
        step.restore(run_with(Db()), tool, LIVE, [])
    assert machine.scripts == []


def test_k7_restore_red_when_copy_name_is_not_a_copy_name(machine: Machine) -> None:
    """Имя копии из истории идёт в сценарий `bash` от root: не по образцу имени копии скрипта
    выката — красное до любого шага, имя в причину не попадает."""
    machine.history = [*HISTORY[:2], {"outcome": "выкат", "copy": f"{COPIES[1]}; touch x"}]
    with pytest.raises(compose_mod.StepError) as red:
        step.restore(run_with(Db()), tool, LIVE, [])
    assert str(red.value) == "восстановление: имя копии в истории — не по образцу копии"
    assert machine.scripts == [] and machine.ups == []


def test_k7_restore_red_when_up_fails_or_row_lost(machine: Machine) -> None:
    """`up` после восстановления не ок — красное его строкой; строки нет — красное."""
    machine.up_answer = (1, "10:00:00 итог: отказ — разовый migrate: код 1\n")
    with pytest.raises(compose_mod.StepError, match="восстановление: up — код 1; итог: отказ"):
        step.restore(run_with(Db()), tool, LIVE, [])
    machine.up_answer = (0, "10:00:00 стек поднят, сверка — ок\n")
    with pytest.raises(compose_mod.StepError, match="проверочной строки нет"):
        step.restore(run_with(Db(row="")), tool, LIVE, [])


def answer(machine: Machine, wrong: dict[str, tuple[int, str]] | None = None) -> None:
    """Ответ каждого наблюдения памятки — его ожидаемый вывод с кодом, кроме `wrong`."""
    for obs in memo.observations(real()):
        code = 1 if obs.code.startswith("!") else int(obs.code)
        out = NOISE + "\n".join(obs.expected) + "\n"
        machine.answers[obs.command] = (wrong or {}).get(obs.name, (code, out))


def test_k7_observe_runs_every_memo_observation_and_is_green(machine: Machine) -> None:
    """К7: каждое наблюдение памятки — её сценарием, вывод по ожидаемому — зелёное; вывод — в
    `said` для поиска значений."""
    answer(machine)
    said = list[str]()
    assert step.observe(said) == f"наблюдений памятки {len(WANTED)} — по ожидаемому"
    seen = memo.observations(real())
    assert machine.scripts == [memo.script(real(), obs.command) for obs in seen]
    assert len(said) == len(WANTED)


def test_k7_observe_red_names_each_failed_observation(machine: Machine) -> None:
    """Красное — имя каждого наблюдения с причинами и выводом под маской; прочие идут дальше."""
    answer(
        machine,
        {
            "observe-alembic-check": (
                1,
                f"FAILED: Target database is not up to date {SERVER_VALUE}\n",
            ),
            "observe-database": (0, "строк alembic_version: 2\n"),
        },
    )
    with pytest.raises(compose_mod.StepError) as red:
        step.observe([])
    text = str(red.value)
    assert text.startswith("наблюдения памятки: observe-alembic-check: код 1, ждали 0; ")
    assert "| observe-database: ожидаемых строк подряд нет" in text
    assert "<значение>" in text and SERVER_VALUE not in text
    assert len(machine.scripts) == len(WANTED)


def test_k7_observe_takes_commands_from_memo_not_a_copy(
    machine: Machine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Порча «команда копией, а не из памятки»: правка наблюдения в памятке — правка шага."""
    edited(
        tmp_path,
        monkeypatch,
        "dc run --rm -T --no-deps migrate alembic check\n",
        "dc run --rm -T --no-deps migrate alembic check  # правка памятки\n",
    )
    with pytest.raises(compose_mod.StepError):
        step.observe([])
    assert any("alembic check  # правка памятки" in script for script in machine.scripts)


#: Прежняя пара роли сервиса после смены пароля — окружением маски, как у прочих красных строк
#: живого подъёма после смены: в файле сервера её уже нет (L339).
PRIOR_VALUE = "prior-pair-value-0987654321"
PRIOR = {"PRIOR_POSTGRES_APP_PASSWORD": PRIOR_VALUE}


@pytest.mark.parametrize("where", ["шаг рецепта", "up", "наблюдение"])
def test_k7_red_after_password_change_masks_the_prior_pair(machine: Machine, where: str) -> None:
    """Живой подъём восстанавливает базу и судит наблюдения после смены пароля роли сервиса:
    прежняя пара в выводе красного шага рецепта, `up` или наблюдения — под маской окружением
    `prior`; без него маска по файлу сервера её не прячет."""
    if where == "наблюдение":
        answer(machine, {"observe-database": (1, f"нет связи: {PRIOR_VALUE}\n")})
    elif where == "шаг рецепта":
        machine.answers["docker volume rm"] = (1, f"Error: volume in use {PRIOR_VALUE}\n")
    else:
        machine.up_answer = (1, f"10:00:00 итог: отказ — {PRIOR_VALUE}\n")
    with pytest.raises(compose_mod.StepError) as red:
        if where == "наблюдение":
            step.observe([], prior=PRIOR)
        else:
            step.restore(run_with(Db()), tool, LIVE, [], prior=PRIOR)
    assert "<значение>" in str(red.value) and PRIOR_VALUE not in str(red.value)
