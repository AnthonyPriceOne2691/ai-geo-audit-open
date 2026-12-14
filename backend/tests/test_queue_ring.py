"""Звонок очереди аудитов (Ч3.3б, A515 (1)): задача `RUN_AUDIT` без аргументов, номер `ring-` и 32
знака, срок договора, итог не хранится, упавшая — сутки, данные — JSON. Числа спеки — числом (урок
Ч3.2а: константу из строки спеки судить и числом, не только «равна константе»).
"""

from __future__ import annotations

import json
import re
import zlib

import pytest
import redistools
from rq.job import Job
from rq.serializers import JSONSerializer

from ai_geo_audit.queue.contract import (
    FAILED_TTL_SECONDS,
    JOB_NAMES,
    JOB_TIMEOUT_SECONDS,
    QUEUE_NAME,
    RUN_AUDIT,
    audit_queue,
)
from ai_geo_audit.queue.ring import ring

RING_ID = re.compile(r"ring-[0-9a-f]{32}")


def test_contract_lists_one_job_name_the_audit_job() -> None:
    """Договор Ч3.3б: в `JOB_NAMES` — одно имя `RUN_AUDIT`, функция у воркера, имя — строкой."""
    assert sorted(JOB_NAMES) == [RUN_AUDIT]
    assert RUN_AUDIT == "ai_geo_audit.worker.jobs.run_audit"


@pytest.mark.usefixtures("redis_url")
def test_a515_two_rings_are_two_listed_jobs_without_arguments() -> None:
    """A515 (1): `ring` дважды — две задачи в `audits`: номера `ring-` и 32 знака, разные; функция
    `RUN_AUDIT`; аргументов нет; срок — `JOB_TIMEOUT_SECONDS`; `result_ttl` 0; `failure_ttl` —
    `FAILED_TTL_SECONDS`, сутки; данные — JSON."""
    client = redistools.client(redistools.session_db())
    first, second = ring(client), ring(client)
    assert audit_queue(client).job_ids == [first.id, second.id]
    assert first.id != second.id
    for number in (first.id, second.id):
        assert RING_ID.fullmatch(number), number
        job = Job.fetch(number, connection=client, serializer=JSONSerializer)
        assert job.origin == QUEUE_NAME
        assert job.func_name == RUN_AUDIT
        assert (list(job.args), job.kwargs) == ([], {})
        assert job.timeout == JOB_TIMEOUT_SECONDS
        assert job.result_ttl == 0
        assert job.failure_ttl == FAILED_TTL_SECONDS == 86400
        raw = client.hget(job.key, "data")
        assert isinstance(raw, bytes)
        assert json.loads(zlib.decompress(raw)) == [RUN_AUDIT, None, [], {}]
        assert (job.success_callback, job.failure_callback, job.stopped_callback) == (None,) * 3
