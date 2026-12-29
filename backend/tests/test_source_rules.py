"""Статическая проверка длины, обработки Exception, импортов и возвратов в backend/src.

Считаются физические строки, включая пустые и комментарии. Обработчики разбираются
через AST, пометки silent-ok — через токены комментариев. Исходники не исполняются.
Снимок нарушений меняется вручную при устранении прежних замечаний.
"""

from __future__ import annotations

import ast
import io
import re
import runpy
import shutil
import tokenize
from collections.abc import Iterator, Mapping
from importlib.util import resolve_name
from pathlib import Path
from typing import NamedTuple

import dbtools
import pytest

SOURCE = dbtools.BACKEND / "src"
LIMIT = 500
LOG_METHODS = frozenset(
    {"debug", "info", "warning", "warn", "error", "exception", "critical", "fatal", "log"}
)
STDERR = frozenset({"sys.stderr", "stderr"})
MARKER = re.compile(r"(?<![\w-])silent-ok(?![\w-])")
SCOPES = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda


class Finding(NamedTuple):
    """Место нарушения и его вид. Размер файла хранится отдельно от номера строки."""

    path: str
    line: int
    rule: str


# На принятой основе оба штатных снимка пусты для backend/src.
# Для длины фиксируется точное число строк, для обработчика — его дерево без координат.
BASELINE: dict[Finding, int | str] = {}


def catches_exception(node: ast.expr | None) -> bool:
    """Прямое имя, имя из builtins или Exception среди типов кортежа."""
    if isinstance(node, ast.Tuple):
        return any(catches_exception(item) for item in node.elts)
    return node is not None and ast.unparse(node) in {"Exception", "builtins.Exception"}


def reports(call: ast.Call) -> bool:
    """Вызов метода журнала либо явная запись в поток ошибок."""
    target = call.func
    if isinstance(target, ast.Name) and target.id == "print":
        return any(kw.arg == "file" and ast.unparse(kw.value) in STDERR for kw in call.keywords)
    if not isinstance(target, ast.Attribute):
        return False
    owner = ast.unparse(target.value)
    if target.attr in {"write", "writelines"}:
        return owner in STDERR
    if target.attr not in LOG_METHODS:
        return False
    if isinstance(target.value, ast.Call):
        return ast.unparse(target.value.func) in {"logging.getLogger", "getLogger"}
    name = owner.rsplit(".", 1)[-1].lower().strip("_")
    return name in {"log", "logger", "logging"} or name.endswith(("_log", "_logger"))


def local_nodes(handler: ast.ExceptHandler) -> Iterator[ast.AST]:
    """Вложенный обработчик и отложенные тела не объясняют внешний перехват."""
    pending: list[ast.AST] = list(handler.body)
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, SCOPES | ast.ExceptHandler | ast.GeneratorExp):
            pending.extend(ast.iter_child_nodes(node))


