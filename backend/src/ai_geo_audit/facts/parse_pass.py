"""Проход разбора (Ч5.2а2): факты записанных страниц аудита в таблицу фактов — функция этапа,
исход «кончен» или «остановлен».

Страницы — строки `audit_pages` аудита с исходом «прочитана» без строки `raw` нынешней версии,
пачками в порядке номера строки: до `BATCH` страниц, до `BATCH_BYTES` тел и `FACTS_BYTES` фактов, но
не меньше одной страницы; записанная пачка отпущена до чтения следующей — вес пачки держит память
копии воркера. Чтение пачки — короткой транзакцией. Разбор — вне транзакции записи: копия
распаковывается не больше предела тела, `page_facts` — с адресом последнего запроса и заголовками
строки, свои ссылки — по домену аудита. Запись пачки — своя транзакция: `hold` Ч3.3а не держит —
«остановлен» без записи; держит — строки фактов, фиксация. Перед каждой пачкой — `stop`. Сбой
разбора страницы — строка с причиной словами без текста исключения, прочие страницы идут. Срок
задачи rq и ошибка базы выходят к вызывающему: обрыв до фиксации строк пачки не оставляет, и
следующий запуск разбирает её заново. Строка журнала — одна на проход: число записанных страниц и
счёт сбоев — по классам исключений и «копии тела нет».

Разбор идёт в потоке цикла: задачу держит один процесс воркера, пульс ему ведёт rq.
"""

from __future__ import annotations

import gzip
import io
import logging
import zlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, NamedTuple

from rq.timeouts import BaseTimeoutException
from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_geo_audit.audits.address import page_path
from ai_geo_audit.audits.hold import hold
from ai_geo_audit.audits.models import Audit, AuditPage
from ai_geo_audit.audits.steps import AUDIT_NUMBER, checked_number
from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.facts.markup import json_size
from ai_geo_audit.facts.models import FactsView, PageFacts
from ai_geo_audit.facts.page import FACTS_VERSION, page_facts
from ai_geo_audit.facts.store import write_facts

#: Страниц в пачке.
BATCH: Final = 100
#: Байт тел до страницы, с которой пачка ещё растёт; байт фактов в JSON, с которых она пишется:
#: в памяти враждебные факты бывают в 30 раз тяжелее своего JSON.
BATCH_BYTES: Final = 2 * 1024 * 1024
FACTS_BYTES: Final = 512 * 1024
#: Предел распакованной копии — с запасом над пределом тела запроса страницы (10 МиБ).
COPY_MAX: Final = 16 * 1024 * 1024
NO_COPY: Final = "копии тела нет"
BAD_COPY: Final = "копия тела не распаковывается"
PARSER: Final = "разбор страницы не удался: {}"

_log = logging.getLogger(__name__)


class PassEnd(StrEnum):
    """Исход прохода: страниц без фактов нынешней версии нет — или проход остановлен."""

    FINISHED = "finished"
    STOPPED = "stopped"


class _Page(NamedTuple):
    """Строка страницы для разбора: номер, путь, адрес последнего запроса, заголовки, копия."""

    number: int
    path: str
    url: str
    headers: list[list[str]]
    copy: bytes | None


class _Parsed(NamedTuple):
    """Итог разбора страницы: факты или причина сбоя; `error` — класс исключения или «копии тела
    нет», для журнала."""

    path: str
    facts: dict[str, Any] | None
    failure: str | None
    error: str | None


@dataclass
class _Tally:
    """Счёт прохода для строки журнала: записанные страницы и сбои по видам."""

    pages: int = 0
    failures: Counter[str] = field(default_factory=Counter)
    ended: str = "сбой"

    def add(self, parsed: list[_Parsed]) -> None:
        """Пачка записана: страницы и сбои — в счёт."""
        self.pages += len(parsed)
        self.failures.update(item.error for item in parsed if item.error is not None)


async def parse_pages(
    sessions: async_sessionmaker[AsyncSession],
    audit_id: object,
    job_id: object,
    *,
    stop: Callable[[], bool],
) -> PassEnd:
    """Факты всех «прочитана» аудита без строки `raw` нынешней версии — пачками до конца или до
    остановки; строка журнала — одна на проход, и при ошибке базы."""
    audit = checked_number(audit_id, AUDIT_NUMBER)
    tally = _Tally()
    try:
        ended = await _run(sessions, audit, job_id, stop, tally)
        tally.ended = ended.value
        return ended
    finally:
        _log.info(
            "проход разбора фактов",
            extra={
                "audit": audit,
                "ended": tally.ended,
                "pages": tally.pages,
                "failures": dict(tally.failures),
            },
        )


