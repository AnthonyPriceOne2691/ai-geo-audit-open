"""Ключ запроса у действий (Ч3.5б; A988, A2031, A2032, A2035): одна работа на ключ — подряд и
разом, чужой запрос с тем же ключом, отказ ключа не занимает, сбой после фиксации добирает повтор.

Гонки — настоящими соединениями: первый запрос держит сырая транзакция теста со строкой того же
ключа. Время строки ключа двигает сырая команда."""

from __future__ import annotations

import asyncio
import logging
import uuid

import asyncpg
import authtools
import dbtools
import httpx
import pytest
from actiontools import (
    HEADER,
    KEYS,
    RUNNING,
    TRANSITIONS,
    K,
    Site,
    entries,
    fetch,
    rings,
    seed,
    site,  # noqa: F401 -- фикстура по имени
    statuses,
    told,
    wrong,
)
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from redis import Redis
from test_api_audits_list import row
from test_request_keys import AGE

from ai_geo_audit.api import audit_actions

IN_PROGRESS = (
    409,
    "in-progress",
    "Этот запрос ещё выполняется — повторите через несколько секунд",
)
CONFLICT = (409, "conflict", "Это уже изменено — обновите страницу")
#: Строка ключа чужой незавершённой работы: учётка, ключ, маршрут, отпечаток, аудит.
HOLD = (
    "INSERT INTO request_keys (user_id, key, route, fingerprint, audit_id)"
    " VALUES ($1, $2, 'POST /api/audits/1/pause', repeat('0', 64), 1)"
)
#: Метка в адресе Redis: в журнале её быть не должно.
MARK = "a2035-mark"