def markers(source: str) -> set[int]:
    """Только комментарии с отдельной пометкой, без совпадений в строках."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return {
        token.start[0]
        for token in tokens
        if token.type == tokenize.COMMENT and MARKER.search(token.string)
    }


def handled(handler: ast.ExceptHandler, comments: set[int]) -> bool:
    """Разрешение относится к заголовку или собственному телу этого обработчика."""
    last = handler.end_lineno or handler.lineno
    own = {line for line in comments if handler.lineno <= line <= last}
    for node in local_nodes(handler):
        if isinstance(node, ast.Raise) or (isinstance(node, ast.Call) and reports(node)):
            return True
        if isinstance(node, SCOPES | ast.ExceptHandler | ast.GeneratorExp):
            end = node.end_lineno or node.lineno
            own.difference_update(range(node.lineno, end + 1))
    return bool(own)


def scan(root: Path) -> dict[Finding, int | str]:
    """Все нарушения в дереве с путями относительно корня обхода."""
    paths = sorted(path for path in root.rglob("*.py") if path.is_file())
    assert paths, f"Нет исходников Python в {root}"
    found: dict[Finding, int | str] = {}
    for path in paths:
        name = path.relative_to(root).as_posix()
        with tokenize.open(path) as stream:
            source = stream.read()
        size = source.count("\n") + int(bool(source) and not source.endswith("\n"))
        if size > LIMIT:
            found[Finding(name, LIMIT + 1, "length")] = size
        tree = ast.parse(source, filename=name)
        comments = markers(source)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ExceptHandler) or not catches_exception(node.type):
                continue
            if not handled(node, comments):
                found[Finding(name, node.lineno, "silent-except")] = ast.dump(node)
    return found


def differences(
    found: Mapping[Finding, int | str],
    known: Mapping[Finding, int | str],
) -> list[str]:
    """Новые и изменённые нарушения, а также устаревшие разрешения для удаления."""
    problems = []
    for item in sorted(found.keys() | known.keys()):
        if found.get(item) == known.get(item):
            continue
        where = f"{item.path}:{item.line}"
        if item not in found:
            problems.append(f"{where}: удалить прежнее разрешение {item.rule}")
        elif item.rule == "length":
            problems.append(f"{where}: {found[item]} строк при пределе {LIMIT}")
        else:
            problems.append(f"{where}: except Exception без обработки")
    return problems


def test_source_rules() -> None:
    """Ни один исходник не получает дополнительного допуска на рост."""
    problems = differences(scan(SOURCE), BASELINE)
    assert not problems, "\n".join(problems)


def _module_tree(module: str) -> ast.Module:
    path = SOURCE.joinpath(*module.split(".")).with_suffix(".py")
    with tokenize.open(path) as stream:
        return ast.parse(stream.read(), filename=str(path))


def _imports(module: str) -> set[str]:
    """Абсолютные имена импортов, включая относительные и переименованные."""
    package = module.rpartition(".")[0]
    names: set[str] = set()
    for node in ast.walk(_module_tree(module)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            source = resolve_name("." * node.level + (node.module or ""), package)
            names.add(source)
            names.update(f"{source}.{alias.name}" for alias in node.names)
    return names


def test_worker_import_direction() -> None:
    """Обход использует прежний импорт, скорость получает запас из общего модуля аудита."""
    stages = "ai_geo_audit.worker.stages"
    crawl = "ai_geo_audit.worker.crawl"
    timing = "ai_geo_audit.worker.timing"
    shared = "ai_geo_audit.audits.timing"
    speed = "ai_geo_audit.speed.stage"
    margin = "ANSWER_MARGIN_SECONDS"
    for module in (crawl, speed):
        imports = _imports(module)
        assert stages not in imports, module
    for module in (crawl, stages):
        assert f"{timing}.{margin}" in _imports(module), module
    speed_imports = _imports(speed)
    assert f"{shared}.{margin}" in speed_imports
    assert not any(name.startswith("ai_geo_audit.worker.") for name in speed_imports)
    assert "ai_geo_audit.worker" not in speed_imports
    assert not _imports(timing).intersection({stages, crawl, speed})
    assert not _imports(shared).intersection({stages, crawl, speed, timing})


def test_worker_timing_reexports_answer_margin() -> None:
    """Прежний модуль только передаёт имя константы из общего модуля аудита."""
    tree = _module_tree("ai_geo_audit.worker.timing")
    body = tree.body[1:] if ast.get_docstring(tree) is not None else tree.body
    [statement] = body
    assert isinstance(statement, ast.ImportFrom)
    assert statement.level == 0
    assert statement.module == "ai_geo_audit.audits.timing"
    [alias] = statement.names
    assert alias.name == alias.asname == "ANSWER_MARGIN_SECONDS"


def _return_lines(function: ast.AsyncFunctionDef) -> list[int]:
    """Считаем возвраты самой функции, включая обработчики, без вложенных областей."""
    pending: list[ast.AST] = list(function.body)
    lines = []
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Return):
            lines.append(node.lineno)
        elif not isinstance(node, SCOPES):
            pending.extend(ast.iter_child_nodes(node))
    return sorted(lines)


def test_crawl_return_limit() -> None:
    tree = _module_tree("ai_geo_audit.worker.crawl")
    [walk] = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "_Walk"]
    for body, name in ((tree.body, "run_crawl"), (walk.body, "download")):
        [function] = [n for n in body if isinstance(n, ast.AsyncFunctionDef) and n.name == name]
        lines = _return_lines(function)
        assert len(lines) <= 6, f"{name} — возвраты в строках {lines}"


def test_rules_in_mutants_read_original_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Перенесённые правила читают исходное дерево при наличии испорченной копии рядом."""
    backend = tmp_path / "backend"
    original = backend / "src"
    mutant = backend / "mutants" / "src"
    tests = backend / "mutants" / "tests"
    for folder in (original, mutant, tests):
        folder.mkdir(parents=True)
    (original / "sample.py").write_text("import math\n", encoding="utf-8")
    broken = "import sys\ntry: work()\nexcept Exception: pass\n"
    (mutant / "sample.py").write_text(broken, encoding="utf-8")
    copied = tests / "test_source_rules.py"
    shutil.copyfile(__file__, copied)
    monkeypatch.setattr(dbtools, "BACKEND", backend)
    rules = runpy.run_path(str(copied))
    assert differences(rules["scan"](mutant), {}) == ["sample.py:3: except Exception без обработки"]
    assert rules["SOURCE"] == original
    rules["test_source_rules"]()
    assert rules["_imports"]("sample") == {"math"}


