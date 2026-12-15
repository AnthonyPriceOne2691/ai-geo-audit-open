"""Выдуманный справочник Ф примеров Ч2.3 (A1190–A1219) поверх `reference_sample.row`, учётка `us`
и помощники справочника и наборов по HTTP.

Ф — редакция 1 из файла, проверки `91`–`94` по месту: у `91` область «сайт», доли нет, важность
«Критично»; у `92` доля `37`, важность «Важно», порог `max_seconds` `3` с пределами единицы
секунд (0.1–60). `us` — Юзер с личным правом «Основные настройки» (`settings`), остальные учётки —
`authtools`. Редакции и наборы до запроса ставят сырые вставки мимо кода сервиса. Ожидания тестов —
литералами спеки (L317), а не словарями модулей.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

import api_probes as probes
import asyncpg
import authtools
import dbtools
import httpx
import pytest
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from reference_sample import insert_all, row
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.access.models import User
from ai_geo_audit.access.rights import Role

#: Ф: `91` — «сайт», «Критично», без доли; `92` — доля `37`, порог `max_seconds` `3` с.
ROWS = [
    row("91", importance="critical", scope="site", share_percent=None),
    row("92", params=[{"name": "max_seconds", "value": Decimal("3"), "unit": "s"}]),
    row("93"),
    row("94"),
]
#: Редакция 1 Ф из файла — вход `insert_all`.
F = [{"rows": ROWS, "number": 1}]
#: Почта `us` — зона `.test`, как у `authtools.EMAILS`.
US = "us@example.test"
#: Слова отказов Ч2.3 — литералами спеки.
NOT_LOADED = "Справочник не загружен — его загружает инженер"
REJECTED = "Изменение не принято — причины в списке"
TOO_MANY = "Слишком много правок — попробуйте позже"
CONFLICT = "Это уже изменено — обновите страницу"
#: Фраза отказа права «Основные настройки» — спека Ч1.7в.
NO_SETTINGS = "Действие «Основные настройки» не выдано этой учётке — права выдаёт Админ"
#: Ключи строки `checks` и карточки — ровно из договора спеки.
CHECK_KEYS = {
    "code",
    "position",
    "block",
    "name",
    "method",
    "coverage",
    "importance",
    "scope",
    "share_percent",
    "params",
}
CARD_KEYS = CHECK_KEYS | {"norm", "error", "recommendation"}


async def load() -> None:
    """Ф в тестовой базе: редакция 1 из файла, активна."""
    await insert_all(F)


async def seed_us(engine: AsyncEngine, password_hash: str) -> User:
    """`us` одной фиксацией: Юзер, личное право `settings`, пароль `P`."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        found = User(
            email=US, role=Role.user, rights={"settings": True}, password_hash=password_hash
        )
        session.add(found)
        await session.commit()
    return found


@pytest.fixture
async def people(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    hashes: dict[str, str],  # noqa: F811 -- фикстура
) -> dict[str, User]:
    """`a`, `m`, `u`, `n` из `authtools` и `us` — в тестовой базе."""
    return accounts | {"us": await seed_us(committed, hashes["P"])}


def client() -> httpx.AsyncClient:
    """Клиент `create_app()` с настоящими воротами."""
    return probes.client(authtools.app())


def edit(code: str, field: str, value: object) -> dict[str, object]:
    """Правка тела справочника."""
    return {"code": code, "field": field, "value": value}


async def fetch(query: str, *args: object) -> list[tuple[Any, ...]]:
    """Строки запроса своим соединением тестовой базы — кортежами."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return [tuple(found) for found in await conn.fetch(query, *args)]
    finally:
        await conn.close()


async def revisions() -> list[tuple[int, str, str]]:
    """(номер, статус, источник) всех редакций по номеру."""
    query = "SELECT number, status, source FROM reference_revisions ORDER BY number"
    return [(number, status, source) for number, status, source in await fetch(query)]


async def row_of(number: int, code: str) -> tuple[str, Decimal | None, list[tuple[str, Decimal]]]:
    """Важность, доля и пороги (имя, значение) строки `code` редакции `number`."""
    query = (
        "SELECT c.importance, c.share_percent, p.name, p.value FROM reference_checks c"
        " JOIN reference_revisions r ON r.id = c.revision_id"
        " LEFT JOIN reference_params p ON p.check_id = c.id"
        " WHERE r.number = $1 AND c.code = $2 ORDER BY p.name"
    )
    found = await fetch(query, number, code)
    params = [(name, value) for _, _, name, value in found if name is not None]
    return found[0][0], found[0][1], params


async def journal(*actions: str) -> list[tuple[str | None, str, str | None, dict[str, Any]]]:
    """Записи журнала действий `actions` (все — без них) по порядку: автор, действие, предмет,
    подробности."""
    query = "SELECT author, action, subject, details FROM audit_log ORDER BY id"
    return [
        (author, action, subject, json.loads(details) if isinstance(details, str) else details)
        for author, action, subject, details in await fetch(query)
        if not actions or action in actions
    ]


def reasons(response: httpx.Response) -> list[str]:
    """Тексты причин `rejected` по порядку; у каждой `field` — `null` (спека)."""
    found = response.json()["reasons"]
    assert all(set(item) == {"field", "text"} and item["field"] is None for item in found)
    return [item["text"] for item in found]


def shaped(response: httpx.Response, kind: str) -> list[str]:
    """Что не так с ответом вида `kind` против образца файла договора; пусто — по образцу: код,
    заголовки образца (у шаблона `header_patterns` — по шаблону), тело без `reasons`; у `reasons`
    ключи каждой причины — `reasons_item_keys` образца."""
    sample = probes.sample(kind)
    patterns = sample.get("header_patterns", {})
    problems = [] if response.status_code == sample["status"] else [f"код {response.status_code}"]
    for name, value in sample["headers"].items():
        got = response.headers.get(name)
        fits = re.fullmatch(patterns[name], got or "") if name in patterns else got == value
        problems += [] if fits else [f"{name}: {got!r}"]
    body = dict(response.json())
    found = body.pop("reasons", None)
    expected = {k: v for k, v in sample["body"].items() if k != "reasons"}
    problems += [] if body == expected else [f"тело {body}"]
    keys = sample.get("reasons_item_keys")
    if keys is not None and (not found or any(sorted(item) != keys for item in found)):
        problems.append(f"reasons {found}")
    if keys is None and found is not None:
        problems.append("reasons у вида без причин")
    return problems


def numbers(items: Sequence[Mapping[str, Any]], key: str = "code") -> list[Any]:
    """Значения ключа `key` у элементов по порядку."""
    return [item[key] for item in items]
