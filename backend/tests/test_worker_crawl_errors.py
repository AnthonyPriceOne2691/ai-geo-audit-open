"""Отказ записи конца обхода, повреждение сохранённых правил и проверка blind-error."""

from __future__ import annotations

import time
from threading import Event
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import audit, job, reason, state
from test_audits_models import BASE, insert_committed
from test_worker_stage_order import claim_work

from ai_geo_audit.audits.closing import Closed, finish_step
from ai_geo_audit.audits.models import AuditPage, AuditStep, StepKind, StepStatus
from ai_geo_audit.audits.steps import ClaimState, claim_step
from ai_geo_audit.crawl import robots_read
from ai_geo_audit.worker import crawl, stages, stop

pytestmark = pytest.mark.usefixtures("hang_dump")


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
