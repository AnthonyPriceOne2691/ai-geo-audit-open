"""Звонок очереди аудитов (Ч3.3б, В1): задача `RUN_AUDIT` без аргументов значит «есть работа».

Номер аудита звонок не несёт: ждущие — строки базы, их порядок и N держит захват (Ч3.3а), и
подделанной задаче некуда указать. Зовут после фиксации: конец задачи (есть ждущие; и конец без
записи — аудит сняли из «в работе» снаружи), возврат в очередь, старт копии воркера. Номер —
`ring-` и 32 знака из `secrets`: звонок во время работы такого же не получает отказа, как получил
бы постоянный номер. Итог удачного не хранится (`result_ttl=0`), упавший — `FAILED_TTL_SECONDS`;
срок — договора (L326). `queue` базы не знает (Р11).

После фиксации действия с аудитом (Ч3.5а) звонит `after_commit`, когда исход говорит «звонок
нужен»: освободился слот или появился ждущий. Исход — любой объект с номером и признаком звонка
(`queue` слоем ниже `audits`). Redis недоступен — строка журнала сервиса без адреса и пароля:
действие уже зафиксировано, ждущего возьмёт следующий звонок. Так же звонит создание по HTTP
(Ч3.9в1) — клиентом `ring_client`, одним на приложение.
"""

from __future__ import annotations

import logging
import secrets
from typing import Final, Protocol

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from rq.job import Job

from ai_geo_audit.queue.contract import FAILED_TTL_SECONDS, RUN_AUDIT, audit_queue

RING_PREFIX = "ring-"
#: Срок соединения и каждого ответа Redis, с: работа уже записана, ответ человеку звонка не ждёт.
RING_SECONDS: Final = 2.0
NOT_SENT: Final = "звонок не ушёл: аудит № %s ждёт следующего события"

log = logging.getLogger("ai_geo_audit.queue")


class Rings(Protocol):
    """Исход действия: номер аудита и нужен ли звонок."""

    @property
    def number(self) -> int: ...

    @property
    def ring(self) -> bool: ...


def ring_client(url: str) -> Redis:
    """Синхронный клиент звонка: rq другого не берёт. Повторов нет, срок — `RING_SECONDS`; до первой
    команды не соединяется."""
    return Redis.from_url(
        url,
        socket_timeout=RING_SECONDS,
        socket_connect_timeout=RING_SECONDS,
        retry=Retry(NoBackoff(), 0),
    )


def ring(connection: Redis) -> Job:
    """Звонок в очередь договора — задача `RUN_AUDIT` по имени, без аргументов и колбэков."""
    return audit_queue(connection).enqueue(
        RUN_AUDIT,
        job_id=RING_PREFIX + secrets.token_hex(16),
        result_ttl=0,
        failure_ttl=FAILED_TTL_SECONDS,
    )


def after_commit(connection: Redis, outcome: Rings) -> None:
    """Звонок после фиксации, если исход его просит; сбой Redis — строка журнала без текста
    ошибки (в нём адрес), класс ошибки — полем записи."""
    if not outcome.ring:
        return
    try:
        ring(connection)
    except RedisError as error:
        fields = {"event": "ring-not-sent", "error": type(error).__name__}
        log.warning(NOT_SENT, outcome.number, extra=fields)
