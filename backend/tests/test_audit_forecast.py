"""Прогноз срока (Ч3.7): длительность по режиму и пределу страниц, дата готовности по модели слотов
очереди, дата до запуска, снимок очереди из базы — в порядке захвата.

Ожидания прогноза — от наборов `params_sample` (ONE, TWO): пара режима, целые секунды вверх.
Литералы дат — примеры спеки на наборе ONE (A1736–A1745), момент чтения 12:00:00Z, предел 389.
Модуль прогноза берётся в момент теста: до кода тест краснеет словами, а не сбором файла.
"""

from __future__ import annotations

import importlib
from datetime import UTC, datetime, timedelta
from types import ModuleType
from typing import Any

import dbtools
import params_sample
import pytest
from api_probes import use_database
from params_sample import ONE, TWO
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import T0, audit, job, parallel, take
from test_audits_models import BASE, seed

from ai_geo_audit import config
from ai_geo_audit.audits.models import AuditMode, AuditStatus

URGENT, ECONOMY = AuditMode.URGENT, AuditMode.ECONOMY
QUEUED, RUNNING, PAUSED = AuditStatus.QUEUED, AuditStatus.RUNNING, AuditStatus.PAUSED
#: Предел примеров спеки — вариант набора ONE и его умолчание.
SPEC_PAGES = 389
WIDE = 911
#: Поля пары режима в наборе — те же имена, что у полей `AuditSettings`.
PAIR = {
    URGENT: ("forecast_urgent_base_seconds", "forecast_urgent_page_ms"),
    ECONOMY: ("forecast_economy_base_seconds", "forecast_economy_page_ms"),
}
KEY = {
    "forecast_urgent_base_seconds": "AUDIT_FORECAST_URGENT_BASE_SECONDS",
    "forecast_urgent_page_ms": "AUDIT_FORECAST_URGENT_PAGE_MS",
    "forecast_economy_base_seconds": "AUDIT_FORECAST_ECONOMY_BASE_SECONDS",
    "forecast_economy_page_ms": "AUDIT_FORECAST_ECONOMY_PAGE_MS",
}


def fc() -> ModuleType:
    """Модуль прогноза в момент вызова; нет — тест краснеет словами."""
    try:
        return importlib.import_module("ai_geo_audit.audits.forecast")
    except ModuleNotFoundError:
        pytest.fail("модуля прогноза `ai_geo_audit.audits.forecast` нет")


