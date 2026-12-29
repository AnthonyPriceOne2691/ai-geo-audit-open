"""Данные отчёта из базы (Ч5.6б): паспорт аудита, сводка, итоги проверок набора, выводы страниц.

Итоги — только проверок набора аудита, в порядке его редакции (`check_rows` Ч5.1б). Слова
статусов, важности и области — таблицы проверок и справочника, текст основания — `describe`: те же,
что у экрана и журнала. Сводка — `summary` Ч5.1б как есть: её расхождение со строками ловит
пересчёт (`reports.recount`). У проверки набора нет итога — отказ «проверок без итога — k из M»:
файл не выпускается. Сайт в паспорте — в виде для людей, версия файла — следующая за последней.

Выводы страниц, кроме «ОК», — потоком пачками по `BATCH`: проверки по порядку, внутри —
статусы `error`, `attention`, `no_data`, внутри статуса — путь побайтно (`COLLATE "C"`); пачка идёт
после последнего пути прошлой. Путь — буквами (`paths.shown`), порядок — по пути из базы. Книга
читает поток не на цикле событий, а в своём потоке исполнения (`asyncio.to_thread`): каждая пачка
— запрос сессии на её цикле. Чтение потока на самом цикле — отказ, а не вечное ожидание.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from typing import Any, Final, NamedTuple, cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.domain import display
from ai_geo_audit.audits.models import MODE_WORDS, Audit
from ai_geo_audit.audits.sitemap_summary import SitemapSummary, saved_sitemap, sitemap_summary
from ai_geo_audit.audits.steps import AUDIT_NUMBER, checked_number
from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.models import CheckResult, CheckResultPage
from ai_geo_audit.checks.rows import CheckRow as EditionRow
from ai_geo_audit.checks.rows import check_rows
from ai_geo_audit.checks.summary import summary
from ai_geo_audit.checks.verdict import WORDS as CHECK_WORDS
from ai_geo_audit.checks.verdict import Basis, Finding, Status, Tally
from ai_geo_audit.reference.models import (
    UNIT_WORDS,
    Importance,
    ReferenceCheck,
    ReferenceRevision,
    Scope,
    Unit,
)
from ai_geo_audit.reference.models import WORDS as REFERENCE_WORDS
from ai_geo_audit.reports.data import (
    Block,
    CheckRow,
    Counts,
    PageRow,
    Passport,
    ReportData,
    Summary,
    Words,
)
from ai_geo_audit.reports.models import LANGUAGE, FileKind, ReportFile
from ai_geo_audit.reports.paths import shown
from ai_geo_audit.reports.recount import counts_of, score_of
from ai_geo_audit.sets.models import CheckSet, CheckSetVersion

NO_RESULT: Final = "проверок без итога — {} из {}"
ON_LOOP: Final = "поток страниц читается вне цикла событий сессии — через asyncio.to_thread"
#: Выводов страниц в одной пачке потока.
BATCH: Final = 1000
#: Статусы листа книги «Страницы» по порядку: выводы без замечаний туда не пишутся.
PAGE_ORDER: Final = (Status.ERROR, Status.ATTENTION, Status.NO_DATA)
WORDS: Final = Words(
    status={str(status): CHECK_WORDS[status] for status in Status},
    importance={str(level): REFERENCE_WORDS[level] for level in Importance},
    scope={str(scope): REFERENCE_WORDS[scope] for scope in Scope},
)


class SourceRefusedError(ValueError):
    """Данные отчёта не собраны: причина словами — файл не выпускается."""


@dataclass(frozen=True, slots=True)
class _Source:
    """Итог проверки, чьи выводы страниц идут в поток: код, имя, номер итога, его единица."""

    code: str
    name: str
    result_id: int
    unit: Unit | None


def _shown_sitemap(sitemap: SitemapSummary | None) -> SitemapSummary | None:
    """Пути карты для книги приводятся к читаемому виду до проверки стоп-листом."""
    if sitemap is None:
        return None
    missing = tuple(replace(page, path=shown(page.path)) for page in sitemap.missing)
    return replace(sitemap, missing=missing)


def _go_on() -> None:
    """Перед пачкой спрашивать нечего."""


async def report_data(
    session: AsyncSession, audit_id: object, *, before_batch: Callable[[], None] = _go_on
) -> ReportData:
    """Данные отчёта аудита в сессии вызывающего; поток страниц — ленивый, читается один раз.
    `before_batch` зовётся в потоке книги перед каждой пачкой: его исключение кончает поток до
    запроса к сессии."""
    rows = await check_rows(session, audit_id)
    number = checked_number(audit_id, AUDIT_NUMBER)
    found = await session.execute(select(CheckResult).where(CheckResult.audit_id == number))
    results = {result.code: result for result in found.scalars()}
    missing = sum(row.code not in results for row in rows)
    if missing:
        raise SourceRefusedError(NO_RESULT.format(missing, len(rows)))
    names = await _names(session, number, [row.code for row in rows])
    checks = tuple(_check(row, names[row.code], results[row.code]) for row in rows)
    # Поток — только у итогов со счётом страниц: у итога без счёта (область «сайт») выводов нет;
    # вывод в базе у такого итога сверка с пересчётом называет на «Проверках».
    sources = tuple(
        _Source(row.code, names[row.code], results[row.code].id, results[row.code].unit)
        for row, check in zip(rows, checks, strict=True)
        if check.pages is not None
    )
    saved = await session.scalar(select(saved_sitemap(number)))
    return ReportData(
        sitemap=_shown_sitemap(await sitemap_summary(session, number, saved)),
        passport=await _passport(session, number),
        summary=await _summary(session, number),
        checks=checks,
        pages=_stream(session, asyncio.get_running_loop(), sources, before_batch),
        words=WORDS,
    )


async def _names(session: AsyncSession, number: int, codes: Sequence[str]) -> dict[str, str]:
    """Имена проверок по коду — из редакции аудита."""
    found = await session.execute(
        select(ReferenceCheck.code, ReferenceCheck.name)
        .join(Audit, Audit.reference_revision_id == ReferenceCheck.revision_id)
        .where(Audit.id == number, ReferenceCheck.code.in_(codes))
    )
    return dict(found.all())


async def _passport(session: AsyncSession, number: int) -> Passport:
    """Паспорт: сайт для людей, набор и его версия, редакция, режим, язык и страна, время сборки,
    следующая версия файла."""
    audit = (
        await session.execute(
            select(Audit.domain, Audit.mode, Audit.language, Audit.country)
            .add_columns(CheckSet.name, CheckSetVersion.number, ReferenceRevision.number)
            .join(CheckSetVersion, CheckSetVersion.id == Audit.check_set_version_id)
            .join(CheckSet, CheckSet.id == CheckSetVersion.set_id)
            .join(ReferenceRevision, ReferenceRevision.id == Audit.reference_revision_id)
            .where(Audit.id == number)
        )
    ).one()
    domain, mode, language, country, check_set, set_version, edition = audit
    return Passport(
        site=display(domain),
        audit_id=number,
        check_set=check_set,
        set_version=set_version,
        edition=edition,
        mode=MODE_WORDS[mode],
        language=language,
        country=country,
        built_at=datetime.now(UTC),
        file_version=await next_version(session, number),
    )


async def next_version(session: AsyncSession, audit_id: int) -> int:
    """Номер версии за последней у файла XLS аудита на языке файла; версий нет — 1."""
    last = select(func.coalesce(func.max(ReportFile.version), 0)).where(
        ReportFile.audit_id == audit_id,
        ReportFile.kind == FileKind.XLS,
        ReportFile.language == LANGUAGE,
    )
    return int((await session.execute(last)).scalar_one()) + 1


async def _summary(session: AsyncSession, number: int) -> Summary:
    """Сводка Ч5.1б в виде данных отчёта: оценка сайта, счёт итогов, блоки по порядку."""
    total = await summary(session, number)
    blocks = tuple(Block(name, score_of(score)) for name, score in total.blocks.items())
    return Summary(score=score_of(total.site), counts=counts_of(total.counts), blocks=blocks)


def _check(row: EditionRow, name: str, result: CheckResult) -> CheckRow:
    """Строка «Проверок»: строка редакции и её итог; счёт страниц — только у итога со счётом."""
    counts = (result.pages_ok, result.pages_attention, result.pages_error, result.pages_no_data)
    tally = None if None in counts else Tally(*cast("tuple[int, int, int, int]", counts))
    detail = result.detail
    if result.basis is Basis.KEY_PAGE and detail is not None:
        detail = shown(detail)
    # Доля относится к итогу. Для замеров страниц _Source сохраняет исходную единицу.
    unit = Unit.PERCENT if result.basis is Basis.SHARE else result.unit
    finding = Finding(result.status, result.basis, result.value, result.threshold, detail)
    return CheckRow(
        code=row.code,
        block=row.block,
        name=name,
        importance=str(row.importance),
        scope=str(row.scope),
        status=str(result.status),
        basis_text=describe(finding, unit=unit, tally=tally),
        value=result.value,
        threshold=result.threshold,
        unit=_unit(unit),
        pages=None if tally is None else Counts(*tally),
        detail=detail,
        recommendation=result.recommendation,
    )


def _unit(unit: Unit | None) -> str | None:
    """Единица словом; у «числа» слова нет — ячейка пустая."""
    return None if unit is None else UNIT_WORDS[unit] or None


def _stream(
    session: AsyncSession,
    loop: asyncio.AbstractEventLoop,
    sources: tuple[_Source, ...],
    before_batch: Callable[[], None],
) -> Iterator[PageRow]:
    """Выводы страниц, кроме «ОК», по порядку листа — пачками, каждая на цикле сессии."""
    for source in sources:
        for status in PAGE_ORDER:
            after = ""
            while True:
                before_batch()
                batch = _on_loop(loop, partial(_batch, session, source.result_id, status, after))
                yield from (_page(source, item) for item in batch)
                if len(batch) < BATCH:
                    break
                after = batch[-1].page


def _on_loop(
    loop: asyncio.AbstractEventLoop, make: Callable[[], Coroutine[Any, Any, list[_Item]]]
) -> list[_Item]:
    """Пачка на цикле сессии из потока исполнения книги; на самом цикле — отказ до создания
    корутины: ожидание циклом самого себя не кончилось бы."""
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if running is loop:
        raise RuntimeError(ON_LOOP)
    return asyncio.run_coroutine_threadsafe(make(), loop).result()


class _Item(NamedTuple):
    """Вывод страницы не «ОК»: вид основания у него есть всегда (проверка `basis_kind`)."""

    page: str
    status: Status
    basis: Basis
    value: Decimal | None
    threshold: Decimal | None
    unit: Unit | None
    detail: str | None


async def _batch(session: AsyncSession, result_id: int, status: Status, after: str) -> list[_Item]:
    """Пачка выводов статуса `status` итога — колонками, путь побайтно после `after`."""
    pages = CheckResultPage
    page = pages.page.collate("C")
    found = await session.execute(
        select(pages.page, pages.status, pages.basis, pages.value, pages.threshold)
        .add_columns(pages.unit, pages.detail)
        .where(pages.result_id == result_id, pages.status == status, page > after)
        .order_by(page)
        .limit(BATCH)
    )
    return [_Item(*item) for item in found.all()]


def _page(source: _Source, item: _Item) -> PageRow:
    """Строка «Страниц»: путь буквами, текст основания страницы; единица — своя или итога."""
    finding = Finding(item.status, item.basis, item.value, item.threshold, item.detail, item.unit)
    return PageRow(
        code=source.code,
        name=source.name,
        path=shown(item.page),
        status=str(item.status),
        basis_text=describe(finding, unit=item.unit or source.unit),
        value=item.value,
        threshold=item.threshold,
        detail=item.detail,
    )
