"""Чтение карт под захватом задачи и восстановление путей до первой выдачи Frontier."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from functools import partial

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.audits.closing import finish_step
from ai_geo_audit.audits.hold import hold
from ai_geo_audit.audits.models import AuditStep, StepKind, StepStatus
from ai_geo_audit.audits.steps import Claim, ClaimState, claim_step
from ai_geo_audit.checks.stage import Work
from ai_geo_audit.crawl.frontier import Frontier
from ai_geo_audit.crawl.page_fetch import PageWaitStoppedError
from ai_geo_audit.crawl.robots_read import RobotsRecord
from ai_geo_audit.crawl.sitemap_read import ReadingContext, files_for_limit, read_sitemaps
from ai_geo_audit.crawl.sitemap_record import SitemapRecord
from ai_geo_audit.crawl.sitemap_status import reading_status
from ai_geo_audit.worker import stop


class MissingPageError(Exception):
    """Сделанный шаг страницы должен иметь сохранённый итог."""


class PageClaimLostError(Exception):
    """Прежняя задача больше не может продолжать цепочку запросов."""


async def require_page_claim(work: Work, _request: httpx.Request) -> None:
    """Сверить захват перед каждым запросом карты или страницы, включая перенаправления."""
    async with AsyncSession(work.engine) as session:
        if not (await hold(session, work.audit, work.job)).holds:
            raise PageClaimLostError


async def _history(work: Work) -> list[dict[str, object]]:
    """Только закрытые результаты этого аудита, в порядке фиксации файлов."""
    query = (
        select(AuditStep.target, AuditStep.status, AuditStep.result)
        .where(
            AuditStep.audit_id == work.audit,
            AuditStep.kind == StepKind.PAGE,
            AuditStep.target.startswith("sitemap:"),
        )
        .order_by(AuditStep.id)
    )
    history: list[dict[str, object]] = []
    async with AsyncSession(work.engine) as session:
        for target, status, result in (await session.execute(query)).all():
            if (
                target != f"sitemap:{len(history) + 1}"
                or status is not StepStatus.DONE
                or not isinstance(result, dict)
            ):
                raise MissingPageError
            history.append(result)
    return history


async def _checkpoint(work: Work, parent: int, number: int, result: dict[str, object]) -> None:
    """Зафиксировать один файл под действующим захватом и открытой попыткой чтения."""
    running = select(AuditStep.id).where(
        AuditStep.id == parent,
        AuditStep.audit_id == work.audit,
        AuditStep.kind == StepKind.PAGE,
        AuditStep.target == "sitemaps",
        AuditStep.status == StepStatus.RUNNING,
    )
    async with AsyncSession(work.engine) as session, session.begin():
        if not (await hold(session, work.audit, work.job)).holds:
            raise PageClaimLostError
        if await session.scalar(running.with_for_update()) is None:
            raise PageClaimLostError
        step = await claim_step(session, work.audit, StepKind.PAGE, f"sitemap:{number}")
        if step.state is not ClaimState.TAKEN:
            raise MissingPageError
        if not (await finish_step(session, step.number, result)).written:
            raise MissingPageError


def _saved_paths(result: dict[str, object] | None) -> list[str]:
    """Закрытый шаг должен содержать список строк даже при пустой карте."""
    if result is None:
        raise MissingPageError
    raw = result.get("paths")
    if not isinstance(raw, list):
        raise MissingPageError
    paths: list[str] = []
    for path in raw:
        if not isinstance(path, str):
            raise MissingPageError
        paths.append(path)
    return paths


async def load_sitemaps(
    work: Work,
    frontier: Frontier,
    record: RobotsRecord,
    claim: Claim,
    *,
    pause: float,
    guard: Callable[[Work, int], AbstractAsyncContextManager[None]],
    save: Callable[[int, dict[str, object]], Awaitable[bool]],
) -> float | None:
    """Вернуть время следующего запроса, 0 при восстановлении или None при остановке."""

    async def check_request(request: httpx.Request) -> None:
        await require_page_claim(work, request)
        if stop.stop_requested():
            raise PageWaitStoppedError

    next_at: float = 0.0
    if claim.state is ClaimState.DONE:
        paths = _saved_paths(claim.result)
    elif claim.state is ClaimState.TAKEN:
        maps: SitemapRecord | None = None
        try:
            async with guard(work, claim.number):
                context = ReadingContext(
                    history=await _history(work),
                    checkpoint=partial(_checkpoint, work, claim.number),
                    before_request=check_request,
                )
                maps = await read_sitemaps(
                    frontier.start,
                    record,
                    frontier.own,
                    pause=pause,
                    files=files_for_limit(frontier.limit),
                    halt=stop.stop_requested,
                    context=context,
                )
                if maps.interrupted:
                    raise PageWaitStoppedError
        except (PageClaimLostError, PageWaitStoppedError):
            return None
        if maps is None:
            return None
        next_at = asyncio.get_running_loop().time() + pause
        paths = [page.path for page in maps.pages]
        result: dict[str, object] = {"paths": paths, "reading": reading_status(maps)}
        if not await save(claim.number, result):
            return None
    else:
        raise MissingPageError
    frontier.add_sitemap(frontier.origin + path for path in paths)
    return next_at
