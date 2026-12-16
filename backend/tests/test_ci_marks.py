"""Контракт CI меток pytest (Ч4.7а1, Ч4.7а2): метки `chromium` и `stand` сняты долями набора
`tests-shard`, полным списком их суммы `tests` и порчами ровно одним выражением; `chromium` идёт
своей командой против Chromium образа службы, `stand` — в джобе `stack` против поднятого стека;
pytest без conftest грузит плагин итога A106 сам — пропуск и там красит прогон.

Вынесено из `test_ci_contract.py` (предел длины тестов — 1000 строк); помощники разбора — оттуда.
Тесты читают файлы дерева и в сеть не ходят; правило возвращает нарушения словами.
"""

from __future__ import annotations

import ast
import json
import shlex
import tomllib
from pathlib import Path
from typing import Any

import pytest
from test_ci_contract import PYPROJECT, QUALITY, ROOT, load, runs

#: Метки тестов, что не идут ни в долях набора, ни в полном списке суммы: настоящий Chromium службы
#: браузера идёт своим шагом против Chromium образа службы (решение ведущей 2026-12-14); стенд
#: «служба без сети» — против стека, поднятого джобой `stack` (К7).
RUN_MARKS = ("chromium", "stand")
#: Джоба, где метка обязана идти: стенду нужен стек, а он есть только в `stack`. Метки вне списка
#: идут в любой джобе.
MARK_JOBS = {"stand": "stack"}
#: Выражение меток доли набора и полного списка суммы — ровно оно: метку не снимут молча и не
#: потеряют.
TESTS_MARKEXPR = "not chromium and not stand"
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


def worn_files(mark: str, tests: Path = ROOT / "backend" / "tests") -> set[str]:
    """Файлы с меткой — путём от `backend/`: `mark.<метка>` в коде файла — декоратор, `pytestmark`
    или `marks=`; строки и комментарии не в счёт."""
    found = set()
    for path in tests.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        names = (
            (getattr(node.value, "attr", getattr(node.value, "id", "")), node.attr)
            for node in (ast.walk(ast.parse(text)) if mark in text else ())
            if isinstance(node, ast.Attribute)
        )
        if ("mark", mark) in names:
            found.add(f"tests/{path.relative_to(tests).as_posix()}")
    return found


