"""Ключи advisory-замков: ключ захвата Ч3.3а в реестре и страж мест вызова.

Страж — без номера примера (решение ведущей 2026-12-09; тест виден в дайджесте утверждений под
подписью владельца). A19 сверяет значения реестра, а не места вызова: число в вызове
`pg_advisory_*` прошло бы мимо. Страж читает дерево разбора `backend/src` и
`backend/migrations`: текст каждого вызова `pg_advisory_*` и `pg_try_advisory_*` (имя — в любом
регистре) — с параметром `:key`, без числа; значение `key` в словаре параметров той же функции —
`locks.<ИМЯ>` со значением из реестра; вызов не текстом — имя функции атрибутом (`func.pg_…`) или
строкой целиком — нарушение. Замок `deploy/db/roles.sql` — вне дерева Python: его число сверяет
A179 (`test_db_roles_script.py`)."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from dbtools import BACKEND

from ai_geo_audit.storage import locks

#: Вызов функции advisory-замка в тексте; годный — только `(:key)` сразу за именем. Имя — в любом
#: регистре: Postgres опускает его без кавычек в нижний (чтение второй T4–T5, проба на стенде).
CALL = re.compile(r"pg_(?:try_)?advisory_\w+\s*\(", re.IGNORECASE)
GOOD = re.compile(r"pg_(?:try_)?advisory_\w+\(:key\)", re.IGNORECASE)
#: Имя функции замка целиком: атрибутом (`func.pg_…` SQLAlchemy) или строкой (`getattr`,
#: `Function`) — вызов мимо текста `(:key)` (чтение второй T1–T3).
NAME = re.compile(r"pg_(?:try_)?advisory_\w+", re.IGNORECASE)
#: Места вызова на main `ee18ac6` и захват Ч3.3а: страж, который их не нашёл, слеп, а не зелен.
KNOWN = {
    "migrations/env.py",
    "src/ai_geo_audit/audits/claim.py",
    "src/ai_geo_audit/audits/create.py",
    "src/ai_geo_audit/audits/status.py",
    "src/ai_geo_audit/reference/store.py",
    "src/ai_geo_audit/sets/service.py",
    "src/ai_geo_audit/settings/changes.py",
}
Scope = ast.Module | ast.FunctionDef | ast.AsyncFunctionDef


def scopes(tree: ast.Module) -> Iterator[tuple[Scope, list[ast.AST]]]:
    """Модуль и каждая функция — с узлами, что лежат в них, а не во вложенных функциях."""
    stack: list[Scope] = [tree]
    while stack:
        scope = stack.pop()
        own: list[ast.AST] = []
        todo = list(ast.iter_child_nodes(scope))
        while todo:
            node = todo.pop()
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                stack.append(node)
                continue
            own.append(node)
            todo.extend(ast.iter_child_nodes(node))
        yield scope, own


def docstrings(tree: ast.Module) -> set[int]:
    """`id` узлов строк документации: слова о замке — не текст вызова."""
    heads = [n.body[0] for n in ast.walk(tree) if isinstance(n, Scope | ast.ClassDef) and n.body]
    return {
        id(head.value)
        for head in heads
        if isinstance(head, ast.Expr)
        and isinstance(head.value, ast.Constant)
        and isinstance(head.value.value, str)
    }


def key_problem(value: ast.expr) -> str | None:
    """Значение `key` — `locks.<ИМЯ>` со значением из реестра; иначе — почему нет."""
    if not isinstance(value, ast.Attribute) or ast.unparse(value.value) != "locks":
        return f"ключ — {ast.unparse(value)}, а не locks.<ИМЯ>"
    if getattr(locks, value.attr, None) not in set(locks.REGISTRY.values()):
        return f"ключ — {ast.unparse(value)}: значения нет в реестре"
    return None


def not_text(place: str, nodes: list[ast.AST]) -> list[str]:
    """Замок не текстом — имя функции целиком атрибутом или строкой: `(:key)` там не проверить,
    это нарушение."""
    names = [n for n in nodes if isinstance(n, ast.Attribute) and NAME.fullmatch(n.attr)]
    strings = [n for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    found = [*names, *(n for n in strings if NAME.fullmatch(n.value))]
    return [
        f"{place}:{n.lineno}: замок — только текстом `(:key)`, а не {ast.unparse(n)}" for n in found
    ]


def lock_calls(root: Path) -> tuple[list[str], set[str]]:
    """Нарушения стража по `.py` под `src` и `migrations` — без повторов: словарь файла с текстом
    на уровне модуля судится и там, и в своей функции; файлы с вызовами замка."""
    problems, places = [], set()
    for path in sorted([*(root / "src").rglob("*.py"), *(root / "migrations").rglob("*.py")]):
        place = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = docstrings(tree)
        for scope, nodes in scopes(tree):
            texts = [
                node
                for node in nodes
                if isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in skip
                and CALL.search(node.value)
            ]
            unfit = not_text(place, nodes)
            problems += unfit
            if unfit or texts:
                places.add(place)
            if not texts:
                continue
            for node in texts:
                if len(CALL.findall(node.value)) != len(GOOD.findall(node.value)):
                    problems.append(f"{place}:{node.lineno}: вызов не `(:key)` — {node.value!r}")
            # Текст на уровне модуля ходит в функции: словари — со всего файла.
            pool = list(ast.walk(tree)) if isinstance(scope, ast.Module) else nodes
            keys = [
                (key, value)
                for node in pool
                if isinstance(node, ast.Dict)
                for key, value in zip(node.keys, node.values, strict=True)
                if isinstance(key, ast.Constant) and key.value == "key"
            ]
            line = getattr(scope, "lineno", 1)
            if not keys:
                problems.append(f"{place}:{line}: у вызова замка нет словаря с `key`")
            for key, value in keys:
                if (problem := key_problem(value)) is not None:
                    problems.append(f"{place}:{key.lineno}: {problem}")
    return sorted(set(problems)), places


def test_every_advisory_call_takes_a_registry_key_by_name() -> None:
    """Страж ключей (без номера): в `backend/src` и `backend/migrations` текст каждого вызова
    `pg_advisory_*` и `pg_try_advisory_*` в любом регистре имени — `(:key)`, без числа; в той же
    функции словарь параметров с `key`, его значение — `locks.<ИМЯ>`, а значение имени — в
    реестре; вызова не текстом нет. Места вызова main и захвата Ч3.3а найдены все: страж, не
    нашедший их, слеп."""
    problems, places = lock_calls(BACKEND)
    assert (problems, sorted(KNOWN - places)) == ([], [])


def test_audit_claim_key_is_1005_in_the_registry_and_keys_differ() -> None:
    """Ключ замка захвата (спека Ч3.3а, In scope): `AUDIT_CLAIM = 1005` в реестре под
    `audit_claim`; ключи реестра различны (A19)."""
    keys = list(locks.REGISTRY.values())
    assert (locks.REGISTRY.get("audit_claim"), len(set(keys))) == (1005, len(keys))
    assert locks.AUDIT_CLAIM == 1005


def test_the_settings_lock_is_in_the_registry_under_its_name() -> None:
    """Ключ замка правок настроек и ключей (спека Ч1.12б, «Устройство»): `SETTINGS` — в реестре под
    `settings`, свой, ни с одним замком не общий."""
    assert locks.REGISTRY.get("settings") == locks.SETTINGS
    assert list(locks.REGISTRY.values()).count(locks.SETTINGS) == 1


GRAB = "src/grab.py"
#: Подставное дерево: текст `src/grab.py` — нарушения стража. Первые пять — проба T1 (decisions,
#: «T1 — тесты до кода»); вызов не текстом — чтение второй T1–T3; имя прописными — чтение
#: второй T4–T5: число — нарушение, `(:key)` в любом регистре имени — нет; докстрока с числом —
#: не вызов.
TREES = {
    "number-in-text": (
        'Q = "SELECT pg_advisory_xact_lock(1005)"\nK = {"key": locks.AUDIT_CLAIM}\n',
        [f"{GRAB}:1: вызов не `(:key)` — 'SELECT pg_advisory_xact_lock(1005)'"],
    ),
    "number-in-dict": (
        'Q = "SELECT pg_advisory_xact_lock(:key)"\nK = {"key": 1005}\n',
        [f"{GRAB}:2: ключ — 1005, а не locks.<ИМЯ>"],
    ),
    "name-not-in-registry": (
        'Q = "SELECT pg_advisory_xact_lock(:key)"\nK = {"key": locks.NOT_A_KEY}\n',
        [f"{GRAB}:2: ключ — locks.NOT_A_KEY: значения нет в реестре"],
    ),
    "text-without-dict": (
        'Q = "SELECT pg_advisory_xact_lock(:key)"\n',
        [f"{GRAB}:1: у вызова замка нет словаря с `key`"],
    ),
    "f-string": (
        'K = 1005\nQ = f"SELECT pg_advisory_xact_lock({K})"\n',
        [
            f"{GRAB}:1: у вызова замка нет словаря с `key`",
            f"{GRAB}:2: вызов не `(:key)` — 'SELECT pg_advisory_xact_lock('",
        ],
    ),
    "func-attribute": (
        "S = select(func.pg_advisory_xact_lock(1005))\n",
        [f"{GRAB}:1: замок — только текстом `(:key)`, а не func.pg_advisory_xact_lock"],
    ),
    "name-as-string": (
        'S = select(getattr(func, "pg_try_advisory_xact_lock")(1005))\n',
        [f"{GRAB}:1: замок — только текстом `(:key)`, а не 'pg_try_advisory_xact_lock'"],
    ),
    "upper-text": (
        'Q = "SELECT PG_ADVISORY_XACT_LOCK(1005)"\nK = {"key": locks.AUDIT_CLAIM}\n'
        'def ok():\n    return "SELECT Pg_Advisory_Xact_Lock(:key)", {"key": locks.AUDIT_CLAIM}\n',
        [f"{GRAB}:1: вызов не `(:key)` — 'SELECT PG_ADVISORY_XACT_LOCK(1005)'"],
    ),
    "upper-func": (
        "S = select(func.PG_ADVISORY_XACT_LOCK(1005))\n",
        [f"{GRAB}:1: замок — только текстом `(:key)`, а не func.PG_ADVISORY_XACT_LOCK"],
    ),
    "docstring-number": ('"""Замок — pg_advisory_xact_lock(1005)."""\n', []),
}


@pytest.mark.parametrize(("source", "said"), list(TREES.values()), ids=list(TREES))
def test_the_guard_finds_each_unfit_lock_call_on_a_stand_in_tree(
    tmp_path: Path, source: str, said: list[str]
) -> None:
    """Страж ключей на подставном дереве (без номера): нарушения `src/grab.py` — по случаю, файл с
    нарушением — место вызова; докстрока с числом — ни нарушения, ни места. Вызов не текстом —
    `func.<имя>` SQLAlchemy и имя строкой: страж его не видел (чтение второй T1–T3, спека :397);
    имя прописными — тоже (чтение второй T4–T5)."""
    (tmp_path / "src").mkdir()
    (tmp_path / "migrations").mkdir()
    (tmp_path / GRAB).write_text(source, encoding="utf-8")
    assert lock_calls(tmp_path) == (said, {GRAB} if said else set())
