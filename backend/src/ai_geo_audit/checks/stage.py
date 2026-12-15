"""Этап «проверки сайта» (Ч5.1б): итог каждой проверки набора аудита — своей транзакцией.

Договор исполнителя Ч3.3б: функция этапа получает работу — движок, номер аудита, номер задачи — и
кончает «кончен» или «остановлен». Слой `worker` выше `checks`: исход здесь своим перечислением,
переходник к исходу исполнителя и место этапа в боевом списке — у слоя `worker` (Ч4.5).

Порядок:
1. Чтение своей сессией, закрытой до счёта: строки набора (`check_rows`), коды со сделанным шагом
   `check`, отметки специалиста аудита.
2. Строки без сделанного шага — по порядку набора; вывод движка — под `greenlet_spawn` SQLAlchemy
   и вне транзакции записи: счёт идёт в главном потоке, сигнал срока задачи его прерывает;
   поставщик фактов ждёт базу через `await_only`, цикл на это время свободен; замок строки
   аудита на счёте не держится.
3. Запись — своя транзакция на проверку: `hold`, шаг `check` с кодом целью, `record`, закрытие
   шага с итогом, фиксация. Задача аудит не держит или шаг не взят — откат, «остановлен».
4. Все строки записаны — «кончен».

Остановку процесса спрашивает исполнитель на границе этапа; паузу и отмену этап видит по `hold`.
Ошибки базы, срок задачи и исключение поставщика не перехватываются: выходят к исполнителю, сессия
записи закрывается откатом — у прерванной проверки нет ни итога, ни шага.
"""

from __future__ import annotations

import enum
from collections.abc import Mapping
from typing import Final, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.util import greenlet_spawn

from ai_geo_audit.audits.closing import finish_step
from ai_geo_audit.audits.hold import hold
from ai_geo_audit.audits.models import Audit, AuditStep, StepKind, StepStatus
from ai_geo_audit.audits.steps import ClaimState, claim_step
from ai_geo_audit.checks.engine import Supplier, evaluate
from ai_geo_audit.checks.record import record
from ai_geo_audit.checks.rows import CheckRow, check_rows
from ai_geo_audit.checks.rules import Rule
from ai_geo_audit.checks.verdict import Verdict

#: Отметки специалиста — колонки аудита (Ч3.1в); их читают правила с отметкой.
MARKS: Final = ("sc_sitemap_submitted", "sc_video_indexed", "logs_ai_bots")


class Ending(enum.Enum):
    """Чем кончился этап."""

    DONE = "кончен"
    STOPPED = "остановлен"


class Work(Protocol):
    """Работа этапа — структурно `Work` исполнителя Ч3.3б: движок, номер аудита, номер задачи."""

    @property
    def engine(self) -> AsyncEngine: ...

    @property
    def audit(self) -> int: ...

    @property
    def job(self) -> str: ...


async def run_checks(work: Work, *, rules: Mapping[str, Rule], facts: Supplier) -> Ending:
    """Итоги проверок набора аудита `work.audit` без сделанного шага — по порядку набора."""
    rows, done, marks = await _read(work)
    for row in rows:
        if row.code in done:
            continue
        verdict = await greenlet_spawn(evaluate, row, rules=rules, facts=facts, marks=marks)
        if not await _write(work, row, verdict):
            return Ending.STOPPED
    return Ending.DONE


async def _read(work: Work) -> tuple[list[CheckRow], frozenset[str], dict[str, object]]:
    """Строки набора, коды со сделанным шагом `check` и отметки — одной сессией, до счёта."""
    async with AsyncSession(work.engine) as session:
        rows = await check_rows(session, work.audit)
        done = await session.scalars(
            select(AuditStep.target).where(
                AuditStep.audit_id == work.audit,
                AuditStep.kind == StepKind.CHECK,
                AuditStep.status == StepStatus.DONE,
            )
        )
        codes = frozenset(done)
        columns = [getattr(Audit, name) for name in MARKS]
        found = (await session.execute(select(*columns).where(Audit.id == work.audit))).one()
    return rows, codes, dict(zip(MARKS, found, strict=True))


async def _write(work: Work, row: CheckRow, verdict: Verdict) -> bool:
    """Итог одной проверки и её шаг — одной фиксацией; `False` — записи нет, откат."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        held = await hold(session, work.audit, work.job)
        if not held.holds:
            return False
        step = await claim_step(session, work.audit, StepKind.CHECK, row.code)
        if step.state is not ClaimState.TAKEN:
            return False
        written = await record(session, work.audit, work.job, verdict, row)
        result = {"status": verdict.finding.status.value, "result": written.result_id}
        await finish_step(session, step.number, result)
        await session.commit()
    return True


# проба: файл в диффе, не сливать