def test_empty_tree_is_refused(tmp_path: Path) -> None:
    (tmp_path / "other.txt").write_text("pass", encoding="utf-8")
    with pytest.raises(AssertionError, match="Нет исходников Python"):
        scan(tmp_path)


@pytest.mark.parametrize("ending", ["", "\n"])
def test_physical_line_boundary(tmp_path: Path, ending: str) -> None:
    folder = tmp_path / "nested" / "package"
    folder.mkdir(parents=True)
    path = folder / "sample.py"
    body = "# строка\n" * 499 + "pass"
    path.write_text(body + ending, encoding="utf-8")
    assert scan(tmp_path) == {}
    path.write_text(body + "\n# ещё одна" + ending, encoding="utf-8")
    assert differences(scan(tmp_path), {}) == [
        "nested/package/sample.py:501: 501 строк при пределе 500",
    ]


def test_reports_every_problem_without_running_the_file(tmp_path: Path) -> None:
    folder = tmp_path / "part"
    folder.mkdir()
    source = (
        "raise AssertionError('исходник исполнять нельзя')\n"
        "try:\n"
        "    work()\n"
        "except Exception as failure:\n"
        "    pass\n"
        "try:\n"
        "    more()\n"
        "except (ValueError, Exception):\n"
        "    ignored = True\n"
    )
    (folder / "bad.py").write_text(source + "\n" * 492, encoding="utf-8")
    (tmp_path / "other.py").write_text("try: work()\nexcept Exception: pass\n", encoding="utf-8")
    assert differences(scan(tmp_path), {}) == [
        "other.py:2: except Exception без обработки",
        "part/bad.py:4: except Exception без обработки",
        "part/bad.py:8: except Exception без обработки",
        "part/bad.py:501: 501 строк при пределе 500",
    ]


@pytest.mark.parametrize(
    "action",
    [
        "raise",
        "raise RuntimeError('сбой') from failure",
        "log.exception('сбой')",
        "_log.error('сбой')",
        "logger.warning('сбой')",
        "logger.fatal('сбой')",
        "logging.error('сбой')",
        "self.logger.info('сбой')",
        "logging.getLogger(__name__).exception('сбой')",
        "sys.stderr.write('сбой')",
        "print('сбой', file=sys.stderr)",
        "stderr.write('сбой')",
        "# silent-ok: вызывающий получает итог\n    pass",
        "pass  # silent-ok",
        "if failure:\n        raise",
    ],
)
def test_allowed_handling(tmp_path: Path, action: str) -> None:
    source = f"try:\n    work()\nexcept Exception as failure:\n    {action}\n"
    (tmp_path / "allowed.py").write_text(source, encoding="utf-8")
    assert scan(tmp_path) == {}


