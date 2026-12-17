"""A1800–A1809: самопроверка Python по одной порче — прогонщик `scripts/mutation_recheck.py`.

Дерево `mutants/` подставное: порчи — ветки функции по `MUTANT_UNDER_TEST`, как трамплин mutmut,
статистика — `mutmut-stats.json` теста, тесты пишут журнал прогона. `py_recheck` гейта — с
подставными mutmut и прогонщиком. Базы нет: правило копий A281 судит настоящий `mutation_db.py`
под подставным conftest, у которого подменён только ввод-вывод базы.
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import envguard
import pytest

RUNNER = envguard.ROOT / "scripts" / "mutation_recheck.py"
LINT = envguard.ROOT / "scripts" / "lint"
HERE = Path(__file__).resolve().parent
FN = "pkg.calc.x_add"
KILLED, ALIVE, LOOP = (f"{FN}__mutmut_{n}" for n in (1, 2, 3))
T = "tests/test_calc.py::"

CALC = """import os
import time


def x_add(a):
    mode = os.environ.get("MUTANT_UNDER_TEST", "")
    if mode == "fail":
        raise RuntimeError("mutmut: fail")
    if mode == "pkg.calc.x_add__mutmut_1":
        return a + 2
    if mode == "pkg.calc.x_add__mutmut_3":
        while True:
            time.sleep(0.05)
    return a + 1
"""

TESTS = """import os
import resource
import threading
import time
from pathlib import Path

import pytest

from pkg.calc import x_add

FLAG = []
if os.environ.get("SPAWN_THREAD"):
    threading.Thread(target=time.sleep, args=(30,), name="проба-поток", daemon=True).start()


def log(name):
    with open(os.environ["RUN_LOG"], "a", encoding="utf-8") as out:
        out.write(name + "\\t" + os.environ.get("MUTANT_UNDER_TEST", "-") + "\\n")


@pytest.fixture
def one():
    assert x_add(0) == 1
    return 1


def test_add():
    log("test_add")
    assert x_add(1) == 2


def test_slow():
    log("test_slow")
    assert x_add(2) == 3


def test_swallow():
    log("test_swallow")
    try:
        x_add(1)
    except Exception:
        pass


def test_broken():
    log("test_broken")
    x_add(1)
    raise AssertionError("падает и без порчи")


def test_set():
    log("test_set")
    x_add(1)
    FLAG.append(1)


def test_needs_clean():
    log("test_needs_clean")
    x_add(1)
    assert not FLAG, "сосед оставил состояние"


def test_fixture(one):
    log("test_fixture")
    assert one == 1


def test_limit():
    log("test_limit")
    Path(os.environ["LIMIT_LOG"]).write_text(str(resource.getrlimit(resource.RLIMIT_CPU)[0]))
    assert x_add(1) == 2
"""

#: Подставной conftest базы: настоящий `mutation_db.py` (правило A281 — кто строит шаблон, копия на
#: сессию, уборка в главном процессе), `dbtools` — заглушка, ввод-вывод базы — журнал событий.
CONFTEST_DB = """import hashlib
import json
import os
import sys
import types
from pathlib import Path

LOG = Path(os.environ["DB_LOG"])
RUN = Path(os.environ["DB_RUN"])
stub = types.ModuleType("dbtools")
stub.PREFIX = "audit_test_"
stub.ROOT = stub.BACKEND = RUN
stub.ACTIVE = []
stub.named = lambda key: "audit_test_" + hashlib.sha256(key.encode()).hexdigest()[:10]
sys.modules["dbtools"] = stub
sys.path.insert(0, os.environ["DB_TESTS"])
import mutation_db  # noqa: E402


def note(*event):
    with LOG.open("a", encoding="utf-8") as out:
        out.write(json.dumps([os.getpid(), *event]) + "\\n")


async def build_template(root=RUN):
    note("build", mutation_db.phase())


async def clone(root=RUN, pid=None):
    note("clone", mutation_db.phase())
    if os.environ["DB_BROKEN"] and mutation_db.phase() == os.environ["DB_BROKEN"]:
        raise RuntimeError("проба: копия не создана")
    return "audit_test_copy"


async def drop(name, root=RUN, pid=None):
    note("drop", mutation_db.phase())


async def sweep(root=RUN):
    note("sweep")
    return []


async def remains(root=RUN):
    return 0, False


mutation_db.build_template, mutation_db.clone, mutation_db.drop = build_template, clone, drop
mutation_db.sweep, mutation_db.remains = sweep, remains


def pytest_sessionstart(session):
    mutation_db.session_start(run_dir=RUN)


def pytest_unconfigure(config):
    mutation_db.session_end(run_dir=RUN)