async def test_a988_the_same_key_twice_is_one_change(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A988: тот же запрос дважды подряд — оба 200 с той же карточкой; смена одна, запись журнала
    одна, звонок один."""
    await seed(row(1, "running", **RUNNING))
    before = rings()
    first, again = await site.act("u", 1, "pause", K), await site.act("u", 1, "pause", K)
    assert [found.status_code for found in (first, again)] == [200, 200]
    assert first.json() == again.json()
    assert (len(await fetch(TRANSITIONS)), len(await entries()), rings() - before) == (1, 1, 1)


async def test_a988_two_at_once_with_one_key_are_one_change(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A988: два запроса разом с одним ключом — оба 200, смена и запись журнала одни."""
    await seed(row(1, "queued"))
    both = await asyncio.gather(*(site.act("u", 1, "pause", K) for _ in range(2)))
    assert [found.status_code for found in both] == [200, 200]
    assert (len(await fetch(TRANSITIONS)), len(await entries())) == (1, 1)


async def test_a988_a_key_held_longer_than_the_wait_is_in_progress(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A988, A2038: первый держит транзакцию дольше предела ожидания — второй получает образец
    `in-progress`: 409
    с `Retry-After: 5`, ничего не записав; первый откатился — тот же ключ делает работу."""
    await seed(row(1, "queued"))
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        held = conn.transaction()
        await held.start()
        await conn.execute(HOLD, site.people["u"].id, uuid.UUID(K))
        found = await site.act("u", 1, "pause", K)
        await held.rollback()
    finally:
        await conn.close()
    assert told(found) == IN_PROGRESS
    assert authtools.refused(found, "in-progress") == []
    assert (await statuses(), await entries()) == ({1: "queued"}, [])
    assert (await site.act("u", 1, "pause", K)).status_code == 200


@pytest.mark.parametrize(("key", "kind"), [(None, "missing"), ("abc", "uuid_parsing")])
@pytest.mark.parametrize("action", ["pause", "resume", "cancel", "retry", "queue"])
async def test_a2031_a_key_is_needed_and_is_a_uuid(
    site: Site,  # noqa: F811 -- фикстура
    action: str,
    key: str | None,
    kind: str,
) -> None:
    """A2031: без ключа и с ключом не UUID — 422 у заголовка, у каждого из пяти маршрутов."""
    await seed(row(1, "queued"))
    if action == "queue":
        found = await site.cancel_queue("m", {"expected": 1, "max_id": 1}, key)
    else:
        found = await site.act("m", 1, action, key)
    assert wrong(found) == [{"loc": ["header", HEADER], "type": kind}]
    assert await statuses() == {1: "queued"}


async def test_a2031_the_key_of_another_request_is_reused(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A2031: ключ паузы № 1 — у паузы № 2, у снятия № 1 и у отмены очереди — 422 `key_reused`;
    ключ отмены очереди с другим телом — тоже; вторая работа не сделана."""
    await seed(row(1, "queued"), row(2, "queued"), row(3, "queued"))
    other = str(uuid.uuid4())
    assert (await site.act("m", 1, "pause", K)).status_code == 200
    before = await statuses()
    replies = [
        await site.act("m", 2, "pause", K),
        await site.act("m", 1, "resume", K),
        await site.cancel_queue("m", {"expected": 3, "max_id": 3}, K),
    ]
    assert await statuses() == before
    assert (await site.cancel_queue("m", {"expected": 2, "max_id": 2}, other)).status_code == 200
    replies.append(await site.cancel_queue("m", {"expected": 3, "max_id": 3}, other))
    for found in replies:
        assert wrong(found) == [{"loc": ["header", HEADER], "type": "key_reused"}]
    assert (await statuses())[3] == "queued"


async def test_a2032_a_refusal_does_not_take_the_key(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A2032: отказ `conflict` ключа не занял — статус сменился, и тот же ключ делает работу;
    номера аудита нет — 404 `not-found`, ключ тоже свободен."""
    await seed(row(1, "queued"))
    assert told(await site.act("m", 1, "resume", K)) == CONFLICT
    missing = await site.act("m", 999, "pause", K)
    assert authtools.refused(missing, "not-found") == []
    assert await fetch(KEYS) == []
    assert (await site.act("m", 1, "pause")).status_code == 200
    assert (await site.act("m", 1, "resume", K)).status_code == 200
    assert await statuses() == {1: "queued"}


async def test_a2032_an_old_key_and_a_foreign_key_are_free(
    site: Site,  # noqa: F811 -- фикстура
) -> None:
    """A2032: тот же ключ у другой учётки — свой запрос; строка ключа старше суток не действует —
    работа сделана заново, старая строка снята."""
    await seed(row(1, "queued"), row(2, "queued"))
    assert (await site.act("u", 1, "pause", K)).status_code == 200
    assert (await site.act("m", 2, "pause", K)).status_code == 200
    await fetch(AGE, -1)
    assert (await site.act("m", 1, "resume")).status_code == 200
    assert (await site.act("u", 1, "pause", K)).status_code == 200
    assert await statuses() == {1: "paused", 2: "paused"}
    user = site.people["u"].id
    assert [found for found in await fetch(KEYS) if found[0] == user] == [(user, K, 1)]


async def test_a2035_an_unreachable_redis_does_not_undo_the_action(
    site: Site,  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A2035: Redis недоступен при звонке — всё равно 200 и пауза в базе; в журнале — «звонок не
    ушёл», без адреса и пароля Redis."""
    await seed(row(1, "running", **RUNNING))
    dead = Redis(host="127.0.0.1", port=1, password=MARK, socket_connect_timeout=0.5)
    monkeypatch.setattr(site.app.state, "queue_redis", dead)
    with caplog.at_level(logging.WARNING):
        found = await site.act("u", 1, "pause")
    assert (found.status_code, found.json()["status"]) == (200, "paused")
    said = [record.getMessage() for record in caplog.records]
    assert "звонок не ушёл: аудит № 1 ждёт следующего события" in said
    assert MARK not in caplog.text
    assert "127.0.0.1" not in caplog.text


async def test_a2035_a_failure_after_the_commit_is_answered_by_the_same_key(
    site: Site,  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A2035: работа зафиксирована, а чтение карточки упало — 500 `internal` с номером запроса;
    тот же ключ — 200 и карточка: смена, запись журнала и звонок — одни."""
    await seed(row(1, "running", **RUNNING))
    before = rings()
    with monkeypatch.context() as broken:

        async def down(*_: object) -> None:
            raise OSError("база недоступна")

        broken.setattr(audit_actions, "opened", down)
        failed: httpx.Response = await site.act("u", 1, "pause", K)
    assert told(failed)[:2] == (500, "internal")
    assert "база недоступна" not in failed.text
    again = await site.act("u", 1, "pause", K)
    assert (again.status_code, again.json()["status"]) == (200, "paused")
    assert (len(await fetch(TRANSITIONS)), len(await entries()), rings() - before) == (1, 1, 1)
