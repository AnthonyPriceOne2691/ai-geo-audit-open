"""Учётки, пропуска и приложение примеров входа по HTTP (Ч1.9).

`a`, `m`, `u` — Админ, Руководитель и Юзер: активны, без личных прав, пароль `P`, «сменить пароль»
— нет. `n` — Руководитель с разовым паролем `T` в сроке, «сменить пароль» — да. Учётки заводятся
настоящими фиксациями в тестовой базе после лишних номеров последовательности: номер учётки не
совпадает с номером строки (L250). Движок процесса смотрит в тестовую базу. Приложение —
`create_app()` с настоящей проверкой пропуска, закрытой пробой Ч1.3 и пробами прав. Ожидания —
словами спеки литералом, не словарями модулей (L317). Фикстуры тоже здесь — модули тестов берут
их импортом по именам, как у `passtools`.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import api_probes as probes
import dbtools
import httpx
import passtools
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.access import passwords
from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import issue_pass
from ai_geo_audit.access.rights import Role
from ai_geo_audit.api.app import create_app

#: `P` — «сосна-река-гора-ветер» Ч1.7а; `T` — разовый пароль `n`: 16 знаков без похожих.
P = passtools.P
T = "Kq7mWx3pRt9vLz2n"
#: Почты учёток примеров — зона `.test` (L309); `x` — учётки нет.
EMAILS = {
    "a": "a@example.test",
    "m": "m@example.test",
    "u": "u@example.test",
    "n": "n@example.test",
}
ROLES = {"a": Role.admin, "m": Role.manager, "u": Role.user, "n": Role.manager}
#: Последовательность `users` — после 41: первая учётка — 42, а не 1 (L250).
SETVAL = text("SELECT setval(pg_get_serial_sequence('users', 'id'), 41)")
#: Срок разового пароля `n` — в сроке на всё время теста.
OTP_TERM = timedelta(hours=72)
#: Учётки, которой нет, — номер пропуска A653.
MISSING = 999
#: Адреса клиентов спеки — `Ад1` и `Ад2`.
AD1 = "203.0.113.7"
AD2 = "198.51.100.9"


@pytest.fixture(scope="module")
def hashes() -> dict[str, str]:
    """Хеши `P` и `T`, один раз на модуль: Argon2 дорогой."""
    return {"P": passwords.hash_password(P), "T": passwords.hash_password(T)}


async def seed(engine: AsyncEngine, hashes: dict[str, str], *, now: datetime) -> dict[str, User]:
    """`a`, `m`, `u`, `n` в базе одной фиксацией; строки возвращаются со своими номерами."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        await session.execute(SETVAL)
        users = {
            label: User(email=email, role=ROLES[label], password_hash=hashes["P"])
            for label, email in EMAILS.items()
            if label != "n"
        }
        users["n"] = User(
            email=EMAILS["n"],
            role=ROLES["n"],
            password_hash=hashes["T"],
            must_change_password=True,
            otp_expires_at=now + OTP_TERM,
        )
        session.add_all(users.values())
        await session.commit()
    return users


@pytest.fixture
async def accounts(
    committed: AsyncEngine, hashes: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> dict[str, User]:
    """Учётки примеров в тестовой базе; движок процесса — туда же, до первого вызова."""
    probes.use_database(monkeypatch, dbtools.own_url())
    return await seed(committed, hashes, now=datetime.now(UTC))


def pass_of(user: User, *, now: datetime | None = None) -> dict[str, str]:
    """Заголовок с пропуском учётки, выданным в `now` (по умолчанию — сейчас)."""
    return {"X-Access-Token": issue_pass(user, now=now or datetime.now(UTC))}


async def change(engine: AsyncEngine, user: User, **values: object) -> None:
    """Правка строки учётки отдельной фиксацией: после неё ворота читают уже новую строку."""
    sets = ", ".join(f"{name} = :{name}" for name in values)
    async with engine.begin() as conn:
        await conn.execute(
            text(f"UPDATE users SET {sets} WHERE id = :id"), {**values, "id": user.id}
        )


async def bump_epoch(engine: AsyncEngine, user: User) -> None:
    """Счётчик сеансов учётки + 1 в базе — так гаснут её пропуска (Ч1.7г)."""
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET session_epoch = session_epoch + 1 WHERE id = :id"),
            {"id": user.id},
        )


async def epoch_of(engine: AsyncEngine, user: User) -> int:
    """Счётчик сеансов учётки в базе сейчас."""
    async with engine.connect() as conn:
        found = await conn.scalar(
            text("SELECT session_epoch FROM users WHERE id = :id"), {"id": user.id}
        )
    return int(found)


def app() -> FastAPI:
    """`create_app()` с настоящей проверкой пропуска, закрытой пробой Ч1.3 и пробами прав."""
    built = create_app()
    built.include_router(probes.probes)
    built.include_router(probes.rights_probes)
    return built


def refused(response: httpx.Response, kind: str) -> list[str]:
    """Что не так с отказом вида `kind`; пусто — по образцу файла: код, заголовки образца, тело.
    У образца с `detail_pattern` текст сверяется шаблоном, остальное тело — равенством. Образца
    в файле нет — одна находка «образца нет», а не падение поиска."""
    found = [s for part in ("samples", "proxy") for s in probes.SAMPLES.get(part, [])]
    if kind not in {s["id"] for s in found}:
        return [f"образца {kind} нет в файле договора"]
    sample = probes.sample(kind)
    problems = []
    if response.status_code != sample["status"]:
        problems.append(f"код {response.status_code}")
    for name, value in sample["headers"].items():
        if response.headers.get(name) != value:
            problems.append(f"{name}: {response.headers.get(name)!r}")
    if "www-authenticate" in response.headers:
        problems.append("есть WWW-Authenticate")
    body = response.json()
    pattern = sample.get("detail_pattern")
    if pattern is None and body != sample["body"]:
        problems.append(f"тело {body}")
    if pattern is not None:
        rest = {k: v for k, v in body.items() if k != "detail"}
        if rest != {k: v for k, v in sample["body"].items() if k != "detail"}:
            problems.append(f"тело {body}")
        if not re.fullmatch(pattern, str(body.get("detail"))):
            problems.append(f"detail {body.get('detail')!r}")
    return problems


def json_records(err: str) -> list[dict[str, Any]]:
    """Записи журнала процесса в формате `json` из перехваченного stderr."""
    return [json.loads(line) for line in err.splitlines() if line.startswith("{")]


def mentions(message: str, number: int) -> bool:
    """В тексте записи есть номер учётки отдельным числом."""
    return re.search(rf"(?<!\d){number}(?!\d)", message) is not None