"""


def tree(where: Path, stats: dict[str, list[tuple[str, float]]], mutmut: str = "") -> Path:
    """Каталог прогона mutmut: `pyproject.toml` с `[tool.mutmut]` и `mutants/` с порчами, тестами
    и статистикой; тесты функции — имена тестов и их длительности."""
    package = where / "mutants" / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "calc.py").write_text(CALC, encoding="utf-8")
    tests = where / "mutants" / "tests"
    tests.mkdir()
    (tests / "test_calc.py").write_text(TESTS, encoding="utf-8")
    data = {
        "tests_by_mangled_function_name": {
            key: [T + name for name, _ in found] for key, found in stats.items()
        },
        "duration_by_test": {T + name: s for found in stats.values() for name, s in found},
        "stats_time": 1.0,
    }
    (where / "mutants" / "mutmut-stats.json").write_text(json.dumps(data), encoding="utf-8")
    config = f'[tool.mutmut]\nsource_paths = ["src"]\n{mutmut}'
    (where / "pyproject.toml").write_text(config, encoding="utf-8")
    return where


def recheck(
    where: Path, *names: str, **env: str
) -> tuple[int, list[tuple[str, str]], list[tuple[str, str]], str]:
    """Прогонщик из каталога прогона: код, исходы «статус, имя», журнал тестов «тест, порча»."""
    seen, log = where / "seen.tsv", where / "run.log"
    environ = {key: value for key, value in os.environ.items() if key != "MUTANT_UNDER_TEST"}
    environ |= {"RUN_LOG": str(log), "PYTHONDONTWRITEBYTECODE": "1", **env}
    done = subprocess.run(
        [sys.executable, str(RUNNER), str(seen), *names],
        cwd=where,
        env=environ,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    pairs = [line.split("\t", 1) for line in read(seen).splitlines()]
    runs = [line.split("\t", 1) for line in read(log).splitlines()]
    out = done.stdout + done.stderr
    return done.returncode, [(a, b) for a, b in pairs], [(a, b) for a, b in runs], out


def with_tests(where: Path, body: str) -> Path:
    """Дерево со своим файлом тестов вместо общего: в шапке — порченая функция и метка `ONCE`."""
    head = "import gc\nimport os\nimport socket\nimport time\nfrom pathlib import Path\n\n"
    head += "import pytest\n\nimport pkg\nfrom pkg.calc import x_add\n\nFLAG = []\n"
    head += 'ONCE = Path(os.environ["RUN_LOG"] + ".once")\n'
    (where / "mutants" / "tests" / "test_calc.py").write_text(head + body, encoding="utf-8")
    return where


def named(where: Path, mutant: str, test: str) -> Path:
    """Прогон доли (`mutation_run`) назвал тест, убивший порчу."""
    said = where / "mutants" / "killers" / hashlib.sha256(mutant.encode()).hexdigest()
    said.parent.mkdir()
    said.write_text(T + test, encoding="utf-8")
    return where


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def test_a1800_killed_mutant_with_a_clean_guard_is_killed(tmp_path: Path) -> None:
    """A1800: порча роняет тест, тот же тест без порчи проходит, повтор порчи роняет его снова —
    `killed`, код 0."""
    code, seen, runs, out = recheck(tree(tmp_path, {FN: [("test_add", 0.01)]}), KILLED)
    assert (code, seen) == (0, [("killed", KILLED)]), out
    assert runs[-3:] == [("test_add", KILLED), ("test_add", ""), ("test_add", KILLED)], out


def test_a1801_living_mutant_is_survived(tmp_path: Path) -> None:
    """A1801: под порчей тесты проходят — `survived`, суд скажет «ПРИБОР ВРЁТ»."""
    code, seen, _, out = recheck(tree(tmp_path, {FN: [("test_add", 0.01)]}), ALIVE)
    assert (code, seen) == (0, [("survived", ALIVE)]), out


def test_a1802_failed_clean_guard_is_not_a_kill(tmp_path: Path) -> None:
    """A1802: убивший тест падает и без порчи — статус стража, не `killed`."""
    code, seen, _, out = recheck(tree(tmp_path, {FN: [("test_broken", 0.01)]}), KILLED)
    assert code == 0, out
    assert [(status.startswith("страж чистоты"), name) for status, name in seen] == [
        (True, KILLED)
    ], out


@pytest.mark.parametrize("listed", [False, True], ids=["no-key", "empty-list"])
def test_a1803_function_without_tests_in_stats(tmp_path: Path, listed: bool) -> None:
    """A1803: функции порчи нет в статистике или её список пуст — свой статус, прочие порчи идут."""
    stats = {FN: [("test_add", 0.01)]} | ({"pkg.calc.x_gone": []} if listed else {})
    gone = "pkg.calc.x_gone__mutmut_1"
    code, seen, _, out = recheck(tree(tmp_path, stats), KILLED, gone)
    assert (code, seen) == (0, [("killed", KILLED), ("тестов нет в статистике", gone)]), out


def test_a1804_link_guard_that_passes_proves_nothing(tmp_path: Path) -> None:
    """A1804: при `fail` тест глотает исключение и проходит — код ≠ 0, порчи не гоняются."""
    code, seen, runs, out = recheck(tree(tmp_path, {FN: [("test_swallow", 0.01)]}), KILLED)
    assert (code != 0, seen, [mutant for _, mutant in runs]) == (True, [], ["fail"]), out
    assert ("страж связи" in out, "не доказала ничего" in out) == (True, True), out


@pytest.mark.parametrize("names", [(), ("pkg.calc.x_gone__mutmut_1",)], ids=["empty", "no-tests"])
def test_a1805_empty_choice_proves_nothing(tmp_path: Path, names: tuple[str, ...]) -> None:
    """A1805: выборка пуста или ни у одной порчи нет тестов — код ≠ 0, тесты не гоняются."""
    code, _, runs, out = recheck(tree(tmp_path, {FN: [("test_add", 0.01)]}), *names)
    assert (code != 0, runs, "не доказала ничего" in out) == (True, [], True), out


def test_a1806_looping_mutant_meets_the_wall_limit(tmp_path: Path) -> None:
    """A1806: порча зацикливает тест сном — предел CPU не сработает, срок стены `(Σ + c) × m` = 1 с
    снимает ребёнка, статус `timeout`."""
    where = tree(tmp_path, {FN: [("test_add", 0.0)]}, "timeout_multiplier = 1.0\n")
    code, seen, _, out = recheck(where, LOOP)
    assert (code, seen) == (0, [("timeout", LOOP)]), out


def test_a1806_hanging_mutant_is_killed_by_the_watch_of_its_test(tmp_path: Path) -> None:
    """A1806: сторож `hang_guard.mutant_hang` берёт срок по замеру теста из той же статистики —
    зависшая порча кончает процесс раньше срока порчи, самопроверка говорит `killed`."""
    where = tree(tmp_path, {FN: [("test_add", 0.01)]})
    conftest = "import hang_guard\nfrom hang_guard import mutant_hang\n\nhang_guard.WATCH = 0.5\n"
    (where / "mutants" / "tests" / "conftest.py").write_text(conftest, encoding="utf-8")
    code, seen, _, out = recheck(where, LOOP, PYTHONPATH=str(HERE))
    assert (code, seen) == (0, [("killed", LOOP)]), out


def test_a1806_child_runs_under_the_cpu_limit_of_mutmut(tmp_path: Path) -> None:
    """A1806: у ребёнка предел CPU — `ceil((Σ + c) × m × 2)` с по умолчаниям mutmut (15 и 1)."""
    limit = tmp_path / "limit.txt"
    where = tree(tmp_path, {FN: [("test_limit", 0.01)]})
    code, seen, _, out = recheck(where, KILLED, LIMIT_LOG=str(limit))
    assert (code, seen) == (0, [("killed", KILLED)]), out
    assert 31 <= int(read(limit)) <= 33, read(limit)


def test_a1807_fast_tests_first_and_the_guard_reruns_the_same_order(tmp_path: Path) -> None:
    """A1807: тесты функции — быстрые первыми; `-x` останавливает на первом упавшем; страж чистоты
    и повтор порчи гонят тот же порядок до него."""
    stats = {FN: [("test_slow", 0.5), ("test_add", 0.01)]}
    code, seen, runs, out = recheck(tree(tmp_path, stats), KILLED)
    assert (code, seen) == (0, [("killed", KILLED)]), out
    assert runs[1:] == [("test_add", KILLED), ("test_add", ""), ("test_add", KILLED)], out


def test_a1807_failure_in_fixture_setup_is_judged_by_the_guard(tmp_path: Path) -> None:
    """A1807: порча роняет фикстуру в setup — тот же тест без порчи проходит, `killed`."""
    code, seen, _, out = recheck(tree(tmp_path, {FN: [("test_fixture", 0.01)]}), KILLED)
    assert (code, seen) == (0, [("killed", KILLED)]), out


def test_a1807_failure_left_by_a_neighbour_is_not_a_kill(tmp_path: Path) -> None:
    """A1807, L151: тест падает только после соседа — страж в том же порядке падает тоже."""
    stats = {FN: [("test_set", 0.01), ("test_needs_clean", 0.02)]}
    code, seen, _, out = recheck(tree(tmp_path, stats), ALIVE)
    assert code == 0, out
    assert [(status.startswith("страж чистоты"), name) for status, name in seen] == [
        (True, ALIVE)
    ], out


EXITS = """

