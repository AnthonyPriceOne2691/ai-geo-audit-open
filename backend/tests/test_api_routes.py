"""Обход маршрутов (A52): каждый маршрут дерева приложения открыт по списку или закрыт воротами,
401 нет нигде, у каждой схемы тела — запрет лишних полей; маршрут вебсокета — находка.

Обход идёт по дереву приложения, а не по схеме API: включённые роутеры раскрывает
`fastapi.routing.iter_route_contexts`, `Mount` — сам обход (проба 3). Голый 401 договор отвечает
отказом `signed-out` — поэтому «401» обхода — это и отказ `signed-out` там, где ворота запрос
пропустили: с пропуском или на открытом пути. Ноль маршрутов — находка, а не зелёный.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

import api_probes as probes
import authtools
import dbtools
import passtools
import pytest
from authtools import hashes  # noqa: F401 -- фикстура по имени
from fastapi import FastAPI
from fastapi.routing import APIWebSocketRoute
from routetools import concrete, flatten, judge
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from starlette.routing import WebSocketRoute
from test_api_walks import calls

from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import issue_pass
from ai_geo_audit.access.rights import Role
from ai_geo_audit.api import access
from ai_geo_audit.api.app import create_app

PASS = {"X-Access-Token": probes.PASS}
Sent = Callable[[], Awaitable[dict[str, str]]]


async def probe_pass() -> dict[str, str]:
    """Тестовый пропуск подставной проверки — у приложений тестов."""
    return PASS


@dataclass
class Walk:
    """Итог обхода: находки с методом и путём, число маршрутов и запросов, пройденные пути."""

    findings: list[str] = field(default_factory=list)
    routes: int = 0
    requests: int = 0
    paths: list[str] = field(default_factory=list)


async def walk(app: FastAPI, sent: Sent = probe_pass) -> Walk:
    """Каждый метод каждого маршрута — без пропуска и с тестовым пропуском, свежим к каждому
    запросу; параметры пути — `1`; маршруту с телом — `{"zz_unknown": 1}`. Список открытых — у
    собранного приложения."""
    listed = dict(getattr(app.state, "open_paths", {}))
    result = Walk()
    routes = list(flatten(app.routes))
    result.routes = len(routes)
    if not routes:
        result.findings.append("ноль маршрутов")
    async with probes.client(app) as http:
        for path, route, methods in routes:
            result.paths.append(path)
            if isinstance(route, APIWebSocketRoute | WebSocketRoute):
                result.findings.append(f"WEBSOCKET {path}: вебсокет мимо ворот")
                continue
            target = concrete(path)
            body = getattr(route, "body_field", None) is not None
            for method in sorted(methods):
                for passed in (False, True):
                    result.requests += 1
                    response = await http.request(
                        method,
                        target,
                        headers=await sent() if passed else {},
                        json={"zz_unknown": 1} if body else None,
                    )
                    result.findings += judge(
                        f"{method} {path}",
                        response,
                        passed=passed,
                        listed=path in listed,
                        body=body,
                    )
    result.findings += [
        f"список: {path} без маршрута" for path in listed if path not in result.paths
    ]
    return result


async def admin_pass(engine: AsyncEngine, admin_hash: str) -> Sent:
    """Учётка Админа в тестовой базе фиксацией; пропуск — свежий к каждому запросу по счётчику
    сеансов из базы: выход обхода гасит прежние."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        await session.execute(authtools.SETVAL)
        admin = User(email="a@example.test", role=Role.admin, password_hash=admin_hash)
        session.add(admin)
        await session.commit()

    async def fresh() -> dict[str, str]:
        admin.session_epoch = await authtools.epoch_of(engine, admin)
        return {"X-Access-Token": issue_pass(admin)}

    return fresh


