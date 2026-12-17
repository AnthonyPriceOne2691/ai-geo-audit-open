"""Сверка номера задачи при записи пачки (Ч3.3а): строка аудита под замком в транзакции
вызывающего, исход значением.

Порядок спеки: номер аудита (`type(x) is int`, L131) и номер задачи — до базы; строка аудита
`FOR NO KEY UPDATE` (Р1, L255): смену статуса — паузу и отмену — держит до фиксации пачки, вставки
со ссылкой на аудит (шаги, `FOR KEY SHARE`) не держит. Строка перечитывается под замком
(`populate_existing`): сессии — с `expire_on_commit=False`, и объект из карты сессии держал бы
прежние статус и номер. Держит, если «в работе» и номер тот же; держит — той же записью отметка
жизни `beat_at` (Ч3.4), не чаще раза в `BEAT_SECONDS`: откат снимет и её. Транзакция —
вызывающего: здесь нет фиксации, отката и своей транзакции, ошибки базы не перехватываются (L9).

Ответ начатой попытки (Ч3.5а, вопрос владельца 2) сверяет `hold_answer`: ответ принадлежит
попытке, не задаче, — номер задачи не сверяется; держат статусы `ANSWERED`, списком «кто держит».
Замок — `FOR SHARE`: с паузой и отменой (`FOR NO KEY UPDATE`) не разминётся, ответы между собой не
ждут.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Final, NamedTuple

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.claim import BAD_JOB, JOB_ID
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import WORDS, Audit, AuditStatus
from ai_geo_audit.audits.steps import checked_number
from ai_geo_audit.config.watch_limits import BEAT_SECONDS

BAD_AUDIT: Final = "номер аудита не целое число"
NO_AUDIT: Final = "аудита № {} нет"
NOT_RUNNING: Final = "аудит № {} сейчас «{}»"
OTHER_JOB: Final = "аудит № {} держит другая задача"
HELD: Final = "аудит № {} держит эта задача"
ANSWER_HELD: Final = "аудит № {} принимает ответ начатой попытки"
#: Статусы, что принимают ответ начатой попытки: аудит ещё продолжится. «Ждёт подтверждения»,
#: «готов» и «отменён» не держат — данные под подтверждением и конечные не меняются.
ANSWERED: Final = (
    AuditStatus.QUEUED,
    AuditStatus.RUNNING,
    AuditStatus.PAUSED,
    AuditStatus.FAILED,
)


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
    await _beat(session, audit_id)
    return Held(True, HELD.format(audit_id))


async def _beat(session: AsyncSession, audit_id: int) -> None:
    """Отметка жизни под замком строки — часы базы в миг записи: `now()` стоял бы на начале
    транзакции, до ожидания замка."""
    moment = func.clock_timestamp()
    old = or_(Audit.beat_at.is_(None), Audit.beat_at < moment - timedelta(seconds=BEAT_SECONDS))
    query = update(Audit).where(Audit.id == audit_id, old).values(beat_at=moment)
    await session.execute(query.execution_options(synchronize_session=False))


async def hold_answer(session: AsyncSession, audit_id: object) -> Held:
    """Принимает ли аудит `audit_id` ответ начатой попытки — в транзакции вызывающего; замок
    строки `FOR SHARE` — до её конца. Отказ — `AuditRefusedError` до запроса к базе."""
    audit_id = checked_number(audit_id, BAD_AUDIT)
    row = select(Audit.status).where(Audit.id == audit_id).with_for_update(read=True)
    status = (await session.execute(row)).scalar()
    if status is None:
        return Held(False, NO_AUDIT.format(audit_id))
    if status not in ANSWERED:
        return Held(False, NOT_RUNNING.format(audit_id, WORDS[status]))
    return Held(True, ANSWER_HELD.format(audit_id))