def test_before():
    x_add(1)


def test_x():
    {body}


def test_after():
    x_add(1)
"""
#: Сторож `hang_dump` тестов воркера: срок вышел — стеки и `_exit(1)` из потока, мимо pytest.
HANGS = "import faulthandler; faulthandler.dump_traceback_later(0.3, exit=True); "
HANGS += "[time.sleep(0.05) for _ in range(100) if x_add(1) != 2]; "
HANGS += "faulthandler.cancel_dump_traceback_later()"
ORDER = [("test_before", 0.01), ("test_x", 0.02), ("test_after", 0.03)]


@pytest.mark.parametrize("body", ["x_add(1) == 2 or os._exit(1)", HANGS], ids=["exit", "hang"])
def test_process_exit_inside_a_test_is_its_failure(tmp_path: Path, body: str) -> None:
    """К3: процесс ребёнка кончился кодом 1 посреди теста — упал начатый и не конченный;
    страж чистоты и повтор — те же тесты до него: `killed`."""
    where = with_tests(tree(tmp_path, {FN: ORDER}), EXITS.format(body=body))
    code, seen, _, out = recheck(where, KILLED)
    assert (code, seen) == (0, [("killed", KILLED)]), out


@pytest.mark.parametrize(
    ("body", "said"),
    [
        ("x_add(1); os.environ['MUTANT_UNDER_TEST'] == 'fail' or os._exit(1)", "страж чистоты"),
        ("x_add(1); ONCE.exists() or (ONCE.write_text('1'), os._exit(1))", "повтор порчи"),
    ],
    ids=["without-the-mutant-too", "once"],
)
def test_process_exit_is_judged_like_a_failure(tmp_path: Path, body: str, said: str) -> None:
    """К4: процесс кончается и без порчи или один раз — не `killed`, как у упавшего теста."""
    where = with_tests(tree(tmp_path, {FN: ORDER}), EXITS.format(body=body))
    code, seen, _, out = recheck(where, ALIVE)
    assert (code, [status.startswith(said) for status, _ in seen]) == (0, [True]), (seen, out)
    assert f"{T}test_x" in seen[0][0], seen


EXIT_AT_THE_END = """import os


