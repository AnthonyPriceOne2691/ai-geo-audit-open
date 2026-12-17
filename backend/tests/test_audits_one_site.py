"""Один сайт — один аудит в работе (Ч3.4; A1885): захват и звонок. Три аудита: № 1 и № 2 одного
сайта на разных языках, № 3 — другого сайта; слотов три. Ниже — звонок прохода сторожа (A1834,
A1835): ждущий, которому пора, не стоит без звонка, а лишних звонков нет."""

from __future__ import annotations

import asyncio

import pytest
import watchtools
from test_audits_claim import N, audit, job, parallel, take
from watchtools import GONE, World, age, execute, hanging, put_copy, row, rows, seed

from ai_geo_audit.audits.claim import NO_WAITING, NOT_YET
from ai_geo_audit.queue.ring import ring
from ai_geo_audit.worker.jobs import _waiting

world = watchtools.world
on_stand = watchtools.on_stand
BY_LANGUAGE = "SELECT id FROM audits WHERE domain = $1 AND language = $2"


async def number(name: str, language: str = "uk") -> int:
    found: int = await watchtools.value(BY_LANGUAGE, f"{name}.example.org", language)
    return found


async def status(of: int) -> str:
    found: str = await watchtools.value("SELECT status FROM audits WHERE id = $1", of)
    return found


async def put(of: int, to: str) -> None:
    """Статус записью — другой стороной: воркером, человеком."""
    await execute("UPDATE audits SET status = $2 WHERE id = $1", of, to)


@pytest.fixture
async def three(world: World) -> tuple[int, int, int]:
    """Ждут № 1 и № 2 сайта x и № 3 сайта y; слотов три; живая копия есть."""
    put_copy(world.client, "w1")
    await seed(
        audit("x", minute=0),
        audit("x", minute=1, language="de"),
        audit("y", minute=2),
    )
    await parallel(world.engine, 3)
    return await number("x"), await number("x", "de"), await number("y")


async def test_a1885_the_second_of_a_site_waits_and_another_site_goes(
    world: World, three: tuple[int, int, int]
) -> None:
    """A1885: три захвата подряд — № 1 и № 3, третий — без записи, слова — пока не пора; звонить
    некому."""
    first, second, third = three
    took = [await take(world.engine, job(n)) for n in (1, 2, 3)]
    assert [claimed.number for claimed in took] == [first, third, None]
    assert (took[2].words, took[2].running, took[2].limit) == (NOT_YET, 2, 3)
    assert await status(second) == "queued"
    assert not await _waiting(world.engine)
    await world.turn()
    assert world.rings() == 0


@pytest.mark.parametrize("end", ["done", "cancelled", "failed", "paused", "review"])
async def test_a1885_the_site_is_free_when_the_first_ends(
    world: World, three: tuple[int, int, int], end: str
) -> None:
    """A1885: № 1 готов, отменён, остановлен сбоем, на паузе, ждёт подтверждения — ждущему пора:
    один звонок, следующий захват берёт № 2."""
    first, second, _ = three
    for n in (1, 2):
        await take(world.engine, job(n))
    await put(first, end)
    assert await _waiting(world.engine)
    await world.turn(2)
    assert world.rings() == 1
    assert (await take(world.engine, job(3))).number == second


async def test_a1885_the_first_resumed_waits_for_the_second(
    world: World, three: tuple[int, int, int]
) -> None:
    """A1885: № 1 снят с паузы, когда № 2 в работе, — ждёт № 2; кончился — берётся."""
    first, second, third = three
    await put(first, "paused")
    assert (await take(world.engine, job(1))).number == second
    await put(first, "queued")
    assert (await take(world.engine, job(2))).number == third
    waits = await take(world.engine, job(3))
    assert (waits.number, waits.words) == (None, NOT_YET)
    await put(second, "done")
    assert (await take(world.engine, job(3))).number == first


async def test_a1885_the_returned_first_goes_before_the_second(
    world: World, three: tuple[int, int, int]
) -> None:
    """A1885: № 1 вернул сторож — звонок, и первым берётся № 1."""
    first, second, _ = three
    await take(world.engine, job(1))
    await age(GONE, "x")
    await world.turn()
    assert (await status(first), world.rings()) == ("queued", 1)
    assert (await take(world.engine, job(2))).number == first
    assert await status(second) == "queued"


async def test_a1885_the_pause_after_a_stage_failure_keeps_the_site(
    world: World, three: tuple[int, int, int]
) -> None:
    """A1885: № 1 ждёт срока после сбоя этапа — № 2 не берётся и до срока; в срок берётся № 1."""
    first, _, third = three
    await execute(
        "UPDATE audits SET resume_at = now() + interval '1 minute', started_at = now(),"
        " returns = 1 WHERE id = $1",
        first,
    )
    took = [(await take(world.engine, job(n))).number for n in (1, 2)]
    assert took == [third, None]
    await execute("UPDATE audits SET resume_at = now() WHERE id = $1", first)
    claimed = await take(world.engine, job(2))
    assert claimed.number == first
    left = await watchtools.value("SELECT resume_at FROM audits WHERE id = $1", first)
    assert left is None


