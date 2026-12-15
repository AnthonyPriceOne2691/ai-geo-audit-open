"""Состояние файла отчёта (Ч5.6б): `ready`, `withheld`, `building` или `none`.

Хранятся только исходы сборки — строки `report_files`. `building` и `none` выводятся из статуса и
этапа аудита: обрыв посреди сборки не оставляет вечного «собирается». Строки версий судятся только
у «готов»: `ready` и `withheld` у других статусов не бывают; причина — только у `withheld`.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.steps import AUDIT_NUMBER, NO_AUDIT, checked_number
from ai_geo_audit.reports.models import LANGUAGE, FileKind, Outcome, ReportFile

#: Этап аудита «файл» (Ч5.6в): пока аудит «в работе» на нём, файл собирается.
FILE_STAGE: Final = "file"


class State(StrEnum):
    NONE = "none"
    BUILDING = "building"
    READY = "ready"
    WITHHELD = "withheld"


@dataclass(frozen=True, slots=True)
class Last:
    """Последняя версия файла аудита."""

    version: int
    outcome: Outcome
    reason: str | None
    name: str


@dataclass(frozen=True, slots=True)
class FileState:
    state: State
    reason: str | None = None
    version: int | None = None
    name: str | None = None


def decide(status: AuditStatus, stage: str | None, last: Last | None) -> FileState:
    """Состояние по статусу и этапу аудита и его последней версии файла."""
    if status is AuditStatus.RUNNING and stage == FILE_STAGE:
        return FileState(State.BUILDING)
    if status is not AuditStatus.DONE or last is None:
        return FileState(State.NONE)
    if last.outcome is Outcome.READY:
        return FileState(State.READY, None, last.version, last.name)
    return FileState(State.WITHHELD, last.reason, last.version, last.name)


async def file_state(session: AsyncSession, audit_id: object) -> FileState:
    """Состояние файла аудита в сессии вызывающего: статус и этап аудита, последняя версия файла
    вида XLS на языке файла. Нет аудита — отказ словами `NO_AUDIT`; записи нет."""
    number = checked_number(audit_id, AUDIT_NUMBER)
    found = select(Audit.status, Audit.stage).where(Audit.id == number)
    audit = (await session.execute(found)).one_or_none()
    if audit is None:
        raise AuditRefusedError(NO_AUDIT.format(number))
    versions = select(ReportFile.version, ReportFile.state, ReportFile.reason, ReportFile.name)
    last = (
        await session.execute(
            versions.where(
                ReportFile.audit_id == number,
                ReportFile.kind == FileKind.XLS,
                ReportFile.language == LANGUAGE,
            )
            .order_by(ReportFile.version.desc())
            .limit(1)
        )
    ).one_or_none()
    return decide(audit.status, audit.stage, None if last is None else Last(*last))
