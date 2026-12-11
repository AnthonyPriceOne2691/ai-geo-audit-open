"""Проверки stderr в тестах не ищут текст, который alembic печатает сам: строка журнала «Running
upgrade/downgrade X -> Y, …» несёт первый абзац докстроки ревизии при любом исходе прогона. Такая
проверка не судит причину сбоя — Ч2.1в: откат с удалением строк отказал триггер неизменности, а
тест отката нашёл имя проверки области в строке журнала и остался зелёным (решение ведущей
2026-12-07, decisions Ч2.1в).

Ревизии — `backend/migrations/versions/` и `tests/probe_revisions/`. Проверки — сравнения
`<текст> in <что-то>.stderr` во всех файлах `tests/`; текст — строка или имя строки уровня модуля.
f-строки и имена из других модулей оракул не разбирает.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from envguard import ROOT

TESTS = Path(__file__).resolve().parent
REVISIONS = (ROOT / "backend" / "migrations" / "versions", TESTS / "probe_revisions")


def revision_titles() -> dict[str, str]:
    """Ревизия — текст из её докстроки в строке журнала alembic: первый абзац, как `Script.doc`."""
    titles: dict[str, str] = {}
    for folder in REVISIONS:
        for path in sorted(folder.rglob("*.py")):
            doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")), clean=False)
            if doc and doc.strip():
                titles[path.relative_to(ROOT).as_posix()] = re.split("\n\n", doc.strip())[0]
    return titles


def module_strings(tree: ast.Module) -> dict[str, str]:
    """Имена уровня модуля, связанные со строкой (`NAME = "…"`)."""
    return {
        target.id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        for target in node.targets
        if isinstance(target, ast.Name)
    }


def needle(node: ast.Compare, names: dict[str, str]) -> str | None:
    """Текст проверки `<текст> in <что-то>.stderr`; у другого сравнения — None."""
    right = node.comparators[0]
    is_check = len(node.ops) == 1 and isinstance(node.ops[0], ast.In)
    if not (is_check and isinstance(right, ast.Attribute) and right.attr == "stderr"):
        return None
    left = node.left
    if isinstance(left, ast.Constant) and isinstance(left.value, str):
        return left.value
    return names.get(left.id) if isinstance(left, ast.Name) else None


def stderr_checks(path: Path) -> list[tuple[int, str]]:
    """Строка и текст каждой проверки stderr в файле."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = module_strings(tree)
    compares = [node for node in ast.walk(tree) if isinstance(node, ast.Compare)]
    return [(node.lineno, text) for node in compares if (text := needle(node, names)) is not None]


def test_no_stderr_check_looks_for_text_alembic_prints_from_a_revision_docstring() -> None:
    """Ни одна проверка stderr в тестах не ищет текст из первого абзаца докстроки ревизии: его
    alembic печатает в строке журнала при любом исходе. Ревизий с докстрокой и проверок stderr —
    не ноль: иначе оракулу нечего сверять, и зелёный ничего не значит."""
    titles = revision_titles()
    checks = [
        (f"{path.relative_to(TESTS).as_posix()}:{line}", text)
        for path in sorted(TESTS.rglob("*.py"))
        for line, text in stderr_checks(path)
    ]
    found = [
        (where, text, revision)
        for where, text in checks
        for revision, title in titles.items()
        if text in title
    ]
    assert (found, bool(titles), bool(checks)) == ([], True, True)
