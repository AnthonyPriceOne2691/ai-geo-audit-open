"""Цель перенаправления в очереди (Ч4.5, К17): `Frontier.moved` — страница шага перенаправила на
другую страницу сайта, её содержимое уже записано. Цель — в счёт лимита один раз, из ожидания снята
в любом ярусе, второй раз не выдаётся; ссылки цели — с глубиной страницы шага, меню цели главной —
вторым ярусом. Сам обход — A1727 (`test_crawl_loop.py`), здесь — очередь без сети и базы."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from frontier_site import (
    SITE,
    START,
    L,
    Robots,
    a,
    crawl,
    items,
    own,
    section_print,
    through_json,
)
from hang_guard import no_hang, watch_of

from ai_geo_audit.crawl.frontier import Frontier, Item
from ai_geo_audit.crawl.links import PageLinks, page_links


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем: порча цикла очереди падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


def links_of(html: str, path: str) -> PageLinks:
    """Ссылки страницы `path` из её разметки."""
    return page_links(html, SITE + path)


def issue(queue: Frontier) -> Item:
    """Следующий выданный путь: очередь не пуста."""
    item = queue.next()
    assert item is not None, queue.end
    return item


def test_target_of_the_main_page_gives_its_menu_to_the_second_tier() -> None:
    """Главная ушла на `/home/`: меню цели — ярус 2 с глубиной 1, остальные ссылки — ярус 4 с
    глубиной 1, как у самой главной; цель не выдаётся, хотя страница ссылается и на себя."""
    queue = Frontier(START, L, own, Robots())
    first = issue(queue)
    body = f"<nav>{a('/m1')}{a('/m2')}</nav>{a('/x')}{a('/home/')}"
    queue.moved(first.path, "/home/", links_of(body, "/home/"))
    assert crawl(queue, {}) == items(("/m1", 2, 1), ("/m2", 2, 1), ("/x", 4, 1))
    assert queue.snapshot().issued == ("/", "/home/", "/m1", "/m2", "/x")
    assert queue.end == ""


def test_menu_of_a_target_of_another_page_is_plain_links() -> None:
    """Перенаправила не главная: меню цели — обычные ссылки, ярус 4, глубина страницы шага + 1."""
    queue = Frontier(START, L, own, Robots())
    queue.opened(issue(queue).path, links_of(a("/a"), "/"))
    queue.moved(issue(queue).path, "/b", links_of(f"<nav>{a('/m')}</nav>", "/b"))
    assert crawl(queue, {}) == items(("/m", 4, 2))


WAITING = {
    "priority": (["/", "/t", "/last"], [], ""),
    "menu": ([], [], f"<nav>{a('/t')}{a('/last')}</nav>"),
    "sitemap": ([], ["/t", "/last"], ""),
    "links": ([], [], a("/t") + a("/last")),
}


@pytest.mark.parametrize(("priority", "sitemap", "body"), WAITING.values(), ids=WAITING.keys())
def test_waiting_target_leaves_its_tier(priority: list[str], sitemap: list[str], body: str) -> None:
    """Главная ушла на `/t`, а `/t` ждёт приоритетной или из карты либо найдена своим же меню и
    ссылками: второй раз она не встаёт, остаётся `/last`; текст путей — без двойного счёта, в
    снимке цели нет среди ждущих, а раздела, где ждала она одна, — в круге; то же — после JSON."""
    queue = Frontier(START, L, own, Robots(), priority)
    queue.add_sitemap([SITE + path for path in sitemap])
    queue.moved(issue(queue).path, "/t", links_of(body, "/t"))
    state = queue.snapshot()
    assert (state.issued, [row[0] for row in state.waiting]) == (("/", "/t"), ["/last"])
    assert queue.used == len("/") + len("/t") + len("/last")
    assert state.sections == (((section_print("last"), 0),) if sitemap else ())
    again = Frontier.restore(through_json(state), own, Robots())
    assert again.used == queue.used
    for kept in (queue, again):
        assert [item.path for item in crawl(kept, {})] == ["/last"]


def test_waiting_target_found_before_the_redirect_is_not_issued() -> None:
    """Ждущая цель найдена раньше страницей меню, карты и приоритетной — по одной на ярус: каждую
    снимает своё перенаправление, а не пропускает выдача."""
    queue = Frontier(START, L, own, Robots(), ["/", "/p", "/p2"])
    queue.add_sitemap([f"{SITE}/s", f"{SITE}/s2"])
    queue.opened(issue(queue).path, links_of(f"<nav>{a('/m')}{a('/m2')}</nav>{a('/x')}", "/"))
    for target in ("/p2", "/m2", "/s2", "/x"):
        queue.moved(issue(queue).path, target, links_of("", "/"))
    assert (queue.next(), queue.end) == (None, "")
    expected = ("/", "/p", "/p2", "/m", "/m2", "/s", "/s2", "/x")
    assert sorted(queue.snapshot().issued) == sorted(expected)


def test_new_target_takes_a_place_in_the_limit_and_the_last_one_goes_over() -> None:
    """Лимит 3: `/` ушла на новую `/home/` — занято два места; `/a` — третье, она уходит на новую
    `/b`: путей лимит и одна цель, выдачи больше нет."""
    queue = Frontier(START, 3, own, Robots())
    queue.moved(issue(queue).path, "/home/", links_of(a("/a") + a("/c"), "/home/"))
    queue.moved(issue(queue).path, "/b", links_of("", "/"))
    assert (queue.next(), queue.end) == (None, "лимит 3")
    assert queue.snapshot().issued == ("/", "/home/", "/a", "/b")


def test_issued_target_does_not_count_twice() -> None:
    """Цель уже выдана и открыта (`/`), и цель другой страницы записана перенаправлением раньше
    (`/t`): места в лимите и текст путей — один раз."""
    queue = Frontier(START, L, own, Robots())
    queue.opened(issue(queue).path, links_of(a("/a") + a("/b") + a("/c"), "/"))
    for target in ("/", "/t", "/t"):
        queue.moved(issue(queue).path, target, links_of("", "/"))
    state = queue.snapshot()
    assert state.issued == ("/", "/a", "/b", "/t", "/c")
    assert queue.used == sum(map(len, state.issued))


def test_target_in_flight_after_restore_is_not_issued_again() -> None:
    """Обрыв оставил выданными без `opened` `/a` и `/b`; `/a` ушла на `/b` — содержимое `/b`
    записано: второй раз она не выдаётся."""
    queue = Frontier(START, L, own, Robots())
    queue.opened(issue(queue).path, links_of(a("/a") + a("/b"), "/"))
    issue(queue)
    issue(queue)
    again = Frontier.restore(through_json(queue.snapshot()), own, Robots())
    again.moved(issue(again).path, "/b", links_of("", "/"))
    assert (again.next(), again.snapshot().in_flight) == (None, ())


def test_target_equal_to_the_page_is_the_page_opened() -> None:
    """Цепочка вернулась на путь шага — это открытая страница: место одно, ссылки — в очередь."""
    queue = Frontier(START, L, own, Robots())
    queue.moved(issue(queue).path, "/", links_of(a("/a"), "/"))
    assert queue.snapshot().issued == ("/",)
    assert crawl(queue, {}) == items(("/a", 4, 1))


def test_page_not_in_flight_changes_nothing() -> None:
    """Страница не выдана — `KeyError`, как у `opened`; ждущая цель и снимок прежние."""
    queue = Frontier(START, L, own, Robots(), ["/", "/t"])
    issue(queue)
    before = queue.snapshot()
    with pytest.raises(KeyError):
        queue.moved("/t", "/home/", links_of(a("/a"), "/home/"))
    assert queue.snapshot() == before
