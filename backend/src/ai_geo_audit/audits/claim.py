"""Захват аудита задачей (Ч3.3а): своя транзакция под замком `AUDIT_CLAIM`, исход значением.

Порядок спеки: в начатой транзакции — отказ до запросов, её не трогаем; номер задачи и первый
этап — до базы; первыми запросами — предел ожидания 5 с и замок; N — из настройки без кэша; счёт
«в работе»; охрана номера; первый ждущий по `QUEUE_ORDER`; `change_status` и колонки захвата той же
транзакцией; фиксация. Код 55P03 — откат, затем исход «захват занят дольше 5 с»: транзакция после
55P03 сорвана (проба 1 шага 0); числа — взятые до отката (L354). Иной сбой, и на фиксации, —
откат и он же наружу: его читает воркер — строка журнала с именем класса, аудит как был (спека
Ч3.3, «Задача»). Под замком — только SQL: ждать замка до 5 с можно, пока держатель не ходит в
сеть. Уровень — READ COMMITTED: счёт после замка видит зафиксированные захваты (L296).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final, NamedTuple, cast

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit, AuditMode, AuditStatus
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.settings import values
from ai_geo_audit.storage import locks

#: Предел ожидания замка захвата, с — константа без настройки: правка — через ревью.
LOCK_WAIT_SECONDS: Final = 5
_LOCK_NOT_AVAILABLE: Final = "55P03"
JOB_ID: Final = re.compile(r"ring-[0-9a-f]{32}")
STAGE: Final = re.compile(r"[a-z][a-z_]{0,39}")
#: Порядок очереди — одним выражением, его берёт место в очереди Ч3.9: продолженный (`started_at`
#: есть) раньше нового, срочный раньше экономного, затем время создания и номер; по возрастанию
#: «ложь» раньше «истины».
QUEUE_ORDER: Final = (
    Audit.started_at.is_(None),
    Audit.mode != AuditMode.URGENT,
    Audit.created_at,
    Audit.id,
)
NOT_FRESH: Final = "захват — с новой транзакции: закройте начатую и повторите"
BAD_JOB: Final = "номер задачи не по образцу: ring- и 32 знака 0–9, a–f"
BAD_STAGE: Final = "первый этап не по образцу: строчная латиница и _, с буквы, до 40 знаков"
BUSY: Final = "захват занят дольше {} с"
NO_SLOTS: Final = "слотов нет: в работе {} из {}"
HOLDS: Final = "задача {} уже держит аудит № {}"
NO_WAITING: Final = "в очереди нет ждущих аудитов"
TAKEN: Final = "взят аудит № {}: в работе {} из {}"


class Claimed(NamedTuple):
    """Исход захвата: номер взятого аудита или None; в работе k из N — None, пока не сосчитаны;
    слова исхода."""

    number: int | None
    running: int | None
    limit: int | None
    words: str


@dataclass(slots=True)
class _Counted:
    """Числа, взятые до сбоя: исход 55P03 — из них, объекты сессии после отката истекают (L354)."""

    running: int | None = None
    limit: int | None = None


async def claim(session: AsyncSession, job_id: object, first_stage: object) -> Claimed:
    """Первый ждущий аудит — «в работе» за задачей `job_id`, порядок спеки. Взят — фиксация; исход
    без записи — откат; отказ до базы — `AuditRefusedError`; негодное N — `SettingInvalid` и откат;
    иной сбой, и на фиксации, — откат и он же наружу. После любого исхода, кроме отказа в начатой
    транзакции, сессия не в транзакции и замка `AUDIT_CLAIM` у неё нет."""
    if session.in_transaction():
        raise AuditRefusedError(NOT_FRESH)
    if not isinstance(job_id, str) or JOB_ID.fullmatch(job_id) is None:
        raise AuditRefusedError(BAD_JOB)
    if first_stage is not None and (
        not isinstance(first_stage, str) or STAGE.fullmatch(first_stage) is None
    ):
        raise AuditRefusedError(BAD_STAGE)
    counted = _Counted()
    try:
        outcome = await _work(session, job_id, first_stage, counted)
        if outcome.number is None:
            await session.rollback()
        else:
            await session.commit()
    except DBAPIError as failure:
        await session.rollback()
        if getattr(failure.orig, "sqlstate", None) != _LOCK_NOT_AVAILABLE:
            raise
        return Claimed(None, counted.running, counted.limit, BUSY.format(LOCK_WAIT_SECONDS))
    except Exception:
        await session.rollback()
        raise
    return outcome


async def _work(
    session: AsyncSession, job_id: str, first_stage: str | None, counted: _Counted
) -> Claimed:
    """Шаги под замком по порядку спеки."""
    setting = text("SELECT set_config('lock_timeout', :value, true)")
    await session.execute(setting, {"value": f"{LOCK_WAIT_SECONDS}s"})
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": locks.AUDIT_CLAIM})
    counted.limit = limit = cast(int, (await values.current(session, "audits_parallel")).value)
    running_now = select(func.count()).select_from(Audit).where(Audit.status == AuditStatus.RUNNING)
    counted.running = running = (await session.execute(running_now)).scalar_one()
    if running >= limit:
        return Claimed(None, running, limit, NO_SLOTS.format(running, limit))
    holding = select(Audit.id).where(Audit.status == AuditStatus.RUNNING, Audit.job_id == job_id)
    held = (await session.execute(holding)).scalar()
    if held is not None:
        return Claimed(None, running, limit, HOLDS.format(job_id, held))
    first = (
        select(Audit)
        .where(Audit.status == AuditStatus.QUEUED)
        .order_by(*QUEUE_ORDER)
        .limit(1)
        .execution_options(populate_existing=True)
    )
    # Если пауза или отмена опередила захват, один раз перечитываем очередь под тем же замком.
    for attempt in range(2):
        audit = (await session.execute(first)).scalar()
        if audit is None:
            return Claimed(None, running, limit, NO_WAITING)
        changed = await change_status(session, audit, AuditStatus.RUNNING)
        if changed.written:
            break
        if attempt == 1 or changed.status not in (AuditStatus.PAUSED, AuditStatus.CANCELLED):
            return Claimed(None, running, limit, changed.words)
    columns = (
        update(Audit)
        .where(Audit.id == audit.id)
        .values(
            job_id=job_id,
            # Начало транзакции могло предшествовать созданию аудита во время ожидания замка.
            started_at=func.coalesce(Audit.started_at, func.clock_timestamp()),
            stage=func.coalesce(Audit.stage, first_stage),
        )
        .execution_options(synchronize_session=False)
    )
    await session.execute(columns)
    taken = running + 1
    return Claimed(audit.id, taken, limit, TAKEN.format(audit.id, taken, limit))
