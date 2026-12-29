"""Конец обхода, срок и целостность сохранённых правил, проверка blind-error."""

from __future__ import annotations

import asyncio
import math
import time
from datetime import timedelta
from threading import Event
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import audit, job, reason, state
from test_audits_models import BASE, insert_committed
from test_worker_stage_order import claim_work

from ai_geo_audit import config
from ai_geo_audit.audits.closing import Closed, expire_step, finish_step
from ai_geo_audit.audits.models import (
    Audit,
    AuditMode,
    AuditPage,
    AuditStatus,
    AuditStep,
    StepFailure,
    StepKind,
    StepStatus,
)
from ai_geo_audit.audits.page_store import ELSEWHERE
from ai_geo_audit.audits.steps import Claim, ClaimState, claim_step
from ai_geo_audit.crawl import page_fetch, robots_read, sitemap_read
from ai_geo_audit.crawl.page_fetch import DISALLOWED
from ai_geo_audit.worker import crawl, crawl_sitemaps, stages, stop

pytestmark = pytest.mark.usefixtures("hang_dump")


@pytest.fixture(autouse=True)
def absent_maps(monkeypatch: pytest.MonkeyPatch) -> None:
    """Отдельный синтетический транспорт для карт сохраняет учёт запросов страниц и правил."""

    def absent(request: httpx.Request) -> httpx.Response:
        assert request.url.path in ("/sitemap.xml", "/sitemap_index.xml")
        return httpx.Response(404)

    def client(**kwargs: object) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(absent))

    monkeypatch.setattr(sitemap_read, "guarded_client", client)


