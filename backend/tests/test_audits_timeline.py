"""Время окончания и факт работы из журнала смен статуса (Ч3.9б; A967, A968): тело
`timeline.attach` через чтение списка. Аудиты — сырые вставки без строк журнала (триггер записи
создания выключен по имени), строки журнала — прямые вставки со своим временем; время чтения —
подменой `timeline.READ_AT`. Порядок строк одного аудита — по `id`, каждый промежуток — с полом
нуля (Р5, Р6): засев держит и вход «в работу» позже времени чтения, и `at` назад."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import DateTime, literal
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_listing import read, row, t
from test_audits_models import BASE, insert_committed

from ai_geo_audit.audits import timeline
from ai_geo_audit.audits.ordering import View


def path(
    audit: int, *moves: tuple[str, datetime], before: str | None = None
) -> list[tuple[str, dict[str, Any]]]:
    """Строки журнала аудита по порядку: статус «в» и время; «из» — статус прошлой строки, у
    первой — `before`: `None` — строка создания, статус — аудит создан до ревизии журнала."""
    rows = []
    for to, at in moves:
        step = {"audit_id": audit, "from_status": before, "to_status": to, "at": at}
        rows.append(("audit_transitions", step))
        before = to
    return rows


async def test_a967_fact_and_finish_come_from_the_journal(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A967: № 1 — создан 10:00, «в работе» 10:05, «на паузе» 10:20, «в очереди» 10:30, «в
    работе» 10:40, «готов» 11:00 — 2100 с и 11:00:00Z; № 2 — «в работе» с 12:00, чтение в 12:10
    — 600 и `None`; № 3 без строки создания — `None` и `None`. Пол нуля: № 4 вошёл «в работу» в
    12:15, позже времени чтения, — 0, не −1; у № 5 выход «на паузу» на 30 с раньше входа (`at`
    назад, порядок по `id`) — промежуток 0, затем минута «в работе»: 60. № 6 только создан, в
    работу не брали: `None`, а не 0."""
    monkeypatch.setattr(timeline, "READ_AT", literal(t(12, 10), DateTime(timezone=True)))
    audits = [(1, "done"), (2, "running"), (3, "done"), (4, "running"), (5, "done"), (6, "queued")]
    await insert_committed(*BASE, *(row(n, s, t(9)) for n, s in audits), journal=False)
    back = t(10) - timedelta(seconds=30)
    later_1 = (("queued", t(10, 30)), ("running", t(10, 40)), ("done", t(11)))
    later_5 = (("queued", t(10, 1)), ("running", t(10, 2)), ("done", t(10, 3)))
    await insert_committed(
        *path(1, ("queued", t(10)), ("running", t(10, 5)), ("paused", t(10, 20)), *later_1),
        *path(2, ("queued", t(11, 50)), ("running", t(12))),
        *path(4, ("queued", t(12)), ("running", t(12, 15))),
        *path(5, ("queued", t(9)), ("running", t(10)), ("paused", back), *later_5),
        *path(6, ("queued", t(11))),
    )
    finished = {i.id: (i.fact, i.finished_at) for i in (await read(committed, View.FINISHED)).items}
    current = {i.id: (i.fact, i.finished_at) for i in (await read(committed)).items}
    assert finished == {1: (2100, t(11)), 3: (None, None), 5: (60, t(10, 3))}
    assert current == {2: (600, None), 4: (0, None), 6: (None, None)}


async def test_an_audit_from_before_the_journal_has_a_finish_but_no_fact(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Аудит, созданный до ревизии журнала, получает строки смен после неё, но не строку создания
    (определения `finished_at` и `duration.fact` спеки): № 7 «в работе» до ревизии, затем «на
    паузе» 10:00, «в работе» 10:10, «готов» 10:40 — `finished_at` 10:40, `fact` `None`, хотя
    промежуток «в работе» в журнале есть; № 8 «в работе» до ревизии, «на паузе» 10:00, «в работе»
    10:10 и идёт — `None` и `None`. Путь всех аудитов в базе в день выката."""
    monkeypatch.setattr(timeline, "READ_AT", literal(t(12, 10), DateTime(timezone=True)))
    audits = [(7, "done"), (8, "running")]
    await insert_committed(*BASE, *(row(n, s, t(9)) for n, s in audits), journal=False)
    moves = (("paused", t(10)), ("running", t(10, 10)))
    await insert_committed(
        *path(7, *moves, ("done", t(10, 40)), before="running"),
        *path(8, *moves, before="running"),
    )
    finished = {i.id: (i.fact, i.finished_at) for i in (await read(committed, View.FINISHED)).items}
    current = {i.id: (i.fact, i.finished_at) for i in (await read(committed)).items}
    assert (finished, current) == ({7: (None, t(10, 40))}, {8: (None, None)})


async def test_a968_finished_go_by_finish_time_then_number(committed: AsyncEngine) -> None:
    """A968: «готов» № 9 в 11:00, «отменён» № 10 в 13:00, «готов» № 12 в 13:00, «готов» № 13 без
    журнала — `finished`: 12, 10, 9, 13."""
    audits = [(9, "done"), (10, "cancelled"), (12, "done"), (13, "done")]
    await insert_committed(*BASE, *(row(n, s, t(8)) for n, s in audits), journal=False)
    await insert_committed(
        *path(9, ("queued", t(8)), ("running", t(9)), ("done", t(11))),
        *path(10, ("queued", t(8)), ("cancelled", t(13))),
        *path(12, ("queued", t(8)), ("running", t(9)), ("done", t(13))),
    )
    assert [i.id for i in (await read(committed, View.FINISHED)).items] == [12, 10, 9, 13]
