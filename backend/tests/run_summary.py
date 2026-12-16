"""A106: строка итога «собрано N, прошло N, пропущено S»; любой пропуск красит прогон.

Не флаг CI: правило одно на машине и в CI. Подключает `conftest.py` (хуки по именам), тест
гоняет этот плагин отдельно — в подпроцессе pytest на временном файле.

Ключ `--tests-report=<файл>` пишет отчёт сессии для суммы долей (A1890, `scripts/tests_shards.py`):
собранные, исполненные и пропущенные тесты и секунды по файлам. Ключ, а не переменная окружения:
её унаследовал бы pytest, который зовёт сам тест, и перезаписал бы отчёт.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import pytest

#: Итоги сессии: что собрано, прошло и пропущено.
OUTCOME: dict[str, list[str]] = {"passed": [], "skipped": []}
COLLECTED: list[int] = [0]
#: Отчёт сессии: собранные и исполненные тесты по порядку, секунды всех фаз по файлам.
NODES: dict[str, list[str]] = {"collected": [], "ran": []}
SECONDS: defaultdict[str, float] = defaultdict(float)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--tests-report", type=Path, help="отчёт сессии для суммы долей (A1890)")


@pytest.hookimpl(tryfirst=True)
def pytest_collection() -> None:
    """Начало счёта сессии — до сборки: mutmut гоняет несколько сессий в одном процессе, а пропуск
    на сборке приходит отчётом раньше `pytest_collection_finish`."""
    for found in (*OUTCOME.values(), *NODES.values()):
        found.clear()
    SECONDS.clear()


def pytest_collectreport(report: pytest.CollectReport) -> None:
    """Пропуск на сборке (пропуск модуля, `importorskip`) — тоже пропуск."""
    if report.skipped:
        OUTCOME["skipped"].append(report.nodeid)


def pytest_collection_finish(session: pytest.Session) -> None:
    """Собрано — тесты сессии; модуль, пропущенный на сборке, тестов не даёт, он в «пропущено»."""
    COLLECTED[0] = len(session.items)
    NODES["collected"] += [item.nodeid for item in session.items]


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    SECONDS[report.nodeid.split("::")[0]] += report.duration
    if report.when == "call" and (not report.skipped or hasattr(report, "wasxfail")):
        NODES["ran"].append(report.nodeid)
    if report.skipped and not hasattr(report, "wasxfail"):
        OUTCOME["skipped"].append(report.nodeid)
    elif report.when == "call" and report.passed:
        OUTCOME["passed"].append(report.nodeid)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Пропуск — не зелёный прогон: код выхода ненулевой."""
    if OUTCOME["skipped"] and exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
    target: Path | None = session.config.getoption("--tests-report")
    if target:
        body = {**NODES, "skipped": OUTCOME["skipped"], "seconds": dict(SECONDS)}
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    passed, skipped = OUTCOME["passed"], OUTCOME["skipped"]
    # При сборе без запуска итога нет: «прошло 0» в журнале суммы читалось бы как её итог (A1891).
    if not terminalreporter.config.getoption("--collect-only"):
        line = f"собрано {COLLECTED[0]}, прошло {len(passed)}, пропущено {len(skipped)}"
        terminalreporter.write_line(line)
    for nodeid in skipped:
        terminalreporter.write_line(f"пропущен: {nodeid} — пропуск красит прогон (A106)")
