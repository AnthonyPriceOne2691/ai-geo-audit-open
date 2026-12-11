"""Звонок очереди аудитов (Ч3.3б, В1): задача `RUN_AUDIT` без аргументов значит «есть работа».

Номер аудита звонок не несёт: ждущие — строки базы, их порядок и N держит захват (Ч3.3а), и
подделанной задаче некуда указать. Зовут после фиксации: конец задачи (есть ждущие; и конец без
записи — аудит сняли из «в работе» снаружи), возврат в очередь, старт копии воркера. Номер —
`ring-` и 32 знака из `secrets`: звонок во время работы такого же не получает отказа, как получил
бы постоянный номер. Итог удачного не хранится (`result_ttl=0`), упавший — `FAILED_TTL_SECONDS`;
срок — договора (L326). `queue` базы не знает (Р11).
"""

from __future__ import annotations

import secrets

from redis import Redis
from rq.job import Job

from ai_geo_audit.queue.contract import FAILED_TTL_SECONDS, RUN_AUDIT, audit_queue

RING_PREFIX = "ring-"


def ring(connection: Redis) -> Job:
    """Звонок в очередь договора — задача `RUN_AUDIT` по имени, без аргументов и колбэков."""
    return audit_queue(connection).enqueue(
        RUN_AUDIT,
        job_id=RING_PREFIX + secrets.token_hex(16),
        result_ttl=0,
        failure_ttl=FAILED_TTL_SECONDS,
    )
