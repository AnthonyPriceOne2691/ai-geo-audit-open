"""Сверка номера задачи при записи пачки (Ч3.3а): строка аудита под замком в транзакции
вызывающего, исход значением.

Порядок спеки: номер аудита (`type(x) is int`, L131) и номер задачи — до базы; строка аудита
`FOR NO KEY UPDATE` (Р1, L255): смену статуса — паузу и отмену — держит до фиксации пачки, вставки
со ссылкой на аудит (шаги, `FOR KEY SHARE`) не держит. Строка перечитывается под замком
(`populate_existing`): сессии — с `expire_on_commit=False`, и объект из карты сессии держал бы
прежние статус и номер. Держит, если «в работе» и номер тот же. Транзакция —
вызывающего: здесь нет фиксации, отката и своей транзакции, ошибки базы не перехватываются (L9).
"""

from __future__ import annotations

from typing import Final, NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.claim import BAD_JOB, JOB_ID
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import WORDS, Audit, AuditStatus
from ai_geo_audit.audits.steps import checked_number

BAD_AUDIT: Final = "номер аудита не целое число"
NO_AUDIT: Final = "аудита № {} нет"
NOT_RUNNING: Final = "аудит № {} сейчас «{}»"
OTHER_JOB: Final = "аудит № {} держит другая задача"
HELD: Final = "аудит № {} держит эта задача"


class Held(NamedTuple):
    """Исход сверки: держит ли задача аудит, слова исхода."""

    holds: bool
    words: str


async def hold(session: AsyncSession, audit_id: object, job_id: object) -> Held:
    """Держит ли задача `job_id` аудит `audit_id` — в транзакции вызывающего; замок строки — до
    её конца. Отказ — `AuditRefusedError` до запроса к базе; не держит — исход без записи."""
    audit_id = checked_number(audit_id, BAD_AUDIT)
    if not isinstance(job_id, str) or JOB_ID.fullmatch(job_id) is None:
        raise AuditRefusedError(BAD_JOB)
    row = (
        select(Audit)
        .where(Audit.id == audit_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    audit = (await session.execute(row)).scalar()
    if audit is None:
        return Held(False, NO_AUDIT.format(audit_id))
    if audit.status != AuditStatus.RUNNING:
        return Held(False, NOT_RUNNING.format(audit_id, WORDS[audit.status]))
    if audit.job_id != job_id:
        return Held(False, OTHER_JOB.format(audit_id))
    return Held(True, HELD.format(audit_id))
