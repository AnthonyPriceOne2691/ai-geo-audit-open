"""Цикл обхода (Ч4.5; A1713, A1714, A1727, A1729): выдача очереди, шаг страницы, запрос, строки,
ссылки в очередь; лимит и отказы; цель перенаправления; попытки страницы. Аудит, сайт и задачу
строит стенд `crawl_seed`: до зависимостей он падает с причиной «зависимость не в main»."""

from __future__ import annotations

import crawl_seed as seed
import pytest
from robots_fakes import crawl_env

from ai_geo_audit import config

pytestmark = pytest.mark.usefixtures("committed", "redis_url")

SMALL = {
    "/": seed.Page(links=("/a", "/old")),
    "/a": seed.Page(links=("/",)),
    "/old": seed.Page(replies=(seed.moved("/docs/"),)),
    "/docs/": seed.Page(links=("guide",)),
    "/docs/guide": seed.Page(),
}


async def test_a1713_small_site_is_crawled_whole_and_the_stage_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1713: сайт из пяти страниц, лимит 10. Каждая выданная страница (`/`, `/a`, `/old`,
    `/docs/guide`) — сделанный шаг и строка; `/old` перенаправляет на `/docs/` — строки обеих;
    ссылка `guide` страницы `/docs/` ведёт на `/docs/guide`: `page_links` — от адреса последнего
    запроса, а не на `/guide`; каждый путь запрошен раз; конец — «сайт целиком»; аудит идёт к
    следующему этапу и готов."""
    audit = await seed.queued_audit(limit=10)
    site = seed.site(monkeypatch, SMALL)
    ran = await seed.run_stage(audit)
    issued = ["/", "/a", "/old", "/docs/guide"]
    assert site.pages() == ["/", "/a", "/old", "/docs/", "/docs/guide"]
    assert site.asked("/guide") == 0
    done = [step.path for step in await seed.steps(audit) if step.status == "done"]
    assert sorted(done) == sorted(issued)
    assert sorted(row.path for row in await seed.rows(audit)) == sorted([*issued, "/docs/"])
    found = await seed.record(audit)
    assert (found.end, found.end_kind) == (seed.WHOLE, "whole")
    assert (ran.outcome, ran.stages, ran.status) == ("готов", (seed.STAGE, seed.NEXT), "done")


async def test_a1714_the_limit_ends_the_crawl_and_refusals_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1714: главная ссылается на двадцать страниц, лимит 5; `/p1` отвечает 503, `/p2` — сроком
    на каждой попытке. Выдано ровно пять путей — `/`, `/p1`…`/p4`, отказы в их числе: строки —
    три «прочитана», «ошибка» и «не прочитана»; конец — «лимит 5»; `/p2` — три попытки шага и не
    больше, `/p5` и дальше не запрашиваются: замены отказам сверх лимита нет."""
    audit = await seed.queued_audit(limit=5)
    failing = {"/p1": seed.Page(replies=(seed.BROKEN,)), "/p2": seed.Page(replies=(seed.LATE,))}
    site = seed.site(monkeypatch, seed.flat(20) | failing)
    await seed.run_stage(audit)
    found = await seed.record(audit)
    assert (found.issued, found.end, found.end_kind) == (5, seed.limit_end(5), "limit")
    assert site.pages() == ["/", "/p1", "/p2", "/p2", "/p2", "/p3", "/p4"]
    assert await seed.counts(audit) == {"read": 3, "error": 1, "failed": 1}


TARGETS = {
    "/": seed.Page(replies=(seed.moved("/home/"),)),
    "/home/": seed.Page(menu=("/m1", "/m2"), links=("/x",)),
    "/m1": seed.Page(links=("/r", "/target")),
    "/m2": seed.Page(),
    "/x": seed.Page(),
    "/r": seed.Page(replies=(seed.moved("/target"),)),
    "/target": seed.Page(links=("deep",)),
    "/deep": seed.Page(),
}
#: Запросы страниц сайта `TARGETS` без лимита по порядку.
WHOLE_ORDER = ["/", "/home/", "/m1", "/m2", "/x", "/r", "/target", "/deep"]


