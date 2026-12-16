"""Обход в базе (Ч4.5): чтение аудита и записи обхода, попытка страницы, пачка и отметка — каждая
запись своей короткой транзакцией.

Попытка фиксируется до запроса, вместе с отметкой страницы в работе: за запрос, которого база не
знает, никто не ответит. Пачка — двумя фиксациями: ответы начатых попыток со строками страниц —
под `hold_answer` (их принимает и аудит на паузе), снимок очереди и отметка прогресса — под `hold`.
Счёт строк и байт копий — из базы: обрыв между фиксациями его не сбивает. Запись не прошла, потому
что аудит сняли снаружи, — `None` или `False`, а не исключение: этап кончает исполнитель.

Здесь же — ссылки копии страницы (`copy_links`): расшифровка лежит в `facts`, слоем выше `crawl`.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Awaitable, Callable, Iterable, Sequence
from datetime import timedelta
from typing import Any, Final, NamedTuple

from sqlalchemy import Executable, Row, Select, Update, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit import config
from ai_geo_audit.audits.crawls import AuditCrawl
from ai_geo_audit.audits.hold import Held, hold, hold_answer
from ai_geo_audit.audits.models import Audit, AuditMode, AuditPage, AuditStep, StepKind, StepStatus
from ai_geo_audit.audits.page_store import close_page, write_page
from ai_geo_audit.audits.steps import Claim, ClaimState
from ai_geo_audit.crawl.ending import End
from ai_geo_audit.crawl.links import TEXT_MAX, PageLinks, page_links
from ai_geo_audit.crawl.page_fetch import Outcome, PageFetch
from ai_geo_audit.crawl.stored import SNAPSHOT_VERSION, text_of
from ai_geo_audit.facts.decode import decode
from ai_geo_audit.worker.attempt import ANSWER_MARGIN_SECONDS, Work, take_in

#: Запас к остатку предела: сравнение Ч3.5 строгое.
_PAST: Final = 1.0


class Params(NamedTuple):
    """Что обход берёт из строки аудита."""

    domain: str
    mode: AuditMode
    page_limit: int
    priority: list[str]
    ignore_robots: bool
    forecast_seconds: int | None


class Saved(NamedTuple):
    """Запись обхода без карт и снимка очереди; `robots_age` и `spent` — в секундах."""

    robots: bytes
    robots_age: float
    slowdown: int
    in_work: str | None
    falls: dict[str, int]
    spent: float
    links_lost: bool
    ended: bool


class Tried(NamedTuple):
    """Последняя попытка шага страницы."""

    attempt: int
    running: bool


class Answer(NamedTuple):
    """Ответ пачки: шаг (нет — попытки кончились без ответа), путь шага, итог запроса; `last` —
    попытка последняя и пишет строку."""

    step: int | None
    path: str
    fetched: PageFetch
    last: bool


class Mark(NamedTuple):
    """Отметка обхода: снимок очереди, счёт, ступень, падения, потраченное время, конец."""

    snapshot: bytes
    issued: int
    written: int
    copy_bytes: int
    slowdown: int
    falls: dict[str, int]
    spent: float
    links_lost: bool
    end: End | None


class Totals(NamedTuple):
    """Строки страниц аудита: всего, «прочитана», байт копий."""

    written: int
    read: int
    copy_bytes: int


class Kept(NamedTuple):
    """Записанная страница: исход с причиной, адреса, заголовки, цепочка ответов и копия."""

    outcome: Outcome
    reason: str | None
    url: str
    final_url: str
    headers: list[list[str]]
    chain: list[dict[str, object]]
    copy: bytes | None


def attempt_seconds() -> int:
    """Предел попытки страницы для `take_in` — срок запроса целым вверх."""
    return math.ceil(config.crawl.page_seconds)


async def params(work: Work) -> Params:
    """Параметры аудита."""
    found = await _rows(
        work,
        select(
            Audit.domain,
            Audit.mode,
            Audit.page_limit,
            Audit.priority_pages,
            Audit.ignore_robots,
            Audit.forecast_seconds,
        ).where(Audit.id == work.audit),
    )
    return Params(*found[0])


async def saved(work: Work) -> Saved | None:
    """Запись обхода; обход ещё не начат — `None`."""
    found = await _rows(
        work,
        select(
            AuditCrawl.robots,
            func.extract("epoch", func.now() - AuditCrawl.robots_at),
            AuditCrawl.slowdown,
            AuditCrawl.in_work,
            AuditCrawl.falls,
            func.extract("epoch", AuditCrawl.spent),
            AuditCrawl.links_lost,
            AuditCrawl.end_words.is_not(None),
        ).where(AuditCrawl.audit_id == work.audit),
    )
    if not found:
        return None
    record = Saved(*found[0])
    return record._replace(robots_age=float(record.robots_age), spent=float(record.spent))


async def snapshot(work: Work) -> tuple[str | None, int | None]:
    """Снимок очереди текстом и его версия — отдельно: у большого аудита это десятки мегабайт, и
    байтам рядом с текстом и разобранной очередью места нет. Не текст — `None`."""
    query = select(AuditCrawl.snapshot, AuditCrawl.snapshot_version).where(
        AuditCrawl.audit_id == work.audit
    )
    data, version = (await _rows(work, query))[0]
    return None if data is None else text_of(data), version


async def sitemap(work: Work) -> bytes | None:
    """Запись чтения карт — отдельно: нужна, только когда очередь строится заново."""
    query = select(AuditCrawl.sitemap).where(AuditCrawl.audit_id == work.audit)
    maps: bytes | None = (await _rows(work, query))[0][0]
    return maps


async def tried(work: Work) -> dict[str, Tried]:
    """Последняя попытка шага каждой страницы без строки: записанную второй раз не берут."""
    page_row = exists().where(
        AuditPage.audit_id == AuditStep.audit_id, AuditPage.path == AuditStep.target
    )
    query = (
        select(AuditStep.target, AuditStep.attempt, AuditStep.status)
        .where(AuditStep.audit_id == work.audit, AuditStep.kind == StepKind.PAGE, ~page_row)
        .order_by(AuditStep.attempt)
    )
    found = await _rows(work, query)
    return {path: Tried(number, status == StepStatus.RUNNING) for path, number, status in found}


async def written(work: Work) -> frozenset[str]:
    """Пути записанных страниц."""
    query = select(AuditPage.path).where(AuditPage.audit_id == work.audit)
    return frozenset(path for (path,) in await _rows(work, query))


async def page(work: Work, path: str) -> Kept | None:
    """Записанная страница пути."""
    query = select(
        AuditPage.outcome,
        AuditPage.reason,
        AuditPage.url,
        AuditPage.final_url,
        AuditPage.headers,
        AuditPage.chain,
        AuditPage.copy,
    ).where(AuditPage.audit_id == work.audit, AuditPage.path == path)
    found = await _rows(work, query)
    return Kept(*found[0]) if found else None


def copy_links(copy: bytes, headers: Iterable[tuple[str, str]], url: str) -> PageLinks:
    """Ссылки копии страницы с адреса `url`."""
    return page_links(_text(copy, list(headers)), url)


def _text(copy: bytes, headers: list[tuple[str, str]]) -> str:
    """Начало текста страницы, которое прочтёт разбор ссылок. Знак — от байта до четырёх, поэтому
    байты — с запасом в четверть, а не хватило текста — вдвое: лишние весили бы в памяти до
    четырёх раз больше себя."""
    text = ""
    for size in (5 * TEXT_MAX // 4, 5 * TEXT_MAX // 2, 5 * TEXT_MAX):
        body = zlib.decompressobj(zlib.MAX_WBITS | 16).decompress(copy, size)
        text = decode(body, headers, TEXT_MAX).text
        if len(text) > TEXT_MAX or len(body) < size:
            break
    return text[:TEXT_MAX]


async def totals(work: Work) -> Totals:
    """Счёт строк страниц и байт копий."""
    query = select(
        func.count(),
        func.count().filter(AuditPage.outcome == Outcome.READ),
        func.coalesce(func.sum(func.octet_length(AuditPage.copy)), 0),
    ).where(AuditPage.audit_id == work.audit)
    count, read, copies = (await _rows(work, query))[0]
    return Totals(count, read, int(copies))


async def begin(work: Work, robots: bytes, maps: bytes, mark: Mark) -> bool:
    """Начало обхода: запись с robots.txt, картами и очередью до первой страницы."""
    row = {"audit_id": work.audit, "robots": robots, "robots_at": func.now(), "sitemap": maps}
    return await _held(work, insert(AuditCrawl).values(row | _mark_values(mark)))


async def not_begun(work: Work, robots: bytes, end: End) -> bool:
    """robots.txt не прочитан: запись сразу с концом, снимка и карт нет."""
    row = {"audit_id": work.audit, "robots": robots, "robots_at": func.now()}
    return await _held(work, insert(AuditCrawl).values(row | _end_values(end)))


async def reread(work: Work, robots: bytes) -> bool:
    """robots.txt перечитан: новая запись чтения и её время."""
    values = {"robots": robots, "robots_at": func.now()}
    return await _held(work, _record(work).values(values))


async def remapped(work: Work, maps: bytes) -> bool:
    """Карты прочитаны заново: прежняя запись не читается."""
    return await _held(work, _record(work).values(sitemap=maps))


async def mark(work: Work, done: Mark) -> bool:
    """Снимок очереди и отметка прогресса; страницы в работе после пачки нет."""
    return await _held(work, _record(work).values(_mark_values(done)))


async def holds(work: Work) -> bool:
    """Держит ли ещё эта задача аудит — перед запросом без попытки (ссылки записанной страницы)."""
    return await _held(work, None)


async def take(
    work: Work, path: str, *, failed: Answer | None, tries: int, falls: dict[str, int]
) -> Claim | None:
    """Попытка страницы до запроса, той же фиксацией — отметка «в работе» и падения. `failed` —
    неудачная попытка той же страницы: живая попытка у шага одна, пачки ей не дождаться. Исход без
    новой попытки тоже фиксируется: этим вызовом могла закрыться истёкшая. Не держит — `None`."""

    async def do(session: AsyncSession) -> Claim | None:
        if failed is not None:
            await _answer(session, work, failed)
        claim = await take_in(
            session,
            work,
            StepKind.PAGE,
            path,
            limit_seconds=attempt_seconds(),
            max_attempts=tries,
        )
        if claim is not None and claim.state is not ClaimState.RUNNING:
            await session.execute(_record(work).values(in_work=path, falls=falls))
        return claim

    return await _write(work, _holding(work), do)


async def left(work: Work, step: int) -> float:
    """Сколько ещё ждать предела открытой попытки, с, — по часам базы."""
    limit = timedelta(seconds=attempt_seconds() + ANSWER_MARGIN_SECONDS)
    query = select(func.extract("epoch", AuditStep.created_at + limit - func.now())).where(
        AuditStep.id == step
    )
    return float((await _rows(work, query))[0][0]) + _PAST


async def answers(work: Work, batch: Sequence[Answer]) -> bool:
    """Ответы пачки со строками страниц — все или ни одного; аудит их не принимает — `False`."""

    async def do(session: AsyncSession) -> bool:
        for answer in batch:
            await _answer(session, work, answer)
        return True

    async def accepts(session: AsyncSession) -> Held:
        return await hold_answer(session, work.audit)

    return bool(await _write(work, accepts, do))


async def _answer(session: AsyncSession, work: Work, answer: Answer) -> None:
    """Закрытие попытки; попытки кончились без ответа — только строка страницы."""
    if answer.step is None:
        await write_page(session, work.audit, answer.path, answer.fetched)
    else:
        await close_page(
            session, answer.step, work.audit, answer.path, answer.fetched, last=answer.last
        )


def _record(work: Work) -> Update:
    return update(AuditCrawl).where(AuditCrawl.audit_id == work.audit)


def _mark_values(done: Mark) -> dict[str, object]:
    return _end_values(done.end) | {
        "snapshot": done.snapshot,
        "snapshot_version": SNAPSHOT_VERSION,
        "issued": done.issued,
        "written": done.written,
        "copy_bytes": done.copy_bytes,
        "slowdown": done.slowdown,
        "in_work": None,
        "falls": done.falls,
        "spent": timedelta(seconds=done.spent),
        "links_lost": done.links_lost,
    }


def _end_values(end: End | None) -> dict[str, object]:
    """Конец обхода колонками; обход ещё идёт — NULL."""
    kind, words, detail = end if end is not None else (None, None, None)
    return {"end_kind": kind, "end_words": words, "end_detail": detail}


def _holding(work: Work) -> Callable[[AsyncSession], Awaitable[Held]]:
    async def holding(session: AsyncSession) -> Held:
        return await hold(session, work.audit, work.job)

    return holding


async def _held(work: Work, query: Executable | None) -> bool:
    """Запись под `hold` своей фиксацией; без запроса — только сверка."""

    async def do(session: AsyncSession) -> bool:
        if query is not None:
            await session.execute(query)
        return True

    return bool(await _write(work, _holding(work), do))


async def _write[T](
    work: Work,
    under: Callable[[AsyncSession], Awaitable[Held]],
    do: Callable[[AsyncSession], Awaitable[T]],
) -> T | None:
    """Одна короткая транзакция под сверкой `under`; не держит — откат и `None`."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        if not (await under(session)).holds:
            await session.rollback()
            return None
        done = await do(session)
        await session.commit()
        return done


async def _rows(work: Work, query: Select[*tuple[Any, ...]]) -> Sequence[Row[*tuple[Any, ...]]]:
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        return (await session.execute(query)).all()
