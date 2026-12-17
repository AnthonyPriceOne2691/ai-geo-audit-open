"""Создание с данными запуска `launch` (Ч3.9в1; A971–A974, A976, A980 — ядро): ключ запроса под
замком `AUDIT_START`, автор для журнала смен статуса, строка ключа — той же транзакцией, что аудит;
отказы, которые маршрут отвечает иначе, различает класс. Подмены сбоя — те же, что у A363."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import dbtools
import params_sample
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import CREATED, P, arrange, count, execute, second
from test_audits_form import users
from test_audits_races import holding
from test_sets_create import ARCHIVE, fetch, ids_of, raw_set
from test_sets_models import NAME, OTHER

from ai_geo_audit.access.rights import Role
from ai_geo_audit.audits import create, request_keys
from ai_geo_audit.audits.request_keys import KeyTakenError, Launch
from ai_geo_audit.storage import locks

KEY, OTHER_KEY = uuid.UUID(int=1), uuid.UUID(int=2)
F1, F2 = "a" * 64, "b" * 64
KEYS = "SELECT user_id, key, fingerprint, audit_id FROM request_keys ORDER BY id"
JOURNAL = "SELECT audit_id, from_status, to_status, author_id FROM audit_transitions ORDER BY id"


async def asked(**changes: object) -> Launch:
    """Запрос Юзера с ключом `KEY`; учётки — сырой вставкой."""
    user_id = (await users())[Role.user]
    return Launch(user_id, "POST /api/audits", KEY, F1)._replace(**changes)


async def run(
    engine: AsyncEngine, version_id: object, launch: Launch | None, **changes: Any
) -> create.Created:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        try:
            return await create.create_audit(
                session, P | changes, set_version_id=version_id, launch=launch
            )
        finally:
            assert not session.in_transaction()


async def test_a971_the_audit_its_author_and_its_key_are_written_together(
    committed: AsyncEngine,
) -> None:
    """A971: создание с запуском — аудит № 1, строка журнала «— → в очереди» с автором и строка
    ключа с номером аудита; звонок нужен. Без запуска — автора и строки ключа нет."""
    v1 = await arrange(committed)
    mine = await asked()
    done = await run(committed, v1, mine)
    assert (done, done.ring) == ((1, "queued", CREATED.format(1), True, False), True)
    assert await fetch(KEYS) == [(mine.user_id, KEY, F1, 1)]
    bare = await run(committed, v1, None, country="PL")
    assert (bare.number, bare.written, bare.replay) == (2, True, False)
    assert await fetch(JOURNAL) == [(1, None, "queued", mine.user_id), (2, None, "queued", None)]
    assert len(await fetch(KEYS)) == 1


async def test_a972_the_same_request_again_is_its_audit_and_no_write(
    committed: AsyncEngine,
) -> None:
    """A972: тот же запрос — № 1 с нынешним статусом, без записи и без звонка, даже когда аудит уже
    кончен и тройка свободна; с другим телом — `KeyTakenError`, записей нет."""
    v1 = await arrange(committed)
    mine = await asked()
    await run(committed, v1, mine)
    await execute("UPDATE audits SET status = 'done' WHERE id = 1")
    again = await run(committed, v1, mine)
    words = "повтор запроса: аудит № 1 уже создан, готов"
    assert (again, again.ring) == ((1, "done", words, False, True), False)
    with pytest.raises(KeyTakenError):
        await run(committed, v1, mine._replace(fingerprint=F2), country="PL")
    assert (await count(), len(await fetch(KEYS))) == (1, 1)


@pytest.mark.parametrize("key", [KEY, OTHER_KEY], ids=["один ключ", "разные ключи"])
async def test_a973_two_at_once_are_settled_under_the_lock(
    committed: AsyncEngine, key: uuid.UUID
) -> None:
    """A973: два запроса ждут замок создания; с одним ключом — один аудит и его повтор, с разными —
    создан и «такой же»; аудит и строка ключа — по одной."""
    v1 = await arrange(committed)
    mine = await asked()
    async with holding():
        tasks = [
            asyncio.create_task(run(committed, v1, launch))
            for launch in (mine, mine._replace(key=key))
        ]
        assert await dbtools.lock_waiters(locks.AUDIT_START, at_least=2) == 2
    done = await asyncio.gather(*tasks)
    assert [outcome.number for outcome in done] == [1, 1]
    assert sorted((o.written, o.replay) for o in done) == [(False, key == KEY), (True, False)]
    assert (await count(), len(await fetch(KEYS))) == (1, 1)


async def test_a980_a_failure_before_the_commit_leaves_the_key_free(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A980: сбой записи ключа — «аудит не создан»: ни аудита, ни ключа, ни строки журнала; повтор
    тем же ключом создаёт."""
    v1 = await arrange(committed)
    mine = await asked()

    async def failing(*_: object) -> None:
        raise RuntimeError("подмена: сбой записи ключа")

    with monkeypatch.context() as patch:
        patch.setattr(request_keys, "keep", failing)
        with pytest.raises(create.AuditWriteError):
            await run(committed, v1, mine)
    assert (await count(), await fetch(KEYS), await fetch(JOURNAL)) == (0, [], [])
    assert (await run(committed, v1, mine)).written


