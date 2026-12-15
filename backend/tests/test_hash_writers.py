"""Страж записей хеша пароля: путь, который задаёт пароль без правила, — обещание подписанной Ч1.7б.
Обход читает модули `backend/src` и `backend/migrations` и находит каждую запись `password_hash`:
присваивание полю, в том числе в кортеже; `setattr` с именем строкой; ключ `password_hash=` у
вызовов записи — `values`, `dict`, `update`, конструктора `User`; ключ словаря — строкой, полем
модели или колонкой таблицы, в литерале и в скобках (`values["password_hash"] = …`); SQL с ним и
`UPDATE` или `INSERT` в любом регистре, кроме докстрингов. Запись вне поимённого списка с причиной —
красный с файлом, строкой и функцией; функция списка без записи — красный «строка списка лишняя».

Чего страж не видит — `setdefault` с ключом и имени поля из данных: `setattr` с переменной,
`**поля`, SQL, склеенный из кусков. Такую запись держат ревью и пример правила её пути.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass

import envguard

FIELD = "password_hash"
#: Вызовы записи: ключ `password_hash=` у них — запись; у прочих вызовов — нет.
WRITE_CALLS = frozenset({"values", "dict", "User", "update"})
#: Деревья обхода — от корня копии.
TREES = ("backend/src", "backend/migrations")
#: Кто пишет хеш — по main на день кода: модуль, функция и причина. Пароль здесь выбирает не
#: человек или он тот же — правило нового пароля не нужно; у смены пароля правило стоит до записи,
#: в функции, что её зовёт.
LISTED = {
    ("backend/src/ai_geo_audit/access/password_change.py", "_change"): (
        "смена своего пароля: правило нового — в `change_password` до окна и хеша (Ч1.9б)"
    ),
    ("backend/src/ai_geo_audit/access/accounts.py", "add_account"): (
        "разовый пароль новой учётки: его выбирает сервис, не человек (Ч1.8а)"
    ),
    ("backend/src/ai_geo_audit/access/accounts.py", "reset_password"): (
        "сброс командой: новый разовый пароль выбирает сервис, не человек (Ч1.8а)"
    ),
    ("backend/src/ai_geo_audit/access/login.py", "_enter"): (
        "перехеш при входе: пароль тот же, что человек ввёл, меняются параметры хеша (Ч1.8б)"
    ),
}
#: Проба — модуль ревизии в памяти: двенадцать записей в `sneak`, ни одной в `calm`.
PROBE_PATH = "backend/migrations/versions/0999_probe.py"
PROBE = '''
"""Проба стража."""


def sneak(user, users, User, execute, h, e):
    user.password_hash = h
    user.password_hash, other = h, 1
    setattr(user, "password_hash", h)
    users.update().values(password_hash=h)
    dict(password_hash=h)
    User(email=e, password_hash=h)
    {"password_hash": h}
    {User.password_hash: h}
    {users.c.password_hash: h}
    execute("UPDATE users SET password_hash = :h")
    execute("update users set password_hash = :h")
    execute("INSERT INTO users (email, password_hash) VALUES (:e, :h)")


def calm(user, User, select, check, h):
    """Цитата: UPDATE users SET password_hash = :h — не запись."""
    seen = user.password_hash
    select(User.password_hash)
    check(password_hash=h)
    return seen
'''

#: Записи по ключу: четыре в `sneak` — ключ в скобках строкой, полем модели и колонкой таблицы,
#: `update(…)`; в `calm` — чтение по ключу и запись другого ключа.
KEYED = """

def sneak(values, User, users, h):
    values["password_hash"] = h
    values[User.password_hash], other = h, 1
    values[users.c.password_hash] = h
    values.update(password_hash=h)


def calm(values, h):
    values["seen"] = values["password_hash"]
    values.update(seen=h)
