"""Пересборка файла отчёта у законченного аудита (Ч5.6в): ядро команды `python -m …reports rebuild`.

Шаги сборки — те же, что у этапа «файл». Запись — под замком строки аудита: он снова «готов», и
номер версии всё ещё следующий; другая команда успела раньше — номер занят, книга с прежним номером
не пишется, сборка идёт заново со следующим. Шаг аудита не заводится: этап уже прошёл. Тревоги нет —
исход виден в консоли.
"""

from __future__ import annotations

from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.hold import NO_AUDIT
from ai_geo_audit.audits.models import WORDS, Audit, AuditStatus
from ai_geo_audit.audits.steps import AUDIT_NUMBER, checked_number
from ai_geo_audit.reports.assemble import Assembled, Halt, assemble, order
from ai_geo_audit.reports.source import SourceRefusedError, next_version

NOT_DONE: Final = "аудит № {}: {} — файл пересобирается только у «готов»"


class RebuildRefusedError(Exception):
    """Пересобрать нельзя: причина словами."""


async def rebuild(engine: AsyncEngine, audit_id: int) -> Assembled:
    """Следующая версия файла аудита `audit_id` — собрана и записана; негодный номер — отказ
    `AuditRefusedError` до базы."""
    audit_id = checked_number(audit_id, AUDIT_NUMBER)
    while True:
        async with AsyncSession(engine) as session:
            await _finished(session, audit_id)
        what = await order(engine, audit_id)
        try:
            file = await assemble(engine, what, Halt(lambda: False))
        except SourceRefusedError as refusal:
            file = what.withheld(str(refusal))
        if await _write(engine, audit_id, file):
            return file


async def _finished(session: AsyncSession, audit_id: int, *, lock: bool = False) -> None:
    """Аудит есть и он «готов» — иначе отказ; `lock` — замок строки до конца транзакции."""
    found = select(Audit.status).where(Audit.id == audit_id)
    if lock:
        found = found.with_for_update(key_share=True)
    status = (await session.execute(found)).scalar()
    if status is None:
        raise RebuildRefusedError(NO_AUDIT.format(audit_id))
    if status is not AuditStatus.DONE:
        raise RebuildRefusedError(NOT_DONE.format(audit_id, WORDS[status]))


async def _write(engine: AsyncEngine, audit_id: int, file: Assembled) -> bool:
    """Строка версии под замком строки аудита; `False` — номер уже занят, записи нет."""
    async with AsyncSession(engine) as session:
        await _finished(session, audit_id, lock=True)
        if await next_version(session, audit_id) != file.version:
            return False
        session.add(file.row(audit_id))
        await session.commit()
    return True
