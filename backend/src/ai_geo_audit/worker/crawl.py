"""Обход захваченного аудита через очередь адресов и попытки исполнителя.

При продолжении очередь применяет текущие правила к приоритетам, карте и ссылкам из копий.
Запрос страницы возможен только после фиксации её попытки. Запись ответа
закрывает ту же попытку под hold_answer. Отклонённое закрытие откатывает и вставки страниц.
Сессии базы закрыты на время сетевого запроса, разбора ссылок и ожидания.
"""

from __future__ import annotations

import asyncio
import base64
import gzip
import io
import math
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import timedelta
from functools import partial
from typing import Final

import httpx
from rq.timeouts import BaseTimeoutException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit import config
from ai_geo_audit.audits.address import page_path
from ai_geo_audit.audits.closing import expire_step, fail_step, finish_step
from ai_geo_audit.audits.hold import hold, hold_answer
from ai_geo_audit.audits.models import Audit, AuditPage, AuditStep, StepKind, StepStatus
from ai_geo_audit.audits.page_store import ELSEWHERE, close_page, given_up, write_page
from ai_geo_audit.audits.steps import Claim, ClaimState, claim_step
from ai_geo_audit.checks.stage import Work
from ai_geo_audit.crawl import robots, robots_read
from ai_geo_audit.crawl.frontier import Frontier, Item
from ai_geo_audit.crawl.links import TEXT_MAX, PageLinks, page_links
from ai_geo_audit.crawl.pace import pause_for
from ai_geo_audit.crawl.page_fetch import (
    Outcome,
    PageFetch,
    PageWaitStoppedError,
    fetch_page,
    page_client,
)
from ai_geo_audit.crawl.robots_read import RobotsRecord, read_robots
from ai_geo_audit.crawl.sitemap_read import files_for_limit, read_sitemaps
from ai_geo_audit.facts.decode import decode
from ai_geo_audit.facts.parse_pass import COPY_MAX
from ai_geo_audit.worker import stop
from ai_geo_audit.worker.timing import ANSWER_MARGIN_SECONDS

Reserve = Callable[[str, int, int], Awaitable[Claim | None]]
Save = Callable[[int, dict[str, object]], Awaitable[bool]]
#: Служебные цели не совпадают с путями страниц, которые начинаются с «/».
ROBOTS_TARGET: Final = "robots.txt"
ROBOTS_MAX_AGE: Final = timedelta(hours=24)
END_TARGET: Final = "crawl_end"
PAGE_ATTEMPTS: Final = 2
POLL_SECONDS: Final = 0.25


class RobotsUnavailableError(Exception):
    """Правила сайта неизвестны, начинать обход нельзя."""


class MissingPageError(Exception):
    """Сделанный шаг страницы должен иметь сохранённый итог."""


class PageClaimLostError(Exception):
    """Прежняя задача больше не может продолжать цепочку запросов страницы."""


async def _require_page_claim(work: Work, _request: httpx.Request) -> None:
    """Сверить захват перед отправкой каждого запроса, включая цели перенаправлений.

    Полученный ответ принадлежит попытке. Следующий запрос требует действующего
    захвата, поскольку другая задача могла уже обновить правила сайта.
    """
    async with AsyncSession(work.engine) as session:
        if not (await hold(session, work.audit, work.job)).holds:
            raise PageClaimLostError


@dataclass(slots=True)
class _Redirects:
    """Проверка целей одной цепочки до запроса с учётом уже записанных путей."""

    frontier: Frontier
    saved: set[str]
    source: str
    stopped: tuple[str, str] | None = None

    def allows(self, url: str) -> bool:
        if not self.frontier.allows(url):
            return False
        path = self.frontier.own(url)
        if not isinstance(path, str):
            return False
        if path == self.source:
            return True
        # Исходный путь тоже займёт строку при закрытии попытки.
        if path not in self.saved and len(self.saved) + 1 < self.frontier.limit:
            return True
        self.stopped = (url, path)
        return False

    def result(self, fetched: PageFetch) -> PageFetch:
        """Отличить остановку на сохранённой цели и лимите от запрета robots.txt."""
        if self.stopped is None or fetched.outcome is not Outcome.REDIRECT:
            return fetched
        url, path = self.stopped
        if path in self.saved:
            return replace(fetched, final_url=url, final_path=path, reason=ELSEWHERE)
        return replace(fetched, reason=f"лимит {self.frontier.limit}")


