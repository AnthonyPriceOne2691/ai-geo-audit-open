"""Страж записи статуса (Ч3.9б; A966): статус аудита пишут только `change_status` и
`insert_audit`, строку журнала смен статуса — только триггер базы. Тест читает `backend/src`
деревом `ast` от корня копии (`envguard.ROOT`): под mutmut пакет переписан и имена функций в нём
другие. Запись в `audits` — `update` или `insert` над `Audit` или `Audit.__table__`, с приставкой
модуля и без (`sa.update(Audit)`, `postgresql.insert(Audit)`, `Audit.__table__.update()`), и имя,
которому такую запись присвоили в модуле. Запись статуса — ключ `status`, `"status"` или
`Audit.status` у `.values()` такой записи или в параметрах `execute(запись, параметры)` (bulk ORM),
присваивание атрибуту `status` любого объекта (тип `ast` не знает — строже), `setattr` строкой,
текст SQL `UPDATE` и `INSERT INTO` в `audits` (и `public.`, и в кавычках) со `status`. Развёртка
`**`, словарь в переменной и параметры не литералом ключей не показывают — место должно стоять в
одном из поимённых списков (решение ведущей 2026-12-11). Строка списка без записи — «лишняя».
Подставные модули — во временной папке. Создание объектом `Audit(status=…)` страж не судит — это
не смена статуса (решение ведущей 2026-12-11)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import envguard
import pytest

#: Места записи статуса: путь от пакета и функция.
STATUS_WRITERS = frozenset(
    {("audits/status.py", "change_status"), ("audits/create.py", "insert_audit")}
)
#: Развёртки без статуса, с причиной: этап и причина задачи Ч3.3б; счёт возвратов, срок
#: продолжения и причина возврата Ч3.4 — статус там меняет `change_status`.
SPREADS = frozenset({("worker/stages.py", "_write"), ("audits/returns.py", "_put")})
#: Таблица в тексте SQL: после `TABLE` и `ONLY` и без них, со схемой `public.` и без, в кавычках
#: и без.
TABLE = r'(?:\s+table)?(?:\s+only)?\s+(?:"?public"?\.)?"?{}"?(?!\w)'
SQL = re.compile(r"(?is)\b(?:update|insert\s+into)" + TABLE.format("audits") + r".*\bstatus\b")
JOURNAL_SQL = re.compile(
    r"(?is)\b(?:insert\s+into|update|delete\s+from|truncate)" + TABLE.format("audit_transitions")
)
WRITES = frozenset({"update", "insert"})
JOURNAL_WRITES = WRITES | {"delete"}
Keys = list[ast.expr | str | None]


def _name(node: ast.expr) -> str:
    """Имя вызываемого: `update` и у `update(…)`, и у `sa.update(…)`."""
    return node.id if isinstance(node, ast.Name) else getattr(node, "attr", "")


def _model(node: ast.expr | None, name: str) -> bool:
    """Узел — модель `name` или её `__table__`."""
    if isinstance(node, ast.Attribute) and node.attr == "__table__":
        node = node.value
    return isinstance(node, ast.Name) and node.id == name


def _write_head(call: ast.Call, model: str, verbs: frozenset[str] = WRITES) -> bool:
    """`update(M)`, `insert(M)` с приставкой модуля и без, над `M` или `M.__table__`, и
    `M.__table__.update()`."""
    head = call.func
    if _name(head) not in verbs:
        return False
    if isinstance(head, ast.Attribute) and _model(head.value, model):
        return True
    return bool(call.args) and _model(call.args[0], model)


def _audits_write(node: ast.expr, statements: frozenset[str]) -> bool:
    """Выражение — запись в `audits`: цепочка с головой записи или имя, которому её присвоили."""
    while isinstance(node, ast.Attribute | ast.Call):
        if isinstance(node, ast.Call):
            if _write_head(node, "Audit"):
                return True
            node = node.func
        else:
            node = node.value
    return isinstance(node, ast.Name) and node.id in statements


def _statements(tree: ast.Module) -> frozenset[str]:
    """Имена, которым в модуле присвоена запись в `audits`, — до неподвижной точки:
    `q = update(Audit)`, затем `r = q.where(…)`."""
    names: frozenset[str] = frozenset()
    while True:
        found = {
            target.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None
            if _audits_write(node.value, names)
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
            if isinstance(target, ast.Name)
        }
        if found <= names:
            return names
        names |= found


def _status_key(key: ast.expr | str | None) -> bool:
    if isinstance(key, ast.Constant):
        return key.value == "status"
    return key == "status" or (isinstance(key, ast.Attribute) and key.attr == "status")


def _key_kinds(keys: Keys) -> list[str]:
    """Ключи записи: статус — «статус»; развёртка или ключи не литералом — «развёртка»."""
    return ["статус"] * any(map(_status_key, keys)) + ["развёртка"] * (None in keys)


def _param_keys(params: ast.expr) -> Keys:
    """Ключи параметров `execute(запись, параметры)`: словарь или список словарей литералом."""
    rows = params.elts if isinstance(params, ast.List | ast.Tuple) else [params]
    return [key for row in rows for key in (row.keys if isinstance(row, ast.Dict) else [None])]


def _call_kinds(call: ast.Call, statements: frozenset[str]) -> list[str]:
    """Вызов: `.values()` записи в `audits` или `execute(запись, параметры)` — по ключам;
    `setattr` строкой `"status"`; `insert`, `update`, `delete` над `AuditTransition` или его
    объект — журнал."""
    head = call.func
    values = isinstance(head, ast.Attribute) and head.attr == "values"
    if values and _audits_write(getattr(head, "value", head), statements):
        dicts = [arg for arg in call.args if isinstance(arg, ast.Dict)]
        loose: Keys = [None for arg in call.args if not isinstance(arg, ast.Dict)]
        words: Keys = [word.arg for word in call.keywords]
        return _key_kinds(words + loose + [k for d in dicts for k in d.keys])
    if len(call.args) > 1 and _audits_write(call.args[0], statements):
        return _key_kinds(_param_keys(call.args[1]))
    name = _name(head)
    if name == "setattr" and len(call.args) > 1 and _status_key(call.args[1]):
        return ["статус"]
    journal = name == "AuditTransition" or _write_head(call, "AuditTransition", JOURNAL_WRITES)
    return ["журнал"] * journal


def _kinds(node: ast.AST, statements: frozenset[str]) -> list[str]:
    """Что пишет узел: «статус», «развёртка», «журнал»."""
    if isinstance(node, ast.Call):
        return _call_kinds(node, statements)
    if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return ["статус" for t in targets if isinstance(t, ast.Attribute) and t.attr == "status"]
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return ["статус"] * bool(SQL.search(node.value)) + ["журнал"] * bool(
            JOURNAL_SQL.search(node.value)
        )
    return []


def problems(package: Path) -> list[str]:
    """Записи вне списков — «путь:строка что»; затем строки списков без записи — «лишняя»."""
    said: list[str] = []
    seen: dict[tuple[str, str], set[str]] = {}
    for path in sorted(package.rglob("*.py")):
        place = path.relative_to(package).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        statements = _statements(tree)
        owner: dict[int, str] = {}
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                owner |= {id(inner): function.name for inner in ast.walk(function)}
        for node in ast.walk(tree):
            where = (place, owner.get(id(node), "-"))
            for kind in _kinds(node, statements):
                seen.setdefault(where, set()).add(kind)
                listed = where in STATUS_WRITERS or (kind == "развёртка" and where in SPREADS)
                if kind == "журнал" or not listed:
                    said.append(f"{place}:{getattr(node, 'lineno', 0)} {kind}")
    unused = [w for w in STATUS_WRITERS if not seen.get(w, set()) & {"статус", "развёртка"}]
    unused += [w for w in SPREADS if "развёртка" not in seen.get(w, set())]
    return said + [f"лишняя: {path} {name}" for path, name in sorted(unused)]


def test_a966_only_the_named_places_write_the_status() -> None:
    """A966: страж на настоящем `backend/src` — зелёный. До переноса Ч3.3б строка `_write`
    списка развёрток — «лишняя»: так задумано (план, T3)."""
    assert problems(envguard.ROOT / "backend" / "src" / "ai_geo_audit") == []


LISTED = {
    "audits/status.py": "async def change_status():\n    update(Audit).values(status=1)\n",
    "audits/create.py": "async def insert_audit():\n    insert(Audit).values(**columns)\n",
    "worker/stages.py": "async def _write():\n    update(Audit).values(**given)\n",
    "audits/returns.py": "async def _put():\n    update(Audit).values(**columns)\n",
}


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("x = 1\n", []),
        ("def f():\n    update(Audit).where(a).values(status=s)\n", ["m.py:2 статус"]),
        ("def f():\n    update(Audit).values({'status': s})\n", ["m.py:2 статус"]),
        ("def f():\n    insert(Audit).values({Audit.status: s})\n", ["m.py:2 статус"]),
        ("def f():\n    Audit.__table__.update().values(status=s)\n", ["m.py:2 статус"]),
        ("q = text('UPDATE audits SET status = :s')\n", ["m.py:1 статус"]),
        ("q = 'insert into audits (domain, status)'\n", ["m.py:1 статус"]),
        ("q = text('UPDATE audits SET stage = :s')\n", []),
        ("def f():\n    insert(AuditTransition).values(audit_id=1)\n", ["m.py:2 журнал"]),
        ("s.add(AuditTransition(audit_id=1))\n", ["m.py:1 журнал"]),
        ("q = 'DELETE FROM audit_transitions'\n", ["m.py:1 журнал"]),
        ("def f(a):\n    a.status = 'done'\n", ["m.py:2 статус"]),
        ("setattr(a, 'status', 'done')\n", ["m.py:1 статус"]),
        ("def f():\n    update(Audit).values(**given)\n", ["m.py:2 развёртка"]),
        ("def f():\n    update(Audit).values({**given})\n", ["m.py:2 развёртка"]),
        ("def f():\n    update(Audit).values(stage=s)\n", []),
        ("def f():\n    sa.update(Audit).values(status=s)\n", ["m.py:2 статус"]),
        ("def f():\n    postgresql.insert(Audit).values(status=s)\n", ["m.py:2 статус"]),
        ("def f():\n    update(Audit.__table__).values(status=s)\n", ["m.py:2 статус"]),
        (
            "def f():\n    q = update(Audit)\n    r = q.where(a)\n    r.values(status=s)\n",
            ["m.py:4 статус"],
        ),
        ("def f():\n    update(Audit).values(changes)\n", ["m.py:2 развёртка"]),
        ("def f(s):\n    s.execute(update(Audit), [{'id': 1, 'status': 2}])\n", ["m.py:2 статус"]),
        ("def f(s):\n    s.execute(sa.update(Audit), {'status': 2})\n", ["m.py:2 статус"]),
        ("def f(s):\n    s.execute(update(Audit), rows)\n", ["m.py:2 развёртка"]),
        ("def f(s):\n    s.execute(update(Audit), [{'id': 1, 'stage': 2}])\n", []),
        ("def f(s):\n    s.execute(insert(CheckSetItem), [{'status': 2}])\n", []),
        ("q = 'UPDATE public.audits SET status = 1'\n", ["m.py:1 статус"]),
        ("q = 'update \"audits\" set status = 1'\n", ["m.py:1 статус"]),
        ("q = 'UPDATE audit_steps SET status = 1'\n", []),
        ("def f():\n    sa.delete(AuditTransition)\n", ["m.py:2 журнал"]),
        ("def f():\n    AuditTransition.__table__.delete()\n", ["m.py:2 журнал"]),
        ("q = 'TRUNCATE public.\"audit_transitions\"'\n", ["m.py:1 журнал"]),
        ("q = 'UPDATE ONLY audits SET status = 1'\n", ["m.py:1 статус"]),
        ("q = 'TRUNCATE TABLE audit_transitions'\n", ["m.py:1 журнал"]),
        ("q = 'DELETE FROM ONLY public.audit_transitions'\n", ["m.py:1 журнал"]),
    ],
)
def test_a966_each_write_outside_the_lists_is_red_with_its_line(
    tmp_path: Path, body: str, expected: list[str]
) -> None:
    """A966: подставной модуль рядом с местами списков — красный с файлом и строкой на каждый
    образец спеки и на развёртку; запись без статуса и SQL без него — зелёный."""
    for place, text in LISTED.items():
        (tmp_path / place).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / place).write_text(text, encoding="utf-8")
    (tmp_path / "m.py").write_text(body, encoding="utf-8")
    assert problems(tmp_path) == expected


def test_a966_a_list_row_without_a_write_is_extra(tmp_path: Path) -> None:
    """A966: строка списка без записи — красный «лишняя»: место ушло, список остался."""
    (tmp_path / "audits").mkdir()
    (tmp_path / "audits" / "status.py").write_text("async def change_status():\n    pass\n")
    assert problems(tmp_path) == [
        "лишняя: audits/create.py insert_audit",
        "лишняя: audits/returns.py _put",
        "лишняя: audits/status.py change_status",
        "лишняя: worker/stages.py _write",
    ]