def pytest_unconfigure():
    if "__mutmut_" in os.environ.get("MUTANT_UNDER_TEST", ""):
        os._exit(1)
"""


def test_code_1_after_the_last_test_is_not_a_kill(tmp_path: Path) -> None:
    """К3, L308: все тесты кончились, код 1 дала уборка сессии — упавшего теста нет: не `killed`."""
    where = tree(tmp_path, {FN: [("test_add", 0.01)]})
    (where / "mutants" / "tests" / "conftest.py").write_text(EXIT_AT_THE_END, encoding="utf-8")
    code, seen, _, out = recheck(where, ALIVE)
    assert (code, seen) == (0, [("код 1 без упавшего теста (не назван)", ALIVE)]), out


#: Тест запускает подпроцесс и висит под порчей; номер подпроцесса — в `PID_LOG`.
LEAVES_A_PROCESS = """

def test_p():
    import subprocess
    if x_add(1) == 2:
        return
    slept = subprocess.Popen(["sleep", "60"])
    Path(os.environ["PID_LOG"]).write_text(str(slept.pid))
    {after}
"""


def gone(pid: int) -> bool:
    """Процесса нет: снятого подбирает init, на это — до 5 с."""
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    os.kill(pid, signal.SIGKILL)
    return False


#: Родитель после `fork` медлит: ребёнок успевает запустить подпроцесс раньше, чем его возьмут.
SLOW_PARENT = """import os
import time

if os.environ.get("MUTANT_UNDER_TEST") == "list_all_tests":
    fork = os.fork

    def forked():
        pid = fork()
        if pid:
            time.sleep(1)
        return pid

    os.fork = forked
"""


@pytest.mark.parametrize(
    ("after", "conftest", "status"),
    [
        ("time.sleep(60)", "", "timeout"),
        ("os._exit(1)", "", "killed"),
        ("os._exit(1)", SLOW_PARENT, "killed"),
    ],
    ids=["wall", "exit", "slow-parent"],
)
def test_processes_of_a_mutant_end_with_it(
    tmp_path: Path, after: str, conftest: str, status: str
) -> None:
    """Тест под порчей запустил подпроцесс: вышел срок стены или процесс ребёнка кончился сам —
    снята вся группа, подпроцесса нет. Группу ребёнок заводит и сам: родитель мог не успеть."""
    where = tree(tmp_path, {FN: [("test_p", 0.0)]}, "timeout_multiplier = 1.0\n")
    pid = tmp_path / "pid.txt"
    with_tests(where, LEAVES_A_PROCESS.format(after=after))
    (where / "mutants" / "tests" / "conftest.py").write_text(conftest, encoding="utf-8")
    code, seen, _, out = recheck(where, KILLED, PID_LOG=str(pid))
    assert (code, seen) == (0, [(status, KILLED)]), out
    assert gone(int(read(pid)))


#: Уборка родителя — не мгновенная: второй SIGTERM приходит посреди неё.
AT_EXIT = """import atexit
import os
import time
from pathlib import Path


def sweep():
    time.sleep(0.6)
    Path(os.environ["PID_LOG"] + ".swept").write_text("убрано")


if os.environ.get("MUTANT_UNDER_TEST") == "list_all_tests":
    atexit.register(sweep)
"""


#: SIGTERM приходит сразу после `fork` порчи — до того, как родитель взял её группу под присмотр.
#: Порча до первого теста спит: иначе она упала бы сама — каталог отчёта родитель уже убрал.
AT_FORK = """

if os.environ.get("MUTANT_UNDER_TEST") == "list_all_tests":
    import signal
    fork = os.fork

    def forked():
        pid = fork()
        if pid:
            Path(os.environ["PID_LOG"]).write_text(str(pid))
            os.kill(os.getpid(), signal.SIGTERM)
        return pid

    os.fork = forked


def pytest_sessionstart(session):
    if "__mutmut_" in os.environ.get("MUTANT_UNDER_TEST", ""):
        time.sleep(30)
"""
#: SIGTERM приходит посреди сбора тестов без порчи.
AT_COLLECTION = """


def pytest_collection(session):
    if os.environ.get("MUTANT_UNDER_TEST") == "list_all_tests":
        import signal
        Path(os.environ["PID_LOG"]).write_text("0")
        os.kill(os.getpid(), signal.SIGTERM)
"""
#: Тест в сессии родителя ловит `caught`: `Exception` сигнал не ловит — тест спал бы дальше, —
#: `BaseException` ловит и глотает.
SWALLOWS = """