async def test_a1727_redirect_target_is_known_to_the_queue_and_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1727: главная перенаправляет на `/home/` — у цели меню `/m1`, `/m2` идёт вторым ярусом,
    как у главной, раньше ссылки `/x`; ссылки цели — с глубиной шага: `/x` раньше `/r`. `/target`
    ждёт в очереди со страницы `/m1`, а `/r` перенаправляет на неё: ждущая цель снята из ожидания
    и второй раз не запрашивается. Лимит 20 — восемь строк, конец «сайт целиком». Второй аудит
    того же сайта с лимитом 6: новые цели `/home/` и `/target` в счёте лимита — строк семь,
    лимит и одна цель последней выданной `/r`; `/deep` не запрашивается; конец — «лимит 6»."""
    first = await seed.queued_audit(limit=20)
    site = seed.site(monkeypatch, TARGETS)
    await seed.run_stage(first)
    assert site.pages() == WHOLE_ORDER
    assert {row.path for row in await seed.rows(first)} == set(TARGETS)
    assert (await seed.record(first)).end == seed.WHOLE
    second = await seed.queued_audit(limit=6)
    again = seed.site(monkeypatch, TARGETS)
    await seed.run_stage(second)
    assert again.pages() == WHOLE_ORDER[:-1]
    assert [row.path for row in await seed.rows(second)] == WHOLE_ORDER[:-1]
    assert (await seed.record(second)).end == seed.limit_end(6)


RETRIES = {
    "/": seed.Page(links=("/slow", "/never", "/after")),
    "/slow": seed.Page(replies=(seed.LATE, seed.LATE, seed.OK)),
    "/never": seed.Page(replies=(seed.LATE,)),
    "/after": seed.Page(),
}


@pytest.mark.parametrize(
    ("attempts", "env", "slow"),
    [(3, {}, "read"), (2, {"PAGE_ATTEMPTS": "2"}, "failed")],
    ids=["default", "two"],
)
async def test_a1729_a_retryable_page_gets_its_attempts_then_its_row(
    monkeypatch: pytest.MonkeyPatch, attempts: int, env: dict[str, str], slow: str
) -> None:
    """A1729: предел попыток страницы — настройка `CRAWL_PAGE_ATTEMPTS` рядом с
    `CRAWL_ROBOTS_ATTEMPTS`, умолчание — три. `/slow` отвечает сроком дважды, затем 200; `/never`
    — сроком всегда. Каждая попытка, кроме последней, — «не удался» с видом `retry`, следующая —
    `next_attempt` после паузы К7: пауза — перед каждым запросом страницы, кроме первого;
    последняя попытка пишет строку по своему исходу: `/slow` при трёх попытках — «прочитана», при
    двух — «не прочитана»; `/never` — «не прочитана»; `/after` — после них: очередь идёт дальше."""
    audit = await seed.queued_audit(limit=10)
    fields = {item.validation_alias: item for item in config.CrawlSettings.model_fields.values()}
    assert "CRAWL_PAGE_ATTEMPTS" in fields, "настройки попыток страницы нет"
    assert fields["CRAWL_PAGE_ATTEMPTS"].default == 3
    crawl_env(monkeypatch, **env)
    site = seed.site(monkeypatch, RETRIES)
    await seed.run_stage(audit)
    asked = ["/", *["/slow"] * attempts, *["/never"] * attempts, "/after"]
    assert site.pages() == asked
    assert len(site.slept) == len(asked) - 1
    tried = await seed.steps(audit)
    failed = [(n, "failed", "retry") for n in range(1, attempts)]
    for path in ("/slow", "/never"):
        found = [(step.attempt, step.status, step.failure) for step in tried if step.path == path]
        assert found == [*failed, (attempts, "done", None)]
    outcomes = {row.path: row.outcome for row in await seed.rows(audit)}
    assert outcomes == {"/": "read", "/slow": slow, "/never": "failed", "/after": "read"}