@pytest.mark.parametrize("case", ["lost", "corrupt", "exhausted", "rejected"])
async def test_sitemap_step_failure_never_starts_pages(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Без подтверждённого результата карты обход не выдаёт страницу и не пишет конец."""
    monkeypatch.setattr(stop, "_requested", Event())
    await insert_committed(*BASE, audit("maps"))
    work = await claim_work(committed, job(1))
    async with AsyncSession(committed) as session:
        await session.execute(
            update(Audit).where(Audit.id == work.audit).values(mode=AuditMode.URGENT)
        )
        await _save_rules(session, work.audit)
        await session.commit()
    targets: list[str] = []
    save = AsyncMock(return_value=False)
    fetch = AsyncMock(side_effect=AssertionError("запрос страницы до записи карты"))
    monkeypatch.setattr(crawl, "fetch_page", fetch)

    async def reserve(target: str, seconds: int, attempts: int) -> Claim | None:
        targets.append(target)
        if target == "sitemaps":
            assert seconds == math.ceil(config.crawl.sitemap_seconds)
            assert attempts == crawl.PAGE_ATTEMPTS
            if case == "lost":
                return None
            if case == "corrupt":
                return Claim(2, 1, ClaimState.DONE, {"paths": [None]}, "", False)
            if case == "exhausted":
                return Claim(2, attempts, ClaimState.EXHAUSTED, None, "", False)
        return await stages.take(
            work, StepKind.PAGE, target, limit_seconds=seconds, max_attempts=attempts
        )

    if case in ("corrupt", "exhausted"):
        with pytest.raises(crawl.MissingPageError):
            await crawl.run_crawl(work, reserve, save)
    else:
        assert await crawl.run_crawl(work, reserve, save) is None
    assert targets == [crawl.ROBOTS_TARGET, "sitemaps"]
    fetch.assert_not_called()
    assert await crawl.saved_end(work) is None
    if case == "rejected":
        async with AsyncSession(committed) as session:
            step = await claim_step(session, work.audit, StepKind.PAGE, "sitemaps")
            assert step.state is ClaimState.RUNNING
            save.assert_awaited_once_with(step.number, {"paths": [], "reading": "absent"})
    else:
        save.assert_not_called()


async def test_sitemap_history_rejects_missing_first_checkpoint(committed: AsyncEngine) -> None:
    """В базе есть второй файл без первого. Продолжение с разрывом запрещено."""
    await insert_committed(*BASE, audit("gap"))
    work = await claim_work(committed, job(1))
    async with AsyncSession(committed) as session, session.begin():
        step = await claim_step(session, work.audit, StepKind.PAGE, "sitemap:2")
        assert step.state is ClaimState.TAKEN
        assert (await finish_step(session, step.number, {"requests": 2})).written
    with pytest.raises(crawl.MissingPageError):
        await crawl_sitemaps._history(work)
    async with AsyncSession(committed) as session:
        query = select(AuditStep.target, AuditStep.result).where(AuditStep.audit_id == work.audit)
        assert (await session.execute(query)).all() == [("sitemap:2", {"requests": 2})]


@pytest.mark.parametrize("case", ["lost", "closed", "conflict", "rejected"])
async def test_sitemap_checkpoint_refusal_preserves_committed_steps(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Отказ не оставляет новую попытку и не перезаписывает уже закрытые результаты."""
    await insert_committed(*BASE, audit("checkpoint"))
    work = await claim_work(committed, job(1))
    async with AsyncSession(committed) as session, session.begin():
        parent = await claim_step(session, work.audit, StepKind.PAGE, "sitemaps")
        assert parent.state is ClaimState.TAKEN
        if case == "closed":
            assert (await finish_step(session, parent.number, {"paths": []})).written
        if case == "conflict":
            child = await claim_step(session, work.audit, StepKind.PAGE, "sitemap:1")
            assert child.state is ClaimState.TAKEN
            assert (await finish_step(session, child.number, {"original": 1})).written
    if case == "lost":
        queued = await stages._write(work, None, AuditStatus.QUEUED, None)
        assert queued is stages.Outcome.QUEUED
        replacement = await claim_work(committed, job(2))
        assert replacement.audit == work.audit and replacement.job != work.job

    query = (
        select(AuditStep.id, AuditStep.target, AuditStep.status, AuditStep.result)
        .where(AuditStep.audit_id == work.audit)
        .order_by(AuditStep.id)
    )
    async with AsyncSession(committed) as session:
        before = (await session.execute(query)).all()
    attempted: list[int] = []

    async def reject_close(session: AsyncSession, number: int, result: object) -> Closed:
        assert result == {"requests": 1}
        written = await finish_step(session, number, result)
        assert written.written
        attempted.append(number)
        refused = await finish_step(session, number, result)
        assert not refused.written
        return refused

    if case == "rejected":
        monkeypatch.setattr(crawl_sitemaps, "finish_step", reject_close)
    error = crawl.PageClaimLostError if case in ("lost", "closed") else crawl.MissingPageError
    with pytest.raises(error):
        await crawl_sitemaps._checkpoint(work, parent.number, 1, {"requests": 1})
    assert len(attempted) == int(case == "rejected")
    async with AsyncSession(committed) as session:
        assert (await session.execute(query)).all() == before
        pages = select(AuditPage.id).where(AuditPage.audit_id == work.audit)
        assert (await session.scalars(pages)).all() == []
    expected = [{"original": 1}] if case == "conflict" else []
    assert await crawl_sitemaps._history(work) == expected
    assert await crawl.saved_end(work) is None


async def test_save_end_rejected_write_identifies_audit_and_rolls_back(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Разные номера аудита и шага позволяют обнаружить их подмену в сообщении."""
    await insert_committed(*BASE, audit("write", id=73))
    work = await claim_work(committed, job(1))
    numbers: list[int] = []
    end = "синтетический текст https://example.invalid/path"

    async def close_twice(session: AsyncSession, number: int, result: object) -> Closed:
        assert result == {"end": end}
        first = await finish_step(session, number, result)
        assert first.written
        second = await finish_step(session, number, result)
        assert not second.written
        numbers.append(number)
        return second

    with monkeypatch.context() as patch:
        patch.setattr(crawl, "finish_step", close_twice)
        with pytest.raises(RuntimeError) as caught:
            await crawl.save_end(work, end)
    [number] = numbers
    assert number != work.audit
    message = str(caught.value)
    assert message == f"конец обхода не записан — аудит № {work.audit}, шаг № {number} (crawl_end)"
    assert "синтетический текст" not in message
    assert "example.invalid" not in message
    async with AsyncSession(committed) as session:
        query = select(AuditStep.id).where(
            AuditStep.audit_id == work.audit,
            AuditStep.kind == StepKind.PAGE,
            AuditStep.target == crawl.END_TARGET,
        )
        assert (await session.scalars(query)).all() == []
    assert await crawl.saved_end(work) is None
    assert await crawl.save_end(work, "")
    assert await crawl.saved_end(work) == ""


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("%%%", id="invalid-base64"),
        pytest.param("/w==", id="invalid-utf8"),
    ],
)
@pytest.mark.parametrize("ignore", [False, True], ids=["respect", "ignore"])
async def test_corrupt_saved_robots_fails_only_the_claimed_audit(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, body: str, ignore: bool
) -> None:
    """Исполнитель сам читает закрытый шаг и фиксирует отказ до обращения к страницам."""
    monkeypatch.setattr(stop, "_requested", Event())
    await insert_committed(
        *BASE,
        audit("rules", ignore_robots=ignore),
        audit("waiting", minute=1),
    )
    work = await claim_work(committed, job(2))
    before = await state()
    assert before["rules"][:4] == (work.audit, "running", work.job, "crawl")
    assert before["waiting"][1:] == ("queued", None, None, None)
    assert await reason(work.audit) is None
    result = {
        "outcome": robots_read.Outcome.READ.value,
        "status": 200,
        "body": body,
        "truncated": False,
    }
    async with AsyncSession(committed) as session:
        step = await claim_step(session, work.audit, StepKind.PAGE, crawl.ROBOTS_TARGET)
        assert step.state is ClaimState.TAKEN
        assert (await finish_step(session, step.number, result)).written
        await session.commit()

    read = AsyncMock(side_effect=AssertionError("повторное чтение robots.txt"))
    pages = Mock(side_effect=AssertionError("открытие клиента страниц"))
    monkeypatch.setattr(crawl, "read_robots", read)
    monkeypatch.setattr(crawl, "page_client", pages)
    outcome = await stages.execute(work, time.monotonic())

    assert outcome is stages.Outcome.FAILED
    after = await state()
    assert after["rules"] == (work.audit, "failed", work.job, "crawl", before["rules"][4])
    assert await reason(work.audit) == "этап crawl: сбой RobotsUnavailableError"
    assert after["waiting"] == before["waiting"]
    assert await reason(before["waiting"][0]) is None
    read.assert_not_called()
    pages.assert_not_called()
    assert await crawl.saved_end(work) is None
    async with AsyncSession(committed) as session:
        query = select(AuditStep.id, AuditStep.status, AuditStep.result).where(
            AuditStep.audit_id == work.audit
        )
        assert (await session.execute(query)).all() == [(step.number, StepStatus.DONE, result)]
        paths = select(AuditPage.path).where(AuditPage.audit_id == work.audit)
        assert (await session.scalars(paths)).all() == []


async def _age_rules(session: AsyncSession, audit_id: int, age: timedelta) -> int:
    """Сдвинуть время первой записи относительно неизменного now() этой транзакции."""
    query = (
        update(AuditStep)
        .where(
            AuditStep.audit_id == audit_id,
            AuditStep.kind == StepKind.PAGE,
            AuditStep.target == crawl.ROBOTS_TARGET,
            AuditStep.status == StepStatus.DONE,
        )
        .values(created_at=func.now() - timedelta(hours=48), finished_at=func.now() - age)
        .returning(AuditStep.id)
    )
    return (await session.execute(query)).scalar_one()


async def _save_rules(session: AsyncSession, audit_id: int) -> None:
    """Сохранённое чтение с разрешёнными страницами."""
    step = await claim_step(session, audit_id, StepKind.PAGE, crawl.ROBOTS_TARGET)
    assert step.state is ClaimState.TAKEN
    result = {"outcome": robots_read.Outcome.UNAVAILABLE.value, "status": 404}
    assert (await finish_step(session, step.number, result)).written


@pytest.mark.parametrize(
    ("offset", "fresh"),
    [(-1, True), (0, True), (1, False)],
    ids=["before", "exactly-24h", "after"],
)
async def test_saved_robots_age_by_database_clock(
    committed: AsyncEngine, offset: int, fresh: bool
) -> None:
    """Граница с точностью до микросекунды и отдельное время начала попытки."""
    await insert_committed(*BASE, audit("clock"))
    work = await claim_work(committed, job(3))
    async with AsyncSession(committed) as session:
        await _save_rules(session, work.audit)
        age = timedelta(hours=24, microseconds=offset)
        number = await _age_rules(session, work.audit, age)
        actual = await crawl._rules_fresh(session, work.audit, number, crawl.ROBOTS_TARGET)
        assert actual is fresh


@pytest.mark.parametrize(
    ("hours", "ignore", "expected"),
    [
        pytest.param(23, False, ["/closed"], id="fresh"),
        pytest.param(25, False, ["/robots.txt", "/open"], id="refresh"),
        pytest.param(25, True, ["/robots.txt", "/closed", "/open"], id="ignore"),
    ],
)
async def test_resume_uses_current_robots_before_pages(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    hours: int,
    ignore: bool,
    expected: list[str],
) -> None:
    """После остановки главная сохранена. Новый файл меняет запрет с /open на /closed."""
    flag = Event()
    monkeypatch.setattr(stop, "_requested", flag)
    await insert_committed(*BASE, audit("resume", ignore_robots=ignore))
    work = await claim_work(committed, job(4))
    async with AsyncSession(committed) as session:
        await session.execute(
            update(Audit)
            .where(Audit.id == work.audit)
            .values(mode=AuditMode.URGENT, priority_pages=["/", "/closed", "/open"], page_limit=10)
        )
        await session.commit()
    calls: list[str] = []
    blocked = "/open"

    def reply(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append(path)
        if path == "/robots.txt":
            return httpx.Response(200, text=f"User-agent: *\nDisallow: {blocked}\n")
        if path == "/":
            flag.set()
        return httpx.Response(200, stream=httpx.ByteStream(b"<html></html>"))

    def client(**kwargs: object) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(reply))

    monkeypatch.setattr(robots_read, "guarded_client", client)
    monkeypatch.setattr(crawl, "page_client", client)
    assert await stages._crawl(work) is stages.Ended.STOPPED
    assert calls == ["/robots.txt", "/"]
    assert await crawl.saved_end(work) is None
    async with AsyncSession(committed) as session:
        home = select(AuditPage.id).where(AuditPage.audit_id == work.audit, AuditPage.path == "/")
        home_id = (await session.execute(home)).scalar_one()
        await _age_rules(session, work.audit, timedelta(hours=hours))
        await session.commit()

    calls.clear()
    blocked = "/closed"
    flag.clear()
    assert await stages._crawl(work) is stages.Ended.DONE
    assert calls == expected
    assert await crawl.saved_end(work) == ""
    async with AsyncSession(committed) as session:
        assert (await session.execute(home)).scalar_one() == home_id
        paths = select(AuditPage.path).where(AuditPage.audit_id == work.audit)
        assert sorted((await session.scalars(paths)).all()) == sorted(
            ["/", *(path for path in expected if path != "/robots.txt")]
        )


@pytest.mark.parametrize("refresh", [False, True], ids=["initial", "refresh"])
async def test_unreadable_robots_stops_before_pages(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, refresh: bool
) -> None:
    """Первое чтение и обновление одинаково закрывают попытку при неизвестных правилах."""
    monkeypatch.setattr(stop, "_requested", Event())
    await insert_committed(*BASE, audit("unreadable"))
    work = await claim_work(committed, job(5))
    if refresh:
        async with AsyncSession(committed) as session:
            await _save_rules(session, work.audit)
            await _age_rules(session, work.audit, timedelta(hours=25))
            await session.commit()
    failed = robots_read.RobotsRecord(robots_read.Outcome.NOT_READ, "синтетический сбой")
    read = AsyncMock(return_value=failed)
    pages = Mock(side_effect=AssertionError("страницы при неизвестных правилах"))
    monkeypatch.setattr(crawl, "read_robots", read)
    monkeypatch.setattr(crawl, "page_client", pages)

    assert await stages.execute(work, time.monotonic()) is stages.Outcome.FAILED
    assert await reason(work.audit) == "этап crawl: сбой RobotsUnavailableError"
    read.assert_awaited_once()
    pages.assert_not_called()
    assert await crawl.saved_end(work) is None
    async with AsyncSession(committed) as session:
        attempts = (
            select(AuditStep.status, AuditStep.error)
            .where(AuditStep.audit_id == work.audit)
            .order_by(AuditStep.id)
        )
        expected = [(StepStatus.DONE, None)] if refresh else []
        expected.append((StepStatus.FAILED, "RobotsUnavailableError"))
        assert (await session.execute(attempts)).all() == expected
        paths = select(AuditPage.path).where(AuditPage.audit_id == work.audit)
        assert (await session.scalars(paths)).all() == []


@pytest.mark.parametrize(
    ("first", "second", "location", "limit", "end"),
    [
        pytest.param("/", "/back", "/", 3, "", id="redirect-to-saved-home"),
        pytest.param("/a", "/b", None, 2, "лимит 2", id="saved-now-forbidden"),
        pytest.param("/a", "/b", "/extra", 2, "лимит 2", id="redirect-over-limit"),
    ],
)
async def test_refresh_preserves_saved_pages_and_total_limit(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    first: str,
    second: str,
    location: str | None,
    limit: int,
    end: str,
) -> None:
    """После смены задачи сохранённые пути остаются в общем лимите и не запрашиваются."""
    flag = Event()
    monkeypatch.setattr(stop, "_requested", flag)
    await insert_committed(*BASE, audit("redirect"))
    work = await claim_work(committed, job(1))
    async with AsyncSession(committed) as session:
        await session.execute(
            update(Audit)
            .where(Audit.id == work.audit)
            .values(mode=AuditMode.URGENT, priority_pages=[first, second], page_limit=limit)
        )
        await session.commit()
    calls: list[str] = []
    blocked = "/back"

    def reply(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append(path)
        if path == "/robots.txt":
            return httpx.Response(200, text=f"User-agent: *\nDisallow: {blocked}\n")
        if path == first:
            flag.set()
        if path == second and location is not None:
            return httpx.Response(302, headers={"Location": location})
        return httpx.Response(200, stream=httpx.ByteStream(b"<html></html>"))

    def client(**kwargs: object) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(reply))

    monkeypatch.setattr(robots_read, "guarded_client", client)
    monkeypatch.setattr(crawl, "page_client", client)
    assert await stages.execute(work, time.monotonic()) is stages.Outcome.QUEUED
    assert calls == ["/robots.txt", first]
    assert await crawl.saved_end(work) is None
    async with AsyncSession(committed) as session:
        original = select(AuditPage.id, AuditPage.copy).where(
            AuditPage.audit_id == work.audit, AuditPage.path == first
        )
        saved = (await session.execute(original)).one()
        assert saved.copy is not None
        await _age_rules(session, work.audit, timedelta(hours=25))
        await session.commit()

    blocked = "/a"
    flag.clear()
    resumed = await claim_work(committed, job(2))
    assert resumed == stages.Work(committed, work.audit, job(2))
    assert await stages._crawl(resumed) is stages.Ended.DONE
    assert calls == ["/robots.txt", first, "/robots.txt", second]
    assert await crawl.saved_end(resumed) == end
    async with AsyncSession(committed) as session:
        assert (await session.execute(original)).one() == saved
        pages = (
            select(AuditPage.path, AuditPage.status, AuditPage.reason)
            .where(AuditPage.audit_id == work.audit)
            .order_by(AuditPage.id)
        )
        rows = (await session.execute(pages)).all()
        assert len(rows) <= limit
        if location is None:
            assert rows == [(first, 200, None), (second, 200, None)]
        else:
            expected_reason = ELSEWHERE if location == first else end
            assert rows == [(first, 200, None), (second, 302, expected_reason)]


async def test_stop_during_retry_after_closes_attempt_without_page(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Остановка во время паузы оставляет попытку для продолжения без ложной страницы."""
    flag = Event()
    monkeypatch.setattr(stop, "_requested", flag)
    await insert_committed(*BASE, audit("retrywait"))
    work = await claim_work(committed, job(1))
    async with AsyncSession(committed) as session:
        await session.execute(
            update(Audit)
            .where(Audit.id == work.audit)
            .values(mode=AuditMode.URGENT, priority_pages=["/"], page_limit=2)
        )
        await _save_rules(session, work.audit)
        await session.commit()
    calls: list[str] = []
    waits: list[float] = []

    def reply(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(503, headers={"Retry-After": "8"})

    async def interrupt(delay: float) -> None:
        waits.append(delay)
        flag.set()

    def client() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(reply))

    monkeypatch.setattr(crawl, "page_client", client)
    monkeypatch.setattr(page_fetch, "monotonic", lambda: 100.0)
    monkeypatch.setattr(page_fetch, "sleep", interrupt)
    assert await stages._crawl(work) is stages.Ended.STOPPED
    assert waits == [0.25]
    assert calls == ["/"]
    assert await crawl.saved_end(work) is None
    async with AsyncSession(committed) as session:
        attempts = select(AuditStep.status, AuditStep.failure, AuditStep.error).where(
            AuditStep.audit_id == work.audit,
            AuditStep.kind == StepKind.PAGE,
            AuditStep.target == "/",
        )
        assert (await session.execute(attempts)).all() == [
            (StepStatus.FAILED, StepFailure.RETRY, "PageWaitStoppedError")
        ]
        pages = select(AuditPage.id).where(AuditPage.audit_id == work.audit)
        assert (await session.scalars(pages)).all() == []


async def _reclaim_with_old_rules(work: stages.Work) -> stages.Work:
    """Сменить задачу при открытой попытке страницы и состарить запись правил."""
    outcome = await stages._write(work, None, AuditStatus.QUEUED, None)
    assert outcome is stages.Outcome.QUEUED
    async with AsyncSession(work.engine) as session:
        await _age_rules(session, work.audit, timedelta(hours=25))
        await session.commit()
    resumed = await claim_work(work.engine, job(2))
    assert resumed == stages.Work(work.engine, work.audit, job(2))
    return resumed


@pytest.mark.parametrize("limit", [2, 3], ids=["full", "one-place-left"])
async def test_refresh_waits_for_previous_redirect_answer(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, limit: int
) -> None:
    """Ответ /a → /x приходит после обновления правил и до выдачи новой страницы."""
    monkeypatch.setattr(stop, "_requested", Event())
    await insert_committed(*BASE, audit("late"))
    work = await claim_work(committed, job(1))
    async with AsyncSession(committed) as session:
        await session.execute(
            update(Audit)
            .where(Audit.id == work.audit)
            .values(mode=AuditMode.URGENT, priority_pages=["/a", "/b"], page_limit=limit)
        )
        await session.commit()
    pending = asyncio.Event()
    release = asyncio.Event()
    calls: list[str] = []

    async def reply(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append(path)
        if path == "/robots.txt":
            blocked = "/a" if pending.is_set() else "/unused"
            return httpx.Response(200, text=f"User-agent: *\nDisallow: {blocked}\n")
        if path in ("/a", "/b"):
            return httpx.Response(302, headers={"Location": "/x"})
        if path == "/x" and not pending.is_set():
            pending.set()
            await release.wait()
        return httpx.Response(200, stream=httpx.ByteStream(b"<html>saved</html>"))

    def client(**kwargs: object) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(reply))

    async def observe_expiry(session: AsyncSession, number: int, *, seconds: int) -> Closed:
        assert seconds == math.ceil(config.crawl.page_seconds) + stages.ANSWER_MARGIN_SECONDS
        closed = await expire_step(session, number, seconds=seconds)
        assert closed.status is StepStatus.RUNNING
        assert not closed.written
        assert calls == ["/robots.txt", "/a", "/x", "/robots.txt"]
        release.set()
        return closed

    monkeypatch.setattr(robots_read, "guarded_client", client)
    monkeypatch.setattr(crawl, "page_client", client)
    monkeypatch.setattr(crawl, "expire_step", observe_expiry)
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        previous = group.create_task(stages._crawl(work))
        await pending.wait()
        assert calls == ["/robots.txt", "/a", "/x"]
        resumed = await _reclaim_with_old_rules(work)
        assert await stages._crawl(resumed) is stages.Ended.DONE
        assert release.is_set()
        assert await previous is stages.Ended.STOPPED

    expected_calls = ["/robots.txt", "/a", "/x", "/robots.txt"]
    expected_pages = [("/a", 302, ELSEWHERE), ("/x", 200, None)]
    if limit == 3:
        expected_calls.append("/b")
        expected_pages.append(("/b", 302, ELSEWHERE))
    assert calls == expected_calls
    assert await crawl.saved_end(resumed) == f"лимит {limit}"
    async with AsyncSession(committed) as session:
        pages = (
            select(AuditPage.path, AuditPage.status, AuditPage.reason)
            .where(AuditPage.audit_id == work.audit)
            .order_by(AuditPage.id)
        )
        rows = (await session.execute(pages)).all()
        assert len(rows) == limit
        assert rows == expected_pages
        original = select(AuditStep.status).where(
            AuditStep.audit_id == work.audit,
            AuditStep.kind == StepKind.PAGE,
            AuditStep.target == "/a",
        )
        assert (await session.scalars(original)).all() == [StepStatus.DONE]


async def test_refresh_expires_forbidden_attempt_without_retry(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Просроченная попытка закрывается штатно, запрещённый путь повторно не берётся."""
    monkeypatch.setattr(stop, "_requested", Event())
    await insert_committed(*BASE, audit("expired"))
    work = await claim_work(committed, job(1))
    async with AsyncSession(committed) as session:
        await session.execute(
            update(Audit)
            .where(Audit.id == work.audit)
            .values(mode=AuditMode.URGENT, priority_pages=["/a"])
        )
        await _save_rules(session, work.audit)
        step = await claim_step(session, work.audit, StepKind.PAGE, "/a")
        assert step.state is ClaimState.TAKEN
        await session.execute(
            update(AuditStep)
            .where(AuditStep.id == step.number)
            .values(created_at=func.now() - timedelta(hours=1))
        )
        await session.commit()
    resumed = await _reclaim_with_old_rules(work)
    calls: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        assert request.url.path == "/robots.txt"
        return httpx.Response(200, text="User-agent: *\nDisallow: /\n")

    def client(**kwargs: object) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(reply))

    monkeypatch.setattr(robots_read, "guarded_client", client)
    monkeypatch.setattr(crawl, "page_client", client)
    async with asyncio.timeout(10):
        assert await stages._crawl(resumed) is stages.Ended.DONE
    assert calls == ["/robots.txt"]
    assert await crawl.saved_end(resumed) == ""
    seconds = math.ceil(config.crawl.page_seconds) + stages.ANSWER_MARGIN_SECONDS
    async with AsyncSession(committed) as session:
        attempts = select(AuditStep.id, AuditStep.status, AuditStep.error).where(
            AuditStep.audit_id == work.audit,
            AuditStep.kind == StepKind.PAGE,
            AuditStep.target == "/a",
        )
        assert (await session.execute(attempts)).all() == [
            (step.number, StepStatus.FAILED, f"ответа нет за {seconds} с")
        ]
        paths = select(AuditPage.path).where(AuditPage.audit_id == work.audit)
        assert (await session.scalars(paths)).all() == []


@pytest.mark.parametrize("forbidden", [True, False], ids=["new-ban", "still-allowed"])
async def test_late_redirect_cannot_continue_under_previous_claim(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, forbidden: bool
) -> None:
    """Прежняя задача получает 302 после фиксации новых правил другой задачей."""
    monkeypatch.setattr(stop, "_requested", Event())
    await insert_committed(*BASE, audit("late302"))
    work = await claim_work(committed, job(1))
    async with AsyncSession(committed) as session:
        await session.execute(
            update(Audit)
            .where(Audit.id == work.audit)
            .values(mode=AuditMode.URGENT, priority_pages=["/a"], page_limit=2)
        )
        await session.commit()
    pending = asyncio.Event()
    release = asyncio.Event()
    calls: list[str] = []
    answer = stages.answer

    async def reply(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append(path)
        if path == "/robots.txt":
            blocked = "/x" if pending.is_set() and forbidden else "/unused"
            return httpx.Response(200, text=f"User-agent: *\nDisallow: {blocked}\n")
        if path == "/a":
            if not pending.is_set():
                pending.set()
                await release.wait()
            return httpx.Response(302, headers={"Location": "/x"})
        return httpx.Response(200, stream=httpx.ByteStream(b"<html>page</html>"))

    def client(**kwargs: object) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(reply))

    async def save_and_release(owner: stages.Work, number: int, result: object) -> bool:
        written = await answer(owner, number, result)
        if owner.job == job(2):
            assert written
            assert calls == ["/robots.txt", "/a", "/robots.txt"]
            release.set()
        return written

    monkeypatch.setattr(robots_read, "guarded_client", client)
    monkeypatch.setattr(crawl, "page_client", client)
    monkeypatch.setattr(stages, "answer", save_and_release)
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        previous = group.create_task(stages._crawl(work))
        await pending.wait()
        assert calls == ["/robots.txt", "/a"]
        resumed = await _reclaim_with_old_rules(work)
        assert await stages._crawl(resumed) is stages.Ended.DONE
        assert release.is_set()
        assert await previous is stages.Ended.STOPPED

    destination = "/" if forbidden else "/x"
    assert calls == ["/robots.txt", "/a", "/robots.txt", "/a", destination]
    assert calls.count("/x") == (0 if forbidden else 1)
    assert await crawl.saved_end(resumed) == "лимит 2"
    async with AsyncSession(committed) as session:
        attempts = (
            select(AuditStep.attempt, AuditStep.status, AuditStep.failure, AuditStep.error)
            .where(
                AuditStep.audit_id == work.audit,
                AuditStep.kind == StepKind.PAGE,
                AuditStep.target == "/a",
            )
            .order_by(AuditStep.attempt)
        )
        assert (await session.execute(attempts)).all() == [
            (1, StepStatus.FAILED, StepFailure.RETRY, "PageClaimLostError"),
            (2, StepStatus.DONE, None, None),
        ]
        pages = (
            select(AuditPage.path, AuditPage.status, AuditPage.reason)
            .where(AuditPage.audit_id == work.audit)
            .order_by(AuditPage.id)
        )
        assert (await session.execute(pages)).all() == [
            ("/a", 302, DISALLOWED if forbidden else ELSEWHERE),
            (destination, 200, None),
        ]