@dataclass(slots=True)
class _Walk:
    """Состояние только текущего обхода, без открытой сессии базы."""

    work: Work
    frontier: Frontier
    reserve: Reserve
    client: httpx.AsyncClient
    pause: float
    saved: set[str]
    next_at: float = 0.0

    async def wait(self) -> bool:
        """Пауза режима между запросами, включая повторные попытки."""
        clock = asyncio.get_running_loop().time
        while not stop.stop_requested():
            left = self.next_at - clock()
            if left <= 0:
                return True
            await asyncio.sleep(min(left, POLL_SECONDS))
        return False

    async def sitemaps(self, record: RobotsRecord, save: Save) -> bool:
        """Одна попытка чтения карт. При продолжении пути снова проходят через Frontier."""
        frontier = self.frontier
        seconds = math.ceil(config.crawl.sitemap_seconds)
        claim = await _reserve(self.reserve, "sitemaps", seconds, PAGE_ATTEMPTS)
        if claim is None:
            return False
        if claim.state is ClaimState.DONE:
            paths = (claim.result or {}).get("paths")
            if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
                raise MissingPageError
        elif claim.state is ClaimState.TAKEN:
            try:
                async with _request_guard(self.work, claim.number):
                    maps = await read_sitemaps(
                        frontier.start,
                        record,
                        frontier.own,
                        pause=self.pause,
                        files=files_for_limit(frontier.limit),
                        halt=stop.stop_requested,
                        before_request=self.check_map_request,
                    )
                    if maps.interrupted:
                        raise PageWaitStoppedError
            except (PageClaimLostError, PageWaitStoppedError):
                return False
            self.next_at = asyncio.get_running_loop().time() + self.pause
            paths = [page.path for page in maps.pages]
            if not await save(claim.number, {"paths": paths}):
                return False
        else:
            raise MissingPageError
        frontier.add_sitemap(frontier.origin + path for path in paths)
        return True

    async def check_map_request(self, request: httpx.Request) -> None:
        await _require_page_claim(self.work, request)
        if stop.stop_requested():
            raise PageWaitStoppedError

    async def request(self, item: Item, claim: Claim) -> PageFetch:
        """Цели перенаправлений ограничены тем же доменом и правилами сайта."""
        redirects = _Redirects(self.frontier, self.saved, item.path)
        async with _request_guard(self.work, claim.number):
            fetched = await fetch_page(
                self.client,
                item.url,
                own=self.frontier.own,
                allows=redirects.allows,
                seconds=config.crawl.page_seconds,
                pause=self.pause,
                stopped=stop.stop_requested,
            )
        fetched = redirects.result(fetched)
        self.next_at = asyncio.get_running_loop().time() + self.pause
        if fetched.outcome is Outcome.FAILED and fetched.cause is None:
            # Транспорт может вернуть текст исключения вместе с адресом или заголовками.
            return replace(fetched, reason="страница не прочитана")
        return fetched

    async def visit(self, item: Item) -> bool:
        """Записанный путь возвращает ссылки без нового запроса, в том числе после обрыва."""
        page = await _stored(self.work, item.path)
        if page is None:
            if not await self.download(item):
                return False
            page = await _stored(self.work, item.path)
        if page is None:
            raise MissingPageError
        self.saved.add(item.path)
        if page.outcome is Outcome.REDIRECT and page.reason == ELSEWHERE:
            target = self.frontier.own(page.final_url)
            if isinstance(target, str):
                page = await _stored(self.work, target)
                if page is None:
                    raise MissingPageError
                self.saved.add(target)
        self.frontier.opened(item.path, _links(page))
        return True

    async def download(self, item: Item) -> bool:
        """Открытая попытка ожидается до ответа или истечения по часам базы."""
        seconds = math.ceil(config.crawl.page_seconds)
        while await self.wait():
            claim = await _reserve(self.reserve, item.path, seconds, PAGE_ATTEMPTS)
            if claim is None:
                break
            if claim.state is ClaimState.DONE:
                return True
            if claim.state is not ClaimState.TAKEN:
                return await _give_up(self.work, item, claim)
            try:
                fetched = await self.request(item, claim)
            except (PageClaimLostError, PageWaitStoppedError):
                # _request_guard уже закрыл прерванную попытку под hold_answer.
                break
            status = await _close(self.work, item, claim, fetched)
            if status is None:
                break
            if status is StepStatus.DONE:
                return True
        return False