async def test_a980_a_failure_inside_the_commit_is_settled_by_the_same_key(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A980: фиксация прошла, затем сбой — «мог быть создан»; повтор тем же ключом — тот же."""
    v1 = await arrange(committed)
    mine = await asked()
    dialect = committed.sync_engine.dialect
    real = dialect.do_commit

    def committed_then_failed(connection: Any) -> None:
        real(connection)
        raise RuntimeError("подмена: сбой после фиксации")

    with monkeypatch.context() as patch:
        patch.setattr(dialect, "do_commit", committed_then_failed)
        with pytest.raises(create.AuditCommitError):
            await run(committed, v1, mine)
    again = await run(committed, v1, mine)
    assert (again.number, again.replay, await count()) == (1, True, 1)


async def test_a980_a_held_lock_is_busy_by_its_class(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A980: замок держат дольше предела — `AuditBusyError`, ключ не занят."""
    monkeypatch.setattr(create, "LOCK_WAIT_SECONDS", 1)
    v1 = await arrange(committed)
    mine = await asked()
    async with holding():
        with pytest.raises(create.AuditBusyError):
            await run(committed, v1, mine)
    assert (await count(), await fetch(KEYS)) == (0, [])


async def test_a976_refusals_of_the_version_are_of_one_class(committed: AsyncEngine) -> None:
    """A976: версии нет, черновик, коды вне каталога, версия ушла в архив — `AuditSetError`; отказ
    поля — не он."""
    v1 = await arrange(committed)
    draft = await second((await ids_of(NAME))[0], ["91"])
    await raw_set(OTHER, (1, "active", 0, ["ghost:metric"]))
    ghost = (await ids_of(OTHER))[1][0]
    await execute(ARCHIVE, v1)
    for version in (999, draft, ghost, v1):
        with pytest.raises(create.AuditSetError):
            await run(committed, version, None)
    with pytest.raises(create.AuditRefusedError) as refused:
        await run(committed, v1, None, mode="fast")
    assert not isinstance(refused.value, create.AuditSetError)


@pytest.mark.parametrize("key", ["AUDIT_PAGE_LIMITS", "AUDIT_FORECAST_ECONOMY_BASE_SECONDS"])
async def test_an_unset_settings_key_is_its_own_class(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    """Ключ настроек не задан — `AuditUnsetError` с его именем, до базы: маршрут ответит сбоем, а
    не причиной человеку."""
    v1 = await arrange(committed)
    params_sample.unset(monkeypatch, key)
    with pytest.raises(create.AuditUnsetError, match=key):
        await run(committed, v1, None)
