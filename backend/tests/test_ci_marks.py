"""Контракт CI меток pytest (Ч4.7а1): метка `chromium` снята долями набора `tests-shard`, полным
списком их суммы `tests` и порчами ровно одним выражением и идёт своей командой против Chromium
образа службы; pytest без conftest грузит плагин итога A106 сам — пропуск и там красит прогон.

Вынесено из `test_ci_contract.py` (предел длины тестов — 1000 строк); помощники разбора — оттуда.
Тесты читают файлы дерева и в сеть не ходят; правило возвращает нарушения словами.
"""

from __future__ import annotations

import json
import shlex
import tomllib
from pathlib import Path
from typing import Any

import pytest
from test_ci_contract import PYPROJECT, QUALITY, ROOT, load, runs

#: Метки тестов, что не идут ни в долях набора, ни в полном списке суммы: настоящий Chromium службы
#: браузера идёт своим шагом против Chromium образа службы (решение ведущей 2026-12-14).
RUN_MARKS = ("chromium",)
#: Выражение меток доли набора и полного списка суммы — ровно оно: метку не снимут молча и не
#: потеряют.
TESTS_MARKEXPR = "not chromium"
#: Разделители команд оболочки — отдельные слова разбора `shlex` с `punctuation_chars`.
SEPARATORS = frozenset({"&&", "||", ";", "|", "&"})
#: Плагин итога A106 (`tests/run_summary.py`): его подключает `conftest.py`; pytest без conftest
#: (`--noconftest`) грузит его сам — иначе пропуск теста в таком прогоне зелёный.
SUMMARY = "run_summary"
#: Образ тестов `chromium` и белый список его контекста.
TEST_IMAGE = ROOT / "backend" / "tests" / "browser" / "Dockerfile"
TEST_IMAGE_IGNORE = TEST_IMAGE.with_name("Dockerfile.dockerignore")


def pytest_commands(run: str) -> list[list[str]]:
    """Доводы каждой команды pytest в тексте `run:` — слова после `pytest` (`uv run … pytest`,
    `python -m pytest`, путь `…/pytest`); продолжения строк склеены, команды оболочки разделены
    `&&`, `;`, `|`; комментарий ` #…` сценария не в счёт."""
    commands = []
    for line in run.replace("\\\n", " ").splitlines():
        if "pytest" not in line:
            continue
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        try:
            words = list(lexer)
        except ValueError as error:
            raise AssertionError(f"строка с pytest не разбирается: {line!r} — {error}") from error
        command: list[str] = []
        for word in [*words, ";"]:
            if word not in SEPARATORS:
                command.append(word)
                continue
            at = next((n for n, w in enumerate(command) if Path(w).name == "pytest"), None)
            if at is not None:
                commands.append(command[at + 1 :])
            command = []
    return commands


def mark_expressions(args: list[str]) -> list[str]:
    """Выражения меток в доводах pytest по порядку: `-m X`, `-mX`, `--markexpr X`,
    `--markexpr=X`; действует последнее."""
    found, words = [], iter(args)
    for word in words:
        if word in ("-m", "--markexpr"):
            found.append(next(words, ""))
        elif word.startswith("--markexpr="):
            found.append(word.removeprefix("--markexpr="))
        elif word.startswith("-m"):
            found.append(word.removeprefix("-m"))
    return found


def workflow_pytest(workflow: dict[Any, Any], job: str = "") -> list[tuple[str, list[str]]]:
    """Команды pytest с местом — путём `jobs/<джоба>/steps/<N>/run`, как у `runs`; с `job` —
    только этой джобы."""
    return [
        (place, args)
        for place, run in runs(workflow)
        if not job or place.startswith(f"jobs/{job}/")
        for args in pytest_commands(run)
    ]


def plugins(args: list[str]) -> list[str]:
    """Плагины доводов pytest по порядку: `-p X` и `-pX`."""
    found, words = [], iter(args)
    for word in words:
        if word == "-p":
            found.append(next(words, ""))
        elif word.startswith("-p"):
            found.append(word.removeprefix("-p"))
    return found


def summary_problems(commands: list[tuple[str, list[str]]]) -> list[str]:
    """A106 без conftest: у каждой команды pytest с `--noconftest` есть `-p run_summary`."""
    return [
        f"итог: {place} — pytest с --noconftest без -p {SUMMARY}"
        for place, args in commands
        if "--noconftest" in args and SUMMARY not in plugins(args)
    ]


def image_pytest() -> list[str]:
    """Доводы pytest в `CMD` образа тестов chromium: форма JSON, продолжения строк склеены."""
    text = TEST_IMAGE.read_text(encoding="utf-8").replace("\\\n", " ")
    line = next(row for row in text.splitlines() if row.startswith("CMD "))
    argv = json.loads(line.removeprefix("CMD "))
    return argv[argv.index("pytest") + 1 :]