async def save_end(work: Work, end: str) -> bool:
    """Конец очереди переживает смену задачи. Взятие и закрытие шага — одна фиксация."""
    result = {"end": end}
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        if not (await hold(session, work.audit, work.job)).holds:
            return False
        step = await claim_step(session, work.audit, StepKind.PAGE, END_TARGET)
        if step.state is ClaimState.DONE and step.result == result:
            return True
        if step.state is not ClaimState.TAKEN:
            raise RuntimeError("причина конца обхода требует сверки")
        closed = await finish_step(session, step.number, result)
        if not closed.written:
            raise RuntimeError(
                f"конец обхода не записан — аудит № {work.audit}, "
                f"шаг № {step.number} ({END_TARGET})"
            )
        await session.commit()
    return True


async def saved_end(work: Work) -> str | None:
    """Точная причина конца обхода этого аудита. Пустая строка означает полное исчерпание."""
    query = select(AuditStep.result).where(
        AuditStep.audit_id == work.audit,
        AuditStep.kind == StepKind.PAGE,
        AuditStep.target == END_TARGET,
        AuditStep.status == StepStatus.DONE,
    )
    async with AsyncSession(work.engine) as session:
        result = await session.scalar(query)
    end = result.get("end") if isinstance(result, dict) else None
    return end if isinstance(end, str) else None


async def _settled_paths(work: Work) -> set[str] | None:
    """Дождаться прежних ответов страниц до подсчёта занятых мест.

    Даже закрытый новыми правилами путь может иметь начатую попытку. Замок hold
    исключает запись под hold_answer между проверкой попыток и чтением путей.
    Истечение не создаёт следующую попытку — её сможет взять только очередь.
    """
    running = select(AuditStep.id).where(
        AuditStep.audit_id == work.audit,
        AuditStep.kind == StepKind.PAGE,
        AuditStep.target.startswith("/"),
        AuditStep.status == StepStatus.RUNNING,
    )
    paths = select(AuditPage.path).where(AuditPage.audit_id == work.audit)
    seconds = math.ceil(config.crawl.page_seconds) + ANSWER_MARGIN_SECONDS
    while not stop.stop_requested():
        async with AsyncSession(work.engine) as session, session.begin():
            if not (await hold(session, work.audit, work.job)).holds:
                return None
            waiting = False
            for number in (await session.scalars(running)).all():
                closed = await expire_step(session, number, seconds=seconds)
                if closed.status is StepStatus.RUNNING:
                    waiting = True
            if not waiting:
                return set((await session.scalars(paths)).all())
        await asyncio.sleep(POLL_SECONDS)
    return None