async def test_a52_every_route_of_the_app_is_listed_or_gated(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    committed: AsyncEngine,
    hashes: dict[str, str],  # noqa: F811 -- фикстура
) -> None:
    """A52: обход по дереву `create_app()` с настоящей проверкой пропуска, в `dev` и в `prod`:
    тестовый пропуск — `issue_pass` учётки Админа тестовой базы, свежий к каждому запросу (выход
    гасит прежние); список открытых — у собранного приложения: находок ноль — ни 401, ни
    `WWW-Authenticate`, ни 500, у каждой строки списка есть маршрут. В `dev` — 36 маршрутов и 78
    запросов (к `GET` у схемы и консолей Starlette добавляет `HEAD`), в `prod` — 33 и 66.
    Обход включает маршруты входа, формы создания и её прогноза (Ч3.11, Ч3.7), списка, карточки,
    создания аудита по ключу и скачивания книги, здоровья, 14 маршрутов Ч2.3 (A1219) и семь
    настроек и ключей Ч1.12б (A1883). Каждый метод проверяется с пропуском и без него.
    Проверка «путь вне списка
    без пропуска — 403» идёт на маршрутах входа."""
    probes.use_database(monkeypatch, dbtools.own_url())
    passtools.use_secret(monkeypatch, passtools.S)
    fresh = await admin_pass(committed, hashes["P"])
    dev = await walk(create_app(), fresh)
    probes.prod_settings(monkeypatch, tmp_path)
    in_production = create_app()
    probes.use_database(monkeypatch, dbtools.own_url())
    prod = await walk(in_production, fresh)
    print(
        f"A52: dev — маршрутов {dev.routes}, запросов {dev.requests}; "
        f"prod — маршрутов {prod.routes}, запросов {prod.requests}"
    )
    assert (dev.findings, dev.routes, dev.requests) == ([], 36, 78)
    assert (prod.findings, prod.routes, prod.requests) == ([], 33, 66)


DEFECTS = [
    ("bearer", "GET /api/defect/bearer: 401 с пропуском"),
    ("oauth2", "GET /api/defect/oauth2: 401 с пропуском"),
    ("api-key-open", "GET /api/defect/api-key-open: 401 без пропуска на открытом пути"),
    ("raise-401", "GET /api/defect/raise-401: 401 с пропуском"),
    ("loose-body", "POST /api/defect/loose-body: тело без запрета лишних полей"),
    ("list-typo", "список: /api/heath без маршрута"),
    ("websocket", "WEBSOCKET /api/defect/websocket: вебсокет мимо ворот"),
    ("empty", "ноль маршрутов"),
]


@pytest.mark.parametrize(("name", "defect"), DEFECTS, ids=[d[0] for d in DEFECTS])
async def test_a52_each_defect_probe_is_named_exactly(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    defect: str,
    committed: AsyncEngine,
    hashes: dict[str, str],  # noqa: F811 -- фикстура
) -> None:
    """A52: приложения тестов с одним дефектом — `HTTPBearer()`, `OAuth2PasswordBearer`,
    `APIKeyHeader` на открытом пути (проба 5), маршрут бросает 401, тело без запрета лишних полей,
    строка списка без маршрута, маршрут вебсокета, ноль маршрутов: обход называет ровно свой
    дефект, с методом и путём. Проверка пропуска — настоящая, как у обхода `create_app()`: с
    подставной продление и выход отвечали бы `signed-out` на пропуск, которого нет в базе."""
    probes.use_database(monkeypatch, dbtools.own_url())
    passtools.use_secret(monkeypatch, passtools.S)
    fresh = await admin_pass(committed, hashes["P"])
    found = (await walk(probes.defect_app(name, access.visitor_for), fresh)).findings
    assert found == [defect]