def deselect_problems(workflow: dict[Any, Any], job: str = "tests") -> list[str]:
    """Джоба набора: основной pytest снимает метки ровно одним выражением `TESTS_MARKEXPR`;
    другая команда pytest джобы — только ровно одной меткой из `RUN_MARKS`."""
    found = workflow_pytest(workflow, job)
    if not found:
        return [f"метки: у джобы {job} нет команды pytest"]
    allowed = [[TESTS_MARKEXPR], *([mark] for mark in RUN_MARKS)]
    problems = [
        f"метки: {place} — у pytest выражения {exprs!r}, ждём [{TESTS_MARKEXPR!r}]"
        for place, args in found
        if (exprs := mark_expressions(args)) not in allowed
    ]
    if not any(mark_expressions(args) == [TESTS_MARKEXPR] for _, args in found):
        problems.append(f"метки: у джобы {job} нет pytest с -m {TESTS_MARKEXPR!r}")
    return problems


def run_marks_problems(workflow: dict[Any, Any]) -> list[str]:
    """Снятое основным pytest где-то идёт: для каждой метки `RUN_MARKS` есть команда pytest,
    чьё действующее выражение ровно эта метка."""
    marked = {
        exprs[-1] for _, args in workflow_pytest(workflow) if (exprs := mark_expressions(args))
    }
    return [f"метки: нет команды pytest с -m {mark}" for mark in RUN_MARKS if mark not in marked]


@pytest.mark.parametrize("job", ["tests-shard", "tests"])
def test_the_suite_jobs_deselect_the_chromium_mark(job: str) -> None:
    """Доля набора и полный список суммы снимают метку `chromium` явно — ровно `-m "not chromium"`:
    без выражения или с другим метку снимут молча или потеряют."""
    assert deselect_problems(load(QUALITY), job) == []


def test_the_chromium_mark_runs_in_its_own_step() -> None:
    """Pytest с `-m chromium` есть — против Chromium образа службы: снятое основным pytest где-то
    идёт."""
    assert run_marks_problems(load(QUALITY)) == []


def test_a106_runs_without_conftest_load_the_summary_plugin() -> None:
    """A106 и в прогонах без conftest: pytest с `--noconftest` в workflow и в `CMD` образа тестов
    chromium грузит `-p run_summary`; модуль — в образе в `/src/backend`, на пути импорта до сбора
    (`pythonpath` «.» pyproject: каталог `tests/` в путь идёт только на сборке), его файл — в белом
    списке контекста образа."""
    commands = [*workflow_pytest(load(QUALITY)), ("CMD образа тестов chromium", image_pytest())]
    assert [place for place, args in commands if "--noconftest" in args]  # правило не пусто
    assert summary_problems(commands) == []
    text = TEST_IMAGE.read_text(encoding="utf-8").replace("\\\n", " ")
    copies = [row.split()[1:] for row in text.splitlines() if row.startswith("COPY ")]
    module = f"backend/tests/{SUMMARY}.py"
    assert any(module in words[:-1] and words[-1] == f"./{SUMMARY}.py" for words in copies)
    assert "WORKDIR /src/backend" in text.splitlines()
    allowed = TEST_IMAGE_IGNORE.read_text(encoding="utf-8").splitlines()
    assert f"!{module}" in allowed


def test_the_chromium_mark_is_registered() -> None:
    """Метка `chromium` зарегистрирована в `markers` pyproject с описанием: под `--strict-markers`
    метка без регистрации роняет сбор."""
    ini = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]
    assert "--strict-markers" in ini["addopts"].split()
    lines = [str(line).partition(":") for line in ini.get("markers", [])]
    marks = {name.strip(): about.strip() for name, _, about in lines}
    assert {mark: bool(marks.get(mark)) for mark in RUN_MARKS} == dict.fromkeys(RUN_MARKS, True)


#: Шаги копий меток: годный `tests` и шаг Chromium — формы, что правило обязано понимать.
SOUND_TESTS = 'uv run --no-sync pytest -m "not chromium" --cov\ngit rev-parse HEAD'
SOUND_CHROMIUM = (
    "docker run --rm browser-test python -m pytest \\\n"
    "  --markexpr=chromium tests/test_render_service.py  # Chromium"
)


def marked_workflow(tests: str = SOUND_TESTS, chromium: str = SOUND_CHROMIUM) -> dict[str, Any]:
    """Малый workflow копий: шаги джобы `tests` — основной pytest и шаг Chromium."""
    return {"jobs": {"tests": {"steps": [{"run": tests}, {"run": chromium}]}}}


