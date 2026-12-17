"""Проба входа, создания, списка и карточки аудита через web изнутри контейнера api (Ч3.9в1; до неё
Ч3.9а и Ч3.9б).

Оракул подаёт файл на вход `python -` в контейнере api: файл самодостаточен, из `scripts/` ничего
не импортирует (L87). Засев — ролью сервиса: пустая редакция справочника, пара страны и языка,
учётка без смены пароля. Дальше — путь человека запросами по сети `front` в web: вход почтой и
паролем, создание аудита встроенным набором, тот же запрос тем же ключом, ожидание воркера по
карточке, список. Пароль и пропуск наружу не выходят: на выходе — одна строка JSON с кодами и
номерами. Этапов у воркера пока нет, и взятый аудит сразу кончается сбоем: каким статусом — проба не
судит, только то, что из очереди он вышел.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from typing import Any

from ai_geo_audit.access.accounts import add_account
from ai_geo_audit.access.journal import CONSOLE
from ai_geo_audit.access.models import Role
from ai_geo_audit.reference.models import (
    ReferenceRevision,
    RevisionSource,
    RevisionStatus,
)
from ai_geo_audit.sets.models import CheckSet, SetKind
from ai_geo_audit.settings import values
from ai_geo_audit.storage.engine import build_engine
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

#: web в сети `front`: имя сервиса compose и порт nginx в контейнере.
WEB = "http://web:8080"
PATH, LOGIN, HEADER = "/api/audits", "/api/auth/login", "X-Access-Token"
EMAIL, COUNTRY, LANGUAGE = "oracle@example.test", "DE", "de"
AUDIT = {
    "domain": "example.com",
    "priority_pages": ["https://example.com/"],
    "country": COUNTRY,
    "language": LANGUAGE,
    "mode": "economy",
}
#: Сколько ждать, пока воркер возьмёт аудит, и как часто смотреть карточку, с.
TAKEN_SECONDS, POLL_SECONDS = 30.0, 0.5


async def seed(session: AsyncSession) -> tuple[int, str]:
    """Номер встроенного набора и пароль учётки без смены пароля — на пустой базе стека."""
    revision = ReferenceRevision(
        number=1,
        status=RevisionStatus.ACTIVE,
        source=RevisionSource.EDIT,
        reason="оракул",
    )
    session.add(revision)
    await values.put_setting(session, "audit_locales", [[COUNTRY, LANGUAGE]])
    now = datetime.now(UTC)
    user, password = await add_account(session, EMAIL, Role.admin, now=now, author=CONSOLE)
    user.must_change_password, user.otp_expires_at = False, None
    builtin = select(CheckSet.id).where(CheckSet.kind == SetKind.ALL_CHECKS)
    set_id = (await session.execute(builtin)).scalar_one()
    await session.commit()
    return set_id, password


def call(
    path: str, headers: dict[str, str] | None = None, body: dict[str, Any] | None = None
) -> tuple[int, list[str], dict[str, Any]]:
    """Ответ web на `GET` или на `POST` с телом: код, значения `Cache-Control`, тело; не JSON —
    пустое тело."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    sent = None if body is None else json.dumps(body).encode()
    kind = {} if body is None else {"Content-Type": "application/json"}
    given = (headers or {}) | kind
    request = urllib.request.Request(WEB + path, sent, given)  # noqa: S310 -- адрес web постоянный
    try:
        with opener.open(request, timeout=10) as response:
            code, got, text = response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        code, got, text = error.code, error.headers, error.read()
    try:
        found = json.loads(text)
    except ValueError:
        found = {}
    return (
        code,
        got.get_all("Cache-Control") or [],
        found if isinstance(found, dict) else {},
    )


def taken(number: object, entry: dict[str, str]) -> bool:
    """Вышел ли аудит из очереди за `TAKEN_SECONDS`: звонок дошёл, воркер его взял."""
    until = time.monotonic() + TAKEN_SECONDS
    while call(f"{PATH}/{number}", entry)[2].get("status") == "queued":
        if time.monotonic() >= until:
            return False
        time.sleep(POLL_SECONDS)
    return True


def ask(set_id: int, password: str) -> dict[str, object]:
    """Вход, создание и его повтор, взятие воркером, список, карточка, номер следом за ней и список
    без пропуска — по кодам и номерам. Идущие читаются раньше завершённых: аудит переходит только в
    эту сторону и мимо обоих чтений не пройдёт."""
    login, login_cache, entered = call(LOGIN, body={"email": EMAIL, "password": password})
    entry = {HEADER: str(entered.get("pass", {}).get("token", ""))}
    key = entry | {"Idempotency-Key": str(uuid.uuid4())}
    made = [call(PATH, key, AUDIT | {"set_id": set_id}) for _ in range(2)]
    number = made[0][2].get("id")
    left = taken(number, entry)
    views = [call(f"{PATH}?view={view}", entry) for view in ("current", "finished")]
    items = {item.get("id") for _, _, body in views for item in body.get("items", [])}
    card_code, card_cache, card = call(f"{PATH}/{number}", entry)
    stranger, _, refused = call(f"{PATH}/{int(number or 0) + 1}", entry)
    out, _, signed_out = call(PATH)
    return {
        "audit": number,
        "login": [login, login_cache],
        "created": [[code, cache, body.get("id")] for code, cache, body in made],
        "taken": left,
        "list": [[code, cache] for code, cache, _ in views],
        "items": sorted(items, key=str),
        "limit": views[0][2].get("queue", {}).get("limit", 0),
        "card": [card_code, card.get("id"), card_cache],
        "stranger": [stranger, refused.get("kind")],
        "signed-out": [out, signed_out.get("kind")],
    }


async def probe(url: str | None = None) -> dict[str, object]:
    """Засев адресом `url`, по умолчанию — адресом процесса, затем запросы к web."""
    engine = build_engine("oracle-audits", url=url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            set_id, password = await seed(session)
    finally:
        await engine.dispose()
    return await asyncio.to_thread(ask, set_id, password)


if __name__ == "__main__":
    sys.stdout.write(json.dumps(asyncio.run(probe()), ensure_ascii=False) + "\n")