"""


@dataclass(frozen=True, order=True)
class Found:
    """Запись хеша: файл от корня копии, строка и функция (с классом, если есть)."""

    file: str
    line: int
    function: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line} {self.function}"


class Writers(ast.NodeVisitor):
    """Записи `password_hash` в одном модуле."""

    def __init__(self, file: str) -> None:
        self.file = file
        self.stack: list[str] = []
        self.found: list[Found] = []

    def _add(self, node: ast.AST) -> None:
        where = ".".join(self.stack) or "<модуль>"
        self.found.append(Found(self.file, getattr(node, "lineno", 0), where))

    def _add_if(self, node: ast.AST, written: bool) -> None:
        if written:
            self._add(node)

    def _scope(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scope(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._scope(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope(node)

    def visit_Expr(self, node: ast.Expr) -> None:
        """Строка-выражение инструкции — докстринг или цитата — не запись."""
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return
        self.generic_visit(node)

    def _targets(self, target: ast.expr) -> Iterator[ast.expr]:
        if isinstance(target, ast.Tuple | ast.List):
            for item in target.elts:
                yield from self._targets(item)
        elif isinstance(target, ast.Starred):
            yield from self._targets(target.value)
        else:
            yield target

    def _assigned(self, node: ast.AST, targets: list[ast.expr]) -> None:
        for target in targets:
            for leaf in self._targets(target):
                keyed = isinstance(leaf, ast.Subscript) and self._names_field(leaf.slice)
                field = isinstance(leaf, ast.Attribute) and leaf.attr == FIELD
                self._add_if(node, keyed or field)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        self._assigned(node, node.targets)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._assigned(node, [node.target])

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self._assigned(node, [node.target])

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        named = node.args[1:2]
        if name == "setattr" and named and isinstance(named[0], ast.Constant):
            self._add_if(node, named[0].value == FIELD)
        if name in WRITE_CALLS and any(k.arg == FIELD for k in node.keywords):
            self._add(node)
        self.generic_visit(node)

    @staticmethod
    def _names_field(key: ast.expr | None) -> bool:
        """Ключ словаря — имя поля: строкой, полем модели или колонкой таблицы."""
        if isinstance(key, ast.Constant):
            return key.value == FIELD
        return isinstance(key, ast.Attribute) and key.attr == FIELD

    def visit_Dict(self, node: ast.Dict) -> None:
        for key in node.keys:
            self._add_if(key or node, self._names_field(key))
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and FIELD in node.value:
            lowered = node.value.lower()
            if "update" in lowered or "insert" in lowered:
                self._add(node)


def writers(file: str, source: str) -> list[Found]:
    """Записи хеша в тексте модуля."""
    visitor = Writers(file)
    visitor.visit(ast.parse(source))
    return visitor.found


def modules() -> list[tuple[str, str]]:
    """Модули обоих деревьев — пары «путь от корня, текст»; корень — по меткам и при вызове."""
    root = envguard.repo_root()
    found = []
    for tree in TREES:
        for path in sorted((root / tree).rglob("*.py")):
            found.append((path.relative_to(root).as_posix(), path.read_text("utf-8")))
    return found


def guard(texts: list[tuple[str, str]], listed: dict[tuple[str, str], str]) -> list[str]:
    """Находки стража: запись вне списка — с файлом, строкой и функцией; строка списка без
    записи — «строка списка лишняя»."""
    found = sorted(f for file, source in texts for f in writers(file, source))
    outside = [f"запись хеша вне списка: {f}" for f in found if (f.file, f.function) not in listed]
    seen = {(f.file, f.function) for f in found}
    extra = [f"строка списка лишняя: {file} {fn}" for file, fn in listed if (file, fn) not in seen]
    return outside + extra


def test_a687_the_writes_in_both_trees_are_the_list() -> None:
    """A687: обход читает оба дерева, `backend/src` и `backend/migrations`; на них — зелёный: в
    списке — функции main на день кода, что пишут хеш (разовый пароль и сброс командой Ч1.8а);
    объявления поля и проверка `CHECK` модели — не записи."""
    texts = modules()
    files = {file for file, _ in texts}
    assert {file.split("/")[1] for file in files} == {"src", "migrations"}
    assert {"backend/src/ai_geo_audit/access/models.py"} <= files
    assert guard(texts, LISTED) == []


def test_a687_each_of_the_twelve_writes_in_the_probe_is_named() -> None:
    """A687: модуль-проба в `backend/migrations/versions` — в функции `sneak` по записи
    `password_hash` каждого вида: присваивание полю и в кортеже, `setattr` строкой, ключ в
    `values(…)`, `dict(…)` и `User(…)`, ключ словаря строкой, полем `User.password_hash` и
    колонкой `users.c.password_hash`, SQL `UPDATE … SET password_hash` прописными и строчными,
    `INSERT INTO users (…, password_hash)` — красный, у каждой из двенадцати — файл, строка и
    `sneak`; у `calm` (чтение поля, `select`, ключ у вызова не записи, докстринг с `UPDATE`)
    находок нет."""
    found = writers(PROBE_PATH, PROBE)
    assert [(f.file, f.line, f.function) for f in found] == [
        (PROBE_PATH, line, "sneak") for line in range(6, 18)
    ]
    assert guard([*modules(), (PROBE_PATH, PROBE)], LISTED) == [
        f"запись хеша вне списка: {PROBE_PATH}:{line} sneak" for line in range(6, 18)
    ]


def test_a687_a_list_line_without_a_write_is_extra() -> None:
    """A687: список стража со строкой функции, которая хеш не пишет, — красный «строка списка
    лишняя»."""
    listed = {**LISTED, ("backend/src/ai_geo_audit/access/models.py", "User.actor"): "проба"}
    assert guard(modules(), listed) == [
        "строка списка лишняя: backend/src/ai_geo_audit/access/models.py User.actor"
    ]


def test_a_write_by_a_key_in_brackets_and_by_update_is_named() -> None:
    """Без номера: запись хеша в словарь значений — ключом в скобках (`values["password_hash"] = h`,
    так пишет перехеш входа Ч1.8б; тот же ключ полем модели и колонкой таблицы) и
    `values.update(password_hash=h)` — находка с файлом, строкой и функцией; чтение по ключу и
    запись другого ключа — нет."""
    assert [(f.file, f.line, f.function) for f in writers(PROBE_PATH, KEYED)] == [
        (PROBE_PATH, line, "sneak") for line in (4, 5, 6, 7)
    ]
