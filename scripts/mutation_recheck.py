"""Самопроверка Python гейта порч: убитые порчи выборки — по одной, как у ребёнка mutmut.

Зовёт `py_recheck` (`scripts/lint/mutation_verdict.sh`) из каталога прогона mutmut питоном его
venv: `python scripts/mutation_recheck.py <файл исходов> <порча>...`. Исход порчи — строка
«статус<TAB>имя» в файл исходов; судит её `recheck_judge` («Суд самопроверки»): `killed` —
подтверждена, `survived` — «ПРИБОР ВРЁТ», иной статус — «не подтвердила».

Не `mutmut run <имена>`: mutmut 3.8.1 перед порчами безусловно гоняет чистый прогон объединения
тестов выборки, и самопроверка доли в свой предел не влезает. Здесь вместо него — по тестам самих
порч: страж связи (`fail` роняет тест — прогон видит порчи), страж чистоты (убивший тест без порчи
проходит — падение от порчи, а не от соседа, L151) и повтор порчи (тот же тест падает снова —
падение не разовое).

Первым порче даётся один тест — тот, что убил её в прогоне доли (имя пишет `mutation_run`): упал,
без порчи прошёл, упал снова — «убита». Перед поздним тестом длинного списка стоят минуты быстрых,
и трижды они в предел самопроверки не влезали. Не подтвердил или имени нет — весь список, как выше.

Родитель — процесс mutmut для `backend/tests/mutation_db.py` (A281). Первая его сессия — сбор
тестов выборки без порчи, как у mutmut: модули загружены и шаблон базы построен чистым кодом, уборка
поставлена на выход родителя. Страж связи — вторая: под `fail` первой она роняла бы не тест, а
импорт (`audit = AuditSettings()` конфига). Дети — `fork` и `os._exit`.

Код 1 без упавшего теста: упавшим считается начатый и не конченный — процесс кончился посреди него
(сторож `hang_dump` тестов воркера выходит мимо pytest). Все тесты кончены, а код 1 — упавшего нет.

Ребёнок — в своей группе процессов: она снимается с его концом, вместе с подпроцессами теста.
SIGTERM внешнего `timeout` до неё не доходит — группу снимает прогонщик и выходит обычным путём, с
уборкой баз. Подпроцесс в своей группе или сессии (`start_new_session`, задача rq) остаётся.
"""

from __future__ import annotations

import gc
import hashlib
import json
import math
import os
import resource
import signal
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import NoReturn

import mutmut.__main__  # noqa: F401 — процесс mutmut: шаблон базы строит он (A281)
import pytest
from mutmut.configuration import config
from mutmut.mutation.trampoline import set_mutant_under_test
from mutmut.runners.harness import BadTestExecutionCommandsException, PytestRunner
from mutmut.state import state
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
#: Код по SIGTERM внешнего `timeout`, как у оболочки.
TERMINATED = 128 + signal.SIGTERM
POLL_SEC = 0.02
STATS = Path("mutants") / "mutmut-stats.json"
#: Имена убивших тестов от прогона доли (`mutation_run`): файл на порчу.
KILLERS = Path("mutants") / "killers"
#: Пришедшие SIGTERM: сессия pytest в родителе кончает сигнал своим кодом, а тест с
#: `except BaseException` глотает его вовсе — после сессии смотрят сюда (`unless_terminated`).
TERMS: list[int] = []
#: Сроки ребёнка: CPU и стена, секунды.
Limits = tuple[int, float]


class NotProvenError(Exception):
    """Самопроверка не доказала ничего: суд гейта — «не просудил», не вердикт о порчах."""


class NotCollectedError(Exception):
    """Тесты выборки не собираются и без порчи: судить порчи нечем."""


class TerminatedError(KeyboardInterrupt):
    """Пришёл SIGTERM. Наследник `KeyboardInterrupt`: сессия pytest в родителе кончается, а не пишет
    его тесту в падение, и `except Exception` теста его не глотает."""


class Report:
    """Плагин pytest: что шло на деле. `ran` — тесты в порядке прогона (порядок доводов pytest может
    сменить), `passed` — прошедшие (пропущенный — не прошёл), `failed` — упавший в любой фазе
    (setup, call, teardown; с `-x` он один), `running` — начатый и не конченный. Ребёнок отдаёт
    отчёт родителю файлом: событие — строка JSON сразу, процесс может кончиться посреди теста."""

    def __init__(self, said: Path | None = None) -> None:
        self.said = said
        self.failed = self.running = ""
        self.ran: list[str] = []
        self.passed: list[str] = []

    def note(self, event: str, test: str) -> None:
        """Событие теста — в отчёт и, у ребёнка, строкой в файл."""
        if event == "start":
            self.ran.append(test)
            self.running = test
        elif event == "finish":
            self.running = ""
        elif event == "passed":
            self.passed.append(test)
        else:
            self.failed = test
        if self.said is not None:
            with self.said.open("a", encoding="utf-8") as out:
                out.write(json.dumps([event, test]) + "\n")

    def pytest_runtest_logstart(self, nodeid: str) -> None:
        self.note("start", nodeid)

    def pytest_runtest_logfinish(self, nodeid: str) -> None:
        self.note("finish", nodeid)

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.failed:
            self.note("failed", report.nodeid)
        elif report.when == "call" and report.passed:
            self.note("passed", report.nodeid)

    @classmethod
    def load(cls, path: Path) -> Report:
        """Отчёт ребёнка по строкам файла; упавшего нет — упал начатый и не конченный."""
        report = cls()
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                report.note(*json.loads(line))
        report.failed = report.failed or report.running
        return report