def test_p():
    if os.environ["MUTANT_UNDER_TEST"] != "fail":
        return
    Path(os.environ["PID_LOG"]).write_text("0")
    for _ in range(1200):
        try:
            time.sleep(0.05)
        except {caught}:
            {then}
    x_add(1)
"""


@pytest.mark.parametrize(
    ("body", "conftest", "ended"),
    [
        (LEAVES_A_PROCESS.format(after="time.sleep(60)"), AT_EXIT, 143),
        (LEAVES_A_PROCESS.format(after="time.sleep(60)"), AT_EXIT + AT_FORK, 143),
        (LEAVES_A_PROCESS.format(after="pass"), AT_EXIT + AT_COLLECTION, 143),
        (SWALLOWS.format(caught="Exception", then="pass"), AT_EXIT, 143),
        (SWALLOWS.format(caught="BaseException", then="break"), AT_EXIT, 143),
    ],
    ids=["mutant", "at-fork", "collection", "link-guard", "link-guard-swallowed"],
)
def test_sigterm_ends_the_run_and_cleans_up(
    tmp_path: Path, body: str, conftest: str, ended: int
) -> None:
    """Внешний `timeout` шлёт SIGTERM, и дважды: порча — в своей группе, и снимает её прогонщик, с
    подпроцессом теста; сессия pytest в самом родителе тоже кончается. Уборка на выход родителя
    (копии баз, A281) идёт."""
    where = with_tests(tree(tmp_path, {FN: [("test_p", 0.0)]}), body)
    (where / "mutants" / "tests" / "conftest.py").write_text(conftest, encoding="utf-8")
    pid = tmp_path / "pid.txt"
    environ = {key: value for key, value in os.environ.items() if key != "MUTANT_UNDER_TEST"}
    environ |= {"RUN_LOG": str(tmp_path / "run.log"), "PID_LOG": str(pid)}
    runner = subprocess.Popen(
        [sys.executable, "-B", str(RUNNER), str(tmp_path / "seen.tsv"), KILLED],
        cwd=where,
        env=environ,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(600):
            if read(pid):
                break
            time.sleep(0.05)
        runner.terminate()
        time.sleep(0.3)
        runner.terminate()
        code = runner.wait(timeout=20)
    finally:
        runner.kill()
    assert (code, read(Path(f"{pid}.swept"))) == (ended, "убрано")
    assert int(read(pid)) == 0 or gone(int(read(pid)))


SENDS_ITSELF_SIGTERM = """

def test_t():
    import signal
    if x_add(1) != 2:
        os.kill(os.getpid(), signal.SIGTERM)
"""


def test_child_takes_sigterm_as_a_plain_process(tmp_path: Path) -> None:
    """Обработчик и задержка SIGTERM — только у родителя: тест под порчей, что шлёт сигнал себе,
    кончает ребёнка им, как под mutmut."""
    where = with_tests(tree(tmp_path, {FN: [("test_t", 0.01)]}), SENDS_ITSELF_SIGTERM)
    code, seen, _, out = recheck(where, KILLED)
    assert (code, seen) == (0, [("код -15", KILLED)]), out


#: Фикстура модуля с `params`: pytest группирует тесты по параметру, и порядок — не порядок доводов.
REORDERED = """

@pytest.fixture(scope="module", params=[0, 1])
def wide(request):
    return request.param


def test_a(wide):
    x_add(1)
    if wide == 1:
        FLAG.append(1)


def test_b(wide):
    x_add(1)
    if wide == 0:
        assert not FLAG


def test_c(wide):
    x_add(1)
    assert wide == 1 or not FLAG
"""


def test_guard_reruns_what_pytest_ran_not_the_arguments(tmp_path: Path) -> None:
    """К4: pytest переставил тесты, и падение оставил сосед, стоявший в доводах позже, — страж гонит
    порядок, в каком тесты шли: живая порча — не `killed`."""
    order = [("test_b[1]", 0.01), ("test_c[0]", 0.02), ("test_a[1]", 0.03), ("test_b[0]", 0.04)]
    code, seen, _, out = recheck(with_tests(tree(tmp_path, {FN: order}), REORDERED), ALIVE)
    assert (code, [status.startswith("страж чистоты") for status, _ in seen]) == (0, [True]), out


SKIPPED_LATER = """

def test_s():
    if os.environ["MUTANT_UNDER_TEST"] == "fail":
        x_add(1)
    if ONCE.exists():
        pytest.skip("ресурс занят")
    ONCE.write_text("1")
    assert x_add(1) == 3
"""


def test_killer_skipped_by_the_guard_is_not_a_kill(tmp_path: Path) -> None:
    """К4: убивший тест у стража пропущен — pytest отвечает 0, но тест не прошёл: не `killed`."""
    where = with_tests(tree(tmp_path, {FN: [("test_s", 0.01)]}), SKIPPED_LATER)
    code, seen, _, out = recheck(where, ALIVE)
    assert (code, [status.startswith("страж чистоты") for status, _ in seen]) == (0, [True]), out


ONE_OFF = """

@pytest.fixture
def resource():
    x_add(1)
    if not ONCE.exists():
        ONCE.write_text("1")
        raise ConnectionError("разовый сбой фикстуры")


def test_f(resource):
    assert x_add(1) == 2
