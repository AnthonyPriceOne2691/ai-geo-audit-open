"""Чтение карточки аудита (Ч3.9б; Р7): `read_card` одной транзакцией REPEATABLE READ READ ONLY,
как список: строка аудита с набором, версией, местом, временем окончания, фактом и `repeat`,
затем цели и сделанные — два запроса, у идущего и ждущего — ещё N и снимок очереди (Ч3.7); номера
нет — `None` после первого. Причина — словами (`reasons`). Аудиты — сырые вставки без журнала смен
статуса; где нужны время окончания и факт, строки журнала — прямые вставки со своим временем."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import DateTime, event, literal
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_listing import read, row, step, t
from test_audits_models import BASE, insert_committed
from test_audits_timeline import path
from test_sets_models import NAME

from ai_geo_audit.audits import stage_names, timeline
from ai_geo_audit.audits.card import read_card
from ai_geo_audit.audits.ordering import View


async def test_read_card_takes_one_snapshot_and_says_the_reason(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Р7: № 1 «остановлен сбоем» на этапе `crawl` — набор `NAME` № 10, версия 1,
    время взятия, причина словами, `repeat` при активной версии; № 2 «в очереди» — место 1, без
    причины; № 3 нет — `None`. Запросы — три на карточку: строка, цели, выключатель паузы (Ч3.5б); у
    ждущего ещё три: N, время чтения и очередь (Ч3.7), один без карточки; все — REPEATABLE READ
    READ ONLY, после чтения сессия без транзакции."""
    monkeypatch.setitem(stage_names.TITLES, "crawl", "Обход сайта")
    failed = row(1, "failed", t(9), stage="crawl", started_at=t(10), reason="этап crawl: сбой E")
    await insert_committed(*BASE, failed, row(2, "queued", t(9)), journal=False)
    seen: list[tuple[object, object]] = []

    def listener(conn: Any, *_: Any) -> None:
        options = conn.get_execution_options()
        seen.append((options.get("isolation_level"), options.get("postgresql_readonly")))

    event.listen(committed.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(committed) as session:
            counts, cards = [], []
            for number in (1, 2, 3):
                before = len(seen)
                cards.append(await read_card(session, number))
                counts.append(len(seen) - before)
            still = session.in_transaction()
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", listener)
    one, two, three = cards
    assert one is not None and two is not None
    assert (one.set_id, one.set_name, one.version, one.started_at, one.item.repeat) == (
        10,
        NAME,
        1,
        t(10),
        True,
    )
    assert one.reason == "Этап «Обход сайта»: сбой — подробности в журнале сервиса"
    assert (two.item.place, two.reason, three) == (1, None, None)
    assert (counts, set(seen), still) == ([3, 6, 1], {("REPEATABLE READ", True)}, False)


async def test_the_card_says_the_same_numbers_as_the_list(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Р7: процент карточка считает своим запросом, окончание и факт берёт своим соединением — числа
    те же, что в списке. № 1 «готов»: две цели, обе сделаны, в работе полчаса; № 2 «в работе» с
    12:00, чтение в 12:10: сделана одна цель из четырёх, со второй попытки; № 3 «отменён»: сделаны
    две цели из трёх, в работе четверть часа. Цели у аудитов разные: чужие шаги сдвинули бы счёт."""
    monkeypatch.setattr(timeline, "READ_AT", literal(t(12, 10), DateTime(timezone=True)))
    audits = [(1, "done"), (2, "running"), (3, "cancelled")]
    done = [(1, "/a", 1), (1, "/b", 1), (2, "/c", 2), (3, "/g", 1), (3, "/h", 1)]
    rest = [(2, "/c", "failed"), (2, "/d", "failed"), (2, "/e", "running"), (2, "/f", "running")]
    await insert_committed(
        *BASE,
        *(row(n, status, t(9)) for n, status in audits),
        *(step(n, "page", target, attempt, "done") for n, target, attempt in done),
        *(step(n, "page", target, 1, status) for n, target, status in rest),
        step(3, "page", "/i", 1, "failed"),
        journal=False,
    )
    await insert_committed(
        *path(1, ("queued", t(10)), ("running", t(10, 5)), ("done", t(10, 35))),
        *path(2, ("queued", t(11, 50)), ("running", t(12))),
        *path(3, ("queued", t(9)), ("running", t(9, 10)), ("cancelled", t(9, 25))),
    )
    async with AsyncSession(committed) as session:
        cards = [await read_card(session, number) for number, _ in audits]
    items = {card.item.id: card.item for card in cards if card is not None}
    assert {n: (i.progress, i.fact, i.finished_at) for n, i in items.items()} == {
        1: (100, 1800, t(10, 35)),
        2: (25, 600, None),
        3: (66, 900, t(9, 25)),
    }
    listed = (await read(committed)).items + (await read(committed, View.FINISHED)).items
    assert items == {item.id: item for item in listed}
