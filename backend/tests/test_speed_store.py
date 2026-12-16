"""Запись замеров скорости (A1063–A1067 и чтение A1068): `write_speed`, `close_speed`, `speed_plan`
и `speed_rows` в транзакции вызывающего, на настоящих фиксациях. Значения замеров — из подделки
PageSpeed Ч4.8а; гонки — на двух соединениях, ожидание видно в `pg_locks`."""

from __future__ import annotations

import asyncio
import gzip
import json
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any

import dbtools
import pytest
from psi_fakes import LAB_L, PAGE, PAGE_L, SITE_L, K, failed, psi_set, read_l
from speed_sample import execute, fetch, rows, started, steps
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.models import KeySource
from ai_geo_audit.audits.steps import Claim, claim_step, next_attempt
from ai_geo_audit.speed.psi_parse import Crux, Kind, Metric, SpeedRead
from ai_geo_audit.speed.store import (
    PsiKey,
    SpeedRow,
    close_speed,
    speed_plan,
    speed_rows,
    write_speed,
)

#: Ключ записи (A1062): источник «настройки», отпечаток — 12 знаков.
KEY = PsiKey(K, KeySource.SETTINGS, "0123456789ab")
COPY = gzip.compress(json.dumps({"снимок": "снимок снят"}).encode(), mtime=0)
#: Итоги замера подготовки: «измерена» с копией, сбой сети, чужой документ, форма, отказ ключа.
MEASURED = read_l(copy=COPY, seconds=1.5)
NETWORK = failed(Kind.NETWORK, "соединение оборвано", retry=True)
DOCUMENT = failed(
    Kind.LIGHTHOUSE, "Lighthouse не открыл страницу: ERRORED_DOCUMENT_REQUEST", retry=False
)
FORM = failed(Kind.FORM, "ответ PageSpeed не той формы: корень; пришло: —", retry=False)
BAD_KEY = failed(Kind.KEY, "ключ PageSpeed не принят Google", retry=False, stop=True)
#: Номера строк и шагов расходятся с порядковыми (L250): результат шага несёт номер строки.
APART = "SELECT setval(pg_get_serial_sequence('audit_speed', 'id'), 70, false)"


async def in_one(engine: AsyncEngine, work: Callable[[AsyncSession], Awaitable[Any]]) -> Any:
    """Работа в своей сессии и её фиксация."""
    async with AsyncSession(engine, expire_on_commit=False) as session, session.begin():
        return await work(session)


async def closed(engine: AsyncEngine, claim: Claim, read: SpeedRead, *, last: bool) -> Any:
    """Закрытие попытки страницы «/» своей фиксацией."""
    return await in_one(
        engine,
        lambda s: close_speed(s, claim.number, 10, "/", read, last=last, key=KEY),
    )


async def claimed(engine: AsyncEngine) -> Claim:
    return await in_one(engine, lambda s: claim_step(s, 10, "speed", "mobile:/"))


async def again(engine: AsyncEngine) -> Claim:
    return await in_one(engine, lambda s: next_attempt(s, 10, "speed", "mobile:/", max_attempts=3))


async def test_a1063_row_keeps_the_read_and_the_second_write_changes_nothing(
    committed: AsyncEngine,
) -> None:
    """A1063: строка — все поля замера, источник и отпечаток ключа, те же байты копии и время базы;
    ключа нет ни в одной колонке. Второй замер того же пути — «уже есть» с исходом прежней строки:
    она не меняется."""
    await started()
    await execute(APART)
    async with AsyncSession(committed, expire_on_commit=False) as session, session.begin():
        first = await write_speed(session, 10, "/", MEASURED, key=KEY)
        now = (await session.execute(text("SELECT now()"))).scalar_one()
    ((raw, made, copy),) = await fetch(
        "SELECT to_jsonb(s) - 'copy' - 'created_at', created_at, copy FROM audit_speed s"
    )
    second = await in_one(committed, lambda s: write_speed(s, 10, "/", NETWORK, key=KEY))
    row = json.loads(raw)
    crux = {"category": "AVERAGE", "url": PAGE}
    assert (first, second) == ((70, "measured", True), (70, "measured", False))
    assert (made, copy, K in raw) == (now, COPY, False)
    assert row["lab"]["lcp"] == {"value": 2400, "note": ""}
    assert {name: row["page"][name] for name in crux} == crux
    assert {
        name: value for name, value in row.items() if name not in {"lab", "page", "origin"}
    } == {
        "id": 70,
        "audit_id": 10,
        "path": "/",
        "strategy": "mobile",
        "outcome": "measured",
        "reason": None,
        "kind": None,
        "final_url": PAGE,
        "origin_fallback": False,
        "version": "12.6.0",
        "analyzed_at": "2026-12-11T10:00:00.000Z",
        "seconds": 1.5,
        "key_source": "settings",
        "key_fingerprint": "0123456789ab",
    }
    assert await rows(10) == [("/", "mobile", "measured", None, None, "settings")]


