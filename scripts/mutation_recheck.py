"""Самопроверка Python гейта порч: убитые порчи выборки — по одной, как у ребёнка mutmut.

Зовёт `py_recheck` (`scripts/lint/mutation_verdict.sh`) из каталога прогона mutmut питоном его
venv: `python scripts/mutation_recheck.py <файл исходов> <порча>...`. Исход порчи — строка
«статус<TAB>имя» в файл исходов; судит её `recheck_judge` («Суд самопроверки»): `killed` —
подтверждена, `survived` — «ПРИБОР ВРЁТ», иной статус — «не подтвердила».

Не `mutmut run <имена>`: mutmut 3.8.1 перед порчами безусловно гоняет чистый прогон объединения
тестов выборки, и самопроверка доли в предел джобы не влезает. Здесь вместо него два стража по
тестам самих порч: страж связи (`fail` роняет тест — прогон видит порчи) и страж чистоты (убивший
тест без порчи проходит — падение от порчи, а не от соседа, L151).

Родитель — процесс mutmut для `backend/tests/mutation_db.py` (A281). Первая его сессия — сбор
тестов выборки без порчи, как у mutmut: модули загружены и шаблон базы построен чистым кодом, уборка
поставлена на выход родителя. Страж связи — вторая: под `fail` первой она роняла бы не тест, а
импорт (`audit = AuditSettings()` конфига). Дети — `fork` и `os._exit`.
"""

from __future__ import annotations

import json
import math
import os
import resource
import signal
import sys
import threading
import time
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

import mutmut.__main__  # noqa: F401 — процесс mutmut: шаблон базы строит он (A281)
import pytest
from mutmut.configuration import config
from mutmut.mutation.trampoline import set_mutant_under_test
from mutmut.runners.harness import BadTestExecutionCommandsException, PytestRunner
from mutmut.utils.file_utils import setup_source_paths
from mutmut.utils.format_utils import mangled_name_from_mutant_name

KILLED, SURVIVED, TIMEOUT = "killed", "survived", "timeout"
NO_TESTS = "тестов нет в статистике"
#: Код «не доказала ничего»: страж связи не упал, выборка пуста, потоки до `fork`.
NOT_PROVEN = 3
#: Код сбоя сбора: тесты выборки не собираются и без порчи — не то же, что пустая выборка.
NOT_COLLECTED = 4
#: Код ребёнка, у которого исключение вышло мимо pytest, — как `-1` у mutmut.
CRASH = 255
USAGE = 2
POLL_SEC = 0.02
STATS = Path("mutants") / "mutmut-stats.json"


class NotProvenError(Exception):
    """Самопроверка не доказала ничего: суд гейта — «не просудил», не вердикт о порчах."""


class NotCollectedError(Exception):
    """Тесты выборки не собираются и без порчи: судить порчи нечем."""


class FirstFailure:
    """Плагин pytest: первый упавший тест — в любой фазе (setup, call, teardown)."""

    def __init__(self) -> None:
        self.nodeid = ""

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.failed and not self.nodeid:
            self.nodeid = report.nodeid


class Stats:
    """Статистика прогона mutmut: тесты функции и длительности тестов."""

    def __init__(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        found = data["tests_by_mangled_function_name"].items()
        self.tests_by_function = {str(key): [str(test) for test in tests] for key, tests in found}
        found = data["duration_by_test"].items()
        self.duration = {str(test): float(seconds) for test, seconds in found}

    def tests_of(self, mutant: str) -> list[str]:
        """Тесты порчи — как `_run` mutmut: ключ без `__init__.` до `__mutmut_`; быстрые первыми."""
        key = mangled_name_from_mutant_name(mutant.replace("__init__.", ""))
        tests = self.tests_by_function.get(key, [])
        return sorted(tests, key=lambda test: (self.duration.get(test, 0.0), test))

    def limits(self, tests: Sequence[str]) -> tuple[int, float]:
        """Сроки ребёнка формулой mutmut: CPU `ceil((Σ + c) × m × 2)` и стена `(Σ + c) × m`."""
        settings = config()
        span = sum(self.duration.get(test, 0.0) for test in tests) + settings.timeout_constant
        return math.ceil(span * settings.timeout_multiplier * 2), span * settings.timeout_multiplier


def execute(args: list[str], plugins: Sequence[object] = ()) -> int:
    """pytest вызовом mutmut: `--rootdir=.`, `pytest_add_cli_args` из `[tool.mutmut]`."""
    try:
        return PytestRunner().execute_pytest(args, plugins=list(plugins))
    except BadTestExecutionCommandsException:
        return int(pytest.ExitCode.USAGE_ERROR)


def run_pytest(tests: Sequence[str], recorder: FirstFailure) -> int:
    """Прогон тестов с аргументами ребёнка mutmut."""
    return execute(PytestRunner()._pytest_args_regular_run(tests), [recorder])


def child(label: str, tests: Sequence[str], cpu: int, pipe: int) -> NoReturn:
    """Ребёнок: предел CPU, порча (у стража чистоты — пустая), pytest; упавший тест — в трубу."""
    code = CRASH
    try:
        limit = cpu + int(time.process_time())
        resource.setrlimit(resource.RLIMIT_CPU, (limit, limit + 1))
        set_mutant_under_test(label)
        recorder = FirstFailure()
        code = run_pytest(tests, recorder)
        os.write(pipe, recorder.nodeid.encode())
    except BaseException:  # ребёнок не возвращается в код родителя: трасса в вывод, код CRASH
        traceback.print_exc()
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)


