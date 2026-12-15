"""Обход маршрутов по дереву приложения — общий для A52 Ч1.3б и обходов Ч1.9: маршруты дерева с
полным путём и методами, судья одного ответа обхода A52.

Включённые роутеры раскрывает `fastapi.routing.iter_route_contexts`, `Mount` — сам обход (проба
3 Ч1.3б). Голый 401 договор отвечает отказом `signed-out` — поэтому «401» обхода — это и отказ
`signed-out` там, где ворота запрос пропустили: с пропуском или на открытом пути.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence

import httpx
from fastapi.routing import iter_route_contexts
from starlette.routing import BaseRoute, Mount

#: Параметр пути маршрута — обходы ставят на его место `1` (A52 Ч1.3б).
PATH_PARAM = re.compile(r"\{[^}]+\}")


def concrete(path: str) -> str:
    """Путь маршрута с `1` на месте каждого параметра — как у обхода A52 Ч1.3б."""
    return PATH_PARAM.sub("1", path)


def flatten(
    routes: Sequence[BaseRoute], prefix: str = ""
) -> Iterator[tuple[str, BaseRoute, set[str]]]:
    """Маршруты дерева с полным путём и методами; `Mount` раскрывается здесь. У маршрута вебсокета
    из включённого роутера путь контекста пуст — тогда путь самого маршрута."""
    for context in iter_route_contexts(routes):
        route = context.original_route
        if isinstance(route, Mount):
            yield from flatten(route.routes, prefix + route.path)
            continue
        path = context.path or getattr(route, "path", "")
        yield prefix + path, route, set(context.methods or ())


def forbids_extra(response: httpx.Response) -> bool:
    if response.status_code != 422:
        return False
    errors = response.json().get("errors", [])
    return {"loc": ["body", "zz_unknown"], "type": "extra_forbidden"} in errors


def judge(
    where: str, response: httpx.Response, *, passed: bool, listed: bool, body: bool
) -> list[str]:
    """Находки по одному ответу."""
    found = []
    if response.status_code == 401 or "www-authenticate" in response.headers:
        found.append(f"{where}: 401")
    if response.status_code >= 500:
        found.append(f"{where}: {response.status_code}")
    refused = response.headers.get("x-access-refusal") == "signed-out"
    if refused and passed:
        found.append(f"{where}: 401 с пропуском")
    elif refused and listed:
        found.append(f"{where}: 401 без пропуска на открытом пути")
    if not passed and not listed and not refused:
        found.append(f"{where}: вне списка без пропуска — {response.status_code}, а не 403")
    if body and passed and not refused and not forbids_extra(response):
        found.append(f"{where}: тело без запрета лишних полей")
    return found