def test_header_marker_and_narrow_exception(tmp_path: Path) -> None:
    source = (
        "try:\n"
        "    work()\n"
        "except ValueError:\n"
        "    pass\n"
        "except Exception:  # silent-ok: ошибка передана вызывающему\n"
        "    pass\n"
    )
    (tmp_path / "allowed.py").write_text(source, encoding="utf-8")
    assert scan(tmp_path) == {}


@pytest.mark.parametrize(
    "action",
    [
        "pass",
        "'raise log.error() sys.stderr.write() # silent-ok'",
        "pass  # raise или log.exception('сбой')",
        "pass  # not-silent-ok",
        "print('сбой')",
        "print('сбой', file=sys.stdout)",
        "sys.stdout.write('сбой')",
        "log.error",
        "form.error('поле')",
        "def later():\n        raise",
        "async def later():\n        log.exception('сбой')",
        "def later():\n        pass  # silent-ok",
        "later = lambda: sys.stderr.write('сбой')",
        "try:\n        work()\n    except ValueError:\n        raise",
        "try:\n        work()\n    except ValueError:  # silent-ok\n        pass",
    ],
)
def test_unrelated_evidence_does_not_hide_a_failure(tmp_path: Path, action: str) -> None:
    source = (
        "try:\n"
        "    work()\n"
        "except ValueError:  # silent-ok\n"
        "    log.error('другая ошибка')\n"
        "except Exception:\n"
        f"    {action}\n"
        "finally:\n"
        "    sys.stderr.write('завершено')\n"
    )
    (tmp_path / "bad.py").write_text(source, encoding="utf-8")
    assert differences(scan(tmp_path), {}) == ["bad.py:5: except Exception без обработки"]


def test_nested_handlers_are_checked_separately(tmp_path: Path) -> None:
    source = (
        "try: work()\n"
        "except Exception:  # silent-ok\n"
        "    try: more()\n"
        "    except builtins.Exception: pass\n"
    )
    (tmp_path / "nested.py").write_text(source, encoding="utf-8")
    assert differences(scan(tmp_path), {}) == ["nested.py:4: except Exception без обработки"]


def test_existing_findings_cannot_grow_or_move(tmp_path: Path) -> None:
    path = tmp_path / "old.py"
    source = "try: work()\nexcept Exception: pass\n" + "\n" * 499
    path.write_text(source, encoding="utf-8")
    original = scan(tmp_path)
    assert set(original) == {
        Finding("old.py", 2, "silent-except"),
        Finding("old.py", 501, "length"),
    }
    assert differences(scan(tmp_path), original) == []
    path.write_text(source + "\n", encoding="utf-8")
    assert differences(scan(tmp_path), original) == ["old.py:501: 502 строк при пределе 500"]
    path.write_text(source.replace("pass", "ignored = True"), encoding="utf-8")
    assert differences(scan(tmp_path), original) == ["old.py:2: except Exception без обработки"]
    path.write_text(source + "try: more()\nexcept Exception: pass\n", encoding="utf-8")
    assert differences(scan(tmp_path), original) == [
        "old.py:501: 503 строк при пределе 500",
        "old.py:503: except Exception без обработки",
    ]
    path.rename(tmp_path / "new.py")
    assert "new.py:2: except Exception без обработки" in differences(scan(tmp_path), original)
    path.write_text("pass\n", encoding="utf-8")
    remaining = differences(scan(tmp_path), original)
    assert "old.py:2: удалить прежнее разрешение silent-except" in remaining
