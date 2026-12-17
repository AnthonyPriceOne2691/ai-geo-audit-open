"""Договор очереди аудитов (Ч3.2): имя, сериализатор, сроки и имена задач; постановка — Ч3.3.

Задачу ставят только через фабрику `audit_queue()`: срок задаче даёт объект очереди при постановке
(`rq/queue.py:598–601`), у простого `rq.Queue` это 180 с.
"""

from __future__ import annotations

from redis import Redis
from rq import Queue
from rq.serializers import JSONSerializer

from ai_geo_audit.config import watch_limits

QUEUE_NAME = "audits"
#: Внешний предел задачи, пока нет живости Ч3.4: не дольше суток. Срок по объёму работы —
#: мягкий срок исполнителя этапов Ч3.3б (`worker/stages.py`), ниже этой константы.
JOB_TIMEOUT_SECONDS = 24 * 60 * 60
#: Предел шага (В4): шаг спрашивает `stop_requested()` на границе и перед каждым внешним запросом.
#: Сам внешний запрос — только внутри попытки, взятой `worker.stages.take` (Ч3.5а: `hold` и взятие
#: одной транзакцией); не взята — аудит сняли паузой или отменой, этап кончается «остановлен».
#: Этап не кончается, пока у него есть открытая попытка: ждёт её ответа или предела. Число — у
#: порогов сторожа (Ч3.4): от него считается «обработчик умер».
LONGEST_STEP_SECONDS = watch_limits.LONGEST_STEP_SECONDS
#: Срок хранения упавшей задачи в реестре упавших, с (В7): сутки; итог удачной не хранится —
#: причина сбоя аудита лежит в базе.
FAILED_TTL_SECONDS = 86400
#: Задача аудита (Ч3.3б) — по имени строкой: функцию-объект из `__main__` rq не ставит (проба 4
#: шага 0); функция — у воркера (`worker/jobs.py`).
RUN_AUDIT = "ai_geo_audit.worker.jobs.run_audit"
#: Имена задач договора; функции — у воркера (`worker/jobs.py`).
JOB_NAMES: frozenset[str] = frozenset({RUN_AUDIT})
SERIALIZER = JSONSerializer


class AuditQueue(Queue):
    """Очередь договора: срок задачи по умолчанию — `JOB_TIMEOUT_SECONDS`, а не 180 с rq."""

    DEFAULT_TIMEOUT = JOB_TIMEOUT_SECONDS


def audit_queue(connection: Redis) -> AuditQueue:
    """Объект очереди договора: имя, сериализатор JSON и срок договора."""
    return AuditQueue(QUEUE_NAME, connection=connection, serializer=SERIALIZER)