async def _run(
    sessions: async_sessionmaker[AsyncSession],
    audit: int,
    job_id: object,
    stop: Callable[[], bool],
    tally: _Tally,
) -> PassEnd:
    """Пачки по порядку номера строки до исхода; перед каждой — `stop`."""
    async with sessions() as session, session.begin():
        own = own_paths(await session.scalar(select(Audit.domain).where(Audit.id == audit)))
    after = 0
    while not stop():
        done = await _turn(sessions, audit, job_id, own, after, tally)
        if isinstance(done, PassEnd):
            return done
        after = done
    return PassEnd.STOPPED


async def _turn(
    sessions: async_sessionmaker[AsyncSession],
    audit: int,
    job_id: object,
    own: Callable[[str], str | None],
    after: int,
    tally: _Tally,
) -> int | PassEnd:
    """Одна пачка после номера `after`: чтение, разбор, запись под `hold`; номер последней
    записанной страницы или исход прохода. Пачка живёт только здесь."""
    async with sessions() as session, session.begin():
        batch = await _batch(session, audit, after)
    if not batch:
        return PassEnd.FINISHED
    parsed = _parse_batch(batch, own)
    async with sessions() as session, session.begin():
        if not (await hold(session, audit, job_id)).holds:
            return PassEnd.STOPPED
        for item in parsed:
            await write_facts(
                session, audit, item.path, item.facts, view=FactsView.RAW, failure=item.failure
            )
    tally.add(parsed)
    return batch[len(parsed) - 1].number


def _parse_batch(batch: list[_Page], own: Callable[[str], str | None]) -> list[_Parsed]:
    """Разбор пачки по порядку — до `FACTS_BYTES` фактов: остальные страницы прочтёт следующая."""
    parsed: list[_Parsed] = []
    weight = 0
    for page in batch:
        parsed.append(_parse(page, own))
        weight += json_size(parsed[-1].facts)
        if weight >= FACTS_BYTES:
            break
    return parsed


async def _batch(session: AsyncSession, audit: int, after: int) -> list[_Page]:
    """Следующая пачка «прочитана» после номера `after` без строки `raw` нынешней версии: страница
    входит, пока тел перед ней меньше `BATCH_BYTES`; копии читаются только у вошедших."""
    done = exists().where(
        PageFacts.audit_id == AuditPage.audit_id,
        PageFacts.path == AuditPage.path,
        PageFacts.view == FactsView.RAW,
        PageFacts.version >= FACTS_VERSION,
    )
    total = func.sum(AuditPage.body_bytes).over(order_by=AuditPage.id)
    ahead = (
        select(AuditPage.id, (total - AuditPage.body_bytes).label("before"))
        .where(
            AuditPage.audit_id == audit,
            AuditPage.outcome == Outcome.READ,
            AuditPage.id > after,
            ~done,
        )
        .order_by(AuditPage.id)
        .limit(BATCH)
        .subquery()
    )
    query = (
        select(AuditPage.id, AuditPage.path, AuditPage.final_url, AuditPage.headers, AuditPage.copy)
        .join(ahead, ahead.c.id == AuditPage.id)
        .where(ahead.c.before < BATCH_BYTES)
        .order_by(AuditPage.id)
    )
    return [_Page(*row) for row in (await session.execute(query)).all()]


def own_paths(domain: str | None) -> Callable[[str], str | None]:
    """Путь страницы домена аудита по адресу или `None`: отказ `page_path` — не путь."""

    def own(address: str) -> str | None:
        path = page_path(address, domain or "")
        return path if isinstance(path, str) else None

    return own


def _parse(page: _Page, own: Callable[[str], str | None]) -> _Parsed:
    """Факты страницы или причина сбоя словами: копии нет, копия не распаковывается, разборщик
    упал; текста исключения в причине нет. Срок задачи rq — не сбой страницы, он выходит."""
    if page.copy is None:
        return _Parsed(page.path, None, NO_COPY, NO_COPY)
    try:
        body = _unpacked(page.copy)
    except (OSError, EOFError, zlib.error) as broken:
        return _Parsed(page.path, None, BAD_COPY, type(broken).__name__)
    headers = [(str(name), str(value)) for name, value in page.headers]
    try:
        facts = page_facts(body, page.url, headers, own=own)
    except BaseTimeoutException:
        raise
    except Exception as failed:  # silent-ok: строка сбоя словами и счёт класса в журнале прохода
        return _Parsed(page.path, None, PARSER.format(type(failed).__name__), type(failed).__name__)
    return _Parsed(page.path, facts, None, None)


def _unpacked(copy: bytes) -> bytes:
    """Копия gzip, не больше `COPY_MAX` байт: длиннее — `OSError`, как у битой копии; битая —
    `BadGzipFile`, обрезанная — `EOFError`."""
    with gzip.GzipFile(fileobj=io.BytesIO(copy)) as unpacked:
        body = unpacked.read(COPY_MAX + 1)
    if len(body) > COPY_MAX:
        raise OSError(BAD_COPY)
    return body
