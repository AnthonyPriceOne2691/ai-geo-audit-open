"""Здоровье сайта (Ч4.5; A1725, A1726): ступени замедления по 429, 5xx и срокам; robots.txt старше
суток перечитывается. Паузы обхода стенд `crawl_seed` пишет, а не спит; до зависимостей стенд
падает с причиной «зависимость не в main»."""

from __future__ import annotations

import crawl_seed as seed
import pytest
from robots_fakes import crawl_env

from ai_geo_audit.audits.models import AuditMode
from ai_geo_audit.crawl.pace import pause_for

pytestmark = pytest.mark.usefixtures("committed", "redis_url")

#: Ответы `/p1`…`/p18` по порядку выдачи: три 429, 503, 500 и 504, срок на каждой попытке
#: `/p7`, одиннадцать 200.
REPLIES = [
    *[seed.TOO_MANY] * 3,
    *(seed.Reply(code) for code in (503, 500, 504)),
    seed.LATE,
    *[seed.OK] * 11,
]
#: Ступень после каждого ответа, кроме последнего: главная, `/p1`…`/p6`, три попытки `/p7`,
#: `/p8`…`/p17`. Третий плохой ответ подряд — вверх, десятый хороший подряд — вниз; попытки
#: одной страницы — ответы подряд, как любые (К15 судит ответы, не страницы).
STEPS = [0, 0, 0, 1, 1, 1, 2, 2, 2, 3, *[3] * 9, 2]


def health_site(monkeypatch: pytest.MonkeyPatch) -> seed.Site:
    """Главная ссылается на `/p1`…`/p18`, ответы — `REPLIES`."""
    coded = {f"/p{n}": seed.Page(replies=(reply,)) for n, reply in enumerate(REPLIES, 1)}
    return seed.site(monkeypatch, seed.flat(18) | coded)


async def test_a1725_slowdown_steps_follow_the_site_health(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1725: экономный режим, `CRAWL_MAX_DELAY_SECONDS` — 1. Три 429 подряд поднимают ступень
    до 1, три ответа 5xx подряд (503, 500, 504) — до 2, три срока подряд — до 3: это три попытки
    одной страницы `/p7`, попытки — ответы подряд, как любые; десять 200 подряд опускают до 2.
    Ступень паузы перед каждым следующим запросом — `STEPS`; пауза — вдвое на ступень от паузы
    режима, не выше 1 с. Второй аудит того же сайта убит в миг запроса `/p12` — после первой
    пачки ступень в записи обхода 3, и продолжение начинает паузы со ступени 3."""
    crawl_env(monkeypatch, MAX_DELAY_SECONDS="1")
    first = await seed.queued_audit(limit=30)
    site = health_site(monkeypatch)
    await seed.run_stage(first)
    assert site.asked("/p7") == 3
    assert [step for _mode, _delay, step in site.paces] == STEPS
    assert site.slept == [pause_for(AuditMode.ECONOMY, None, slowdown=step) for step in STEPS]
    assert max(site.slept) == 1.0
    second = await seed.queued_audit(limit=30)
    await seed.kill_at(second, health_site(monkeypatch), "/p12")
    assert (await seed.record(second)).slowdown == 3
    resumed = health_site(monkeypatch)
    await seed.run_stage(second)
    assert resumed.paces[0][2] == 3


@pytest.mark.parametrize(
    ("hours", "reads", "p20"), [(23, 1, 1), (25, 2, 0)], ids=["younger", "older-than-a-day"]
)
async def test_a1726_robots_older_than_a_day_is_read_again(
    monkeypatch: pytest.MonkeyPatch, hours: int, reads: int, p20: int
) -> None:
    """A1726: главная ссылается на 24 страницы, лимит 30; мягкая остановка на третьей странице;
    время чтения robots.txt в записи сдвинуто на `hours` ч; второй robots.txt закрывает `/p20`.
    Моложе суток — продолжение не перечитывает его: `/p20` запрошена и записана. Старше суток —
    перечитан на границе пачки до следующей выдачи: первый запрос продолжения — robots.txt, время
    чтения в записи новое, очередь спрашивает новую запись — `/p20` не выдаётся и строки нет."""
    audit = await seed.queued_audit(limit=30)
    closed = "User-agent: *\nDisallow: /p20\n"
    site = seed.site(monkeypatch, seed.flat(24), robots=(seed.OPEN, closed))
    await seed.run_stage(audit, stop_at=3)
    stopped = len(site.requests)
    await seed.age_robots(audit, hours=hours)
    before = await seed.record(audit)
    await seed.run_stage(audit)
    after = await seed.record(audit)
    assert (site.asked("/robots.txt"), site.asked("/p20")) == (reads, p20)
    assert site.requests[stopped] == ("/robots.txt" if reads == 2 else "/p3")
    assert (after.robots_at > before.robots_at) == (reads == 2)
    assert ("/p20" in {row.path for row in await seed.rows(audit)}) == bool(p20)


async def test_robots_gone_stale_mid_batch_waits_for_the_batch_to_land(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """К16, без номера: пауза — секунда, срок robots.txt на время теста — 4,5 с, главная ссылается
    на 24 страницы. Срок выходит посреди пачки, а перечитан robots.txt на её границе: между его
    запросами — ровно по десять страниц."""
    crawl_env(monkeypatch, ECONOMY_PAUSE_SECONDS="1")
    audit = await seed.queued_audit(limit=30)
    site = seed.site(monkeypatch, seed.flat(24))
    monkeypatch.setattr("ai_geo_audit.worker.crawl.ROBOTS_FRESH_SECONDS", 4.5)
    await seed.run_stage(audit)
    seen = [path for path in site.requests if path not in seed.SERVICE - {"/robots.txt"}]
    assert [n for n, path in enumerate(seen) if path == "/robots.txt"] == [0, 11, 22]
    assert len(site.pages()) == 25