"""


def test_one_off_failure_is_not_a_kill(tmp_path: Path) -> None:
    """К4: фикстура упала один раз, страж прошёл, повтор порчи тоже — не `killed`."""
    where = with_tests(tree(tmp_path, {FN: [("test_f", 0.01)]}), ONE_OFF)
    code, seen, _, out = recheck(where, ALIVE)
    assert (code, [status.startswith("повтор порчи") for status, _ in seen]) == (0, [True]), out


NEIGHBOUR = """

def test_a():
    x_add(1)
    FLAG.append(1)


def test_b():
    x_add(1)
    assert not FLAG
"""
#: Плагин, который переставляет тесты по прошлому прогону, как `--ff`: у стража порядок обратный.
REVERSED_GUARD = """import os


def pytest_collection_modifyitems(items):
    if not os.environ.get("MUTANT_UNDER_TEST"):
        items.reverse()
"""


def test_guard_in_another_order_is_not_a_kill(tmp_path: Path) -> None:
    """К4: у стража тесты пошли в другом порядке — упавший без соседа прошёл, но это не довод: живая
    порча — не `killed`."""
    where = with_tests(tree(tmp_path, {FN: [("test_a", 0.01), ("test_b", 0.02)]}), NEIGHBOUR)
    (where / "mutants" / "tests" / "conftest.py").write_text(REVERSED_GUARD, encoding="utf-8")
    code, seen, _, out = recheck(where, ALIVE)
    said = "страж чистоты: порядок тестов без порчи другой"
    assert (code, seen) == (0, [(said, ALIVE)]), out


def test_the_named_killer_alone_proves_the_kill(tmp_path: Path) -> None:
    """Прогон доли назвал убивший тест: под порчей, без неё и снова под порчей идёт он один —
    быстрые тесты, что стоят в списке перед ним, не гоняются."""
    where = tree(tmp_path, {FN: [("test_add", 0.01), ("test_slow", 0.5)]})
    code, seen, runs, out = recheck(named(where, KILLED, "test_slow"), KILLED)
    assert (code, seen) == (0, [("killed", KILLED)]), out
    assert runs[1:] == [("test_slow", KILLED), ("test_slow", ""), ("test_slow", KILLED)], out


STRANGER = """

def test_own():
    x_add(1)


def test_other():
    assert x_add(1) == 2
"""
PAIR = [("test_a", 0.01), ("test_b", 0.02)]


@pytest.mark.parametrize(
    ("body", "order", "mutant", "killer", "said"),
    [
        (NEIGHBOUR, PAIR, ALIVE, "test_b", "страж чистоты: без порчи"),
        (ONE_OFF, [("test_f", 0.01)], ALIVE, "test_f", "survived"),
        (STRANGER, [("test_own", 0.01)], KILLED, "test_other", "survived"),
    ],
    ids=["neighbour", "once", "not-its-test"],
)
def test_a_named_killer_that_proves_nothing_leaves_the_whole_list(
    tmp_path: Path, body: str, order: list[tuple[str, float]], mutant: str, killer: str, said: str
) -> None:
    """Названный тест один не падает, упал разово или порче не принадлежит — судит полный список:
    не `killed`."""
    where = named(with_tests(tree(tmp_path, {FN: order}), body), mutant, killer)
    code, seen, _, out = recheck(where, mutant)
    assert (code, [status.startswith(said) for status, _ in seen]) == (0, [True]), (seen, out)


JOINT = """import sys

sys.path.insert(0, sys.argv[1])
from mutation_recheck import KILLERS, killer_of
from mutation_run import Naming, Started

KILLERS.mkdir(parents=True)
node = "tests/test_calc.py::test_add[\\r\\n]"
Started(Naming(KILLERS.absolute()).file_of("порча")).pytest_runtest_logstart(node)
print(killer_of(KILLERS, "порча") == node, killer_of(KILLERS, "другая") == "")
"""


def test_the_share_run_writes_the_name_where_the_recheck_reads_it(tmp_path: Path) -> None:
    """Стык: имя убившего теста пишет прогон доли, читает самопроверка — тот же файл и те же знаки.
    Разойдутся — короткий путь молча пропал бы, и вернулась бы «не уложилась»."""
    (tmp_path / "pyproject.toml").write_text('[tool.mutmut]\nsource_paths = ["src"]\n')
    done = subprocess.run(
        [sys.executable, "-B", "-c", JOINT, str(RUNNER.parent)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.stdout.split() == ["True", "True"], done.stderr


def test_a_named_killer_that_fails_without_the_mutant_is_not_a_kill(tmp_path: Path) -> None:
    """Названный тест падает и без порчи — короткий довод не засчитан, страж чистоты полного списка
    говорит то же."""
    where = named(tree(tmp_path, {FN: [("test_broken", 0.01)]}), KILLED, "test_broken")
    code, seen, _, out = recheck(where, KILLED)
    assert (code, [status.startswith("страж чистоты") for status, _ in seen]) == (0, [True]), out


FLAKY_PAIR = """

def test_a():
    x_add(1)
    with ONCE.open("a") as runs:
        runs.write("a")
    assert len(ONCE.read_text()) != 3


def test_b():
    x_add(1)
    assert len(ONCE.read_text()) != 1
