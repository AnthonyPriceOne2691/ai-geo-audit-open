"""Этап «файл» (Ч5.6в): файл отчёта собирается сам, после проверок сайта и без инженера.

Договор исполнителя Ч3.3б — как у этапа проверок: функция получает работу и кончает «кончен» или
«остановлен». Переходник и место в боевом списке — у слоя `worker`; флаг остановки процесса приходит
доводом `stopping`.

Порядок:
1. Шаг `file` с целью `xls:<язык>` сделан — «кончен» без сборки и записи.
2. Сборка (`reports.assemble`) — вне транзакции записи; остановили — «остановлен», записи нет.
3. Запись — одна фиксация: `hold`, шаг, строка версии, закрытие шага. Задача аудит не держит или шаг
   не взят — откат, «остановлен».
4. Файл не выпущен — после фиксации одна тревога и строка ERROR журнала; аудит идёт дальше.

Сбой среды, ошибка базы, срок задачи и отказ данным без итога проверки выходят к исполнителю: ни
строки, ни сделанного шага нет, продолжение собирает заново.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Final

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.alerts import queue_alert
from ai_geo_audit.audits.closing import finish_step
from ai_geo_audit.audits.hold import hold
from ai_geo_audit.audits.models import AuditStep, StepKind, StepStatus
from ai_geo_audit.audits.steps import ClaimState, claim_step
from ai_geo_audit.checks.stage import Ending, Work
from ai_geo_audit.reports.assemble import (
    NOT_OUT,
    Assembled,
    Halt,
    HaltedError,
    assemble,
    log,
    order,
)
from ai_geo_audit.reports.models import LANGUAGE, FileKind

#: Цель шага `file`: вид и язык файла.
TARGET: Final = f"{FileKind.XLS}:{LANGUAGE}"
TITLE: Final = "файл отчёта не выпущен"
TODO: Final = (
    "устраните причину и пересоберите файл — docker compose exec worker"
    " python -m ai_geo_audit.reports rebuild {}"
)


async def run_file(work: Work, *, stopping: Callable[[], bool]) -> Ending:
    """Версия файла аудита `work.audit`; `stopping` — просили ли процесс остановиться."""
    if await _done(work):
        return Ending.DONE
    halt = Halt(stopping)
    try:
        halt.check()
        file = await assemble(work.engine, await order(work.engine, work.audit), halt)
    except HaltedError:
        return Ending.STOPPED
    if not await _write(work, file):
        return Ending.STOPPED
    if file.detail is not None:
        log.error(NOT_OUT, work.audit, file.version, file.detail)
        lines = [f"Аудит: № {work.audit}", f"Причина: {file.detail}"]
        await asyncio.to_thread(queue_alert, "СБОЙ", TITLE, lines, TODO.format(work.audit))
    return Ending.DONE


async def _done(work: Work) -> bool:
    """Сделан ли шаг файла у аудита."""
    async with AsyncSession(work.engine) as session:
        step = select(
            exists().where(
                AuditStep.audit_id == work.audit,
                AuditStep.kind == StepKind.FILE,
                AuditStep.target == TARGET,
                AuditStep.status == StepStatus.DONE,
            )
        )
        return bool((await session.execute(step)).scalar())


async def _write(work: Work, file: Assembled) -> bool:
    """Версия файла и её шаг — одной фиксацией; `False` — записи нет, откат."""
    async with AsyncSession(work.engine) as session:
        held = await hold(session, work.audit, work.job)
        if not held.holds:
            return False
        step = await claim_step(session, work.audit, StepKind.FILE, TARGET)
        if step.state is not ClaimState.TAKEN:
            return False
        row = file.row(work.audit)
        session.add(row)
        await session.flush()
        await finish_step(session, step.number, {"state": row.state.value, "version": row.version})
        await session.commit()
    return True
