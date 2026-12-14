"""Контракт CI меток pytest (Ч4.7а1): метка `chromium` снята основным pytest джобы `tests` и
порчами ровно одним выражением и идёт своей командой против Chromium образа службы.

Вынесено из `test_ci_contract.py` (предел длины тестов — 1000 строк); помощники разбора — оттуда.
Тесты читают файлы дерева и в сеть не ходят; правило возвращает нарушения словами.
"""

from __future__ import annotations

import shlex
import tomllib
from pathlib import Path
from typing import Any

import pytest
from test_ci_contract import PYPROJECT, QUALITY, load, runs

#: Метки тестов, что не идут в основном pytest джобы `tests`: настоящий Chromium службы браузера
#: идёт своим шагом против Chromium образа службы (решение ведущей 2026-12-14).
RUN_MARKS = ("chromium",)
#: Выражение меток основного pytest джобы `tests` — ровно оно: метку не снимут молча и не потеряют.
TESTS_MARKEXPR = "not chromium"
#: Разделители команд оболочки — отдельные слова разбора `shlex` с `punctuation_chars`.
SEPARATORS = frozenset({"&&", "||", ";", "|", "&"})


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


def deselect_problems(workflow: dict[Any, Any]) -> list[str]:
    """Джоба `tests`: основной pytest снимает метки ровно одним выражением `TESTS_MARKEXPR`;
    другая команда pytest джобы — только ровно одной меткой из `RUN_MARKS`."""
    found = workflow_pytest(workflow, "tests")
    if not found:
        return ["метки: у джобы tests нет команды pytest"]
    allowed = [[TESTS_MARKEXPR], *([mark] for mark in RUN_MARKS)]
    problems = [
        f"метки: {place} — у pytest выражения {exprs!r}, ждём [{TESTS_MARKEXPR!r}]"
        for place, args in found
        if (exprs := mark_expressions(args)) not in allowed
    ]
    if not any(mark_expressions(args) == [TESTS_MARKEXPR] for _, args in found):
        problems.append(f"метки: у джобы tests нет pytest с -m {TESTS_MARKEXPR!r}")
    return problems


def run_marks_problems(workflow: dict[Any, Any]) -> list[str]:
    """Снятое основным pytest где-то идёт: для каждой метки `RUN_MARKS` есть команда pytest,
    чьё действующее выражение ровно эта метка."""
    marked = {
        exprs[-1] for _, args in workflow_pytest(workflow) if (exprs := mark_expressions(args))
    }
    return [f"метки: нет команды pytest с -m {mark}" for mark in RUN_MARKS if mark not in marked]


def test_the_tests_job_deselects_the_chromium_mark() -> None:
    """Основной pytest джобы `tests` снимает метку `chromium` явно — ровно `-m "not chromium"`:
    без выражения или с другим метку снимут молча или потеряют."""
    assert deselect_problems(load(QUALITY)) == []


def test_the_chromium_mark_runs_in_its_own_step() -> None:
    """Pytest с `-m chromium` есть — против Chromium образа службы: снятое основным pytest где-то
    идёт."""
    assert run_marks_problems(load(QUALITY)) == []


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


@pytest.mark.parametrize(("case", "over", "named"), MARK_COPIES, ids=[c[0] for c in MARK_COPIES])
def test_marks_copies_are_red_and_named(case: str, over: dict[str, str], named: str) -> None:
    """Копии: без выражения, с другим или перебитым, вторая команда без него, только шаг меткой,
    нет pytest у `tests`; нет команды с меткой — красный, названы правило и место."""
    workflow = marked_workflow(**over)
    found = "\n".join([*deselect_problems(workflow), *run_marks_problems(workflow)])
    assert named in found, case


def test_mutation_runs_deselect_the_chromium_mark() -> None:
    """Порчи судит тот же набор, что джоба `tests`: mutmut добавляет к каждому своему pytest ровно
    `-m "not chromium"` — без него сбор статистики упал бы на тестах с Chromium без Playwright."""
    mutmut = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["mutmut"]
    assert mark_expressions(list(mutmut.get("pytest_add_cli_args", []))) == [TESTS_MARKEXPR]