"""


def test_repeat_that_fails_another_test_is_not_a_kill(tmp_path: Path) -> None:
    """К4: в первом прогоне упал один тест, страж прошёл, в повторе упал другой — сбои разовые,
    живая порча — не `killed`."""
    where = with_tests(tree(tmp_path, {FN: [("test_a", 0.01), ("test_b", 0.02)]}), FLAKY_PAIR)
    code, seen, _, out = recheck(where, ALIVE)
    assert (code, seen) == (0, [(f"повтор порчи: упал другой тест — {T}test_a", ALIVE)]), out


SLOW_FIXTURE = """

@pytest.fixture
def base():
    time.sleep(1.5)


def test_quick(base):
    assert x_add(1) == 2


def test_long():
    x_add(1)
"""


def test_all_three_runs_have_the_time_of_the_whole_mutant(tmp_path: Path) -> None:
    """К7: mutmut пишет тесту только время тела, без фикстур. У убившего записан ноль, а идёт он
    дольше срока по своему списку (1 с) и меньше срока по всем тестам порчи (6 с) — `killed`."""
    stats: dict[str, list[tuple[str, float]]] = {FN: [("test_quick", 0.0), ("test_long", 5.0)]}
    where = with_tests(tree(tmp_path, stats, "timeout_multiplier = 1.0\n"), SLOW_FIXTURE)
    code, seen, _, out = recheck(where, KILLED)
    assert (code, seen) == (0, [("killed", KILLED)]), out


PARENT_GARBAGE = """

def test_g():
    if os.environ["MUTANT_UNDER_TEST"] == "fail":
        box = [socket.socket()]
        box.append(box)
        pkg.KEEP = box
        x_add(1)
    pkg.__dict__.pop("KEEP", None)
    gc.collect()
    assert x_add(1) == 2
"""


def test_parent_garbage_is_not_collected_by_the_child(tmp_path: Path) -> None:
    """К2: родитель замораживает кучу до порч, как `ForkRunner.startup` mutmut: его брошенный сокет
    под `filterwarnings = error` тест ребёнка не роняет, живая порча — `survived`."""
    where = with_tests(tree(tmp_path, {FN: [("test_g", 0.01)]}), PARENT_GARBAGE)
    config = '[tool.pytest.ini_options]\nasyncio_default_fixture_loop_scope = "function"\n'
    config += 'filterwarnings = ["error"]\n'
    (where / "mutants" / "pyproject.toml").write_text(config, encoding="utf-8")
    code, seen, _, out = recheck(where, ALIVE)
    assert (code, seen) == (0, [("survived", ALIVE)]), out


def test_code_run_at_import_is_loaded_without_a_mutant(tmp_path: Path) -> None:
    """К5, К6: функцию выборки зовёт импорт модуля, как `audit = AuditSettings()` конфига. Первая
    сессия родителя — сбор тестов без порчи, как у mutmut: `fail` роняет тест, а не импорт."""
    where = tree(tmp_path, {FN: [("test_add", 0.01)]})
    with (where / "mutants" / "src" / "pkg" / "calc.py").open("a", encoding="utf-8") as module:
        module.write("\n\nREADY = x_add(1)\n")
    code, seen, runs, out = recheck(where, KILLED)
    assert (code, seen) == (0, [("killed", KILLED)]), out
    assert [mutant for _, mutant in runs] == ["fail", KILLED, "", KILLED], out


def test_failed_collection_is_not_an_empty_choice(tmp_path: Path) -> None:
    """К5: файл тестов не собирается и без порчи — свой код 4 и свои слова, не «не доказала ничего»
    пустой выборки; тесты не гоняются."""
    where = tree(tmp_path, {FN: [("test_add", 0.01)]})
    (where / "mutants" / "tests" / "test_calc.py").write_text("import pkg.gone\n", encoding="utf-8")
    code, seen, runs, out = recheck(where, KILLED)
    assert (code, seen, runs) == (4, [], []), out
    said = ("сбор тестов без порчи не прошёл" in out, "не доказала ничего" in out)
    assert said == (True, False), out


def test_threads_before_fork_prove_nothing(tmp_path: Path) -> None:
    """К8: в родителе до `fork` живёт второй поток (его пустил модуль тестов при импорте) — код ≠ 0,
    порчи не гоняются, поток назван."""
    where = tree(tmp_path, {FN: [("test_add", 0.01)]})
    code, seen, runs, out = recheck(where, KILLED, SPAWN_THREAD="1")
    assert (code != 0, seen, [mutant for _, mutant in runs]) == (True, [], ["fail"]), out
    assert ("проба-поток" in out, "не доказала ничего" in out) == (True, True), out


#: Подделка mutmut для `py_recheck`: `results` — две убитые порчи, `run` — метка `RAN`.
FAKE_MUTMUT = """#!/usr/bin/env bash
case "$1" in
  results) printf '    pkg.x_f__mutmut_1: killed\\n    pkg.x_g__mutmut_1: killed\\n' ;;
  run) : > "$RAN" ;;