@pytest.mark.parametrize("commits", [True, False], ids=["commit", "rollback"])
async def test_a1063_race_leaves_one_row(committed: AsyncEngine, commits: bool) -> None:
    """A1063: две сессии пишут один путь: вторая ждёт первую. Первая зафиксирована — «уже есть» без
    ошибки; откатана — строку пишет вторая. Строка одна."""
    await started()
    async with AsyncSession(committed) as first, AsyncSession(committed) as second:
        await write_speed(first, 10, "/y", MEASURED, key=KEY)
        waiting = asyncio.create_task(write_speed(second, 10, "/y", NETWORK, key=KEY))
        waiters = await dbtools.row_waiters()
        await (first.commit() if commits else first.rollback())
        stored = await asyncio.wait_for(waiting, timeout=15)
        await second.commit()
    assert (waiters, stored.written) == (1, not commits)
    assert [row[2] for row in await rows(10)] == ["measured" if commits else "failed"]


UNFIT: dict[str, tuple[object, object, SpeedRead, str]] = {
    "audit": ("10", "/", MEASURED, "номер аудита — целое"),
    "path-empty": (10, "", MEASURED, "путь замера"),
    "path-long": (10, "/" + "a" * 2040, MEASURED, "путь замера"),
    "path-nul": (10, "/\x00", MEASURED, "путь замера"),
    "path-none": (10, None, MEASURED, "путь замера"),
    "strategy": (10, "/", replace(MEASURED, strategy="tablet"), "стратегия замера"),
    "reason-empty": (10, "/", replace(NETWORK, reason=""), "причина замера"),
    "reason-long": (10, "/", replace(NETWORK, reason="я" * 1001), "причина замера"),
    "reason-nul": (10, "/", replace(NETWORK, reason="a\x00"), "тексты замера"),
    "final-url": (10, "/", replace(MEASURED, final_url="a\ud800"), "тексты замера"),
    "version": (10, "/", replace(MEASURED, version="\x00"), "тексты замера"),
    "analyzed": (10, "/", replace(MEASURED, analyzed_at="\x00"), "тексты замера"),
    "note": (
        10,
        "/",
        replace(MEASURED, lab=replace(LAB_L, lcp=Metric(None, "\x00"))),
        "тексты замера",
    ),
    "crux-url": (10, "/", replace(MEASURED, page=replace(PAGE_L, url="\x00")), "тексты замера"),
    "site": (10, "/", replace(MEASURED, origin=replace(SITE_L, category="\x00")), "тексты замера"),
}


@pytest.mark.parametrize(
    ("audit_id", "path", "read", "words"), list(UNFIT.values()), ids=list(UNFIT)
)
async def test_a1063_unfit_input_is_refused_before_the_base(
    session: AsyncSession, audit_id: object, path: Any, read: SpeedRead, words: str
) -> None:
    """A1063: вход, который база не примет, — отказ словами до запроса: транзакция вызывающего
    жива."""
    with pytest.raises(AuditRefusedError, match=words):
        await write_speed(session, audit_id, path, read, key=KEY)
    assert (await session.execute(text("SELECT 1"))).scalar_one() == 1


async def test_a1064_measured_closes_the_step_with_the_row(committed: AsyncEngine) -> None:
    """A1064: «измерена» — строка и шаг «сделан» с её номером и исходом; повторное взятие — тот же
    результат: мерить нечего."""
    await started()
    await execute(APART)
    claim = await claimed(committed)
    done = await closed(committed, claim, MEASURED, last=False)
    second = await claimed(committed)
    assert (done.status, done.written) == ("done", True)
    assert (second.state, second.result) == ("done", {"speed": 70, "outcome": "measured"})
    assert len(await rows(10)) == 1


async def test_a1065_retry_writes_no_row_until_the_last_attempt(committed: AsyncEngine) -> None:
    """A1065: сбой сети не на последней попытке — «не удался (повтор поможет)» без строки; попытка
    2 — строка «измерена» и «сделан»."""
    await started()
    await closed(committed, await claimed(committed), NETWORK, last=False)
    assert (await rows(10), await steps(10)) == (
        [],
        [("mobile:/", 1, "failed", "соединение оборвано")],
    )
    await closed(committed, await again(committed), MEASURED, last=False)
    assert [row[2] for row in await rows(10)] == ["measured"]
    assert [step[1:3] for step in await steps(10)] == [(1, "failed"), (2, "done")]


@pytest.mark.parametrize("read", [NETWORK, BAD_KEY], ids=["network", "key"])
async def test_a1066_last_attempt_writes_the_failure(
    committed: AsyncEngine, read: SpeedRead
) -> None:
    """A1065, A1066: сбой, которому повтор помог бы, и отказ ключа на последней попытке — строка
    «не измерена» с видом и причиной, шаг «сделан»."""
    await started()
    await closed(committed, await claimed(committed), read, last=True)
    assert await rows(10) == [("/", "mobile", "failed", read.kind, read.reason, "settings")]
    assert await steps(10) == [("mobile:/", 1, "done", "")]


