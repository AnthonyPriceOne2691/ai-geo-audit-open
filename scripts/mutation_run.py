"""mutmut с готовой статистикой: порчи доли без чистого прогона всех их тестов.

    .venv/bin/python ../scripts/mutation_run.py [--max-children N] <порча или маска>...

Зовёт гейт (`scripts/lint/mutation_py.sh`) из `backend/`, когда статистика сложена из частей
`stats-shard`. mutmut 3.8.1 перед порчами безусловно гоняет без порчи объединение их тестов; доле по
весу достаются и порчи файла, который зовёт почти весь набор, — и чистым прогоном шёл бы почти весь
набор в каждой доле. Набор без порчи на этом коммите уже прошёл: с красным тестом части нет. Здесь:

- до порч — самый быстрый тест каждой функции доли: база, Redis и импорт живы;
- у каждой порчи — имя убившего теста: с `-x` это последний начатый, и когда процесс кончился
  посреди теста — тоже;
- после порч — все убившие тесты один раз без порчи: упал, пропущен или не назван — «убита» не
  доказана. Служба, умершая посреди доли, видна здесь, а прежнему чистому прогону не была.

Выход: 0 — порчи прошли, убившие тесты без порчи зелёные; 1 — нет, с именами.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
from collections.abc import Iterable, Sequence
from fnmatch import filter as matching
from pathlib import Path

import mutmut.__main__ as engine
from mutation_recheck import Report, run_pytest
from mutmut.mutation.trampoline import set_mutant_under_test
from mutmut.runners.harness import PytestRunner
from mutmut.state import state
from mutmut.stats import status_by_exit_code
from mutmut.utils.file_utils import change_cwd
from mutmut.workers.isolation import ForkRunner

KILLERS = Path("mutants") / "killers"


def quickest(names: Iterable[str]) -> list[str]:
    """Самый быстрый тест каждой функции порч; ни у одной тестов нет — самый быстрый в наборе:
    пустой список pytest понял бы как «весь набор»."""
    tests, seconds = state().tests_by_mangled_function_name, state().duration_by_test
    functions: set[str] = set()
    for name in names:
        functions |= set(matching(tests, name)) if "*" in name else {name.partition("__mutmut_")[0]}
    groups = [found for function in functions if (found := tests.get(function))] or [set(seconds)]
    return sorted({min(group, key=lambda test: (seconds[test], test)) for group in groups})


class Started:
    """Плагин pytest порчи: имя начатого теста — в её файл."""

    def __init__(self, said: Path) -> None:
        self.said = said

    def pytest_runtest_logstart(self, nodeid: str) -> None:
        self.said.write_text(nodeid, encoding="utf-8")


class Naming(PytestRunner):
    """pytest порчи называет свои тесты; остальные сессии — как у mutmut."""

    def __init__(self, killers: Path) -> None:
        super().__init__()
        self.killers = killers

    def file_of(self, mutant: str) -> Path:
        """Имя порчи бывает длиннее имени файла — берётся хеш."""
        return self.killers / hashlib.sha256(mutant.encode()).hexdigest()

    def run_tests(self, *, mutant_name: str | None, tests: Iterable[str]) -> int:
        if mutant_name is None:
            return super().run_tests(mutant_name=None, tests=tests)
        plugin = Started(self.file_of(mutant_name))
        with change_cwd("mutants"):
            return self.execute_pytest(self._pytest_args_regular_run(tests), plugins=[plugin])


class ShortClean(ForkRunner):
    """Прогонщик mutmut: чистый прогон — быстрые тесты функций доли."""

    def __init__(self, names: Sequence[str], max_workers: int, naming: Naming) -> None:
        super().__init__(max_workers=max_workers, test_runner=naming)
        self.names, self.said = names, ""

    def run_clean_tests(self, tests: Iterable[str]) -> int:
        picked, full, started = quickest(self.names), len(set(tests)), time.monotonic()
        code = super().run_clean_tests(picked)
        spent = time.monotonic() - started
        self.said = f"до порч быстрых тестов {len(picked)} вместо {full}, {spent:.1f} с"
        return code


def killers_of(names: Sequence[str], naming: Naming) -> dict[str, list[str]]:
    """Убивший тест и его порчи; порча убита, а теста нет — под пустым именем."""
    found: dict[str, list[str]] = {}
    for _, mutant, code in engine.collect_source_file_mutation_data(mutant_names=list(names))[0]:
        if status_by_exit_code[code] == "killed":
            said = naming.file_of(mutant)
            test = said.read_text(encoding="utf-8") if said.exists() else ""
            found.setdefault(test, []).append(mutant)
    return found


def unproven(killers: dict[str, list[str]]) -> list[str]:
    """Убившие тесты без порчи, одной сессией: беды с ними — или пусто."""
    if nameless := killers.get(""):
        return [f"убита, а убившего теста нет: {name}" for name in sorted(nameless)]
    if not killers:
        return []
    report = Report()
    set_mutant_under_test("")
    with change_cwd("mutants"):
        code = run_pytest(sorted(killers), report)
    if report.failed:
        victims = len(killers.get(report.failed, ()))
        return [f"без порчи упал {report.failed}, а им убито порч {victims}"]
    silent = sorted(set(killers) - set(report.passed))
    problems = [
        f"без порчи не прошёл {test}, а им убито порч {len(killers[test])}" for test in silent
    ]
    return problems or ([f"проверка убивших тестов: код pytest {code}"] if code else [])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="mutmut с готовой статистикой")
    parser.add_argument("--max-children", type=int)
    parser.add_argument("names", nargs="+")
    args = parser.parse_args(argv)
    here = Path(__file__).resolve().parent
    if sys.path and Path(sys.path[0]).resolve() == here:
        del sys.path[0]  # каталог скриптов тестам не виден, как у mutmut
    KILLERS.mkdir(parents=True)
    naming = Naming(KILLERS.absolute())
    runners: list[ShortClean] = []

    def runner(max_workers: int = 1) -> ShortClean:
        runners.append(ShortClean(args.names, max_workers, naming))
        return runners[-1]

    engine.get_mutant_runner = runner
    engine._run(args.names, args.max_children)
    killers, started = killers_of(args.names, naming), time.monotonic()
    problems = unproven(killers)
    for problem in problems:
        print(f"✗ {problem}")
    after = f"убивших тестов {len(killers)} у порч {sum(map(len, killers.values()))}"
    spent = time.monotonic() - started
    print(f"mutation_run: {runners[-1].said}; после порч {after}, {spent:.1f} с")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