def killer_file(folder: Path, mutant: str) -> Path:
    """Файл с именем теста, убившего порчу. Имя порчи бывает длиннее имени файла — берётся хеш."""
    return folder / hashlib.sha256(mutant.encode()).hexdigest()


def killer_of(folder: Path, mutant: str) -> str:
    """Тест, убивший порчу в прогоне доли; имени нет — пусто. Байтами: `read_text` заменил бы
    возврат каретки в параметре теста, и имя стало бы чужим."""
    said = killer_file(folder, mutant)
    return said.read_bytes().decode("utf-8") if said.is_file() else ""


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

    def limits(self, tests: Sequence[str]) -> Limits:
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


def run_pytest(tests: Sequence[str], report: Report) -> int:
    """Прогон тестов с аргументами ребёнка mutmut."""
    return execute(PytestRunner()._pytest_args_regular_run(tests), [report])


def child(label: str, tests: Sequence[str], cpu: int, said: Path) -> NoReturn:
    """Ребёнок: своя группа, SIGTERM — как до прогонщика, предел CPU, порча (у стража чистоты —
    пустая), pytest; отчёт — в файл."""
    code = CRASH
    try:
        os.setpgid(0, 0)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM})
        limit = cpu + int(time.process_time())
        resource.setrlimit(resource.RLIMIT_CPU, (limit, limit + 1))
        set_mutant_under_test(label)
        code = run_pytest(tests, Report(said))
    except BaseException:  # ребёнок не возвращается в код родителя: трасса в вывод, код CRASH
        traceback.print_exc()
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)


def wait(pid: int, wall: float) -> int | None:
    """Код ребёнка; None — вышел срок стены. Без потоков: опрос `waitpid`."""
    deadline = time.monotonic() + wall
    while True:
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            return os.waitstatus_to_exitcode(status)
        if time.monotonic() >= deadline:
            return None
        time.sleep(POLL_SEC)


