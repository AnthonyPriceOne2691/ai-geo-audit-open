"""Выгрузка числа проверенных страниц за московский месяц для Статистики (№2725)."""

from __future__ import annotations

import argparse
import asyncio
import csv
import logging
import re
import sys
from collections.abc import Sequence
from contextlib import redirect_stderr
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import Select, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.sql.selectable import CTE

from ai_geo_audit.audits import timeline
from ai_geo_audit.audits.listing import SNAPSHOT
from ai_geo_audit.audits.models import Audit, AuditStatus, AuditStep, StepKind, StepStatus
from ai_geo_audit.checks.models import CheckResult, CheckResultPage
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.logs import setup_logging
from ai_geo_audit.reference.models import ReferenceCheck
from ai_geo_audit.sets.models import CheckSet, CheckSetItem, CheckSetVersion, ItemKind, SetKind
from ai_geo_audit.storage import build_engine

log = logging.getLogger("ai_geo_audit.monthly")

MOSCOW: Final = ZoneInfo("Europe/Moscow")
JUDGED: Final = (Status.OK, Status.ATTENTION, Status.ERROR)
PROG: Final = "python -m ai_geo_audit.monthly"


def bounds(month: str, now: datetime) -> tuple[datetime, datetime]:
    """Начало месяца включительно, начало следующего исключительно, оба по Москве."""
    if not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", month) or month.startswith("0000"):
        raise ValueError("Укажите существующий месяц в формате ГГГГ-ММ")
    year, number = map(int, month.split("-"))
    current = now.astimezone(MOSCOW)
    if (year, number) > (current.year, current.month):
        raise ValueError("Будущий месяц выгружать нельзя")
    start = datetime(year, number, 1, tzinfo=MOSCOW)
    end = datetime(year + number // 12, number % 12 + 1, 1, tzinfo=MOSCOW)
    return start, end


def _audits(start: datetime, end: datetime) -> CTE:
    """Дата окончания общая со списком аудитов. Без даты строка в интервал не попадает."""
    query = select(Audit.id).where(Audit.status == AuditStatus.DONE)
    joined, finished, _ = timeline.attach(query)
    return (
        joined.add_columns(Audit.reference_revision_id, Audit.check_set_version_id)
        .where(finished >= start, finished < end)
        .cte("monthly_audits")
    )


def _expected(audits: CTE) -> CTE:
    """Коды этапа checks в редакции и версии самого аудита, включая архивные версии."""
    item = CheckSetItem
    check = ReferenceCheck
    included = (
        exists()
        .where(
            item.version_id == audits.c.check_set_version_id,
            item.kind == ItemKind.CHECK,
            item.code == check.code,
        )
        .correlate(audits, check)
    )
    return (
        select(audits.c.id.label("audit_id"), check.code)
        .select_from(audits)
        .join(CheckSetVersion, CheckSetVersion.id == audits.c.check_set_version_id)
        .join(CheckSet, CheckSet.id == CheckSetVersion.set_id)
        .join(check, check.revision_id == audits.c.reference_revision_id)
        .where(or_(CheckSet.kind == SetKind.ALL_CHECKS, included))
        .cte("monthly_expected")
    )


def _results(expected: CTE) -> CTE:
    """Шаг check и итог записываются вместе. Отсутствие любого сохраняем для сверки."""
    step = AuditStep
    result = CheckResult
    return (
        select(expected.c.audit_id, result.id.label("result_id"), step.id.label("step_id"))
        .select_from(expected)
        .outerjoin(
            result,
            and_(result.audit_id == expected.c.audit_id, result.code == expected.c.code),
        )
        .outerjoin(
            step,
            and_(
                step.audit_id == expected.c.audit_id,
                step.kind == StepKind.CHECK,
                step.target == expected.c.code,
                step.status == StepStatus.DONE,
            ),
        )
        .cte("monthly_results")
    )


def _count(start: datetime, end: datetime) -> Select[int]:
    """Счёт в базе. Область каждой проверки задают записанные выводы её страниц."""
    results = _results(_expected(_audits(start, end)))
    complete = (
        select(results.c.audit_id)
        .group_by(results.c.audit_id)
        .having(
            func.count(results.c.result_id) == func.count(),
            func.count(results.c.step_id) == func.count(),
        )
        .cte("monthly_complete")
    )
    page = CheckResultPage
    pairs = (
        select(results.c.audit_id, page.page)
        .select_from(results)
        .join(complete, complete.c.audit_id == results.c.audit_id)
        .join(page, page.result_id == results.c.result_id)
        .where(page.status.in_(JUDGED))
        .distinct()
        .subquery("monthly_pairs")
    )
    return select(func.count()).select_from(pairs)


async def count_pages(engine: AsyncEngine, start: datetime, end: datetime) -> int:
    """Один снимок REPEATABLE READ READ ONLY, без фиксации и изменений схемы."""
    async with AsyncSession(engine) as session:
        await session.connection(execution_options=SNAPSHOT)
        try:
            result = await session.execute(_count(start, end))
            return result.scalar_one()
        finally:
            await session.rollback()


async def _read(start: datetime, end: datetime) -> int:
    engine = build_engine("monthly")
    try:
        return await count_pages(engine, start, end)
    finally:
        await engine.dispose()


def _write(target: Path, name: str, month: str, count: int) -> None:
    """Готовая строка заменяет прежний файл одной операцией в той же файловой системе."""
    with TemporaryDirectory(dir=target.parent) as folder:
        temporary = Path(folder) / "monthly.csv"
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream, lineterminator="\n").writerow((name, month, count))
        temporary.replace(target)


def main(argv: Sequence[str], *, now: datetime | None = None) -> int:
    """Три позиционных аргумента. Отказ ввода предшествует открытию базы и файла."""
    parser = argparse.ArgumentParser(prog=PROG, description="Проверенные страницы за месяц")
    parser.add_argument("month", metavar="ГГГГ-ММ")
    parser.add_argument("name", metavar="имя")
    parser.add_argument("path", type=Path, metavar="путь")
    try:
        call = parser.parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        start, end = bounds(call.month, now or datetime.now(tz=MOSCOW))
        if not call.name.strip() or "\n" in call.name or "\r" in call.name:
            raise ValueError("Имя проекта должно занимать одну непустую строку")
    except ValueError as refusal:
        sys.stderr.write(f"{refusal}\n")
        return 2
    if not log.hasHandlers():
        # Журнал команды идёт в stdout, в stderr остаётся сообщение для вызывающего.
        with redirect_stderr(sys.stdout):
            setup_logging(fmt="json")
    try:
        count = asyncio.run(_read(start, end))
        _write(call.path, call.name, call.month, count)
    except Exception as failure:
        kind = type(failure).__name__
        log.log(logging.ERROR, "%s", kind)
        sys.stderr.write(f"Сбой выгрузки ({kind})\n")
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
