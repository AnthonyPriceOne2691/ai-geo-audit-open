"""Состояние файла отчёта (Ч5.6б): `ready`, `withheld`, `building` или `none`.

Хранятся только исходы сборки — строки `report_files`. `building` и `none` выводятся из статуса и
этапа аудита: обрыв посреди сборки не оставляет вечного «собирается». Строки версий судятся только
у «готов»: `ready` и `withheld` у других статусов не бывают; причина — только у `withheld`.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from sqlalchemy import Select, select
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


def _latest_xls(number: int) -> Select[ReportFile]:
    """Последняя версия XLS независимо от исхода. Удержание закрывает и прежние версии."""
    return (
        select(ReportFile)
        .where(
            ReportFile.audit_id == number,
            ReportFile.kind == FileKind.XLS,
            ReportFile.language == LANGUAGE,
        )
        .order_by(ReportFile.version.desc())
        .limit(1)
    )


async def read_xls(session: AsyncSession, audit_id: object) -> tuple[str, bytes] | None:
    """Имя и байты доступной книги одним чтением вместе со статусом аудита.

    Проверка исхода снаружи подзапроса исключает возврат к прежней готовой версии.
    """
    number = checked_number(audit_id, AUDIT_NUMBER)
    latest = (
        _latest_xls(number)
        .with_only_columns(ReportFile.audit_id, ReportFile.state, ReportFile.name, ReportFile.body)
        .subquery()
    )
    query = (
        select(latest.c.name, latest.c.body)
        .join_from(latest, Audit, Audit.id == latest.c.audit_id)
        .where(Audit.status == AuditStatus.DONE, latest.c.state == Outcome.READY)
    )
    found = (await session.execute(query)).one_or_none()
    if found is None or found.body is None:
        return None
    return found.name, found.body


async def file_state(session: AsyncSession, audit_id: object) -> FileState:
    """Состояние файла аудита в сессии вызывающего: статус и этап аудита, последняя версия файла
    вида XLS на языке файла. Нет аудита — отказ словами `NO_AUDIT`; записи нет."""
    number = checked_number(audit_id, AUDIT_NUMBER)
    found = select(Audit.status, Audit.stage).where(Audit.id == number)
    audit = (await session.execute(found)).one_or_none()
    if audit is None:
        raise AuditRefusedError(NO_AUDIT.format(number))
    versions = _latest_xls(number).with_only_columns(
        ReportFile.version, ReportFile.state, ReportFile.reason, ReportFile.name
    )
    last = (await session.execute(versions)).one_or_none()
    return decide(audit.status, audit.stage, None if last is None else Last(*last))
