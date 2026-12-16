"""Обходы маршрутов `create_app()`: у каждого маршрута объявлен доступ — открытый путь с причиной,
маршрут входа из списка под `signed_in`, `working_user` или `needs(r)`; каждое право спрашивает
маршрут или стоит поимённым исключением с поставкой его маршрута; GET-маршруты базу не меняют.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

import api_probes as probes
import asyncpg
import authtools
import dbtools
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from fastapi import APIRouter, FastAPI, Security
from fastapi.dependencies.models import Dependant
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from routetools import concrete, flatten
from sqlalchemy import text

from ai_geo_audit.access.models import User
from ai_geo_audit.access.rights import Right
from ai_geo_audit.api import access
from ai_geo_audit.api.app import create_app
from ai_geo_audit.storage import session_scope

#: Права без маршрута — поимённо, с поставкой, что его маршрут принесёт. Маршрут с правом
#: снимает здесь свою строку: иначе оракул назовёт исключение лишним. `settings` сняла Ч2.3 —
#: справочник и наборы по HTTP (A1219), `keys` — Ч1.12б, ключи по HTTP (A1883).
EXCEPTIONS = {
    "users": "«Учётки по HTTP»",
    "journal": "Часть 12",
    "costs": "Часть 3",
}
TABLES = (
    "SELECT table_schema, table_name FROM information_schema.tables"
    " WHERE table_type = 'BASE TABLE' AND table_schema NOT IN ('pg_catalog', 'information_schema')"
    " ORDER BY 1, 2"
)


def calls(dependant: Dependant) -> Iterator[object]:
    """Все зависимости дерева маршрута — вызываемые объекты, вглубь."""
    for sub in dependant.dependencies:
        yield sub.call
        yield from calls(sub)


def declared(app: FastAPI) -> list[str]:
    """Находки объявления доступа: маршрут без объявленного доступа или под голым `signed_in` вне
    списка маршрутов входа — с методом и путём."""
    listed = dict(app.state.open_paths)
    found = []
    for path, route, methods in flatten(app.routes):
        tree = list(calls(route.dependant)) if hasattr(route, "dependant") else []
        guarded = any(isinstance(c, access.Needs) for c in tree) or access.working_user in tree
        for method in sorted(methods - {"HEAD"}):
            where = f"{method} {path}"
            if guarded:
                continue
            if access.signed_in in tree:
                if (method, path) not in access.SIGN_IN_ROUTES:
                    found.append(f"{where}: голый signed_in вне списка входа")
                continue
            if not listed.get(path, "").strip():
                found.append(f"{where}: доступ не объявлен")
    return found


def asked(app: FastAPI) -> set[str]:
    """Права, которые спрашивают маршруты приложения: поле `right` зависимостей `needs`."""
    return {
        str(c.right)
        for _, route, _ in flatten(app.routes)
        if hasattr(route, "dependant")
        for c in calls(route.dependant)
        if isinstance(c, access.Needs)
    }


def oracle(app: FastAPI, exceptions: dict[str, str]) -> list[str]:
    """Находки оракула прав: исключение, чьё право спрашивает маршрут, и право без маршрута и без
    исключения."""
    rights = asked(app)
    extra = [f"исключение лишнее: {r}" for r in sorted(exceptions) if r in rights]
    missing = [
        f"право без маршрута: {r}"
        for r in sorted(map(str, Right))
        if r not in rights | set(exceptions)
    ]
    return extra + missing


walk_probes = APIRouter(prefix="/api/probe/walk")


@walk_probes.get("/undeclared")
async def undeclared() -> dict[str, str]:
    return {}


@walk_probes.get("/bare")
async def bare(visitor: Annotated[access.Visitor, Security(access.signed_in)]) -> dict[str, str]:
    return {"visitor": visitor.name}


@walk_probes.get("/costs")
async def costs(visitor: Annotated[access.Visitor, Security(access.needs(Right.costs))]) -> dict:
    return {"visitor": visitor.name}


@walk_probes.get("/writes")
async def writes(visitor: Annotated[access.Visitor, Security(access.working_user)]) -> dict:
    """GET, который пишет строку, — дефект, который ловит обход GET."""
    async with session_scope() as session:
        await session.execute(
            text("INSERT INTO probe.owner (id) SELECT coalesce(max(id), 0) + 1 FROM probe.owner")
        )
    return {"visitor": visitor.name}


def with_probe(*paths: str) -> FastAPI:
    """`create_app()` с выбранными пробами обхода."""
    app = create_app()
    picked = APIRouter()
    for route in walk_probes.routes:
        if getattr(route, "path", "") in paths:
            picked.routes.append(route)
    app.include_router(picked)
    return app


def test_a656_every_route_of_create_app_declares_its_access() -> None:
    """A656: у `create_app()` каждый маршрут — открытый путь с причиной, маршрут входа из списка
    под `signed_in`, `working_user` или `needs(r)`: находок ноль."""
    assert declared(create_app()) == []


def test_a656_a_route_without_access_and_a_bare_signed_in_are_named() -> None:
    """A656: приложение тестов с пробой без объявления доступа и с пробой под голым `signed_in`
    вне списка входа — обход красный и называет метод и путь обеих."""
    app = with_probe("/api/probe/walk/undeclared", "/api/probe/walk/bare")
    assert declared(app) == [
        "GET /api/probe/walk/undeclared: доступ не объявлен",
        "GET /api/probe/walk/bare: голый signed_in вне списка входа",
    ]


def test_a657_rights_asked_by_routes_and_exceptions_are_exactly_all_rights() -> None:
    """A657, A1219, A1883: права, которые спрашивают маршруты `create_app()`, и поимённые
    исключения вместе — ровно все права `Right`; исключения — три, у каждого — поставка его
    маршрута: `users` — «Учётки по HTTP», `journal` — Часть 12, `costs` — Часть 3; `settings` и
    `keys` спрашивают маршруты — их исключений нет."""
    assert oracle(create_app(), EXCEPTIONS) == []
    assert {"settings", "keys"} <= asked(create_app())
    assert EXCEPTIONS == {
        "users": "«Учётки по HTTP»",
        "journal": "Часть 12",
        "costs": "Часть 3",
    }


def test_a657_an_exception_whose_right_has_a_route_is_extra() -> None:
    """A657: приложение тестов с `needs(costs)` при `costs` в исключениях — красный «исключение
    лишнее»."""
    app = with_probe("/api/probe/walk/costs")
    assert oracle(app, EXCEPTIONS) == ["исключение лишнее: costs"]


def test_a657_a_right_without_a_route_and_without_an_exception_is_named() -> None:
    """A657: право без маршрута и без исключения — красный, оракул называет право."""
    fewer = {r: where for r, where in EXCEPTIONS.items() if r != "costs"}
    assert oracle(create_app(), fewer) == ["право без маршрута: costs"]


async def snapshot() -> dict[str, list[str]]:
    """Содержимое всех таблиц тестовой базы — строки текстом, по порядку."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        found: dict[str, list[str]] = {}
        for schema, table in await conn.fetch(TABLES):
            rows = await conn.fetch(f'SELECT * FROM "{schema}"."{table}"')
            found[f"{schema}.{table}"] = sorted(repr(tuple(r)) for r in rows)
        return found
    finally:
        await conn.close()