async def test_a52_routes_without_defects_are_all_found_and_clean(
    monkeypatch: pytest.MonkeyPatch,
    committed: AsyncEngine,
    hashes: dict[str, str],  # noqa: F811 -- фикстура
) -> None:
    """A52: маршруты во включённом роутере, в роутере, включённом в роутер, внутри `Mount`, со
    скрытой схемой и с телом на базе схем запросов найдены все и без находок: без пропуска — 403
    `signed-out`, у маршрута с телом — 422 `extra_forbidden` на `["body", "zz_unknown"]`. Обход
    по схеме API не увидел бы скрытого, по `app.routes` без раскрытия — включённого и вложенного.
    Проверка пропуска — настоящая, как у дефектов."""
    probes.use_database(monkeypatch, dbtools.own_url())
    passtools.use_secret(monkeypatch, passtools.S)
    fresh = await admin_pass(committed, hashes["P"])
    result = await walk(probes.clean_app(access.visitor_for), fresh)
    assert result.findings == []
    assert [path for path in probes.CLEAN_PATHS if path not in result.paths] == []


#: Маршруты Ч2.3 — договор спеки: пять чтений и девять записей (метод, путь).
READS = {
    ("GET", "/api/reference"),
    ("GET", "/api/reference/checks/{code}"),
    ("GET", "/api/sets"),
    ("GET", "/api/sets/catalog"),
    ("GET", "/api/sets/{set_id}"),
}
WRITES = {
    ("POST", "/api/reference/preview"),
    ("POST", "/api/reference/changes"),
    ("POST", "/api/sets"),
    ("POST", "/api/sets/{set_id}/draft"),
    ("POST", "/api/sets/{set_id}/discard"),
    ("POST", "/api/sets/{set_id}/publish"),
    ("POST", "/api/sets/{set_id}/archive"),
    ("POST", "/api/sets/copies"),
    ("POST", "/api/sets/{set_id}/description"),
}


def test_a1219_reference_and_sets_routes_are_exactly_the_contract() -> None:
    """A1219: из маршрутов `create_app()` под `/api/reference` и `/api/sets` — ровно пять чтений и
    девять записей договора, ни одного сверх; у каждой записи — `needs(settings)`, у чтения —
    `working_user` без права."""
    found: dict[tuple[str, str], tuple[set[str], bool]] = {}
    for path, route, methods in flatten(create_app().routes):
        if not path.startswith(("/api/reference", "/api/sets")):
            continue
        tree = list(calls(route.dependant))
        rights = {str(c.right) for c in tree if isinstance(c, access.Needs)}
        for method in methods - {"HEAD"}:
            found[(method, path)] = (rights, access.working_user in tree)
    assert set(found) == READS | WRITES
    assert {key: found[key][0] for key in WRITES} == {key: {"settings"} for key in WRITES}
    assert {key: found[key] for key in READS} == dict.fromkeys(READS, (set(), True))


#: Маршруты Ч1.12б — договор спеки: два чтения и пять записей (метод, путь) и право каждого.
SETTINGS_AND_KEYS = {
    ("GET", "/api/settings"): {"settings"},
    ("POST", "/api/settings/audits-parallel"): {"settings"},
    ("POST", "/api/settings/audit-locales"): {"settings"},
    ("POST", "/api/settings/score-rule"): {"settings"},
    ("GET", "/api/keys"): {"keys"},
    ("POST", "/api/keys/{name}"): {"keys"},
    ("POST", "/api/keys/{name}/drop"): {"keys"},
}


def test_a1883_settings_and_key_routes_are_exactly_the_contract() -> None:
    """A1883: из маршрутов `create_app()` под `/api/settings` и `/api/keys` — ровно два чтения и
    пять записей договора, ни одного сверх; `needs(settings)` — у четырёх, `needs(keys)` — у
    трёх."""
    found = {
        (method, path): {
            str(c.right) for c in calls(route.dependant) if isinstance(c, access.Needs)
        }
        for path, route, methods in flatten(create_app().routes)
        if path.startswith(("/api/settings", "/api/keys"))
        for method in methods - {"HEAD"}
    }
    assert found == SETTINGS_AND_KEYS