def wait(pid: int, wall: float) -> int | None:
    """Код ребёнка; None — вышел срок стены, ребёнок снят. Без потоков: опрос `waitpid`."""
    deadline = time.monotonic() + wall
    while True:
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            return os.waitstatus_to_exitcode(status)
        if time.monotonic() >= deadline:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
            return None
        time.sleep(POLL_SEC)


def forked(label: str, tests: Sequence[str], stats: Stats) -> tuple[int | None, str]:
    """Прогон в ребёнке: код pytest (None — срок, -24 — предел CPU) и первый упавший тест."""
    if threading.active_count() > 1:
        names = ", ".join(thread.name for thread in threading.enumerate())
        raise NotProvenError(f"до fork в родителе потоков {threading.active_count()}: {names}")
    cpu, wall = stats.limits(tests)
    read_end, write_end = os.pipe()
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:
        os.close(read_end)
        child(label, tests, cpu, write_end)
    os.close(write_end)
    code = wait(pid, wall)
    os.set_blocking(read_end, False)
    with os.fdopen(read_end, "rb") as pipe:
        try:
            failed = (pipe.read() or b"").decode()
        except BlockingIOError:
            failed = ""
    return code, failed


def load_clean(sample: Sequence[tuple[str, list[str]]]) -> None:
    """Первая сессия родителя — сбор файлов тестов выборки без порчи, фаза mutmut `list_all_tests`:
    модули и шаблон базы — чистым кодом, дети получают их через `fork`."""
    if not sample:
        raise NotProvenError("выборка пуста")
    files = sorted({test.partition("::")[0] for _, tests in sample for test in tests})
    if not files:
        raise NotProvenError(f"ни у одной из {len(sample)} порч выборки нет тестов в статистике")
    set_mutant_under_test("list_all_tests")
    code = execute(["-x", "-q", "--collect-only", *files])
    if code != pytest.ExitCode.OK:
        raise NotCollectedError(f"сбор тестов без порчи не прошёл: код pytest {code}")


def link_guard(sample: Sequence[tuple[str, list[str]]], stats: Stats) -> None:
    """Страж связи — в родителе, после чистого сбора: при `fail` быстрый тест каждой функции выборки
    с `-x`; хоть один обязан упасть, иначе прогон порч не видит."""
    first = {tests[0] for _, tests in sample if tests}
    fastest = sorted(first, key=lambda test: (stats.duration.get(test, 0.0), test))
    set_mutant_under_test("fail")
    recorder = FirstFailure()
    code = run_pytest(fastest, recorder)
    if code != pytest.ExitCode.TESTS_FAILED or not recorder.nodeid:
        raise NotProvenError(
            f"страж связи: при `fail` из {len(fastest)} тестов не упал ни один (код pytest {code})"
        )


def status_of(code: int | None) -> str | None:
    """Статус по коду ребёнка; None — код 1, решает страж чистоты."""
    if code is None or code == -signal.SIGXCPU:
        return TIMEOUT
    if code == pytest.ExitCode.OK:
        return SURVIVED
    return None if code == pytest.ExitCode.TESTS_FAILED else f"код {code}"


def judge(mutant: str, tests: list[str], stats: Stats) -> str:
    """Исход порчи: под порчей — её тесты; упал тест — тот же порядок до него без порчи."""
    if not tests:
        return NO_TESTS
    code, failed = forked(mutant, tests, stats)
    status = status_of(code)
    if status is not None:
        return status
    if failed not in tests:
        return f"код 1 без упавшего теста из набора ({failed or 'не назван'})"
    prefix = tests[: tests.index(failed) + 1]
    guard, broken = forked("", prefix, stats)
    if guard == pytest.ExitCode.OK:
        return KILLED
    if guard == pytest.ExitCode.TESTS_FAILED:
        return f"страж чистоты: без порчи упал {broken or failed}"
    return f"страж чистоты: {status_of(guard) or 'код 1'}"


def run(seen: Path, names: Sequence[str]) -> None:
    stats = Stats(STATS)
    setup_source_paths()
    os.environ["PY_IGNORE_IMPORTMISMATCH"] = "1"
    os.chdir("mutants")
    sample = [(name, stats.tests_of(name)) for name in names]
    load_clean(sample)
    link_guard(sample, stats)
    with seen.open("w", encoding="utf-8") as out:
        for name, tests in sample:
            status = " ".join(judge(name, tests, stats).split())
            out.write(f"{status}\t{name}\n")
            out.flush()
            print(f"mutation_recheck: {name} — {status}", flush=True)


def main(argv: Sequence[str]) -> int:
    if not argv:
        print("usage: mutation_recheck.py <файл исходов> <порча>...", file=sys.stderr)
        return USAGE
    here = Path(__file__).resolve().parent
    if sys.path and Path(sys.path[0]).resolve() == here:
        del sys.path[0]  # каталог скриптов тестам не виден, как у mutmut
    config()  # `[tool.mutmut]` каталога прогона — до смены каталога
    try:
        run(Path(argv[0]).absolute(), argv[1:])
    except NotProvenError as exc:
        print(f"mutation_recheck: самопроверка не доказала ничего — {exc}", file=sys.stderr)
        return NOT_PROVEN
    except NotCollectedError as exc:
        print(f"mutation_recheck: {exc}", file=sys.stderr)
        return NOT_COLLECTED
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
