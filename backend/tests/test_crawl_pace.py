"""Пауза между страницами (A450) при исходе (б) развилки `Crawl-delay`: в срочном режиме — пауза
режима и с `Crawl-delay`, и при замедлении. Режимы — значения аудита Ч3.1 (`AuditMode`).
Пауза экономного режима — из набора условных значений процесса; случаи считаются от неё.

Сверх примеров — без номера: три ступени замедления — восемь пауз: ступень удваивает паузу, а не
умножает её на номер ступени; в экономном режиме ступень удваивает действующую паузу — и
`Crawl-delay` (порча T3 2026-12-04)."""

from __future__ import annotations

import crawl_seed as seed
import params_sample
import pytest
from robots_fakes import ROBOTS, START, Reply, crawl_env, install_site

from ai_geo_audit import config
from ai_geo_audit.audits.models import AuditMode
from ai_geo_audit.crawl.pace import pause_for
from ai_geo_audit.crawl.robots import parse
from ai_geo_audit.crawl.robots_read import read_robots

URGENT, ECONOMY = AuditMode.URGENT, AuditMode.ECONOMY
#: Пауза экономного режима первого набора (автоприменение) и потолок задержки по умолчанию.
PAUSE, CEILING = params_sample.ONE.economy_pause_seconds, 10
#: Режим, `Crawl-delay`, ступеней замедления, пауза.
A450 = {
    "economy": (ECONOMY, None, 0, PAUSE),
    "urgent": (URGENT, None, 0, 0.25),
    "urgent-delay-2": (URGENT, 2, 0, 0.25),
    "economy-delay-below": (ECONOMY, PAUSE / 2, 0, PAUSE),
    "economy-delay-0": (ECONOMY, 0, 0, PAUSE),
    "economy-delay-120": (ECONOMY, 120, 0, CEILING),
    "economy-slow-1": (ECONOMY, None, 1, 2 * PAUSE),
    "economy-slow-2": (ECONOMY, None, 2, 4 * PAUSE),
    "economy-slow-5": (ECONOMY, None, 5, CEILING),
    "urgent-delay-2-slow-1": (URGENT, 2, 1, 0.5),
}


@pytest.mark.parametrize(("mode", "delay", "slowdown", "pause"), A450.values(), ids=A450.keys())
def test_a450_pause_by_mode_delay_and_slowdown(
    mode: AuditMode, delay: float | None, slowdown: int, pause: float
) -> None:
    """A450: пауза режима, `Crawl-delay` больше неё — только в экономном режиме (при (б));
    `Crawl-delay: 0` — пауза режима; потолок 10 с; замедление удваивает действующую паузу — в
    срочном при (б) паузу режима."""
    assert 4 * PAUSE < CEILING < 32 * PAUSE, "условие набора: две ступени ниже потолка, пять — выше"
    assert pause_for(mode, delay, slowdown=slowdown) == pause


@pytest.mark.parametrize("params", [params_sample.ONE, params_sample.TWO], ids=["first", "second"])
def test_a909_economy_pause_comes_from_the_process_set(
    monkeypatch: pytest.MonkeyPatch, params: params_sample.Sample
) -> None:
    """A909: пауза экономного режима — из набора процесса, у каждого набора своя; пауза срочного
    режима — прежняя."""
    assert params_sample.ONE.economy_pause_seconds != params_sample.TWO.economy_pause_seconds
    params_sample.use(monkeypatch, params)
    assert (pause_for(ECONOMY), pause_for(URGENT)) == (params.economy_pause_seconds, 0.25)


def test_a450_parsed_overflow_delay_is_the_ceiling() -> None:
    """A450: `economy` с `Crawl-delay` 10 из разбора 400 девяток (A444) — 10 с."""
    body = b"User-agent: *\nCrawl-delay: " + b"9" * 400
    delay = parse(body, crawler="AIGeoAuditBot", ceiling=10).for_crawler().crawl_delay
    assert (delay, pause_for(ECONOMY, delay)) == (10, 10)