def test_marks_sound_forms_have_no_problems() -> None:
    """Годные формы — без нарушений: выражение в кавычках и через `--markexpr=`, продолжение
    строки, `cd … &&` перед командой, шаг Chromium в другой джобе."""
    elsewhere = marked_workflow(chromium="")
    elsewhere["jobs"]["stack"] = {"steps": [{"run": "cd backend && .venv/bin/pytest -mchromium"}]}
    checked = [marked_workflow(), elsewhere]
    assert [(*deselect_problems(w), *run_marks_problems(w)) for w in checked] == [(), ()]


MARK_COPIES = [
    ("tests-without-m", {"tests": "uv run --no-sync pytest --cov"}, "jobs/tests/steps/1/run"),
    (
        "tests-other-expression",
        {"tests": 'uv run --no-sync pytest -m "not slow" --cov'},
        "выражения ['not slow']",
    ),
    (
        "tests-second-m-wins",
        {"tests": f"{SOUND_TESTS} && pytest -m 'not chromium' -m 'chromium or not chromium'"},
        "выражения ['not chromium', 'chromium or not chromium']",
    ),
    (
        "tests-second-command",
        {"tests": f"{SOUND_TESTS}\nuv run --no-sync pytest tests/test_x.py"},
        "выражения []",
    ),
    (
        "tests-only-chromium",
        {"tests": "uv run --no-sync pytest -m chromium"},
        "нет pytest с -m 'not chromium'",
    ),
    (
        "tests-no-pytest",
        {"tests": "bash delivery/evals/smoke/run.sh", "chromium": ""},
        "у джобы tests нет",
    ),
    ("no-chromium-step", {"chromium": ""}, "нет команды pytest с -m chromium"),
    (
        "chromium-overridden",
        {"chromium": "python -m pytest -m chromium -m 'not chromium'"},
        "нет команды pytest с -m chromium",
    ),
]


#: Копии правила итога: без плагина, плагин другой, `-p` без значения; годные — `-p run_summary`,
#: `-prun_summary`, без `--noconftest` плагин не нужен (его даёт conftest).
SUMMARY_COPIES = [
    ("без-плагина", ["--noconftest", "-m", "chromium"], True),
    ("другой-плагин", ["-p", "no:cacheprovider", "--noconftest", "-m", "chromium"], True),
    ("p-без-значения", ["--noconftest", "-p"], True),
    ("годный", ["-p", "no:cacheprovider", "--noconftest", "-p", "run_summary"], False),
    ("слитно", ["--noconftest", "-prun_summary"], False),
    ("с-conftest", ["-m", "chromium"], False),
]


@pytest.mark.parametrize(
    ("case", "args", "red"), SUMMARY_COPIES, ids=[c[0] for c in SUMMARY_COPIES]
)
def test_summary_copies_are_red_and_named(case: str, args: list[str], red: bool) -> None:
    """Копии правила итога A106: pytest с `--noconftest` без `-p run_summary` — красный с местом;
    годные формы — без нарушений."""
    found = summary_problems([("jobs/tests/steps/9/run", args)])
    assert found == (
        ["итог: jobs/tests/steps/9/run — pytest с --noconftest без -p run_summary"] if red else []
    ), case


@pytest.mark.parametrize(("case", "over", "named"), MARK_COPIES, ids=[c[0] for c in MARK_COPIES])
def test_marks_copies_are_red_and_named(case: str, over: dict[str, str], named: str) -> None:
    """Копии: без выражения, с другим или перебитым, вторая команда без него, только шаг меткой,
    нет pytest у `tests`; нет команды с меткой — красный, названы правило и место."""
    workflow = marked_workflow(**over)
    found = "\n".join([*deselect_problems(workflow), *run_marks_problems(workflow)])
    assert named in found, case


def test_a_shard_without_the_expression_is_red_and_named() -> None:
    """Копия: у доли набора фильтра меток нет, у полного списка суммы есть — красный, названо место
    доли; с фильтром у обеих — без нарушений."""
    workflow = marked_workflow()
    workflow["jobs"]["tests-shard"] = {"steps": [{"run": "uv run --no-sync pytest --cov @files"}]}
    assert deselect_problems(workflow) == []
    assert "jobs/tests-shard/steps/1/run" in "\n".join(deselect_problems(workflow, "tests-shard"))
    workflow["jobs"]["tests-shard"] = {"steps": [{"run": SOUND_TESTS}]}
    assert deselect_problems(workflow, "tests-shard") == []


def test_mutation_runs_deselect_the_chromium_mark() -> None:
    """Порчи судит тот же набор, что джоба `tests`: mutmut добавляет к каждому своему pytest ровно
    `-m "not chromium"` — без него сбор статистики упал бы на тестах с Chromium без Playwright."""
    mutmut = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["mutmut"]
    assert mark_expressions(list(mutmut.get("pytest_add_cli_args", []))) == [TESTS_MARKEXPR]
