"""POST создания с ключом повтора на синтетических данных временной PostgreSQL.

Два запроса действительно ждут один замок в pg_locks. Одинаковый xmin доказывает
совместную запись аудита, ключа и перехода. При сбое после обеих вставок сравниваем
видимость внутри транзакции и на отдельном соединении, затем проверяем откат и повтор.
Таблицу ключей создаёт штатная цепочка миграций тестовой базы.
Очередь читаем из базы Redis тестовой сессии. Два отправителя одновременно готовят
звонок под WATCH. Сбой до EXEC и потеря подтверждения после EXEC проверяются отдельно.
При ошибке команды внутри EXEC проверяем состояние Redis до обработки ошибки клиентом.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import threading
from collections.abc import AsyncIterator
from typing import Any, NamedTuple
from uuid import UUID

import authtools
import dbtools
import httpx
import passtools
import pytest
import redistools
from api_probes import client, use_database
from params_sample import ONE
from pydantic import SecretStr
from redis import Redis, exceptions
from redis.client import Pipeline
from rq.job import Job
from rq.serializers import JSONSerializer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_api_audits_list import freeze
from test_audits_create import SHOWN, P, arrange, created, execute, holders, run
from test_audits_races import holding
from test_sets_create import ARCHIVE, fetch, ids_of
from test_sets_models import NAME

from ai_geo_audit import config
from ai_geo_audit.access.models import User
from ai_geo_audit.api.app import create_app
from ai_geo_audit.audits import create, request_keys
from ai_geo_audit.audits.claim import JOB_ID
from ai_geo_audit.queue import contract, ring
from ai_geo_audit.storage import locks

accounts = authtools.accounts
hashes = authtools.hashes
signing = passtools.signing

PATH = "/api/audits"
HEADER = "Idempotency-Key"
KEY = "e1224e69-07c4-4a56-a9cb-7c58ac4a0011"
OTHER = "a225fb15-0272-4c93-b579-62f6beff0022"
COUNTS = (
    "SELECT (SELECT count(*) FROM audits), (SELECT count(*) FROM request_keys),"
    " (SELECT count(*) FROM audit_transitions)"
)
RECORD = (
    "SELECT a.id, a.status, a.check_set_version_id, t.from_status, t.to_status,"
    " t.author_id, k.user_id, k.key, k.route, k.fingerprint, k.response_code,"
    # A759. Ключ и переход датируются началом транзакции, аудит — моментом вставки.
    " t.at = k.created_at AND a.created_at >= k.created_at,"
    " a.xmin = k.xmin AND k.xmin = t.xmin"
    " FROM audits a JOIN request_keys k ON k.audit_id = a.id"
    " JOIN audit_transitions t ON t.audit_id = a.id"
)


class Site(NamedTuple):
    http: httpx.AsyncClient
    users: dict[str, User]
    body: dict[str, Any]
    version: int
    queue: contract.AuditQueue

    def headers(self, key: str = KEY, who: str = "u") -> dict[str, str]:
        return {**authtools.pass_of(self.users[who]), HEADER: key}

    async def post(self, key: str = KEY, who: str = "u", **changes: object) -> httpx.Response:
        body = self.body | changes
        return await self.http.post(PATH, headers=self.headers(key, who), json=body)

    async def card(self, number: int) -> httpx.Response:
        return await self.http.get(f"{PATH}/{number}", headers=authtools.pass_of(self.users["u"]))


def _job(site: Site, number: int) -> Job:
    """Проверяем сохранённую задачу RQ и её связь с отдельной отметкой создания."""
    connection = site.queue.connection
    receipt = f"ai-geo-audit:audits:created:{number}"
    raw = connection.get(receipt)
    assert isinstance(raw, bytes)
    assert 0 < connection.ttl(receipt) <= 86400
    identifier = raw.decode("ascii")
    assert JOB_ID.fullmatch(identifier)
    job = Job.fetch(identifier, connection=connection, serializer=JSONSerializer)
    assert job.origin == "audits"
    assert job.func_name == contract.RUN_AUDIT
    assert (list(job.args), job.kwargs) == ([], {})
    assert job.timeout == contract.JOB_TIMEOUT_SECONDS
    assert job.result_ttl == 0
    assert job.failure_ttl == contract.FAILED_TTL_SECONDS
    assert (job.success_callback, job.failure_callback, job.stopped_callback) == (None,) * 3
    return job


@pytest.fixture
async def site(
    committed: AsyncEngine,
    accounts: dict[str, User],
    monkeypatch: pytest.MonkeyPatch,
    redis_url: str,
) -> AsyncIterator[Site]:
    """Клиент использует мигрированную тестовую базу и изолированную очередь Redis."""
    use_database(monkeypatch, dbtools.own_url())
    storage = config.storage.model_copy(update={"redis_url": SecretStr(redis_url)})
    monkeypatch.setattr(config, "storage", storage)
    db = redistools.session_db()
    cache = redistools.client(db)
    queue = contract.audit_queue(cache)
    assert queue.job_ids == []
    freeze(monkeypatch)
    version = await arrange(committed)
    set_id = (await ids_of(NAME))[0]
    try:
        async with client(create_app()) as http:
            yield Site(http, accounts, P | {"set_id": set_id}, version, queue)
    finally:
        redistools.flush(db)
        assert cache.dbsize() == 0


async def test_two_simultaneous_posts_commit_one_audit_and_one_key(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Оба POST ждут AUDIT_START, затем оба готовят задачу до первого EXEC."""
    meeting = threading.Barrier(2, timeout=5)
    original = ring.ring
    prepared = []

    def simultaneous(connection: Redis, *, pipeline: Pipeline | None = None) -> Job:
        assert pipeline is not None
        job = original(connection, pipeline=pipeline)
        prepared.append(job.id)
        assert site.queue.job_ids == []
        meeting.wait()
        return job

    monkeypatch.setattr(ring, "ring", simultaneous)
    async with asyncio.timeout(20), asyncio.TaskGroup() as group:
        async with holding():
            first = group.create_task(site.post())
            one = await dbtools.lock_waiters(locks.AUDIT_START)
            second = group.create_task(site.post())
            both = await dbtools.lock_waiters(locks.AUDIT_START, at_least=2)
            assert await fetch(COUNTS) == [(0, 0, 0)]
            assert site.queue.job_ids == []
    assert (one, both, await holders()) == (1, 2, 0)
    assert len(prepared) == len(set(prepared)) == 2
    winner = _job(site, 1)
    assert winner.id in prepared
    assert site.queue.job_ids == [winner.id]
    loser = next(identifier for identifier in prepared if identifier != winner.id)
    assert not site.queue.connection.exists(Job.key_for(loser))
    responses = [first.result(), second.result()]
    assert [response.status_code for response in responses] == [201, 201]
    assert [response.json()["id"] for response in responses] == [1, 1]
    assert [response.headers["cache-control"] for response in responses] == ["no-store"] * 2
    card = await site.card(1)
    assert card.status_code == 200
    assert responses[0].json() == responses[1].json() == card.json()
    assert responses[0].json()["file_state"] == "none"
    assert (card.json()["domain"], card.json()["status"]) == (SHOWN, "queued")
    assert card.json()["set"] == {"id": site.body["set_id"], "name": NAME, "version": 1}
    assert card.json()["page_limit"] == ONE.page_limit_default
    assert card.json()["ignore_robots"] is False
    assert await fetch(COUNTS) == [(1, 1, 1)]
    user_id = site.users["u"].id
    canonical = json.dumps(site.body, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("ascii")).hexdigest()
    assert await fetch(RECORD) == [
        (
            1,
            "queued",
            site.version,
            None,
            "queued",
            user_id,
            user_id,
            UUID(KEY),
            "POST /api/audits",
            digest,
            201,
            True,
            True,
        )
    ]