esac
"""
#: Подделка python venv: прогонщик — путь в `CALLED`, исходы `SEEN` в файл, метка базы, код.
FAKE_PYTHON = """#!/usr/bin/env bash
echo "$1" > "$CALLED"
printf "$SEEN" "$3" "$4" > "$2"
[[ -z "${MARK:-}" ]] || { mkdir -p "$MARK"; echo "копия базы не создана: проба" > "$MARK/$3.txt"; }
exit "${CODE:-0}"
"""


def block(start: str, part: str) -> str:
    """Кусок части гейта от строки `start` до закрывающей скобки функции."""
    text = (LINT / part).read_text(encoding="utf-8")
    begin = text.index(start)
    return text[begin : text.index("\n}\n", begin) + 3]


@pytest.mark.parametrize(
    ("seen", "code", "marked", "said"),
    [
        ("killed\\t%s\\nkilled\\t%s\\n", "0", False, "2 убитых перепрогнаны последовательно"),
        ("killed\\t%s\\nsurvived\\t%s\\n", "0", False, "ПРИБОР ВРЁТ"),
        ("killed\\t%s\\nkilled\\t%s\\n", "124", False, "не уложилась"),
        ("killed\\t%s\\nkilled\\t%s\\n", "0", True, "копия базы не создана: проба"),
    ],
    ids=["killed", "alive", "timeout", "mark"],
)
def test_a1808_py_recheck_runs_the_runner_not_mutmut_run(
    tmp_path: Path, seen: str, code: str, marked: bool, said: str
) -> None:
    """A1808: `py_recheck` гонит выборку прогонщиком, а не `mutmut run`; исходы — в суд «Суда
    самопроверки», код 124 — «не уложилась», метка базы — «не просудил» (`db_marks`)."""
    for name, body in (("mutmut", FAKE_MUTMUT), ("python", FAKE_PYTHON)):
        (tmp_path / name).write_text(body, encoding="utf-8")
        (tmp_path / name).chmod(0o755)
    runs = tmp_path / "mutants" / "db-copies"
    head = f'. "{LINT / "mutation_shard.sh"}"; yellow= reset= red=; RECHECK=10; RECHECK_SEC=120\n'
    head += f'MUTMUT="{tmp_path / "mutmut"}"; REPO_ROOT="{tmp_path}"; MUT_CWD=.\n'
    head += f'out="{tmp_path / "out"}"; killed=2; MUTATION_WORKERS=4; TIMEOUT_BIN=\n'
    head += f'db_run="{runs}"; export RAN="{tmp_path / "ran"}" CALLED="{tmp_path / "called"}"\n'
    head += f'export SEEN="{seen}" CODE={code}\n'
    head += f'export MARK="{runs / "failed"}"\n' if marked else ""
    head += 'not_judged() { echo "не просудил"; exit 7; }\n'
    script = head + block("db_marks() {", "mutation_py.sh")
    script += block("py_recheck() {", "mutation_verdict.sh") + "py_recheck\n"
    done = subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, timeout=30, check=False
    )
    out = done.stdout + done.stderr
    assert (said in out, (tmp_path / "ran").exists()) == (True, False), out
    assert read(tmp_path / "called").strip() == f"{tmp_path}/scripts/mutation_recheck.py", out


def events(log: Path) -> list[tuple[int, str, str]]:
    rows = [json.loads(line) for line in read(log).splitlines()]
    return [(row[0], row[1], row[2] if len(row) > 2 else "") for row in rows]


@pytest.mark.parametrize("broken", ["", KILLED], ids=["copies", "broken-copy"])
def test_a1809_one_template_in_the_parent_and_a_copy_per_session(
    tmp_path: Path, broken: str
) -> None:
    """A1809: шаблон строит один раз родитель — первой сессией, сбором тестов без порчи; копия — на
    каждую сессию, снос — в своей; уборка — в родителе на выходе, `report.txt` есть. Сбой копии у
    порчи — метка с её именем и не `killed`."""
    where = tree(tmp_path, {FN: [("test_add", 0.01)]})
    (where / "mutants" / "tests" / "conftest.py").write_text(CONFTEST_DB, encoding="utf-8")
    run, log = tmp_path / "db-run", tmp_path / "db.log"
    env = {"DB_LOG": str(log), "DB_RUN": str(run), "DB_TESTS": str(HERE), "DB_BROKEN": broken}
    code, seen, _, out = recheck(where, KILLED, ALIVE, **env)
    rows = events(log)
    parent = rows[0][0]
    assert code == 0, out
    assert [row for row in rows if row[1] in {"build", "sweep"}] == [
        (parent, "build", "list_all_tests"),
        (parent, "sweep", ""),
    ], rows
    sessions = [(pid == parent, label) for pid, event, label in rows if event == "clone"]
    mine = [(True, "list_all_tests"), (True, "fail")]
    if broken:
        assert sessions == [*mine, (False, KILLED), (False, ALIVE)], rows
        assert seen[0][0] != "killed", seen
        assert read(run / "failed" / f"{KILLED}.txt").startswith("копия базы не создана"), out
    else:
        judged = [(False, KILLED), (False, ""), (False, KILLED), (False, ALIVE)]
        assert sessions == [*mine, *judged], rows
        assert seen == [("killed", KILLED), ("survived", ALIVE)], out
    drops = [label for _, event, label in rows if event == "drop"]
    assert drops == [label for _, label in sessions if not broken or label != broken], rows
    assert read(run / "report.txt").startswith("базы гейта:"), out