async def test_a1885_two_claims_at_once_take_one(world: World, three: tuple[int, int, int]) -> None:
    """A1885: два захвата разом, ждут только № 1 и № 2, — взят один № 1."""
    first, second, third = three
    await put(third, "done")
    took = await asyncio.gather(take(world.engine, job(1)), take(world.engine, job(2)))
    assert sorted(str(claimed.number) for claimed in took) == sorted([str(first), "None"])
    assert await status(second) == "queued"


async def test_a1885_the_end_of_another_job_rings_nobody(
    world: World, three: tuple[int, int, int]
) -> None:
    """A1885: № 1 в работе, ждёт один № 2, кончилась чужая задача — звонить некому."""
    _, _, third = three
    for n in (1, 2):
        await take(world.engine, job(n))
    await put(third, "done")
    assert not await _waiting(world.engine)


async def test_a1885_two_hold_the_site_at_once(world: World, three: tuple[int, int, int]) -> None:
    """A1885: № 1 после сбоя этапа на паузе, взят № 2, № 1 снят с паузы до своего срока, ждёт ещё
    № 4 того же сайта: не берётся никто; кончился № 2 — № 4 ждёт срока № 1, в срок берётся № 1."""
    first, second, third = three
    await put(third, "done")
    await put(first, "paused")
    await execute("UPDATE audits SET resume_at = now() + interval '1 hour' WHERE id = $1", first)
    assert (await take(world.engine, job(1))).number == second
    await put(first, "queued")
    await watchtools.insert_committed(audit("x", minute=3, language="fr"))
    both = await take(world.engine, job(2))
    await put(second, "done")
    later = await take(world.engine, job(2))
    await execute("UPDATE audits SET resume_at = now() WHERE id = $1", first)
    due = await take(world.engine, job(2))
    assert [claimed.number for claimed in (both, later, due)] == [None, None, first]
    assert both.words == later.words == NOT_YET


async def test_an_empty_queue_still_says_so(world: World) -> None:
    """Ждущих нет вовсе — прежние слова, а не «пока не пора»."""
    await seed(audit("x", status="paused"))
    assert (await take(world.engine, job(1))).words == NO_WAITING
    assert len(await rows()) == 1


async def test_a1834_the_pass_rings_for_the_one_left_waiting(world: World) -> None:
    """A1834: захват сорван паузой первого, второй ждёт, звонков в очереди нет: проход — один
    звонок; захват по нему берёт второго."""
    put_copy(world.client, "w1")
    await seed(audit("a", status="paused"), audit("b", minute=1))
    await world.turn()
    assert world.rings() == 1
    claimed = await take(world.engine, job(1))
    assert claimed.number == (await row("b"))["id"]


async def test_a1835_no_ring_without_a_reason(world: World) -> None:
    """A1835: ждущих нет; слотов нет; единственный ждущий ещё в паузе после сбоя; единственный
    ждущий стоит за своим сайтом — звонка нет."""
    put_copy(world.client, "w1")
    rings = {}

    async def passed(what: str) -> None:
        await world.turn()
        rings[what] = world.rings()

    await seed(hanging("a"))
    await passed("ждущих нет")
    await watchtools.insert_committed(audit("a", language="de"))
    await passed("ждёт своего сайта")
    await execute("UPDATE audits SET domain = 'c.example.org' WHERE language = 'de'")
    await execute("UPDATE audits SET resume_at = now() + interval '1 minute'")
    await passed("в паузе после сбоя")
    await execute("UPDATE audits SET resume_at = NULL")
    busy = [hanging(f"s{n}", job_id=job(10 + n)) for n in range(N - 1)]
    await watchtools.insert_committed(*busy)
    await passed("слотов нет")
    assert rings == {
        "ждущих нет": 0,
        "ждёт своего сайта": 0,
        "в паузе после сбоя": 0,
        "слотов нет": 0,
    }


async def test_a1835_a_ring_already_there_is_enough(world: World) -> None:
    """A1835: звонок уже лежит — второго нет."""
    put_copy(world.client, "w1")
    await seed(audit("a"))
    ring(world.client)
    await world.turn()
    assert world.rings() == 1


async def test_a1835_five_passes_without_copies_leave_one_ring(world: World) -> None:
    """A1835: живых копий нет пять проходов подряд — в очереди не больше одного."""
    await seed(audit("a"))
    await world.turn(5)
    assert world.rings() == 1