async def test_lost_response_then_finished_audit_and_a_different_key(site: Site) -> None:
    """Обрыв на клиенте после ответа сервера. Завершение освобождает тройку, но не ключ."""

    async def lose(response: httpx.Response) -> None:
        assert response.status_code == 201
        raise httpx.ReadError("синтетический обрыв ответа", request=response.request)

    site.http.event_hooks["response"].append(lose)
    try:
        with pytest.raises(httpx.ReadError, match="синтетический обрыв ответа"):
            await site.post()
    finally:
        site.http.event_hooks["response"].remove(lose)
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert await fetch("SELECT id, status FROM audits") == [(1, "queued")]
    first_job = _job(site, 1)
    assert site.queue.job_ids == [first_job.id]
    retry = await site.post()
    assert (retry.status_code, retry.json()["id"]) == (201, 1)
    conflict = await site.post(OTHER)
    assert (conflict.status_code, conflict.json()["kind"]) == (409, "same-audit")
    assert conflict.json()["audit"] == {"id": 1, "status": "queued", "domain": SHOWN}
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert site.queue.job_ids == [first_job.id]
    await execute("UPDATE audits SET status = 'done' WHERE id = 1")
    reordered = dict(reversed(list(site.body.items())))
    again = await site.http.post(PATH, headers=site.headers(), json=reordered)
    card = await site.card(1)
    assert (again.status_code, card.status_code) == (201, 200)
    assert again.json() == card.json()
    assert (again.json()["id"], again.json()["status"]) == (1, "done")
    assert await fetch(COUNTS) == [(1, 1, 2)]
    another = await site.post(OTHER)
    assert (another.status_code, another.json()["id"], another.json()["status"]) == (
        201,
        2,
        "queued",
    )
    old = await site.post()
    assert (old.status_code, old.json()["id"], old.json()["status"]) == (201, 1, "done")
    assert await fetch(COUNTS) == [(2, 2, 3)]
    second_job = _job(site, 2)
    assert second_job.id != first_job.id
    assert site.queue.job_ids == [first_job.id, second_job.id]
    assert await fetch("SELECT key, audit_id FROM request_keys ORDER BY audit_id") == [
        (UUID(KEY), 1),
        (UUID(OTHER), 2),
    ]