def expect(sample: params_sample.Sample, mode: AuditMode, pages: int) -> int:
    """Прогноз по набору: постоянная часть плюс доля на страницу × страницы, секунды вверх —
    целочисленно, без дробей."""
    base, page = (getattr(sample, name) for name in PAIR[mode])
    return -(-(base * 1000 + page * pages) // 1000)


def at(clock: str) -> datetime:
    """Время дня примера спеки, `ЧЧ:ММ:СС`, 15.12 по UTC."""
    hours, minutes, seconds = map(int, clock.split(":"))
    return datetime(2026, 12, 15, hours, minutes, seconds, tzinfo=UTC)


READ = at("12:00:00")


def line(number: int, status: AuditStatus, mode: AuditMode = URGENT, **extra: Any) -> Any:
    """Строка снимка: предел — 389, факт, с, — 0, новый, записи прогноза нет, если не сказано
    иное."""
    fields = {"page_limit": SPEC_PAGES, "fact": 0, "continued": False, "stored": None} | extra
    fields["fact"] = timedelta(seconds=fields["fact"])
    return fc().Line(id=number, status=status, mode=mode, **fields)


def a1738() -> list[Any]:
    """Очередь A1738: R1 срочный «в работе» с фактом 60, R2 экономный «в работе»; ждут — в порядке
    захвата — Q3 экономный продолженный с фактом 50, Q1 срочный, Q2 экономный."""
    return [
        line(1, RUNNING, URGENT, fact=60),
        line(2, RUNNING, ECONOMY),
        line(5, QUEUED, ECONOMY, continued=True, fact=50),
        line(3, QUEUED, URGENT),
        line(4, QUEUED, ECONOMY),
    ]


@pytest.mark.parametrize("pages", [SPEC_PAGES, WIDE])
@pytest.mark.parametrize("sample", [ONE, TWO], ids=["one", "two"])
def test_a1733_seconds_take_the_pair_of_the_mode(
    monkeypatch: pytest.MonkeyPatch, sample: params_sample.Sample, pages: int
) -> None:
    """A1733: ONE и TWO, срочный и экономный, 389 и 911 страниц — ответ по формуле своей пары."""
    params_sample.use(monkeypatch, sample)
    got = {mode: fc().seconds(mode, pages) for mode in (URGENT, ECONOMY)}
    assert got == {mode: expect(sample, mode, pages) for mode in (URGENT, ECONOMY)}


def test_a1733_the_spec_numbers_and_swapped_pairs(monkeypatch: pytest.MonkeyPatch) -> None:
    """A1733: на ONE и 389 страницах — 103 и 144 с (примеры спеки); пары режимов переставлены в
    окружении — ответы меняются местами: каждый режим читает свою пару, не чужую."""
    assert SPEC_PAGES in ONE.page_limits
    spec = (fc().seconds(URGENT, SPEC_PAGES), fc().seconds(ECONOMY, SPEC_PAGES))
    urgent, economy = (tuple(KEY[name] for name in PAIR[mode]) for mode in (URGENT, ECONOMY))
    env = ONE.env()
    for mine, other in zip(urgent + economy, economy + urgent, strict=True):
        monkeypatch.setenv(mine, env[other])
    monkeypatch.setattr(config, "audit", config.AuditSettings())
    swapped = (fc().seconds(URGENT, SPEC_PAGES), fc().seconds(ECONOMY, SPEC_PAGES))
    assert (spec, swapped) == ((103, 144), (144, 103))


@pytest.mark.parametrize("sample", [ONE, TWO], ids=["one", "two"])
def test_a1734_forecast_is_the_upper_bound_by_the_page_limit_for_any_status(
    monkeypatch: pytest.MonkeyPatch, sample: params_sample.Sample
) -> None:
    """A1734: прогноз аудита — записанный, если запись есть; без записи — по режиму и пределу
    аудита по нынешним ключам; от статуса не зависит — у строки любого статуса тот же ответ."""
    params_sample.use(monkeypatch, sample)
    for mode in (URGENT, ECONOMY):
        for pages in (SPEC_PAGES, WIDE):
            assert fc().of_audit(mode, pages, None) == expect(sample, mode, pages)
            assert fc().of_audit(mode, pages, 500) == 500
    lines = [line(n, status, ECONOMY) for n, status in enumerate(AuditStatus, 1)]
    assert {fc().forecast_of(item) for item in lines} == {expect(sample, ECONOMY, SPEC_PAGES)}


def test_a1735_forecast_rounds_up_to_a_whole_second() -> None:
    """A1735: срочный ONE — 389 страниц дают дробное произведение доли (5,057 с): вверх до
    секунды; 1000 страниц — ровное (13 с): не растёт."""
    base, page = ONE.forecast_urgent_base_seconds, ONE.forecast_urgent_page_ms
    assert (page * SPEC_PAGES % 1000, page * 1000 % 1000) == (57, 0)
    assert fc().seconds(URGENT, SPEC_PAGES) == base + page * SPEC_PAGES // 1000 + 1
    assert fc().seconds(URGENT, 1000) == base + page


def test_a1736_running_ready_at_is_read_plus_forecast_minus_fact_and_may_pass() -> None:
    """A1736: N=2; R1 срочный «в работе» с фактом 60 — 12:00:43Z; с фактом 200 — 11:58:23Z,
    раньше момента чтения."""
    assert fc().ready(READ, 2, [line(1, RUNNING, fact=60)]) == {1: at("12:00:43")}
    assert fc().ready(READ, 2, [line(1, RUNNING, fact=200)]) == {1: at("11:58:23")}


def test_a1736_running_ready_at_does_not_jump_between_two_reads() -> None:
    """A1736, край: R1 начат с долей секунды — 11:58:59,3Z, готов в 12:00:42,3Z. Два чтения одной
    секунды, 12:00:00,2Z и 12:00:00,95Z, с фактом к своему моменту дают одну дату — 12:00:42Z, и
    ждущий за ним при N=1 — одну: факт не округлён до даты."""
    start = at("11:58:59") + timedelta(seconds=0.3)
    dates = []
    for shift in (0.2, 0.95):
        read = READ + timedelta(seconds=shift)
        lines = [line(1, RUNNING, fact=(read - start).total_seconds()), line(2, QUEUED)]
        dates.append(fc().ready(read, 1, lines))
    assert dates == [{1: at("12:00:42"), 2: at("12:02:25")}] * 2


def test_a1737_queued_with_a_free_slot_is_ready_after_its_own_forecast() -> None:
    """A1737: N=2; R1 «в работе», Q1 экономный новый — слот свободен: Q1 — 12:02:24Z."""
    lines = [line(1, RUNNING, fact=60), line(2, QUEUED, ECONOMY)]
    assert fc().ready(READ, 2, lines) == {1: at("12:00:43"), 2: at("12:02:24")}


def test_a1738_queued_take_the_earliest_freed_slot_one_after_another() -> None:
    """A1738: Q3 (остаток 94) — в слот R1, готов 12:02:17Z; Q1 — в слот Q3, освободившийся раньше
    R2, готов 12:04:00Z; Q2 — в слот R2, готов 12:04:48Z."""
    assert fc().ready(READ, 2, a1738()) == {
        1: at("12:00:43"),
        2: at("12:02:24"),
        5: at("12:02:17"),
        3: at("12:04:00"),
        4: at("12:04:48"),
    }


def test_a1738_a_continued_audit_with_fact_over_forecast_waits_nothing() -> None:
    """A1738, край: продолженный с фактом больше прогноза — остаток ноль, готов в миг, когда
    встал в слот."""
    lines = [line(1, QUEUED, ECONOMY, continued=True, fact=500)]
    assert fc().ready(READ, 2, lines) == {1: READ}


async def test_a1739_queued_go_in_the_order_of_the_claim(committed: AsyncEngine) -> None:
    """A1739: ждут Q2 экономный (создан первым), Q1 срочный, Q3 экономный продолженный (создан
    последним). Снимок отдаёт ждущих в порядке Q3, Q1, Q2 — в том же порядке их берёт захват при
    N=3; продолженный отмечен; момент чтения — `now()` той же транзакции; N — то, что дано."""
    await seed(
        *BASE,
        audit("q2", minute=0),
        audit("q1", urgent=True, minute=1),
        audit("q3", minute=2, started_at=T0),
    )
    async with AsyncSession(committed) as session:
        snap = await fc().snapshot(session, 3)
        now = (await session.execute(select(func.now()))).scalar_one()
    waiting = [(item.id, item.continued) for item in snap.lines if item.status == QUEUED]
    await parallel(committed, 3)
    claimed = [(await take(committed, job(n))).number for n in (1, 2, 3)]
    assert waiting == [(3, True), (2, False), (1, False)]
    assert [number for number, _ in waiting] == claimed
    assert (snap.read_at, snap.parallel) == (now, 3)


async def test_snapshot_needs_no_key_the_api_start_does_not_require(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: в окружении только ключи, которых требует старт api (`use_database`), — N
    прочитано, как у списка, и снимок с датами собран. Ключ, которого api не требует, уронил бы
    список, карточку и форму в бою на первом запросе."""
    await seed(*BASE, audit("q1", minute=0))
    use_database(monkeypatch, dbtools.own_url())
    async with AsyncSession(committed) as session:
        limit = await fc().current_parallel(session)
        dates = await fc().dates(session, limit)
    assert (limit, len(dates), None in dates.values()) == (ONE.parallel_default, 1, False)


def test_a1739_dates_follow_the_given_order() -> None:
    """A1739: даты — по порядку снимка: тот же набор ждущих в другом порядке даёт другие даты."""
    first = fc().ready(READ, 1, [line(1, QUEUED, URGENT), line(2, QUEUED, ECONOMY)])
    second = fc().ready(READ, 1, [line(2, QUEUED, ECONOMY), line(1, QUEUED, URGENT)])
    assert (first[1], first[2]) == (at("12:01:43"), at("12:04:07"))
    assert (second[2], second[1]) == (at("12:02:24"), at("12:04:07"))


def test_a1740_a_late_running_audit_frees_its_slot_at_the_read_moment() -> None:
    """A1740: N=1; R1 срочный с фактом 200 опоздал — 11:58:23Z; Q1 срочный встаёт в 12:00:00Z, не
    в прошлом: готов 12:01:43Z."""
    lines = [line(1, RUNNING, fact=200), line(2, QUEUED)]
    assert fc().ready(READ, 1, lines) == {1: at("11:58:23"), 2: at("12:01:43")}


def test_a1741_queued_wait_until_running_drop_below_n() -> None:
    """A1741: N=1 (снизили), «в работе» двое, как в A1738; Q1 срочный встаёт, когда кончатся оба —
    в 12:02:24Z; готов 12:04:07Z."""
    lines = [*a1738()[:2], line(3, QUEUED)]
    assert fc().ready(READ, 1, lines)[3] == at("12:04:07")


def test_a1742_only_queued_and_running_have_a_date_and_pause_holds_no_slot() -> None:
    """A1742: N=2; R1 «в работе», P1 «на паузе», Q1 срочный — пауза слот не держит: Q1 — 12:01:43Z;
    у паузы и прочих статусов даты нет."""
    others = [s for s in AuditStatus if s not in (QUEUED, RUNNING, PAUSED)]
    lines = [
        line(1, RUNNING, fact=60),
        line(2, PAUSED, ECONOMY),
        line(3, QUEUED),
        *(line(10 + n, status) for n, status in enumerate(others)),
    ]
    dates = fc().ready(READ, 2, lines)
    assert (dates[1], dates[2], dates[3]) == (at("12:00:43"), None, at("12:01:43"))
    assert {dates[10 + n] for n in range(len(others))} == {None}
    assert len(others) == 4


def test_a1745_before_launch_places_a_new_audit_as_the_claim_would() -> None:
    """A1745: очередь A1738. Срочный до запуска встаёт после Q3 и Q1, перед Q2 — в слот R2: готов
    12:04:07Z. Экономный — после Q2: слоты Q1 (12:04:00Z) и Q2 (12:04:48Z), берёт Q1: 12:06:24Z.
    Даты очереди от вопроса не меняются."""
    lines = a1738()
    before = fc().ready(READ, 2, lines)
    urgent = fc().before_launch(READ, 2, lines, URGENT, SPEC_PAGES)
    economy = fc().before_launch(READ, 2, lines, ECONOMY, SPEC_PAGES)
    assert (urgent, economy) == (at("12:04:07"), at("12:06:24"))
    assert fc().ready(READ, 2, lines) == before


def test_a1745_before_launch_with_a_free_slot_is_read_plus_forecast() -> None:
    """A1745, край: очередь пуста — дата до запуска есть момент чтения плюс прогноз режима."""
    assert fc().before_launch(READ, 2, [], ECONOMY, SPEC_PAGES) == at("12:02:24")


def test_a1749_without_n_only_the_running_have_a_date() -> None:
    """A1749: очередь A1738, N негодно — `None`. У идущих даты прежние, у ждущих и до запуска даты
    нет; прогноз есть у всех пяти и у нового."""
    lines = a1738()
    dates = fc().ready(READ, None, lines)
    assert dates == {1: at("12:00:43"), 2: at("12:02:24"), 5: None, 3: None, 4: None}
    assert fc().before_launch(READ, None, lines, URGENT, SPEC_PAGES) is None
    assert [fc().forecast_of(item) for item in lines] == [103, 144, 144, 103, 144]
    assert fc().seconds(URGENT, SPEC_PAGES) == 103


#: Один сайт (Ч3.4, A1885): прогноз каждого — записанный, с; страницы на дату не влияют.
def on_site(number: int, status: AuditStatus, site: str | None, stored: int, **extra: Any) -> Any:
    """Строка снимка с сайтом и записанным прогнозом."""
    return line(number, status, site=site, stored=stored, **extra)


def test_a1885_the_second_of_a_site_starts_after_the_first() -> None:
    """A1885: N = 2, № 1 сайта x в работе, осталось 100 с; ждут № 2 сайта x и № 3 сайта y, каждому
    60 с: № 3 — через 60 с, № 2 — через 160 с."""
    lines = [
        on_site(1, RUNNING, "x", 100),
        on_site(2, QUEUED, "x", 60),
        on_site(3, QUEUED, "y", 60),
    ]
    assert fc().ready(READ, 2, lines) == {1: at("12:01:40"), 2: at("12:02:40"), 3: at("12:01:00")}


def test_a1885_a_site_is_held_by_every_running_audit_even_over_n() -> None:
    """A1885: N уменьшили до 2, идут трое: ждущий сайта x — после конца № 1, ждущий сайта y — в
    первый свободный слот, хотя его сайт освободился раньше."""
    lines = [
        on_site(1, RUNNING, "x", 300),
        on_site(2, RUNNING, "y", 100),
        on_site(3, RUNNING, "z", 200),
        on_site(4, QUEUED, "x", 60),
        on_site(5, QUEUED, "y", 60),
    ]
    found = fc().ready(READ, 2, lines)
    assert (found[4], found[5]) == (at("12:06:00"), at("12:04:20"))


def test_a1885_a_late_running_audit_frees_its_site_at_the_read_moment() -> None:
    """A1885: идущий опоздал — сайт свободен в момент чтения, как и слот."""
    lines = [on_site(1, RUNNING, "x", 60, fact=90), on_site(2, QUEUED, "x", 60)]
    assert fc().ready(READ, 1, lines)[2] == at("12:01:00")


def test_a1885_audits_without_a_site_share_nothing() -> None:
    """A1885: до запуска сайта в модели нет — такие друг друга не ждут."""
    lines = [on_site(1, RUNNING, None, 100), on_site(2, QUEUED, None, 60)]
    assert fc().ready(READ, 2, lines)[2] == at("12:01:00")


async def test_a1885_the_snapshot_carries_the_site(committed: AsyncEngine) -> None:
    """A1885: снимок читает домен аудита."""
    await seed(*BASE, audit("a"))
    async with AsyncSession(committed) as session:
        snap = await fc().snapshot(session, 1)
    assert [found.site for found in snap.lines] == ["a.example.org"]