@pytest.mark.parametrize("read", [DOCUMENT, FORM], ids=["document", "form"])
async def test_a1066_final_failures_write_the_row_at_once(
    committed: AsyncEngine, read: SpeedRead
) -> None:
    """A1066: страница с кодом ошибки и ответ не той формы на первой попытке — строка сразу, шаг
    «сделан»: повтор дал бы то же."""
    await started()
    await closed(committed, await claimed(committed), read, last=False)
    assert await rows(10) == [("/", "mobile", "failed", read.kind, read.reason, "settings")]
    assert (await again(committed)).state == "done"


async def test_a1066_a_stop_waits_for_the_next_run(committed: AsyncEngine) -> None:
    """A1066: отказ ключа не на последней попытке — «не удался (повтор поможет)», строки нет: замер
    ждёт правки ключа."""
    await started()
    await closed(committed, await claimed(committed), BAD_KEY, last=False)
    assert await rows(10) == []
    assert await steps(10) == [("mobile:/", 1, "failed", "ключ PageSpeed не принят Google")]


async def test_row_without_a_request_has_no_key(committed: AsyncEngine) -> None:
    """Строка без запроса: источника и отпечатка ключа нет."""
    await started()
    read = failed(Kind.DEADLINE, "не измерялась", retry=False)
    await in_one(committed, lambda s: write_speed(s, 10, "/", read, key=None))
    assert await fetch("SELECT key_source, key_fingerprint, copy, lab FROM audit_speed") == [
        (None, None, None, None)
    ]


async def test_a1067_strategies_are_chosen_once(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1067: первый вызов записывает текущую настройку, смена настройки аудит не меняет; новый
    аудит берёт новую. Аудита нет — отказ словами."""
    await started()
    await started(11, "second.example")
    plan = []
    for chosen, number in (("mobile", 10), ("mobile,desktop", 10), ("mobile,desktop", 11)):
        psi_set(monkeypatch, strategies_text=chosen)
        plan.append(await in_one(committed, lambda s, n=number: speed_plan(s, n)))
    assert plan == [["mobile"], ["mobile"], ["mobile", "desktop"]]
    assert await fetch("SELECT id, speed_strategies FROM audits ORDER BY id") == [
        (10, ["mobile"]),
        (11, ["mobile", "desktop"]),
    ]
    with pytest.raises(AuditRefusedError, match="аудита № 99 нет — перечитайте аудиты"):
        await in_one(committed, lambda s: speed_plan(s, 99))


@pytest.mark.parametrize("commits", [True, False], ids=["commit", "rollback"])
async def test_a1067_race_keeps_the_first_choice(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, commits: bool
) -> None:
    """A1067: две сессии выбирают стратегии при разных настройках: вторая ждёт первую и получает её
    выбор; первая откатана — выбор второй."""
    await started()
    async with AsyncSession(committed) as first, AsyncSession(committed) as second:
        psi_set(monkeypatch, strategies_text="mobile")
        await speed_plan(first, 10)
        psi_set(monkeypatch, strategies_text="desktop")
        waiting = asyncio.create_task(speed_plan(second, 10))
        waiters = await dbtools.row_waiters()
        await (first.commit() if commits else first.rollback())
        got = await asyncio.wait_for(waiting, timeout=15)
        await second.commit()
    expected = ["mobile"] if commits else ["desktop"]
    assert (waiters, got) == (1, expected)
    assert await fetch("SELECT speed_strategies FROM audits") == [(expected,)]


async def test_a1068_rows_by_path_of_this_audit(committed: AsyncEngine) -> None:
    """A1068: значения аудита одной стратегией по порядку путей, только этого аудита; блоки JSONB —
    снова значения разбора. Порядок — побайтный: заглавная раньше строчной. Строк нет — пусто."""
    await started()
    await started(11, "second.example")
    gone = Crux(*[Metric(None, "у CrUX нет данных по странице")] * 4)
    for number, path, read in (
        (10, "/b", NETWORK),
        (10, "/a", replace(MEASURED, page=gone, origin_fallback=True)),
        (10, "/Z", MEASURED),
        (10, "/c", replace(MEASURED, strategy="desktop")),
        (11, "/d", MEASURED),
    ):
        await in_one(
            committed, lambda s, n=number, p=path, r=read: write_speed(s, n, p, r, key=KEY)
        )
    found = await in_one(committed, lambda s: speed_rows(s, 10, "mobile"))
    common = ("12.6.0", "2026-12-11T10:00:00.000Z")
    good = ("measured", None, None, PAGE, LAB_L)
    assert found == [
        SpeedRow("/Z", *good, PAGE_L, SITE_L, False, *common),
        SpeedRow("/a", *good, gone, SITE_L, True, *common),
        SpeedRow("/b", "failed", NETWORK.reason, "network", *[None] * 4, False, None, None),
    ]
    assert await in_one(committed, lambda s: speed_rows(s, 12, "mobile")) == []
    with pytest.raises(AuditRefusedError, match="стратегия замера — mobile или desktop"):
        await in_one(committed, lambda s: speed_rows(s, 10, "tablet"))
