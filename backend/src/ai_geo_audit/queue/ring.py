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
действие уже зафиксировано, ждущего возьмёт следующий звонок.

Для создания по HTTP `after_creation` записывает звонок и отметку по номеру аудита
одной транзакцией Redis. Последняя команда сверяет результат постановки до записи отметки.
Отметка живёт весь срок повтора независимо от удаления задачи воркером. Обычные звонки
при старте и освобождении слота этой отметки не используют.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Callable
from datetime import timedelta
from typing import Final, Protocol

from redis import Redis
from redis.client import Pipeline
from redis.exceptions import RedisError, WatchError
from rq.job import Job

from ai_geo_audit.queue.contract import FAILED_TTL_SECONDS, RUN_AUDIT, audit_queue

RING_PREFIX = "ring-"
CREATION_RECEIPT: Final = "ai-geo-audit:audits:created:{}"
SEND_TIMEOUT_SECONDS: Final = 5
NOT_SENT: Final = "звонок не ушёл: аудит № %s ждёт следующего события"

# EXEC изолирует команды, но не откатывает соседние команды при ошибке одной из них.
# RQ добавляет новую задачу в конец списка. До завершения EXEC воркер её не заберёт.
# Проверяем сохранение данных, регистрацию очереди и именно этот номер в хвосте.
# При частичном отказе снимаем только собственную незавершённую постановку.
_CONFIRM_CREATION: Final = """
local queue, job, receipt, registry = KEYS[1], KEYS[2], KEYS[3], KEYS[4]
local id = ARGV[1]
local pushed = redis.pcall('LINDEX', queue, -1) == id
local stored = redis.pcall('HEXISTS', job, 'data') == 1
local registered = redis.pcall('SISMEMBER', registry, queue) == 1
if pushed and stored and registered then
    local marked = redis.pcall('SET', receipt, id, 'EX', ARGV[2])
    if marked.ok then
        return 1
    end
end
if pushed then
    redis.call('RPOP', queue)
end
if stored then
    redis.call('DEL', job)
end
return redis.error_reply('ERR incomplete RQ enqueue')
"""

log = logging.getLogger("ai_geo_audit.queue")


class Rings(Protocol):
    """Исход действия: номер аудита и нужен ли звонок."""

    @property
    def number(self) -> int: ...

    @property
    def ring(self) -> bool: ...


def ring(connection: Redis, *, pipeline: Pipeline | None = None) -> Job:
    """Обычный звонок отправляется сразу. Переданный pipeline фиксирует вызывающий."""
    return audit_queue(connection).enqueue_call(
        RUN_AUDIT,
        job_id=RING_PREFIX + secrets.token_hex(16),
        result_ttl=0,
        failure_ttl=FAILED_TTL_SECONDS,
        pipeline=pipeline,
    )


def _not_sent(number: int, error: RedisError) -> None:
    fields = {"event": "ring-not-sent", "error": type(error).__name__}
    log.warning(NOT_SENT, number, extra=fields)


def _ring_once(connection: Redis, number: int, lifetime: timedelta) -> None:
    """WATCH защищает промежуток между проверкой и совместной записью задачи и отметки.

    Если подтверждение EXEC потерялось, повтор проверит ту же отметку. До EXEC ни одна
    команда постановки не выполняется. Успешный конкурент оставляет свою отметку.
    """
    receipt = CREATION_RECEIPT.format(number)
    try:
        with connection.pipeline(transaction=True) as pipe:
            watch: Callable[[str], bool] = pipe.watch
            if not watch(receipt):
                raise RedisError("Redis не подтвердил WATCH")
            if pipe.exists(receipt):
                return
            queue = audit_queue(connection)
            pipe.multi()
            job = ring(connection, pipeline=pipe)
            pipe.eval(
                _CONFIRM_CREATION,
                4,
                queue.key,
                job.key,
                receipt,
                queue.redis_queues_keys,
                job.id,
                int(lifetime.total_seconds()),
            )
            pipe.execute()
    except WatchError:
        # Обрыв соединения под WATCH тоже может дать WatchError.
        if not connection.exists(receipt):
            raise


def after_creation(url: str, number: int, lifetime: timedelta) -> None:
    """Восстановить звонок ждущего аудита после фиксации создания или при повторе POST."""
    try:
        with Redis.from_url(
            url,
            socket_connect_timeout=SEND_TIMEOUT_SECONDS,
            socket_timeout=SEND_TIMEOUT_SECONDS,
        ) as connection:
            _ring_once(connection, number, lifetime)
    except RedisError as error:
        _not_sent(number, error)


def after_commit(connection: Redis, outcome: Rings) -> None:
    """Звонок после фиксации, если исход его просит; сбой Redis — строка журнала без текста
    ошибки (в нём адрес), класс ошибки — полем записи."""
    if not outcome.ring:
        return
    try:
        ring(connection)
    except RedisError as error:
        _not_sent(outcome.number, error)