async def get_walk(app: FastAPI, users: dict[str, User]) -> tuple[list[str], list[str]]:
    """Каждый GET-маршрут — с `pa`, `pm`, `pu`, `pn` и без пропуска; снимок всех таблиц до и
    после маршрута: пройденные пути и пути, после которых база другая."""
    walked, changed = [], []
    async with probes.client(app) as http:
        for path, _route, methods in flatten(app.routes):
            if "GET" not in methods:
                continue
            target = concrete(path)
            before = await snapshot()
            for sent in [*(authtools.pass_of(users[w]) for w in "amun"), {}]:
                await http.get(target, headers=sent)
            walked.append(path)
            if await snapshot() != before:
                changed.append(path)
    return walked, changed


async def test_a658_get_routes_do_not_change_the_database(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A658: обход GET — каждый GET-маршрут `create_app()` в режиме `test` с `pa`, `pm`, `pu`,
    `pn` и без пропуска: содержимое всех таблиц тестовой базы до и после — одно; обход прошёл не
    меньше `/api/health` и `/api/auth/me`."""
    walked, changed = await get_walk(create_app(), accounts)
    assert {"/api/health", "/api/auth/me"} <= set(walked)
    assert changed == []


async def test_a658_a_get_that_writes_is_named_by_its_path(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A658: приложение тестов с пробой GET, которая пишет строку, — обход красный с её путём."""
    _walked, changed = await get_walk(with_probe("/api/probe/walk/writes"), accounts)
    assert changed == ["/api/probe/walk/writes"]