def on_term(signum: int, _frame: object) -> None:
    """Второй SIGTERM — не в счёт: GNU `timeout` шлёт его и прогонщику, и своей группе, а он прервал
    бы снятие порчи и уборку."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    TERMS.append(signum)
    raise TerminatedError("SIGTERM")


def unless_terminated() -> None:
    """После сессии pytest в родителе: пришёл в ней SIGTERM — прогон кончается здесь."""
    if TERMS:
        raise TerminatedError("SIGTERM")


@contextmanager
def group_of(pid: int) -> Iterator[None]:
    """Группа ребёнка `pid` — на время блока: на выходе, и по исключению, снята целиком. Заводят её
    оба, кто успеет первым. SIGTERM до блока придержан: пришёл бы между `fork` и блоком — ребёнок
    остался бы жить."""
    try:
        with suppress(ProcessLookupError, PermissionError):
            os.setpgid(pid, pid)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGTERM})
        yield
    finally:
        with suppress(ProcessLookupError, PermissionError):  # в группе никого — или только зомби
            os.killpg(pid, signal.SIGKILL)
        with suppress(ChildProcessError):  # ребёнка уже подобрал `wait`
            os.waitpid(pid, 0)


def forked(label: str, tests: Sequence[str], limits: Limits) -> tuple[int | None, Report]:
    """Прогон в ребёнке: код pytest (None — срок, -24 — предел CPU) и отчёт. Отчёт — файлом, а не
    трубой: список тестов бывает больше её буфера, а читают его после выхода ребёнка. Снятый
    ребёнок мог не дописать строку — отчёт читается только при кодах 0 и 1."""
    if threading.active_count() > 1:
        names = ", ".join(thread.name for thread in threading.enumerate())
        raise NotProvenError(f"до fork в родителе потоков {threading.active_count()}: {names}")
    cpu, wall = limits
    with tempfile.TemporaryDirectory() as folder:
        said = Path(folder) / "report.jsonl"
        sys.stdout.flush()
        sys.stderr.flush()
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
        pid = os.fork()
        if pid == 0:
            child(label, tests, cpu, said)
        with group_of(pid):
            code = wait(pid, wall)
        judged = code in {pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED}
        return code, Report.load(said) if judged else Report()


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
    unless_terminated()
    if code != pytest.ExitCode.OK:
        raise NotCollectedError(f"сбор тестов без порчи не прошёл: код pytest {code}")


def link_guard(sample: Sequence[tuple[str, list[str]]], stats: Stats) -> None:
    """Страж связи — в родителе, после чистого сбора: при `fail` быстрый тест каждой функции выборки
    с `-x`; хоть один обязан упасть, иначе прогон порч не видит."""
    first = {tests[0] for _, tests in sample if tests}
    fastest = sorted(first, key=lambda test: (stats.duration.get(test, 0.0), test))
    set_mutant_under_test("fail")
    report = Report()
    code = run_pytest(fastest, report)
    unless_terminated()
    if code != pytest.ExitCode.TESTS_FAILED or not report.failed:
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


def clean_guard(prefix: list[str], limits: Limits) -> str | None:
    """Страж чистоты: те же тесты без порчи в том же порядке, убивший (последний) обязан пройти.
    None — прошёл, иначе статус порчи."""
    code, report = forked("", prefix, limits)
    if code == pytest.ExitCode.TESTS_FAILED:
        return f"страж чистоты: без порчи упал {report.failed or 'тест без имени'}"
    if code != pytest.ExitCode.OK:
        return f"страж чистоты: {status_of(code)}"
    if report.ran != prefix:
        return "страж чистоты: порядок тестов без порчи другой"
    if prefix[-1] not in report.passed:
        return f"страж чистоты: без порчи {prefix[-1]} не прошёл — пропущен"
    return None


def repeated(mutant: str, prefix: list[str], limits: Limits) -> str | None:
    """Повтор порчи на тех же тестах: упасть обязан тот же тест — разовый сбой второй раз не
    случится. None — упал он, иначе статус порчи."""
    code, report = forked(mutant, prefix, limits)
    if code == pytest.ExitCode.TESTS_FAILED and report.failed == prefix[-1]:
        return None
    if code == pytest.ExitCode.TESTS_FAILED:
        return f"повтор порчи: упал другой тест — {report.failed or 'не назван'}"
    return f"повтор порчи: {prefix[-1]} второй раз не упал ({status_of(code)})"


def alone(mutant: str, killer: str, limits: Limits) -> bool:
    """Порчу убивает один тест, без соседей: под порчей упал он, без порчи прошёл, под порчей упал
    снова. Нет — это ещё не «жива»: судит полный список."""
    code, report = forked(mutant, [killer], limits)
    if code != pytest.ExitCode.TESTS_FAILED or report.failed != killer:
        return False
    return clean_guard([killer], limits) is None and repeated(mutant, [killer], limits) is None


def judge(mutant: str, tests: list[str], stats: Stats, killer: str) -> str:
    """Исход порчи. Сначала — один тест, убивший её в прогоне доли (`alone`); не убедил — все её
    тесты: упал тест — всё, что шло до него, без порчи и ещё раз под порчей. Срок у всех прогонов
    один — по всем тестам порчи: mutmut пишет тесту только время тела, без фикстур, и срок по
    короткому списку снимал бы здоровый прогон."""
    if not tests:
        return NO_TESTS
    limits = stats.limits(tests)
    if killer in tests and alone(mutant, killer, limits):
        return KILLED
    code, report = forked(mutant, tests, limits)
    status = status_of(code)
    if status is not None:
        return status
    if report.failed not in report.ran:
        return f"код 1 без упавшего теста ({report.failed or 'не назван'})"
    prefix = report.ran[: report.ran.index(report.failed) + 1]
    return clean_guard(prefix, limits) or repeated(mutant, prefix, limits) or KILLED


def run(seen: Path, names: Sequence[str]) -> None:
    stats, killers = Stats(STATS), {name: killer_of(KILLERS, name) for name in names}
    # Срок сторожа порчи (`hang_guard.mutant_hang`) — по замерам теста в состоянии mutmut.
    state().duration_by_test.update(stats.duration)
    setup_source_paths()
    os.environ["PY_IGNORE_IMPORTMISMATCH"] = "1"
    os.chdir("mutants")
    sample = [(name, stats.tests_of(name)) for name in names]
    load_clean(sample)
    link_guard(sample, stats)
    gc.collect()
    gc.freeze()  # как `ForkRunner.startup` mutmut: мусор родителя ребёнок не собирает
    with seen.open("w", encoding="utf-8") as out:
        for name, tests in sample:
            status = " ".join(judge(name, tests, stats, killers[name]).split())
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
    signal.signal(signal.SIGTERM, on_term)
    try:
        run(Path(argv[0]).absolute(), argv[1:])
    except NotProvenError as exc:
        print(f"mutation_recheck: самопроверка не доказала ничего — {exc}", file=sys.stderr)
        return NOT_PROVEN
    except NotCollectedError as exc:
        print(f"mutation_recheck: {exc}", file=sys.stderr)
        return NOT_COLLECTED
    except TerminatedError as exc:
        print(f"mutation_recheck: снят — {exc}", file=sys.stderr)
        return TERMINATED
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