async def run_crawl(work: Work, reserve: Reserve, save: Save) -> str | None:
    """Причина конца Frontier, включая пустую строку. Остановка или потеря захвата — None."""
    async with AsyncSession(work.engine, expire_on_commit=False) as session:
        if not (await hold(session, work.audit, work.job)).holds:
            return None
        audit = await session.get_one(Audit, work.audit)
    start = f"https://{audit.domain}/"
    record = await _rules(work, start, audit.ignore_robots, reserve, save)
    if record is None:
        return None
    if not record.starts_crawl():
        raise RobotsUnavailableError
    own = partial(page_path, canon=audit.domain)
    frontier = Frontier(start, audit.page_limit, own, record.allows, audit.priority_pages)
    pause = pause_for(audit.mode, record.crawl_delay())
    saved = await _settled_paths(work)
    if saved is None:
        return None
    async with page_client() as client:
        client.event_hooks["request"].append(partial(_require_page_claim, work))
        walk = _Walk(work, frontier, reserve, client, pause, saved)
        if len(saved) < audit.page_limit:
            walk.next_at = asyncio.get_running_loop().time() + pause
            if not await walk.wait() or not await walk.sitemaps(record, save):
                return None
        return await _visit_pages(walk)


async def _visit_pages(walk: _Walk) -> str | None:
    while not stop.stop_requested():
        if len(walk.saved) >= walk.frontier.limit:
            return f"лимит {walk.frontier.limit}"
        item = walk.frontier.next()
        if item is None:
            return walk.frontier.end
        if not await walk.visit(item):
            break
    return None


async def _reserve(reserve: Reserve, target: str, seconds: int, attempts: int) -> Claim | None:
    """Взятие с повторной сверкой захвата, пока прежний запрос ещё может ответить."""
    while not stop.stop_requested():
        claim = await reserve(target, seconds, attempts)
        if claim is None or claim.state is not ClaimState.RUNNING:
            return claim
        await asyncio.sleep(POLL_SECONDS)
    return None


@asynccontextmanager
async def _request_guard(work: Work, number: int) -> AsyncIterator[None]:
    """При неожиданном сбое запроса закрыть попытку без текста исключения и передать сбой выше."""
    try:
        yield
    except BaseTimeoutException:
        raise
    except Exception as error:
        async with AsyncSession(work.engine) as session:
            if (await hold_answer(session, work.audit)).holds:
                closed = await fail_step(session, number, type(error).__name__, failure="retry")
                if closed.written:
                    await session.commit()
        raise


async def _rules_fresh(session: AsyncSession, audit: int, number: int, target: str) -> bool:
    """Срок от закрытия попытки по часам базы. Ровно сутки ещё допустимы."""
    query = select(AuditStep.finished_at >= func.now() - ROBOTS_MAX_AGE).where(
        AuditStep.id == number,
        AuditStep.audit_id == audit,
        AuditStep.kind == StepKind.PAGE,
        AuditStep.target == target,
        AuditStep.status == StepStatus.DONE,
    )
    fresh = await session.scalar(query)
    if fresh is None:
        raise RobotsUnavailableError
    return fresh


async def _reserve_rules(work: Work, reserve: Reserve, seconds: int) -> Claim | None:
    """У каждой просроченной записи одна цель обновления, общая для всех продолжений."""
    target = ROBOTS_TARGET
    while True:
        claim = await _reserve(reserve, target, seconds, PAGE_ATTEMPTS)
        if claim is None or claim.state is not ClaimState.DONE:
            return claim
        async with AsyncSession(work.engine) as session:
            if await _rules_fresh(session, work.audit, claim.number, target):
                return claim
        # Закрытую попытку не меняем. Обновление проходит через тот же захват и запись.
        target = f"{ROBOTS_TARGET}:{claim.number}"


