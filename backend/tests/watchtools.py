"""Обвязка тестов сторожа (Ч3.4): копии воркера записями rq в Redis, возраст отметки — записью в
базу, команды копиям — подпиской на их каналы, исходящие — чтением списка. Часы сторожа для задач
без аудита — свои у теста: `World.now`."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import asyncpg
import dbtools
import pytest
import redistools
from redis import Redis
from redis.client import PubSub
from rq.utils import now, utcformat
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_claim import T0, audit, job
from test_audits_models import BASE, insert_committed
from workertools import WORKERS_KEY

from ai_geo_audit import alerts, config
from ai_geo_audit.audits import stage_names
from ai_geo_audit.config.watch_limits import LOST_SECONDS
from ai_geo_audit.queue.contract import audit_queue
from ai_geo_audit.watch.loop import Watcher

#: Отметка на секунду старше порога «умер».
GONE = LOST_SECONDS + 1
#: Время первого захвата, этап и номер задачи зависшего — как у аудита, что уже шёл.
HANGING: dict[str, Any] = {
    "status": "running",
    "job_id": job(1),
    "stage": "b",
    "started_at": T0,
}
ROWS = (
    "SELECT id, domain, status, job_id, stage, started_at, reason, returns, hung, resume_at,"
    " beat_at, extract(epoch FROM clock_timestamp() - beat_at)::float8 AS age,"
    " extract(epoch FROM resume_at - clock_timestamp())::float8 AS later FROM audits ORDER BY id"
)


async def execute(query: str, *args: object) -> None:
    """Запрос своим соединением с фиксацией."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await conn.execute(query, *args)
    finally:
        await conn.close()


async def value(query: str, *args: object) -> Any:
    """Одно значение своим соединением."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return await conn.fetchval(query, *args)
    finally:
        await conn.close()


async def until(
    happened: Callable[[], Awaitable[bool]],
    timeout: float = 20,  # noqa: ASYNC109 -- опрос
) -> None:
    """Ждать, пока случится, не дольше `timeout`; не случилось — краснеет тут."""
    end = time.monotonic() + timeout
    while not await happened():
        assert time.monotonic() < end, "не случилось в срок"
        await asyncio.sleep(0.05)


async def rows() -> dict[str, dict[str, Any]]:
    """Аудиты по имени — все колонки жизни; `age` — возраст отметки, `later` — до срока, с."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        found = await conn.fetch(ROWS)
    finally:
        await conn.close()
    return {row["domain"].split(".")[0]: dict(row) for row in found}


async def row(name: str = "a") -> dict[str, Any]:
    return (await rows())[name]


async def age(seconds: float, name: str = "a") -> datetime:
    """Отметке аудита — столько секунд; → сама отметка."""
    query = "UPDATE audits SET beat_at = clock_timestamp() - $1::interval WHERE domain = $2"
    await execute(query, timedelta(seconds=seconds), f"{name}.example.org")
    beat: datetime = (await row(name))["beat_at"]
    return beat


async def seed(*inserts: tuple[str, dict[str, Any]]) -> None:
    await insert_committed(*BASE, *inserts)


def hanging(name: str = "a", **extra: Any) -> tuple[str, dict[str, Any]]:
    """Аудит «в работе» за `job(1)`, этап «b»; отметка — за тестом."""
    return audit(name, **(HANGING | extra))


def put_copy(client: Redis, name: str, busy: str | None = None, *, silent: float = 0) -> None:
    """Запись живой копии `name`, как у rq: признак жизни — `silent` с назад, задача — `busy`."""
    key = f"rq:worker:{name}"
    entry = {"last_heartbeat": utcformat(now() - timedelta(seconds=silent)), "queues": "audits"}
    client.sadd(WORKERS_KEY, key)
    client.delete(key)
    client.hset(key, mapping=entry | ({"current_job": busy} if busy else {}))


def drop_copy(client: Redis, name: str) -> None:
    """Копия убита целиком: записи нет, имя в реестре осталось (проба П3)."""
    client.delete(f"rq:worker:{name}")


@dataclass
class World:
    """Сторож теста с его базой и Redis."""

    engine: AsyncEngine
    client: Redis
    url: str
    now: float = 1000.0
    watcher: Watcher = field(init=False)
    _channels: PubSub = field(init=False)

    def __post_init__(self) -> None:
        self._channels = self.client.pubsub(ignore_subscribe_messages=True)
        self._channels.psubscribe("rq:pubsub:*")
        self._channels.get_message(timeout=1)
        self.restart()

    def restart(self) -> None:
        """Новый процесс сторожа: память между проходами пуста."""
        self.watcher = Watcher(lambda: self.engine, self.url, clock=lambda: self.now)

    async def turn(self, times: int = 1) -> None:
        for _ in range(times):
            await self.watcher.turn()

    def commands(self) -> list[tuple[str, str]]:
        """Команды копиям с прошлого вопроса: копия и задача; иная команда — своим именем."""
        found = []
        while (message := self._channels.get_message(timeout=0.2)) is not None:
            copy = message["channel"].decode().removeprefix("rq:pubsub:")
            payload = json.loads(message["data"])
            known = payload["command"] == "stop-job"
            found.append((copy, payload["job_id"] if known else payload["command"]))
        return found

    def alerts(self) -> list[str]:
        """Тексты исходящих, старые первыми."""
        found = self.client.lrange(alerts.OUTBOX, 0, -1)
        return [json.loads(record)["text"] for record in reversed(found)]

    def rings(self) -> int:
        """Задач в очереди договора."""
        return int(audit_queue(self.client).count)

    def close(self) -> None:
        self._channels.close()


@pytest.fixture
def on_stand(redis_url: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """Конфиг процесса — на базу и Redis теста: исходящие идут по нему."""
    storage = config.StorageSettings(database_url=dbtools.own_url(), redis_url=redis_url)
    monkeypatch.setattr(config, "storage", storage)
    return redis_url


@pytest.fixture
async def world(committed: AsyncEngine, on_stand: str) -> AsyncIterator[World]:
    made = World(committed, redistools.client(redistools.session_db()), on_stand)
    yield made
    made.close()


@pytest.fixture
def titles(monkeypatch: pytest.MonkeyPatch) -> None:
    """Название этапа «b» — как даст его поставка этапа."""
    monkeypatch.setitem(stage_names.TITLES, "b", "Обход сайта")
