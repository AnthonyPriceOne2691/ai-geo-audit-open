"""Настройки и ключи по HTTP (Ч1.12б, A1860–A1884): учётки примеров, приложение в области
`lifespan`, вызовы маршрутов, прямые записи мимо маршрутов и чтение таблиц.

Учётки — `a` (Админ), `m` (Руководитель), `u` (Юзер), `us` и `uk` — Юзеры с личным правом
`settings` и `keys`, `n` — Админ с разовым паролем. Умолчание аудитов одновременно — 3, предел —
10, как в «Общем» спеки. Значения ключей — метки `masterkeys.marker`, файлы мастер-ключа —
временные. Ожидания — литералами спеки (L317).
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import Any

import asyncpg
import authtools
import dbtools
import entrytools
import httpx
import masterkeys
import params_sample
import pytest
import redistools
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from reference_http_sample import fetch, people  # noqa: F401 -- фикстура по имени
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.access.models import User
from ai_geo_audit.access.rights import Role
from ai_geo_audit.settings import keys

SETTINGS = "/api/settings"
PARALLEL = "/api/settings/audits-parallel"
LOCALES = "/api/settings/audit-locales"
RULE = "/api/settings/score-rule"
KEYS = "/api/keys"
UK = "uk@example.test"
WRONG = "wrong-guess-7f3a9c"
#: «Общее» спеки: `AUDIT_PARALLEL_DEFAULT` 3, `AUDIT_PARALLEL_MAX` 10.
THREE = replace(params_sample.ONE, parallel_default=3, parallel_max=10)
#: Реестр ключей по порядку: имя и слово.
WORDS = [
    ("openai", "OpenAI"),
    ("anthropic", "Claude"),
    ("gemini", "Gemini"),
    ("perplexity", "Perplexity"),
    ("ahrefs", "Ahrefs"),
    ("pagespeed", "PageSpeed Insights"),
]
#: Новые действия журнала.
ACTIONS = (
    "setting_changed",
    "key_set",
    "key_dropped",
    "keys_rekeyed",
    "password_confirm_failed",
)
#: Настройки без строк в базе — ответ чтения целиком.
EMPTY = {"problem": None, "changed_at": None, "changed_by": None}
DEFAULT_PARALLEL = {"word": "Аудитов одновременно", "value": 3, "version": 0, **EMPTY}
DEFAULT_PARALLEL |= {"min": 1, "max": 10, "copies": 3}
DEFAULT_LOCALES = {"word": "Страны и языки аудита", "value": [], "version": 0, **EMPTY}
DEFAULT_LOCALES |= {"max_pairs": 300}
#: «Правило оценки» без строк в базе — из окружения процесса; уровни — по убыванию важности.
RULE_ONE = {"weights": {"critical": 9, "important": 5, "low": 4}, "middle_share": "0.375"}
RULE_TWO = {"weights": {"critical": 8, "important": 7, "low": 5}, "middle_share": "0.625"}
DEFAULT_RULE = {"word": "Правило оценки", "value": RULE_ONE, "version": 0, **EMPTY}
DEFAULT_RULE |= {"levels": ["critical", "important", "low"]}
VERSION = "INSERT INTO setting_versions (name, version, value) VALUES ($1, $2, $3::jsonb)"
KEY_ROWS = "SELECT name, master_id, fingerprint, hint, set_at, ciphertext FROM service_keys"


@dataclass(frozen=True)
class Api:
    """Приложение в области `lifespan` и учётки; у каждого вызова пропуск свежий."""

    http: httpx.AsyncClient
    people: dict[str, User]

    async def get(self, path: str, who: str) -> httpx.Response:
        return await self.http.get(path, headers=authtools.pass_of(self.people[who]))

    async def post(self, path: str, who: str, body: object) -> httpx.Response:
        headers = authtools.pass_of(self.people[who])
        return await self.http.post(path, json=body, headers=headers)

    async def parallel(self, expected: object, value: object, who: str = "m") -> httpx.Response:
        return await self.post(PARALLEL, who, {"expected": expected, "value": value})

    async def locales(self, expected: object, value: object, who: str = "m") -> httpx.Response:
        return await self.post(LOCALES, who, {"expected": expected, "value": value})

    async def rule(self, expected: object, value: object, who: str = "m") -> httpx.Response:
        return await self.post(RULE, who, {"expected": expected, "value": value})

    async def set_key(
        self,
        expected: str | None,
        value: str,
        *,
        name: str = "openai",
        password: str = authtools.P,
        who: str = "a",
    ) -> httpx.Response:
        body = {"expected": expected, "value": value, "password": password}
        return await self.post(f"{KEYS}/{name}", who, body)

    async def drop_key(
        self,
        expected: str | None,
        *,
        name: str = "openai",
        password: str = authtools.P,
        who: str = "a",
    ) -> httpx.Response:
        body = {"expected": expected, "password": password}
        return await self.post(f"{KEYS}/{name}/drop", who, body)

    async def settings(self) -> dict[str, Any]:
        """Чтение настроек с `pm`: 200 и тело."""
        response = await self.get(SETTINGS, "m")
        assert response.status_code == 200, response.text
        return dict(response.json())

    async def key(self, name: str = "openai") -> dict[str, Any]:
        """Состояние ключа `name` из чтения с `pa`."""
        response = await self.get(KEYS, "a")
        assert response.status_code == 200, response.text
        return next(dict(item) for item in response.json()["items"] if item["name"] == name)


@pytest.fixture
def three(monkeypatch: pytest.MonkeyPatch, audit_params: params_sample.Sample) -> None:
    """Аудитов одновременно: умолчание 3, предел 10 — «Общее» спеки."""
    params_sample.use(monkeypatch, THREE)


@pytest.fixture
async def folk(
    three: None,
    people: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    hashes: dict[str, str],  # noqa: F811 -- фикстура
) -> dict[str, User]:
    """Учётки «Общего»: `uk` — Юзер с личным правом `keys`; `n` — Админ с разовым паролем."""
    async with AsyncSession(committed, expire_on_commit=False) as session:
        uk = User(email=UK, role=Role.user, rights={"keys": True}, password_hash=hashes["P"])
        session.add(uk)
        await session.commit()
    await authtools.change(committed, people["n"], role="admin")
    return people | {"uk": uk}


@pytest.fixture
async def api(
    folk: dict[str, User], master_file: masterkeys.MasterFile, redis_url: str
) -> AsyncIterator[Api]:
    """Маршруты `create_app()` с настоящими воротами, базой и Redis теста."""
    async with entrytools.running() as http:
        yield Api(http, folk)


def forget_windows() -> None:
    """Снять окна попыток: у примера больше 10 сверок с одного адреса, а окна — не его предмет."""
    found = entrytools.keys()
    if found:
        redistools.client(redistools.session_db()).delete(*found)


async def versions(name: str | None = None) -> list[tuple[str, int, Any]]:
    """Версии настроек в базе: имя, номер, значение."""
    rows = await fetch("SELECT name, version, value FROM setting_versions ORDER BY name, version")
    return [(n, v, json.loads(value)) for n, v, value in rows if name in (None, n)]


async def raw_version(name: str, version: int, value: object) -> None:
    """Версия настройки мимо сервиса — как правка базы руками."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await conn.execute(VERSION, name, version, json.dumps(value))
    finally:
        await conn.close()


async def seed_key(engine: AsyncEngine, name: str, value: str) -> str:
    """Ключ в базе мимо маршрутов, без записи журнала: отпечаток."""
    async with AsyncSession(engine) as session:
        written = await keys.put_key(session, name, value)
        await session.commit()
    assert written.state.fingerprint is not None
    return written.state.fingerprint


async def resolved(engine: AsyncEngine, name: str = "openai") -> str | None:
    """Значение ключа, как его возьмёт следующий вызов сервиса; не задан — None."""
    async with AsyncSession(engine) as session:
        try:
            return (await keys.resolve(session, name)).value
        except keys.KeyMissing:
            return None


async def key_rows() -> dict[str, tuple[Any, ...]]:
    """Строки ключей по имени: номер мастер-ключа, отпечаток, подсказка, время, шифротекст."""
    return {row[0]: row[1:] for row in await fetch(KEY_ROWS)}


@asynccontextmanager
async def held(key: int) -> AsyncIterator[None]:
    """Advisory-замок `key` держит чужая транзакция, пока открыт контекст."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock($1)", key)
            yield
    finally:
        await conn.close()