def mark_files_problems(workflow: dict[Any, Any], mark: str, worn: set[str]) -> list[str]:
    """Файлы с меткой — ровно файлы команд pytest с этой меткой: набор метку снимает, и тест в
    файле вне команды не шёл бы нигде и молча. Файл с `::` или без пути — не файл целиком."""
    sent = {
        word
        for _, args in workflow_pytest(workflow)
        if mark_expressions(args)[-1:] == [mark]
        for word in args
        if ".py" in word
    }
    if sent == worn:
        return []
    return [f"метки: файлы с меткой {mark} — {sorted(worn)}, команда берёт {sorted(sent)}"]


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
    чьё действующее выражение ровно эта метка, — в джобе `MARK_JOBS`, если она названа."""
    problems = []
    for mark in RUN_MARKS:
        job = MARK_JOBS.get(mark, "")
        marked = {
            exprs[-1]
            for _, args in workflow_pytest(workflow, job)
            if (exprs := mark_expressions(args))
        }
        if mark not in marked:
            where = f"у джобы {job} " if job else ""
            problems.append(f"метки: {where}нет команды pytest с -m {mark}")
    return problems


@pytest.mark.parametrize("job", ["tests-shard", "tests"])
def test_the_suite_jobs_deselect_the_chromium_and_stand_marks(job: str) -> None:
    """A1918: доля набора и полный список суммы снимают метки `chromium` и `stand` явно — ровно
    `-m "not chromium and not stand"`: без выражения или с другим метку снимут молча или
    потеряют."""
    assert deselect_problems(load(QUALITY), job) == []


def test_the_chromium_and_stand_marks_run_in_their_steps() -> None:
    """Pytest с `-m chromium` есть — против Chromium образа службы, pytest с `-m stand` — в джобе
    `stack` против поднятого стека: снятое основным pytest где-то идёт."""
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


def test_the_run_marks_are_registered() -> None:
    """Метки `chromium` и `stand` зарегистрированы в `markers` pyproject с описанием: под
    `--strict-markers` метка без регистрации роняет сбор."""
    ini = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]
    assert "--strict-markers" in ini["addopts"].split()
    lines = [str(line).partition(":") for line in ini.get("markers", [])]
    marks = {name.strip(): about.strip() for name, _, about in lines}
    assert {mark: bool(marks.get(mark)) for mark in RUN_MARKS} == dict.fromkeys(RUN_MARKS, True)


#: Шаги копий меток: годный `tests`, шаг Chromium и шаг стенда — формы, что правило обязано
#: понимать.
SOUND_TESTS = 'uv run --no-sync pytest -m "not chromium and not stand" --cov\ngit rev-parse HEAD'
SOUND_CHROMIUM = (
    "docker run --rm browser-test python -m pytest \\\n"
    "  --markexpr=chromium tests/test_render_service.py  # Chromium"
)
SOUND_STAND = "cd backend && uv run --no-sync pytest -m stand tests/test_stack_browser_stand.py"


def marked_workflow(
    tests: str = SOUND_TESTS, chromium: str = SOUND_CHROMIUM, stand: str = SOUND_STAND
) -> dict[str, Any]:
    """Малый workflow копий: шаги джобы `tests` — основной pytest и шаг Chromium; шаг джобы
    `stack` — стенд."""
    return {
        "jobs": {
            "tests": {"steps": [{"run": tests}, {"run": chromium}]},
            "stack": {"steps": [{"run": stand}]},
        }
    }


def test_marks_sound_forms_have_no_problems() -> None:
    """Годные формы — без нарушений: выражение в кавычках и через `--markexpr=`, продолжение
    строки, `cd … &&` перед командой, шаг Chromium в другой джобе."""
    elsewhere = marked_workflow(chromium="")
    elsewhere["jobs"]["stack"]["steps"].append({"run": "cd backend && .venv/bin/pytest -mchromium"})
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
        {"tests": f"{SOUND_TESTS} && pytest -m 'not chromium and not stand' -m 'not chromium'"},
        "выражения ['not chromium and not stand', 'not chromium']",
    ),
    (
        "tests-second-command",
        {"tests": f"{SOUND_TESTS}\nuv run --no-sync pytest tests/test_x.py"},
        "выражения []",
    ),
    (
        "tests-only-chromium",
        {"tests": "uv run --no-sync pytest -m chromium"},
        "нет pytest с -m 'not chromium and not stand'",
    ),
    (
        "tests-only-chromium-deselected",
        {"tests": 'uv run --no-sync pytest -m "not chromium" --cov'},
        "выражения ['not chromium']",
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
    ("no-stand-step", {"stand": ""}, "у джобы stack нет команды pytest с -m stand"),
    (
        "stand-in-tests-job",
        {"stand": "", "chromium": f"{SOUND_CHROMIUM}\nuv run --no-sync pytest -m stand"},
        "у джобы stack нет команды pytest с -m stand",
    ),
    (
        "stand-overridden",
        {"stand": "uv run --no-sync pytest -m stand -m 'not stand'"},
        "у джобы stack нет команды pytest с -m stand",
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


@pytest.mark.parametrize("mark", RUN_MARKS)
def test_the_marked_files_are_the_files_of_their_step(mark: str) -> None:
    """Файлы с меткой, снятой набором, — ровно файлы команды её шага: новый файл с меткой без
    правки шага — красный, а не тест, которого нет ни в одном прогоне."""
    worn = worn_files(mark)
    assert worn != set()
    assert mark_files_problems(load(QUALITY), mark, worn) == []


@pytest.mark.parametrize(
    "form",
    [
        "@pytest.mark.{mark}\ndef test_x(): ...",
        "pytestmark = pytest.mark.{mark}",
        "pytestmark = [mark.slow, mark.{mark}]",
        "CASES = [pytest.param(1, marks=pytest.mark.{mark})]",
    ],
    ids=["декоратор", "pytestmark", "список", "marks"],
)
@pytest.mark.parametrize("mark", RUN_MARKS)
def test_a_marked_file_outside_the_step_is_red_and_named(
    tmp_path: Path, mark: str, form: str
) -> None:
    """Копия: пробный файл с меткой в любой её форме, шаг о нём не знает — красный, файл назван;
    метка в строке и в комментарии — не метка."""
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "test_probe.py").write_text(form.format(mark=mark), encoding="utf-8")
    words = f'SAMPLE = "@pytest.mark.{mark}"  # pytest.mark.{mark}\n'
    (tmp_path / "test_words.py").write_text(words, encoding="utf-8")
    assert worn_files(mark, tmp_path) == {"tests/deep/test_probe.py"}
    worn = worn_files(mark) | worn_files(mark, tmp_path)
    [problem] = mark_files_problems(load(QUALITY), mark, worn)
    assert "tests/deep/test_probe.py" in problem


@pytest.mark.parametrize(
    "files",
    ["", "tests", "tests/test_a.py::test_one", "tests/test_a.py tests/test_b.py"],
    ids=["без-файлов", "каталог", "один-тест", "лишний-файл"],
)
def test_a_step_with_other_files_is_red_and_named(files: str) -> None:
    """Копия: команда шага без файла, с каталогом, одним тестом или лишним файлом — красный; ровно
    файл с меткой — без нарушений."""
    sound = marked_workflow(chromium="python -m pytest -m chromium tests/test_a.py")
    assert mark_files_problems(sound, "chromium", {"tests/test_a.py"}) == []
    other = marked_workflow(chromium=f"python -m pytest -m chromium {files}")
    [problem] = mark_files_problems(other, "chromium", {"tests/test_a.py"})
    assert problem.startswith("метки: файлы с меткой chromium — ['tests/test_a.py'], команда берёт")


@pytest.mark.parametrize(("case", "over", "named"), MARK_COPIES, ids=[c[0] for c in MARK_COPIES])
def test_marks_copies_are_red_and_named(case: str, over: dict[str, str], named: str) -> None:
    """Копии: без выражения, с другим или перебитым, вторая команда без него, только шаг меткой,
    снята одна метка из двух, нет pytest у `tests`; нет команды с меткой, стенд не в `stack` —
    красный, названы правило и место."""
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


def test_mutation_runs_deselect_the_chromium_and_stand_marks() -> None:
    """Порчи судит тот же набор, что джоба `tests`: mutmut добавляет к каждому своему pytest ровно
    `-m "not chromium and not stand"` — без него сбор статистики упал бы на тестах с Chromium без
    Playwright и на стенде без поднятого стека."""
    mutmut = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["mutmut"]
    assert mark_expressions(list(mutmut.get("pytest_add_cli_args", []))) == [TESTS_MARKEXPR]
