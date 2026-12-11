"""Порядок списка аудитов и место в очереди (Ч3.9а; A951, A952): выражения `audits/ordering.py`
судятся запросом к настоящему Postgres — каждая граница групп и каждый ключ внутри группы своим
случаем (L332), а не одним итоговым списком; весь порядок A951 — в `test_audits_listing.py`. Время
окончания вида `finished` — колонкой параметром: в а заготовка отдаёт NULL, тест подставляет
`started_at`, и тот же тест держит Ч3.9б. Договор заготовки `audits/timeline.py` — без базы:
две колонки, имена и типы (предложение второй к плану v0.3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from ai_geo_audit.audits.ordering import STATUSES, View, keys, places
from ai_geo_audit.audits.timeline import attach
from sqlalchemy import ColumnElement, DateTime, Integer, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_models import AUDIT, BASE, insert_committed

from ai_geo_audit.audits.models import Audit

T0 = datetime(2026, 12, 11, 9, tzinfo=UTC)


def row(n: int, status: str, minute: int, **extra: Any) -> tuple[str, dict[str, Any]]:
    """Аудит № n со своим доменом и временем создания `T0 + minute`."""
    created = T0 + timedelta(minutes=minute)
    return (
        "audits",
        AUDIT
        | {"id": n, "domain": f"a{n}.example.org", "status": status, "created_at": created}
        | extra,
    )


def at(minute: int) -> datetime:
    return T0 + timedelta(minutes=minute)


async def order(
    engine: AsyncEngine, view: View, finished_at: ColumnElement[Any] | None = None
) -> list[int]:
    """Номера аудитов вида по выражениям порядка; время окончания — колонка параметром."""
    ended = Audit.started_at if finished_at is None else finished_at
    query = select(Audit.id).where(Audit.status.in_(STATUSES[view])).order_by(*keys(view, ended))
    async with AsyncSession(engine) as session:
        return list((await session.scalars(query)).all())


async def test_a951_groups_go_running_queued_paused_review_failed(committed: AsyncEngine) -> None:
    """A951: группы `current` — «в работе», «в очереди», «на паузе», «ждёт подтверждения»,
    «остановлен сбоем»; созданы в обратном порядке, время создания группы не обгоняет; «готов» и
    «отменён» в вид не входят."""
    await insert_committed(
        *BASE,
        row(1, "failed", 0),
        row(2, "review", 1),
        row(3, "paused", 2),
        row(4, "queued", 3),
        row(5, "running", 4, started_at=at(4)),
        row(6, "done", 5),
        row(7, "cancelled", 6),
    )
    assert await order(committed, View.CURRENT) == [5, 4, 3, 2, 1]


async def test_a951_running_by_start_then_number(committed: AsyncEngine) -> None:
    """A951: «в работе» — раньше взятые выше; равное время взятия — меньший номер выше; время
    создания внутри группы не судит."""
    await insert_committed(
        *BASE,
        row(1, "running", 0, started_at=at(60)),
        row(2, "running", 1, started_at=at(0)),
        row(3, "running", -9, started_at=at(60)),
    )
    assert await order(committed, View.CURRENT) == [2, 1, 3]


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        pytest.param({"started_at": None}, {"started_at": T0}, [2, 1], id="returned-first"),
        pytest.param({"mode": "economy"}, {"mode": "urgent"}, [2, 1], id="urgent-first"),
        pytest.param({}, {"created_at": T0 - timedelta(hours=1)}, [2, 1], id="older-first"),
        pytest.param({"created_at": T0}, {"created_at": T0}, [1, 2], id="smaller-number"),
    ],
)
async def test_a951_queued_follow_the_claim_order(
    committed: AsyncEngine, first: dict[str, Any], second: dict[str, Any], expected: list[int]
) -> None:
    """A951: «в очереди» — порядок захвата `QUEUE_ORDER`: вернувшийся раньше нового, срочный раньше
    экономного, раньше созданный выше, затем номер; каждый ключ — своим случаем."""
    await insert_committed(*BASE, row(1, "queued", 0, **first), row(2, "queued", 1, **second))
    assert await order(committed, View.CURRENT) == expected


@pytest.mark.parametrize("status", ["paused", "review", "failed"])
async def test_a951_other_groups_by_creation_then_number(
    committed: AsyncEngine, status: str
) -> None:
    """A951: «на паузе», «ждёт подтверждения», «остановлен сбоем» — по времени создания, равное —
    меньший номер выше; время взятия внутри этих групп не судит."""
    await insert_committed(
        *BASE,
        row(1, status, 30, started_at=at(0)),
        row(2, status, 0, started_at=at(60)),
        row(3, status, 30),
    )
    assert await order(committed, View.CURRENT) == [2, 1, 3]


async def test_a952_finished_newest_first_then_none_then_bigger_number(
    committed: AsyncEngine,
) -> None:
    """A952: `finished` — по времени окончания, новые выше; без времени — после всех; равные и без
    времени — больший номер выше. Время окончания подставлено колонкой."""
    await insert_committed(
        *BASE,
        row(1, "done", 0, started_at=at(10)),
        row(2, "cancelled", 1, started_at=at(30)),
        row(3, "done", 2),
        row(4, "done", 3, started_at=at(10)),
        row(5, "cancelled", 4),
    )
    assert await order(committed, View.FINISHED, Audit.started_at) == [2, 4, 1, 5, 3]


async def test_a951_place_counts_only_queued_in_claim_order(committed: AsyncEngine) -> None:
    """A951: место — номер среди всех «в очереди» по `QUEUE_ORDER`, от 1; у прочих места нет."""
    await insert_committed(
        *BASE,
        row(1, "queued", 0),
        row(2, "queued", 1, mode="urgent"),
        row(3, "paused", 2),
        row(4, "queued", 3, started_at=at(0)),
        row(5, "running", 4, started_at=at(0)),
    )
    found = places()
    async with AsyncSession(committed) as session:
        rows = (await session.execute(select(found.c.id, found.c.place))).all()
    assert sorted((n, place) for n, place in rows) == [(1, 3), (2, 2), (4, 1)]


def test_attach_gives_two_named_typed_columns() -> None:
    """Договор заготовки: `attach` отдаёт запрос и две колонки — `finished_at` со временем с
    часовым поясом и `fact` целым; в а обе — NULL этого типа. Тот же договор держит Ч3.9б."""
    query, finished_at, fact = attach(select(Audit.id))
    assert (finished_at.name, fact.name) == ("finished_at", "fact")
    assert isinstance(finished_at.type, DateTime)
    assert finished_at.type.timezone is True
    assert isinstance(fact.type, Integer)
    assert len(query.selected_columns) == 1
