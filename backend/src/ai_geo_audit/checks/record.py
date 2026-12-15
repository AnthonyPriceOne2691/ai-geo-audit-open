"""Запись итога проверки (Ч5.1б): под `hold` Ч3.3а — строка итога и выводы страниц пачками, в
транзакции вызывающего; исход значением.

Порядок: сначала `hold` — отказ номера аудита и задачи словами `hold` до базы; не держит —
исход без записи. Держит — строка итога (`RETURNING id`), затем выводы страниц многострочными
вставками по `BATCH`: у «ОК» — только страница и статус, у прочих — основание, значение, порог,
единица вывода и деталь. Рекомендация — текст строки редакции у «Ошибки» и «Внимания», у
прочих её нет; счёт страниц — из итога, у проверок «сайта» его нет. Фиксации, отката, своей
транзакции и перехвата ошибок базы нет (L9): записанное видно другим только после фиксации
вызывающего.
"""

from __future__ import annotations

from typing import Final, NamedTuple

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.hold import hold
from ai_geo_audit.checks.models import CheckResult, CheckResultPage
from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.verdict import PageVerdict, Status, Verdict

#: Выводов страниц в одной вставке: пачка держит число параметров запроса в пределе драйвера.
BATCH: Final = 1000
#: Статусы, у которых есть рекомендация строки редакции.
ADVISED: Final = (Status.ERROR, Status.ATTENTION)
RECORDED: Final = "записан: аудит № {}, проверка {}, страниц {}"


class Recorded(NamedTuple):
    """Исход записи: номер итога (`None` — записи нет) и слова исхода."""

    result_id: int | None
    words: str


async def record(
    session: AsyncSession, audit_id: object, job_id: object, verdict: Verdict, row: CheckRow
) -> Recorded:
    """Итог `verdict` строки `row` у аудита `audit_id` задачи `job_id` — в транзакции вызывающего,
    только если задача держит аудит; иначе — исход без записи словами `hold`."""
    held = await hold(session, audit_id, job_id)
    if not held.holds:
        return Recorded(None, held.words)
    finding, tally = verdict.finding, verdict.tally
    advised = finding.status in ADVISED
    result = (
        insert(CheckResult)
        .values(
            audit_id=audit_id,
            code=verdict.code,
            status=finding.status,
            basis=finding.basis,
            value=finding.value,
            threshold=finding.threshold,
            unit=verdict.unit,
            detail=finding.detail,
            pages_ok=None if tally is None else tally.ok,
            pages_attention=None if tally is None else tally.attention,
            pages_error=None if tally is None else tally.error,
            pages_no_data=None if tally is None else tally.no_data,
            recommendation=row.recommendation if advised else None,
        )
        .returning(CheckResult.id)
    )
    result_id = (await session.execute(result)).scalar_one()
    pages = verdict.pages
    for start in range(0, len(pages), BATCH):
        batch = [_page_row(result_id, page) for page in pages[start : start + BATCH]]
        await session.execute(insert(CheckResultPage).values(batch))
    return Recorded(result_id, RECORDED.format(audit_id, verdict.code, len(pages)))


def _page_row(result_id: int, page: PageVerdict) -> dict[str, object]:
    """Строка вывода страницы: у «ОК» основания, чисел и детали нет — в памяти вид у неё есть."""
    finding = page.finding
    full = finding.status is not Status.OK
    return {
        "result_id": result_id,
        "page": page.page,
        "status": finding.status,
        "basis": finding.basis if full else None,
        "value": finding.value if full else None,
        "threshold": finding.threshold if full else None,
        "unit": finding.unit if full else None,
        "detail": finding.detail if full else None,
    }


# проба: файл в диффе, не сливать
