"""Состояние файла Ч5.6б — по статусу и этапу аудита и последней строке версии (A1016).

Таблица «Состояния» спеки: `ready` и `withheld` — только у «готов», `building` — только у «в
работе» на этапе «файл», прочее — `none`; причина — только у `withheld`. С базой — `file_state`
над строками аудита и версий: последняя — по номеру версии XLS на языке файла.
"""

from __future__ import annotations

import itertools
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import execute
from test_audits_models import BASE, audit, seed

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import AuditStatus
from ai_geo_audit.reports.models import Outcome
from ai_geo_audit.reports.state import FILE_STAGE, FileState, Last, State, decide, file_state

READY = Last(2, Outcome.READY, None, "example.test_2026-12-11_v2.xlsx")
WITHHELD = Last(
    1,
    Outcome.WITHHELD,
    "формула в файле — лист книги «Проверки», ячейка B2",
    "example.test_2026-12-11_v1.xlsx",
)
LASTS = (None, READY, WITHHELD)
#: Этапы аудита: до этапа «файл», сам он, без этапа.
STAGES = ("check", FILE_STAGE, None)


def test_a1016_done_with_ready_last_is_ready() -> None:
    assert decide(AuditStatus.DONE, None, READY) == FileState(State.READY, None, 2, READY.name)


def test_a1016_done_with_withheld_last_is_withheld_with_reason() -> None:
    found = decide(AuditStatus.DONE, None, WITHHELD)
    assert found == FileState(State.WITHHELD, WITHHELD.reason, 1, WITHHELD.name)


def test_a1016_done_without_versions_is_none() -> None:
    assert decide(AuditStatus.DONE, None, None) == FileState(State.NONE)


@pytest.mark.parametrize("last", LASTS)
def test_a1016_running_on_file_stage_is_building(last: Last | None) -> None:
    assert decide(AuditStatus.RUNNING, FILE_STAGE, last) == FileState(State.BUILDING)


@pytest.mark.parametrize(("stage", "last"), list(itertools.product(("check", None), LASTS)))
def test_a1016_running_before_file_stage_is_none(stage: str | None, last: Last | None) -> None:
    assert decide(AuditStatus.RUNNING, stage, last) == FileState(State.NONE)


@pytest.mark.parametrize(
    ("status", "stage", "last"),
    list(
        itertools.product(
            [s for s in AuditStatus if s not in (AuditStatus.DONE, AuditStatus.RUNNING)],
            STAGES,
            LASTS,
        )
    ),
)
def test_a1016_other_statuses_are_none(
    status: AuditStatus, stage: str | None, last: Last | None
) -> None:
    assert decide(status, stage, last) == FileState(State.NONE)


@pytest.mark.parametrize(
    ("status", "stage", "last"), list(itertools.product(AuditStatus, STAGES, LASTS))
)
def test_a1016_reason_only_at_withheld(
    status: AuditStatus, stage: str | None, last: Last | None
) -> None:
    found = decide(status, stage, last)
    assert (found.reason is not None) == (found.state is State.WITHHELD)
    assert (found.version is not None) == (found.state in (State.READY, State.WITHHELD))


def version(number: int, state: str, language: str = "ru") -> tuple[str, dict[str, Any]]:
    """Строка версии аудита 10: `withheld` — с причиной, `ready` — с телом."""
    outcome: dict[str, Any] = (
        {"reason": f"причина версии {number}"}
        if state == "withheld"
        else {"body": b"PK", "size": 2, "sha256": "0" * 64}
    )
    name = f"example.org_2026-12-11_v{number}.xlsx"
    return (
        "report_files",
        {"audit_id": 10, "kind": "xls", "language": language, "version": number, "state": state,
         "name": name, **outcome},
    )  # fmt: skip


async def states(engine: AsyncEngine, *changes: tuple[str, str | None]) -> list[FileState]:
    """`file_state` аудита 10 после каждой пары «статус — этап»."""
    found = []
    for status, stage in changes:
        await execute("UPDATE audits SET status = $1, stage = $2 WHERE id = 10", status, stage)
        async with AsyncSession(engine) as session:
            found.append(await file_state(session, 10))
    return found


async def test_a1016_file_state_reads_the_audit_and_its_last_version(
    committed: AsyncEngine,
) -> None:
    """A1016: «готов» с версиями 1 `withheld` и 2 `ready` и версией 3 на другом языке — `ready`,
    версия 2; «в работе» на этапе «файл» — `building`; «отменён» и «остановлен сбоем» со строками —
    `none`."""
    await seed(*BASE, audit(id=10), version(1, "withheld"), version(2, "ready"))
    await seed(version(3, "withheld", "en"))
    found = await states(
        committed, ("done", None), ("running", FILE_STAGE), ("cancelled", None), ("failed", None)
    )
    name = "example.org_2026-12-11_v2.xlsx"
    assert found == [
        FileState(State.READY, None, 2, name),
        FileState(State.BUILDING),
        FileState(State.NONE),
        FileState(State.NONE),
    ]


async def test_a1016_withheld_last_version_gives_its_reason(committed: AsyncEngine) -> None:
    """A1016: «готов», последняя версия 1 — `withheld` с причиной строки; без версий — `none`."""
    await seed(*BASE, audit(id=10), audit(id=11, domain="example.net"))
    await seed(version(1, "withheld"))
    await execute("UPDATE audits SET status = 'done'")
    async with AsyncSession(committed) as session:
        found = (await file_state(session, 10), await file_state(session, 11))
    name = "example.org_2026-12-11_v1.xlsx"
    assert found == (
        FileState(State.WITHHELD, "причина версии 1", 1, name),
        FileState(State.NONE),
    )


async def test_file_state_of_a_missing_audit_is_refused(committed: AsyncEngine) -> None:
    """Сверх примеров: нет аудита — отказ словами «аудита № … нет»."""
    async with AsyncSession(committed) as session:
        with pytest.raises(AuditRefusedError) as refused:
            await file_state(session, 99)
    assert str(refused.value) == "аудита № 99 нет — перечитайте аудиты"
