"""Проба списка и карточки аудита через web изнутри контейнера api (Ч3.9б, долг Ч3.9а).

Оракул подаёт файл на вход `python -` в контейнере api: файл самодостаточен, из `scripts/` ничего
не импортирует (L87). Засев — ролью сервиса: пустая редакция справочника, пара страны и языка,
учётка; аудит заводит `create_audit` продукта. Срок продолжения у него — завтра: сторож (Ч3.4) не
позовёт за ним воркер, и аудит стоит «в очереди» до конца прогона. Пропуск выпускается здесь же и
наружу не выходит: запросы идут отсюда по сети `front` в web, на выходе — одна строка JSON с кодами
и номерами.

Создания аудита по HTTP ещё нет, поэтому аудит и учётку заводят функции сервиса. Замена — в Ч3.9в1:
запрос создания вместо засева и `POST /api/auth/login` вместо выпуска пропуска.
"""

from __future__ import annotations

import asyncio
import json
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

from ai_geo_audit.access.accounts import add_account
from ai_geo_audit.access.journal import CONSOLE
from ai_geo_audit.access.models import Role
from ai_geo_audit.access.passes import issue_pass
from ai_geo_audit.audits.create import create_audit
from ai_geo_audit.audits.models import Audit
from ai_geo_audit.reference.models import ReferenceRevision, RevisionSource, RevisionStatus
from ai_geo_audit.sets.models import CheckSet, CheckSetVersion, SetKind, VersionStatus
from ai_geo_audit.settings import values
from ai_geo_audit.storage.engine import build_engine
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

#: web в сети `front`: имя сервиса compose и порт nginx в контейнере.
WEB = "http://web:8080"
PATH, HEADER = "/api/audits", "X-Access-Token"
EMAIL, COUNTRY, LANGUAGE = "oracle@example.test", "DE", "de"
AUDIT = {
    "domain": "example.com",
    "priority_pages": ["https://example.com/"],
    "country": COUNTRY,
    "language": LANGUAGE,
    "mode": "economy",
}


async def seed(session: AsyncSession) -> tuple[int, str]:
    """Номер аудита «в очереди» и пропуск учётки без смены пароля — на пустой базе стека."""
    revision = ReferenceRevision(
        number=1, status=RevisionStatus.ACTIVE, source=RevisionSource.EDIT, reason="оракул"
    )
    session.add(revision)
    await values.put_setting(session, "audit_locales", [[COUNTRY, LANGUAGE]])
    now = datetime.now(UTC)
    user, _ = await add_account(session, EMAIL, Role.admin, now=now, author=CONSOLE)
    user.must_change_password, user.otp_expires_at = False, None
    await session.flush()
    await session.refresh(user)
    token = issue_pass(user)
    builtin = (
        select(CheckSetVersion.id)
        .join(CheckSet, CheckSet.id == CheckSetVersion.set_id)
        .where(CheckSet.kind == SetKind.ALL_CHECKS, CheckSetVersion.status == VersionStatus.ACTIVE)
    )
    version = (await session.execute(builtin)).scalar_one()
    await session.commit()
    created = await create_audit(session, AUDIT, set_version_id=version)
    waits = update(Audit).where(Audit.id == created.number)
    await session.execute(waits.values(resume_at=now + timedelta(days=1)))
    await session.commit()
    return created.number, token


def get(path: str, token: str | None = None) -> tuple[int, list[str], dict[str, Any]]:
    """Ответ web на `GET`: код, значения `Cache-Control`, тело; не JSON — пустое тело."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    opener.addheaders += [(HEADER, token)] if token else []
    try:
        with opener.open(WEB + path, timeout=10) as response:
            code, headers, body = response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        code, headers, body = error.code, error.headers, error.read()
    try:
        found = json.loads(body)
    except ValueError:
        found = {}
    return code, headers.get_all("Cache-Control") or [], found if isinstance(found, dict) else {}


def ask(number: int, token: str) -> dict[str, object]:
    """Список, карточка аудита, номер следом за ним и список без пропуска — по кодам и номерам."""
    code, cache, body = get(PATH, token)
    items = [[item.get("id"), item.get("place")] for item in body.get("items", [])]
    limit = body.get("queue", {}).get("limit")
    card_code, card_cache, card = get(f"{PATH}/{number}", token)
    stranger, _, refused = get(f"{PATH}/{number + 1}", token)
    out, _, signed_out = get(PATH)
    return {
        "audit": number,
        "list": [code, body.get("total"), items, limit, cache],
        "card": [card_code, card.get("id"), card.get("status"), card_cache],
        "stranger": [stranger, refused.get("kind")],
        "signed-out": [out, signed_out.get("kind")],
    }


async def probe(url: str | None = None) -> dict[str, object]:
    """Засев адресом `url`, по умолчанию — адресом процесса, затем запросы к web."""
    engine = build_engine("oracle-audits", url=url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            number, token = await seed(session)
    finally:
        await engine.dispose()
    return await asyncio.to_thread(ask, number, token)


if __name__ == "__main__":
    sys.stdout.write(json.dumps(asyncio.run(probe()), ensure_ascii=False) + "\n")