async def test_a450_without_robots_delay_stays_and_urgent_keeps_its_pause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A450: `urgent` с `Crawl-delay: 2` и без robots.txt — при (б) 0,25 с: `Crawl-delay` без
    robots.txt остаётся (по вопросу 2) и действует в экономном режиме."""
    crawl_env(monkeypatch, ROBOTS_RETRY_SECONDS="0.1")
    install_site(monkeypatch).serve(ROBOTS, Reply(200, b"User-agent: *\nCrawl-delay: 2\n"))
    record = await read_robots(START, ignore_robots=True)
    delay = record.crawl_delay()
    assert PAUSE < 2, "условие набора"
    assert (delay, pause_for(URGENT, delay), pause_for(ECONOMY, delay)) == (2, 0.25, 2)


def test_three_slowdown_steps_double_three_times(monkeypatch: pytest.MonkeyPatch) -> None:
    """Без номера: `economy`, три ступени замедления — восемь пауз, а не три; потолок задержки
    поднят проверенной копией настроек обхода — её края судит валидация, а не подмена поля, —
    чтобы его не достать ни при одном наборе."""
    raised = config.crawl.model_dump() | {"max_delay_seconds": 60}
    monkeypatch.setattr(config, "crawl", config.CrawlSettings.model_validate(raised))
    assert pause_for(ECONOMY, slowdown=3) == 8 * PAUSE


def test_slowdown_doubles_the_crawl_delay_in_economy() -> None:
    """Без номера: в экономном режиме ступень замедления удваивает действующую паузу — max(режим,
    `Crawl-delay`) ([М]9): `Crawl-delay: 2`, одна ступень — 4 с, а не 2."""
    assert PAUSE < 2, "условие набора"
    assert pause_for(ECONOMY, 2, slowdown=1) == 4


def test_unset_economy_pause_is_refused_by_name_and_the_urgent_mode_needs_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без номера: пауза экономного режима не задана — `pause_for` в экономном режиме —
    `NotSetError` с именем ключа; срочный режим её не читает."""
    params_sample.unset(monkeypatch, params_sample.PAUSE)
    with pytest.raises(config.NotSetError) as refused:
        pause_for(ECONOMY)
    assert "CRAWL_ECONOMY_PAUSE_SECONDS" in str(refused.value)
    assert pause_for(URGENT) == 0.25


@pytest.mark.usefixtures("committed", "redis_url")
@pytest.mark.parametrize("mode", [ECONOMY, URGENT], ids=["economy", "urgent"])
async def test_a1717_pause_between_pages_follows_mode_delay_and_slowdown(
    monkeypatch: pytest.MonkeyPatch, mode: AuditMode
) -> None:
    """A1717: аудит в режиме `mode`, robots.txt с `Crawl-delay: 2`, главная ссылается на шесть
    страниц, `/p1`…`/p3` отвечают 429. Пауза после каждой страницы, кроме последней, —
    `pause_for` с режимом аудита, `Crawl-delay` и действующей ступенью замедления: ступень 0 до
    третьего 429 подряд, дальше 1; отсыпано ровно то, что дал `pause_for`; клиент страниц —
    один на обход аудита."""
    audit = await seed.queued_audit(limit=10, mode=mode.value)
    many = {f"/p{n}": seed.Page(replies=(seed.TOO_MANY,)) for n in (1, 2, 3)}
    robots = "User-agent: *\nCrawl-delay: 2\n"
    site = seed.site(monkeypatch, seed.flat(6) | many, robots=(robots,))
    await seed.run_stage(audit)
    steps = [0, 0, 0, 1, 1, 1]
    assert site.paces == [(mode.value, 2.0, step) for step in steps]
    assert site.slept == [pause_for(mode, 2.0, slowdown=step) for step in steps]
    assert site.clients == 1
