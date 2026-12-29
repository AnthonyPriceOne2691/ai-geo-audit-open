"""Имя файла отчёта (Ч5.6б): `<домен>_<ГГГГ-ММ-ДД>_a<аудит>_v<N>.xlsx`, до 255 байт.

Домен — канонический, как в аудите: ASCII, кириллица — в виде `xn--`. Не влезает — домен
обрезается по границе метки, за ним ставятся `-` и первые 8 знаков hex его sha256: имена разных
длинных доменов не сходятся. Одна метка длиннее места режется по знакам. День — `file_day`: день
последнего закрытого шага проверок аудита по UTC; у следующих версий он тот же.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.models import AuditStep, StepKind
from ai_geo_audit.audits.steps import AUDIT_NUMBER, checked_number

#: Предел имени файла в байтах; имя — только ASCII, байт равен знаку.
LIMIT: Final = 255
#: Знаков суммы домена за обрезанным доменом.
DIGEST: Final = 8
#: Канонический домен — как проверка домена аудита.
_DOMAIN: Final = re.compile(r"[a-z0-9.-]{3,253}")


def file_name(domain: str, day: date, version: int, *, audit_id: int) -> str:
    """Имя файла содержит домен, день проверки по UTC, номер аудита и версию файла."""
    if not _DOMAIN.fullmatch(domain):
        raise ValueError("домен файла — канонический, как в аудите")
    if version < 1:
        raise ValueError(f"версия файла — от 1, дана {version}")
    if type(audit_id) is not int or not 1 <= audit_id < 2**63:
        raise ValueError("номер аудита — положительное целое в пределах bigint")
    tail = f"_{day.isoformat()}_a{audit_id}_v{version}.xlsx"
    if len(domain) + len(tail) <= LIMIT:
        return domain + tail
    room = LIMIT - len(tail) - 1 - DIGEST
    if room < 1:
        raise ValueError("версия файла не помещается в имя")
    cut = domain
    while len(cut) > room and "." in cut:
        cut = cut.rpartition(".")[0]
    digest = hashlib.sha256(domain.encode()).hexdigest()[:DIGEST]
    return f"{cut[:room]}-{digest}{tail}"


async def file_day(session: AsyncSession, audit_id: object) -> date | None:
    """День последнего закрытого шага проверок аудита по UTC; закрытых шагов нет — None."""
    number = checked_number(audit_id, AUDIT_NUMBER)
    last = await session.scalar(
        select(func.max(AuditStep.finished_at)).where(
            AuditStep.audit_id == number, AuditStep.kind == StepKind.CHECK
        )
    )
    return None if last is None else last.astimezone(UTC).date()