async def _rules(
    work: Work,
    start: str,
    ignore: bool,
    reserve: Reserve,
    save: Save,
) -> RobotsRecord | None:
    """Одна попытка исполнителя охватывает чтение robots.txt со штатными повторами и паузами."""
    settings = config.crawl
    count = settings.robots_attempts
    waits = settings.robots_retry_seconds * count * (count - 1) / 2
    seconds = math.ceil(settings.page_seconds * count + waits)
    claim = await _reserve_rules(work, reserve, seconds)
    if claim is None:
        return None
    if claim.state is ClaimState.DONE:
        return _restore_rules(claim.result, ignore)
    if claim.state is not ClaimState.TAKEN:
        raise RobotsUnavailableError
    async with _request_guard(work, claim.number):
        record = await read_robots(start, ignore_robots=ignore)
        if not record.starts_crawl():
            raise RobotsUnavailableError
    parsed = record.robots
    result: dict[str, object] = {"outcome": record.outcome.value, "status": record.status}
    if parsed is not None:
        # JSONB не принимает NUL, который допустим в чужом файле.
        result["body"] = base64.b64encode(parsed.text.encode()).decode("ascii")
        result["truncated"] = parsed.truncated
    if not await save(claim.number, result):
        return None
    return record


def _restore_rules(result: dict[str, object] | None, ignore: bool) -> RobotsRecord:
    """Восстановить правила прежнего чтения. Неполная запись не разрешает обход."""
    if result is None:
        raise RobotsUnavailableError
    saved = result.get("outcome")
    if not isinstance(saved, str):
        raise RobotsUnavailableError
    try:
        outcome = robots_read.Outcome(saved)
    except ValueError:
        raise RobotsUnavailableError from None
    if outcome is not robots_read.Outcome.READ:
        return RobotsRecord(outcome, "", ignore_robots=ignore)
    encoded = result.get("body")
    if not isinstance(encoded, str) or type(result.get("truncated")) is not bool:
        raise RobotsUnavailableError
    try:
        body = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise RobotsUnavailableError from None
    parsed = robots.parse(
        body,
        crawler=config.crawl.bot_name,
        ceiling=config.crawl.max_delay_seconds,
        cut=result["truncated"] is True,
    )
    if parsed.text.encode() != body:
        raise RobotsUnavailableError
    return RobotsRecord(
        outcome,
        "",
        ignore_robots=ignore,
        robots=parsed,
        answer=parsed.for_crawler(),
    )


async def _stored(work: Work, path: str) -> AuditPage | None:
    """Сохранённая строка пути только своего аудита."""
    async with AsyncSession(work.engine) as session:
        query = select(AuditPage).where(
            AuditPage.audit_id == work.audit,
            AuditPage.path == path,
        )
        return await session.scalar(query)


def _links(page: AuditPage) -> PageLinks:
    """Ссылки из той же копии и с той же кодировкой, что у прохода разбора фактов."""
    if page.outcome is not Outcome.READ or page.copy is None:
        return PageLinks((), (), {}, ())
    with gzip.GzipFile(fileobj=io.BytesIO(page.copy)) as stream:
        body = stream.read(COPY_MAX + 1)
    if len(body) > COPY_MAX:
        raise OSError("копия страницы превышает предел")
    headers = [(name, value) for name, value in page.headers]
    decoded = decode(body, headers, TEXT_MAX)
    return page_links(decoded.text, page.final_url)


async def _close(work: Work, item: Item, claim: Claim, fetched: PageFetch) -> StepStatus | None:
    """Страницы и закрытие попытки фиксируются вместе, включая цель перенаправления."""
    async with AsyncSession(work.engine) as session:
        if not (await hold_answer(session, work.audit)).holds:
            return None
        closed = await close_page(
            session,
            claim.number,
            work.audit,
            item.path,
            fetched,
            last=claim.attempt >= PAGE_ATTEMPTS,
        )
        if not closed.written:
            await session.rollback()
            return None
        await session.commit()
        return closed.status


async def _give_up(work: Work, item: Item, claim: Claim) -> bool:
    """При исчерпании попыток сохранить исход без запроса. Неизвестный исход требует сверки."""
    if claim.state not in (ClaimState.EXHAUSTED, ClaimState.FINAL):
        raise RuntimeError("исход попытки требует сверки")
    async with AsyncSession(work.engine) as session:
        if not (await hold(session, work.audit, work.job)).holds:
            return False
        await write_page(session, work.audit, item.path, given_up(item.url, claim.words))
        await session.commit()
    return True
