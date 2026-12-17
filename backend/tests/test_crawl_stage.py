"""Этап «обход» в исполнителе этапов (Ч4.5; A1711): первый в списке стенда, начало — robots.txt,
карты и очередь. Аудит, сайт и задачу строит стенд `crawl_seed` (сайт — подмена транспорта клиента
защиты, без сети): до зависимостей он падает с причиной «зависимость не в main»."""

from __future__ import annotations

import crawl_seed as seed
import pytest

from ai_geo_audit.worker.crawl import STAGE

pytestmark = pytest.mark.usefixtures("committed", "redis_url")

#: robots.txt с запретом `/a`; строку `Sitemap` дописывает стенд.
ROBOTS = "User-agent: *\nDisallow: /a\n"
PAGES = {
    "/": seed.Page(links=("/a",)),
    "/pricing": seed.Page(),
    "/a": seed.Page(),
    "/from-map": seed.Page(),
}


@pytest.mark.parametrize("ignore_robots", [False, True], ids=["robots", "without-robots"])
async def test_a1711_crawl_stage_starts_with_robots_maps_and_the_queue(
    monkeypatch: pytest.MonkeyPatch, ignore_robots: bool
) -> None:
    """A1711: этап «обход» (`crawl`) — первый в списке стенда, за ним — заглушка; аудит из
    очереди с лимитом 6 и приоритетными путями `/pricing`, `/` приходит в него, следом — заглушка. В
    записи обхода robots.txt «прочитан» и отметка «без robots.txt» — как у аудита; карта из строки
    `Sitemap` прочитана до первого запроса страницы, её путь `/from-map` — в записи чтения карт;
    очередь с лимитом 6 выдаёт приоритетные пути по порядку аудита, затем страницу карты, затем
    ссылку главной `/a` — у аудита «без robots.txt» запрет `/a` снят, иначе она не выдаётся."""
    audit = await seed.queued_audit(
        limit=6, priority=("/pricing", "/"), ignore_robots=ignore_robots
    )
    site = seed.site(monkeypatch, PAGES, robots=(ROBOTS,), sitemap=("/from-map",))
    ran = await seed.run_stage(audit)
    assert (STAGE.name, STAGE.title) == ("crawl", "обход")
    assert ran.stages == (STAGE.name, seed.NEXT)
    found = await seed.record(audit)
    assert (found.robots, found.ignore_robots) == ("прочитан", ignore_robots)
    assert (found.sitemap, found.limit, found.end) == (("/from-map",), 6, seed.WHOLE)
    requests = site.requests
    assert requests.index("/robots.txt") < requests.index("/sitemap.xml")
    assert requests.index("/sitemap.xml") < requests.index("/pricing")
    allowed = ["/a"] if ignore_robots else []
    assert site.pages() == ["/pricing", "/", "/from-map", *allowed]