async def test_failure_after_both_inserts_rolls_back_and_releases_the_key(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = request_keys.keep
    inside = []
    outside = []

    async def fail_after_key(
        session: AsyncSession, launch: request_keys.Launch, number: int
    ) -> None:
        await original(session, launch, number)
        inside.append(tuple((await session.execute(text(COUNTS))).one()))
        outside.append(await fetch(COUNTS))
        assert site.queue.job_ids == []
        raise RuntimeError("синтетический сбой после обеих вставок")

    with monkeypatch.context() as patch:
        patch.setattr(request_keys, "keep", fail_after_key)
        failed = await site.post()
    assert inside == [(1, 1, 1)]
    assert outside == [[(0, 0, 0)]]
    assert authtools.refused(failed, "internal") == []
    assert "синтетический сбой" not in failed.text
    assert await fetch(COUNTS) == [(0, 0, 0)]
    assert await holders() == 0
    assert site.queue.job_ids == []
    assert not site.queue.connection.exists("ai-geo-audit:audits:created:1")
    retry = await site.post()
    assert (retry.status_code, retry.json()["id"]) == (201, 2)
    assert site.queue.job_ids == [_job(site, 2).id]
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert await fetch("SELECT key, audit_id FROM request_keys") == [(UUID(KEY), 2)]
    again = await site.post()
    assert (again.status_code, again.json()["id"]) == (201, 2)
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert site.queue.job_ids == [_job(site, 2).id]


def assert_invalid_key(response: httpx.Response, kind: str) -> None:
    assert (response.status_code, response.json()) == (
        422,
        {
            "detail": "Запрос заполнен неверно — проверьте данные",
            "kind": "invalid",
            "retry": False,
            "errors": [{"loc": ["header", HEADER], "type": kind}],
        },
    )


@pytest.mark.parametrize("error", [ValueError, RecursionError], ids=["value", "recursion"])
async def test_fingerprint_failure_rejects_body_without_writes(
    site: Site, monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    """Сбой отпечатка до создания оставляет ключ свободным для повторного POST."""
    received: list[dict[str, object]] = []

    def fail_fingerprint(body: dict[str, object]) -> str:
        received.append(body.copy())
        raise error("синтетический сбой отпечатка")

    with monkeypatch.context() as patch:
        patch.setattr(request_keys, "fingerprint", fail_fingerprint)
        response = await site.post(KEY)
    assert received == [site.body]
    assert (response.status_code, response.json()) == (
        422,
        {
            "detail": "Запрос заполнен неверно — проверьте данные",
            "kind": "invalid",
            "retry": False,
            "errors": [{"loc": ["body"], "type": "json_invalid"}],
        },
    )
    assert "синтетический сбой отпечатка" not in response.text
    assert await fetch(COUNTS) == [(0, 0, 0)]
    assert await holders() == 0
    assert site.queue.job_ids == []
    connection = site.queue.connection
    assert list(connection.scan_iter(match="rq:job:*")) == []
    assert list(connection.scan_iter(match="ai-geo-audit:audits:created:*")) == []

    retry = await site.post(KEY)
    assert (retry.status_code, retry.json()["id"], retry.json()["status"]) == (201, 1, "queued")
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert await fetch("SELECT key, audit_id FROM request_keys") == [(UUID(KEY), 1)]
    job = _job(site, 1)
    assert site.queue.job_ids == [job.id]
    repeated = await site.post(KEY)
    assert (repeated.status_code, repeated.json()) == (201, retry.json())
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert site.queue.job_ids == [job.id]


async def test_invalid_mode_leaves_key_free_for_corrected_request(site: Site) -> None:
    """После отказа по режиму исправленный POST с тем же ключом создаёт один аудит."""
    refused = await site.post(KEY, mode="invalid-mode")
    reason = "режим — срочный или экономный — выберите режим"
    assert (refused.status_code, refused.json()) == (
        400,
        {
            "kind": "audit-refused",
            "retry": False,
            "detail": reason,
            "reasons": [{"field": None, "text": reason}],
        },
    )
    assert await fetch(COUNTS) == [(0, 0, 0)]
    assert site.queue.job_ids == []
    assert not site.queue.connection.exists("ai-geo-audit:audits:created:1")

    corrected = await site.post(KEY)
    assert corrected.status_code == 201
    card = corrected.json()
    assert (card["id"], card["status"], card["mode"]) == (1, "queued", site.body["mode"])
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert await fetch("SELECT user_id, key, audit_id FROM request_keys") == [
        (site.users["u"].id, UUID(KEY), 1)
    ]
    job = _job(site, 1)
    assert site.queue.job_ids == [job.id]
    saved = await fetch(RECORD)
    assert len(saved) == 1

    repeated = await site.post(KEY)
    assert (repeated.status_code, repeated.json()) == (201, card)
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert await fetch(RECORD) == saved
    assert site.queue.job_ids == [job.id]


async def test_key_is_bound_to_account_route_and_original_body(site: Site) -> None:
    headers = authtools.pass_of(site.users["u"])
    missing = await site.http.post(PATH, headers=headers, json=site.body)
    assert_invalid_key(missing, "missing")
    assert_invalid_key(await site.post("abc"), "uuid_parsing")
    assert await fetch(COUNTS) == [(0, 0, 0)]
    assert (await site.post()).status_code == 201
    before = await fetch(RECORD)
    assert_invalid_key(await site.post(mode="urgent"), "key_reused")
    assert_invalid_key(await site.post(country="PL"), "key_reused")
    assert_invalid_key(await site.post(set_id=999999), "key_reused")
    assert_invalid_key(await site.post(sc_video_indexed=None), "key_reused")
    assert await fetch(RECORD) == before
    assert await fetch(COUNTS) == [(1, 1, 1)]
    await execute("UPDATE request_keys SET route = 'POST /api/audits/1/retry'")
    assert_invalid_key(await site.post(), "key_reused")
    other = await site.post(who="m", country="PL")
    assert (other.status_code, other.json()["id"]) == (201, 2)
    assert await fetch(COUNTS) == [(2, 2, 2)]
    assert await fetch("SELECT user_id, key FROM request_keys ORDER BY audit_id") == [
        (site.users["u"].id, UUID(KEY)),
        (site.users["m"].id, UUID(KEY)),
    ]


async def test_expired_key_does_not_override_an_active_target(site: Site) -> None:
    assert (await site.post()).status_code == 201
    await execute("UPDATE request_keys SET created_at = now() - interval '25 hours'")
    occupied = await site.post()
    assert (occupied.status_code, occupied.json()["kind"]) == (409, "same-audit")
    assert await fetch(COUNTS) == [(1, 1, 1)]
    await execute("UPDATE audits SET status = 'done' WHERE id = 1")
    fresh = await site.post()
    assert (fresh.status_code, fresh.json()["id"]) == (201, 2)
    assert await fetch("SELECT key, audit_id FROM request_keys") == [(UUID(KEY), 2)]
    assert await fetch(COUNTS) == [(2, 1, 3)]


async def test_access_crawl_permissions_and_set_selection(site: Site) -> None:
    out = await site.http.post(PATH, headers={HEADER: KEY}, json=site.body)
    flagged = await site.post(who="n")
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(flagged, "change-password") == []
    assert (out.status_code, flagged.status_code) == (403, 403)
    assert site.queue.job_ids == []
    for wrong in ({"set_id": True}, {"set_id": 0}, {"unknown": "лишнее"}):
        response = await site.post(**wrong)
        assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    absent = await site.post(set_id=999999)
    assert (absent.status_code, absent.json()["kind"]) == (400, "audit-refused")
    assert absent.json()["reasons"][0]["field"] == "set_id"
    options = {"page_limit": ONE.page_limits[-1], "ignore_robots": True}
    denied = await site.post(**options)
    assert (denied.status_code, denied.json()["kind"]) == (400, "audit-refused")
    assert [reason["field"] for reason in denied.json()["reasons"]] == [
        "page_limit",
        "ignore_robots",
    ]
    assert await fetch(COUNTS) == [(0, 0, 0)]
    assert site.queue.job_ids == []
    assert (await site.post()).status_code == 201
    for who, locale in (("m", {"country": "PL"}), ("a", {"language": "en"})):
        allowed = await site.post(who=who, **locale, **options)
        assert allowed.status_code == 201
        assert {k: allowed.json()[k] for k in options} == options
    assert await fetch(COUNTS) == [(3, 3, 3)]
    await execute(ARCHIVE, site.version)
    replay = await site.post()
    assert (replay.status_code, replay.json()["id"]) == (201, 1)
    archived = await site.post(OTHER, country="PL", language="pl")
    assert (archived.status_code, archived.json()["kind"]) == (400, "audit-refused")
    assert archived.json()["reasons"][0]["field"] == "set_id"
    assert await fetch(COUNTS) == [(3, 3, 3)]
    assert site.queue.job_ids == [_job(site, number).id for number in (1, 2, 3)]


async def test_lock_timeout_leaves_the_key_free(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(create, "LOCK_WAIT_SECONDS", 1)
    async with holding():
        response = await site.post()
    assert (response.status_code, response.json()["kind"]) == (503, "busy")
    assert response.headers["retry-after"] == "60"
    assert await fetch(COUNTS) == [(0, 0, 0)]
    assert site.queue.job_ids == []
    assert (await site.post()).status_code == 201
    assert await fetch(COUNTS) == [(1, 1, 1)]


async def test_post_dispatch_observes_committed_rows(
    site: Site,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Перед постановкой отдельное соединение уже видит аудит, ключ и автора перехода."""
    loop = asyncio.get_running_loop()
    original = ring.ring
    observed = []

    def inspect_commit(connection: Redis, *, pipeline: Pipeline | None = None) -> Job:
        future = asyncio.run_coroutine_threadsafe(fetch(RECORD), loop)
        observed.append((future.result(timeout=5), site.queue.job_ids))
        return original(connection, pipeline=pipeline)

    monkeypatch.setattr(ring, "ring", inspect_commit)
    response = await site.post()
    assert (response.status_code, response.json()["id"], response.json()["status"]) == (
        201,
        1,
        "queued",
    )
    [saved] = await fetch(RECORD)
    assert saved[0] == 1
    assert saved[5:8] == (site.users["u"].id, site.users["u"].id, UUID(KEY))
    assert saved[-2:] == (True, True)
    assert observed == [([saved], [])]
    job = _job(site, 1)
    assert site.queue.job_ids == [job.id]
    repeat = await site.post()
    assert (repeat.status_code, repeat.json()) == (201, response.json())
    assert repeat.json()["file_state"] == "none"
    assert observed == [([saved], [])]
    assert site.queue.job_ids == [job.id]


@pytest.mark.parametrize("sent", [False, True], ids=["before-exec", "lost-reply"])
async def test_redis_failure_and_recovery_with_the_same_key(
    site: Site,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    sent: bool,
) -> None:
    """Обрыв до EXEC оставляет очередь пустой. Обрыв после EXEC сохраняет саму задачу."""
    original = Pipeline.execute
    interrupted = []
    caplog.set_level(logging.WARNING, logger="ai_geo_audit.queue")

    def disconnect(pipe: Pipeline, *args: Any, **kwargs: Any) -> Any:
        if not pipe.watching:
            return original(pipe, *args, **kwargs)
        if sent:
            original(pipe, *args, **kwargs)
        interrupted.append(site.queue.job_ids)
        raise exceptions.ConnectionError("private-redis-marker")

    with monkeypatch.context() as patch:
        patch.setattr(Pipeline, "execute", disconnect)
        first = await site.post()
    assert (first.status_code, first.json()["id"], first.json()["status"]) == (201, 1, "queued")
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert await fetch("SELECT id, status FROM audits") == [(1, "queued")]
    records = [r for r in caplog.records if getattr(r, "event", None) == "ring-not-sent"]
    assert len(records) == 1
    assert records[0].getMessage() == "звонок не ушёл: аудит № 1 ждёт следующего события"
    assert getattr(records[0], "error", None) == "ConnectionError"
    assert "private-redis-marker" not in caplog.text
    assert "private-redis-marker" not in first.text
    if sent:
        expected = [_job(site, 1).id]
    else:
        expected = []
        assert not site.queue.connection.exists("ai-geo-audit:audits:created:1")
    assert interrupted == [expected]
    assert site.queue.job_ids == expected
    assert (await site.post(who="n")).status_code == 403
    assert_invalid_key(await site.post(mode="urgent"), "key_reused")
    assert (await site.post(OTHER)).status_code == 409
    assert site.queue.job_ids == expected
    recovered = await site.post()
    assert (recovered.status_code, recovered.json()) == (201, first.json())
    job = _job(site, 1)
    assert site.queue.job_ids == [job.id]
    if sent:
        assert expected == [job.id]
    again = await site.post()
    assert (again.status_code, again.json()["id"]) == (201, 1)
    assert site.queue.job_ids == [job.id]
    assert await fetch(COUNTS) == [(1, 1, 1)]


@pytest.mark.parametrize(
    ("damaged", "lost_reply"),
    [("queue", False), ("queue", True), ("registry", False)],
    ids=["wrong-queue-type", "wrong-queue-type-lost-reply", "wrong-registry-type"],
)
async def test_partial_redis_failure_does_not_confirm_delivery(
    site: Site,
    monkeypatch: pytest.MonkeyPatch,
    damaged: str,
    lost_reply: bool,
) -> None:
    """Настоящий WRONGTYPE внутри EXEC не оставляет отметку или неполную задачу.

    Состояние читаем другим клиентом до возврата ошибки вызывающему. В отдельном случае
    ответ Redis об ошибке теряется уже после исполнения команд на сервере.
    """
    connection = site.queue.connection
    key = site.queue.key if damaged == "queue" else site.queue.redis_queues_keys
    receipt = "ai-geo-audit:audits:created:1"
    original = Pipeline.execute
    observed = []

    def observe_failure(pipe: Pipeline, *args: Any, **kwargs: Any) -> Any:
        if not pipe.watching:
            return original(pipe, *args, **kwargs)
        try:
            return original(pipe, *args, **kwargs)
        except exceptions.ResponseError as error:
            jobs = list(connection.scan_iter(match="rq:job:*"))
            observed.append((connection.get(receipt), jobs))
            if lost_reply:
                raise exceptions.ConnectionError("синтетический обрыв ответа EXEC") from error
            raise

    assert connection.set(key, b"wrong-type", nx=True)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(Pipeline, "execute", observe_failure)
            first = await site.post()
        assert (first.status_code, first.json()["id"], first.json()["status"]) == (
            201,
            1,
            "queued",
        )
        assert observed == [(None, [])]
        assert connection.get(key) == b"wrong-type"
        assert not connection.exists(receipt)
        assert await fetch(COUNTS) == [(1, 1, 1)]
        assert await fetch("SELECT key, audit_id FROM request_keys") == [(UUID(KEY), 1)]
        assert await fetch("SELECT id, status FROM audits") == [(1, "queued")]
    finally:
        connection.delete(key)
    assert site.queue.job_ids == []
    assert not connection.exists(receipt)
    recovered = await site.post()
    assert (recovered.status_code, recovered.json()) == (201, first.json())
    job = _job(site, 1)
    assert site.queue.job_ids == [job.id]
    repeat = await site.post()
    assert (repeat.status_code, repeat.json()) == (201, first.json())
    assert site.queue.job_ids == [job.id]
    assert connection.get(receipt) == job.id.encode()
    assert await fetch(COUNTS) == [(1, 1, 1)]


@pytest.mark.parametrize("saved", [False, True], ids=["rollback", "commit-reply-lost"])
async def test_unconfirmed_commit_waits_for_a_repeat(
    site: Site, monkeypatch: pytest.MonkeyPatch, saved: bool
) -> None:
    """Неизвестный исход фиксации разрешает повторное чтение ключа, без ранней постановки."""
    original = request_keys.keep
    reached = []

    async def interrupt_commit(
        session: AsyncSession, launch: request_keys.Launch, number: int
    ) -> None:
        await original(session, launch, number)
        commit = session.commit

        async def interrupted() -> None:
            reached.append(number)
            if saved:
                await commit()
            raise RuntimeError("синтетический обрыв при фиксации")

        patch.setattr(session, "commit", interrupted)

    with monkeypatch.context() as patch:
        patch.setattr(request_keys, "keep", interrupt_commit)
        failed = await site.post()
    assert reached == [1]
    assert authtools.refused(failed, "internal") == []
    assert await fetch(COUNTS) == ([(1, 1, 1)] if saved else [(0, 0, 0)])
    assert site.queue.job_ids == []
    assert not site.queue.connection.exists("ai-geo-audit:audits:created:1")
    retry = await site.post()
    number = 1 if saved else 2
    assert (retry.status_code, retry.json()["id"]) == (201, number)
    assert await fetch(COUNTS) == [(1, 1, 1)]
    assert site.queue.job_ids == [_job(site, number).id]


async def test_receipt_survives_consumption_and_does_not_block_worker_rings(site: Site) -> None:
    """Воркер может получить звонок и не найти свободного слота. Итог задачи не хранится."""
    first = await site.post()
    assert (first.status_code, first.json()["id"]) == (201, 1)
    job = _job(site, 1)
    connection = site.queue.connection
    assert connection.lpop(site.queue.key) == job.id.encode()
    assert connection.delete(job.key) == 1
    assert site.queue.job_ids == []
    repeat = await site.post()
    assert (repeat.status_code, repeat.json()["id"]) == (201, 1)
    assert site.queue.job_ids == []
    assert connection.get("ai-geo-audit:audits:created:1") == job.id.encode()
    ordinary = [ring.ring(connection).id for _ in range(2)]
    assert len({job.id, *ordinary}) == 3
    assert site.queue.job_ids == ordinary
    assert await fetch(COUNTS) == [(1, 1, 1)]


async def test_direct_creation_does_not_write_a_request_key(committed: AsyncEngine) -> None:
    """Прямой вызов Ч3.1 создаёт аудит и переход без автора и ключа повтора."""
    assert await fetch(COUNTS) == [(0, 0, 0)]
    version = await arrange(committed)
    assert await run(committed, version) == (created(1), False, 0)
    assert await fetch("SELECT author_id FROM audit_transitions") == [(None,)]
    assert await fetch(COUNTS) == [(1, 0, 1)]
