"""Таблица ключей запросов `request_keys` (Ч3.9в1, Ч3.5б; A972, A974 — ядро): что держит база и как
ключ занимают, узнают и отпускают. Аудиты № 1 и № 2 и учётки — сырыми вставками с фиксацией; время
строки ключа двигает сырая команда, а не часы теста."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

import dbtools
import pytest
from dbtools import public_tables, refused_by
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_api_audits_list import row
from test_audits_create import execute
from test_audits_form import users
from test_audits_models import BASE, insert_committed
from test_sets_create import fetch

from ai_geo_audit.access.rights import Role
from ai_geo_audit.audits import request_keys
from ai_geo_audit.audits.request_keys import (
    Done,
    KeyBusyError,
    KeyTakenError,
    Launch,
    NoAuditError,
)

KEY, OTHER_KEY = uuid.UUID(int=1), uuid.UUID(int=2)
F1, F2 = "a" * 64, "0123456789abcdef" * 4
ROUTE = "POST /api/audits"
#: Головы до ревизии ключей и до ревизии их исхода (Ч3.5б).
BELOW, KEYS_ONLY = "0026", "0027"
ROWS = "SELECT user_id, key, route, fingerprint, audit_id FROM request_keys ORDER BY id"
NULLABLE = (
    "SELECT column_name, is_nullable FROM information_schema.columns"
    " WHERE table_name = 'request_keys' AND column_name IN ('audit_id', 'cancelled')"
    " ORDER BY column_name"
)
#: Строка ключа — старше или моложе суток на минуту.
AGE = "UPDATE request_keys SET created_at = now() - interval '1 day' + $1 * interval '1 minute'"


async def two_audits() -> dict[Role, int]:
    """Аудиты № 1 и № 2 и учётки по ролям."""
    await insert_committed(*BASE, row(1, "queued"), row(2, "done"))
    return await users()


async def within[T](engine: AsyncEngine, work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """`work` в своей транзакции с фиксацией."""
    async with AsyncSession(engine) as session, session.begin():
        return await work(session)


def asked(user_id: int, **changes: object) -> Launch:
    return Launch(user_id, ROUTE, KEY, F1)._replace(**changes)


async def test_the_base_holds_one_key_per_account_and_a_hex_fingerprint(
    committed: AsyncEngine,
) -> None:
    """Пара «учётка, ключ» — одна; отпечаток — ровно 64 знака 0–9, a–f; учётка и аудит — только
    те, что есть; исход — ровно один: аудит или число отменённых. Тот же ключ у другой учётки — не
    повтор."""
    found = await two_audits()
    user, manager = found[Role.user], found[Role.manager]
    good = {"user_id": user, "key": KEY, "route": ROUTE, "fingerprint": F1, "audit_id": 1}
    await insert_committed(("request_keys", good))
    cases = {
        "uq_request_keys_user_id_key": good,
        "fk_request_keys_user_id_users": good | {"user_id": 999},
        "fk_request_keys_audit_id_audits": good | {"key": OTHER_KEY, "audit_id": 999},
    }
    cases |= {
        f"ck_request_keys_fingerprint {text!r}": good | {"key": OTHER_KEY, "fingerprint": text}
        for text in ("", "a" * 63, "a" * 65, "A" * 64, "g" * 64, "a" * 64 + "\n")
    }
    fresh = good | {"key": OTHER_KEY}
    cases |= {
        "ck_request_keys_outcome оба": fresh | {"cancelled": 0},
        "ck_request_keys_outcome ни одного": fresh | {"audit_id": None},
    }
    refused = {name: await refused_by(("request_keys", given)) for name, given in cases.items()}
    assert refused == {name: name.split(" ")[0] for name in cases}
    assert await refused_by(("request_keys", good | {"user_id": manager})) is None
    assert await refused_by(("request_keys", fresh | {"audit_id": None, "cancelled": 0})) is None


async def test_a972_a_kept_key_is_seen_only_by_its_own_request(committed: AsyncEngine) -> None:
    """A972: занятый ключ — номер своего аудита; свободный, чужой учётки — `None`; иное тело или
    маршрут — `KeyTakenError`, слова — без номера и отпечатка."""
    found = await two_audits()
    mine = asked(found[Role.user])
    await within(committed, lambda s: request_keys.keep(s, mine, 2))
    assert await fetch(ROWS) == [(mine.user_id, KEY, ROUTE, F1, 2)]
    others = [mine, mine._replace(key=OTHER_KEY), asked(found[Role.manager])]
    seen = [await within(committed, lambda s, a=a: request_keys.seen(s, a)) for a in others]
    assert seen == [Done(2, None), None, None]
    for other in (mine._replace(fingerprint=F2), mine._replace(route="POST /api/queue/cancel")):
        with pytest.raises(KeyTakenError) as refused:
            await within(committed, lambda s, a=other: request_keys.seen(s, a))
        assert str(refused.value) == "ключ запроса занят другим запросом — повторите с новым ключом"


@pytest.mark.parametrize(("minutes", "number"), [(1, 1), (-1, None), (0, None)])
async def test_a974_a_key_lives_for_a_day(
    committed: AsyncEngine, minutes: int, number: int | None
) -> None:
    """A974: моложе суток на минуту — узнан, и тот же ключ с другим телом — отказ; сутки и старше —
    свободен для любого тела."""
    mine = asked((await two_audits())[Role.user])
    await within(committed, lambda s: request_keys.keep(s, mine, 1))
    await execute(AGE, minutes)
    known = None if number is None else Done(number, None)
    assert await within(committed, lambda s: request_keys.seen(s, mine)) == known
    other = mine._replace(fingerprint=F2)
    if number is None:
        assert await within(committed, lambda s: request_keys.seen(s, other)) is None
        return
    with pytest.raises(KeyTakenError):
        await within(committed, lambda s: request_keys.seen(s, other))


async def test_a974_the_next_key_sweeps_the_old_ones_of_its_account(
    committed: AsyncEngine,
) -> None:
    """A974: новая строка ключа снимает у своей учётки строки старше суток — и свой прежний ключ
    тоже; чужие и свежие целы."""
    found = await two_audits()
    mine, others = asked(found[Role.user]), asked(found[Role.manager])
    old = mine._replace(key=uuid.UUID(int=3))
    for given in (mine, old, others):
        await within(committed, lambda s, g=given: request_keys.keep(s, g, 1))
    await execute(AGE, -1)
    fresh = mine._replace(key=OTHER_KEY)
    await within(committed, lambda s: request_keys.keep(s, fresh, 1))
    await within(committed, lambda s: request_keys.keep(s, mine._replace(fingerprint=F2), 2))
    assert await fetch(ROWS) == [
        (others.user_id, KEY, ROUTE, F1, 1),
        (mine.user_id, OTHER_KEY, ROUTE, F1, 1),
        (mine.user_id, KEY, ROUTE, F2, 2),
    ]


async def test_the_revision_goes_down_with_living_keys_and_comes_back(
    committed: AsyncEngine,
) -> None:
    """Модель и база сходятся (`alembic check`); откат на прежнюю голову снимает таблицу вместе с
    живым ключом, аудит цел; снова `upgrade head` — таблица на месте и пуста. Голова — в
    `finally`."""
    mine = asked((await two_audits())[Role.user])
    await within(committed, lambda s: request_keys.keep(s, mine, 1))
    try:
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", BELOW)
        gone = "request_keys" not in await public_tables()
        audits = await fetch("SELECT id FROM audits ORDER BY id")
        again = dbtools.alembic("upgrade", "head")
        rows = await fetch(ROWS)
    finally:
        await dbtools.prepare()
    assert (check.returncode, down.returncode, again.returncode) == (0, 0, 0)
    assert (gone, audits, rows) == (True, [(1,), (2,)], [])


async def test_a_claimed_key_is_the_work_of_its_own_transaction(committed: AsyncEngine) -> None:
    """Занять: свой впервые — `None`, работа впереди; откат — ключ снова свободен; после фиксации
    тот же запрос узнаёт аудит, другой отпечаток — `KeyTakenError`."""
    mine = asked((await two_audits())[Role.user])
    async with AsyncSession(committed) as session:
        assert await request_keys.claim(session, mine, audit_id=2) is None
        await session.rollback()
    assert await fetch(ROWS) == []
    claims = [
        await within(committed, lambda s: request_keys.claim(s, mine, audit_id=2)) for _ in range(2)
    ]
    assert claims == [None, Done(2, None)]
    other = mine._replace(fingerprint=F2)
    with pytest.raises(KeyTakenError):
        await within(committed, lambda s: request_keys.claim(s, other, audit_id=2))


async def test_the_number_of_the_cancelled_is_kept_with_its_key(committed: AsyncEngine) -> None:
    """Без аудита строка — об отмене очереди: ноль, пока работа не назвала число; `count` ставит
    его своей строке, чужие целы."""
    found = await two_audits()
    mine, others = asked(found[Role.manager]), asked(found[Role.user])
    second = mine._replace(key=OTHER_KEY)
    for given in (mine, others, second):
        assert await within(committed, lambda s, g=given: request_keys.claim(s, g)) is None
    await within(committed, lambda s: request_keys.count(s, mine, 5))
    again = [
        await within(committed, lambda s, g=given: request_keys.claim(s, g))
        for given in (mine, others, second)
    ]
    assert again == [Done(None, 5), Done(None, 0), Done(None, 0)]


async def test_a_claim_names_a_missing_audit_and_no_other_failure(committed: AsyncEngine) -> None:
    """Аудита нет — `NoAuditError`; иное нарушение базы — как есть, а не «аудита нет»."""
    mine = asked((await two_audits())[Role.user])
    with pytest.raises(NoAuditError):
        await within(committed, lambda s: request_keys.claim(s, mine, audit_id=999))
    with pytest.raises(IntegrityError, match="fk_request_keys_user_id_users"):
        await within(committed, lambda s: request_keys.claim(s, asked(999), audit_id=1))
    assert await fetch(ROWS) == []


async def test_a988_a_claim_waits_for_the_first_and_gives_up(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A988: тот же ключ держит незаконченная работа — `KeyBusyError` после предела; старая строка
    под замком другого запроса — тоже занято, а не двойная работа."""
    monkeypatch.setattr(request_keys, "WAIT_SECONDS", 1)
    mine = asked((await two_audits())[Role.user])
    async with AsyncSession(committed) as first:
        await request_keys.claim(first, mine, audit_id=1)
        with pytest.raises(KeyBusyError):
            await within(committed, lambda s: request_keys.claim(s, mine, audit_id=1))
        await first.commit()
    await execute(AGE, -1)
    async with AsyncSession(committed) as sweeper:
        await sweeper.execute(text("SELECT id FROM request_keys FOR UPDATE"))
        with pytest.raises(KeyBusyError):
            await within(committed, lambda s: request_keys.claim(s, mine, audit_id=1))
        await sweeper.rollback()
    assert await within(committed, lambda s: request_keys.claim(s, mine, audit_id=1)) is None
    assert len(await fetch(ROWS)) == 1


async def test_the_outcome_revision_goes_down_without_the_queue_keys(
    committed: AsyncEngine,
) -> None:
    """Откат на ревизию ключей снимает строки без аудита, ключ с аудитом цел, номер снова
    обязателен; вверх — колонка и проверка на месте. Голова — в `finally`."""
    found = await two_audits()
    mine, queue = asked(found[Role.user]), asked(found[Role.manager])
    await within(committed, lambda s: request_keys.claim(s, mine, audit_id=1))
    await within(committed, lambda s: request_keys.claim(s, queue))
    try:
        down = dbtools.alembic("downgrade", KEYS_ONLY)
        left = await fetch(ROWS)
        nullable = await fetch(NULLABLE)
        again = dbtools.alembic("upgrade", "head")
        check = dbtools.alembic("check")
        back = await fetch(NULLABLE)
    finally:
        await dbtools.prepare()
    assert (down.returncode, again.returncode, check.returncode) == (0, 0, 0)
    assert left == [(mine.user_id, KEY, ROUTE, F1, 1)]
    assert (nullable, back) == ([("audit_id", "NO")], [("audit_id", "YES"), ("cancelled", "YES")])
