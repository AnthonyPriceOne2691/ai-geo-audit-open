"""Живые копии воркера в Redis и команда копии (Ч3.4) — договор очереди, без базы.

Копия — регистрация rq в реестре воркеров очереди; живая — без отметки смерти и с признаком жизни
не старше `FRESHNESS_SECONDS`. Реестр держит имя и после смерти копии: её запись уходит по сроку, а
имя остаётся (проба П3), поэтому имя без записи — не копия. Задача копии — номер из её же записи:
его пишет главный процесс, когда берёт задачу, и снимает, когда процесс задачи кончился.

Команда `stop-job` — по каналу самой копии: копия сверяет номер задачи у себя и чужой пропускает.
Клиент — без `decode_responses`: ключи и значения — байты.

Давно ли живых копий нет — тоже в Redis: переживает перезапуск сторожа. Начало — первый проход
без копий, часы Redis; «уже сказано» — только после принятой тревоги. Появилась копия — оба
следа снимаются, и новое отсутствие считается заново.
"""

from __future__ import annotations

import datetime
from collections.abc import Mapping
from typing import Final, NamedTuple, cast

from redis import Redis
from rq.command import send_command
from rq.utils import now, utcparse
from rq.worker import Worker
from rq.worker_registration import WORKERS_BY_QUEUE_KEY

from ai_geo_audit.queue.contract import QUEUE_NAME

#: Порог свежести признака жизни: вдвое реже самого редкого признака — страж A506 (7) держит
#: признак в простое и под задачей не реже раза в 60 с (т[М]1).
FRESHNESS_SECONDS: Final = 120
#: Следы отсутствия копий: с какого мига и сказано ли.
ABSENCE_KEY: Final = "ai-geo-audit:watch:no-worker"
SINCE: Final = "since"
TOLD: Final = "told"


class Copy(NamedTuple):
    """Живая копия воркера: имя rq и номер задачи, если занята."""

    name: str
    job: str | None


def heartbeat(registration: Mapping[bytes, bytes]) -> datetime.datetime | None:
    """Последний признак жизни регистрации; поля нет или оно не разбирается — None."""
    try:
        return utcparse(registration[b"last_heartbeat"].decode())
    except (KeyError, UnicodeDecodeError, ValueError):
        return None


def fresh(registration: Mapping[bytes, bytes], at: datetime.datetime) -> bool:
    """Признак жизни есть и на момент `at` не старше порога."""
    beat = heartbeat(registration)
    return beat is not None and at - beat <= datetime.timedelta(seconds=FRESHNESS_SECONDS)


def live_copies(client: Redis) -> list[Copy]:
    """Живые копии очереди договора, по имени."""
    prefix = Worker.redis_worker_namespace_prefix
    at, found = now(), []
    for key in sorted(cast("set[bytes]", client.smembers(WORKERS_BY_QUEUE_KEY % QUEUE_NAME))):
        entry = cast("dict[bytes, bytes]", client.hgetall(key))
        if not entry or b"death" in entry or not fresh(entry, at):
            continue
        job = entry.get(b"current_job", b"").decode()
        found.append(Copy(key.decode().removeprefix(prefix), job or None))
    return found


def stop_job(client: Redis, copy: str, job: str) -> None:
    """Команда копии `copy` остановить задачу `job`: копия убивает только процесс задачи."""
    send_command(client, copy, "stop-job", job_id=job)


class Absence(NamedTuple):
    """Сколько секунд подряд нет копий и сказано ли об этом."""

    seconds: int
    told: bool


def note_absence(client: Redis) -> Absence:
    """Копий нет: начало — если не стоит — и сколько прошло от него."""
    moment = client.time()[0]
    client.hsetnx(ABSENCE_KEY, SINCE, str(moment))
    entry = cast("dict[bytes, bytes]", client.hgetall(ABSENCE_KEY))
    return Absence(moment - int(entry[SINCE.encode()]), TOLD.encode() in entry)


def mark_told(client: Redis) -> None:
    """Тревога принята: до появления копии новой не будет."""
    client.hset(ABSENCE_KEY, TOLD, "1")


def clear_absence(client: Redis) -> None:
    """Копия есть — следы прежнего отсутствия сняты."""
    client.delete(ABSENCE_KEY)
