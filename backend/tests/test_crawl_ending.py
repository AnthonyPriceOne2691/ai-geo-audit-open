"""Чем кончился обход и куда ушла страница (Ч4.5) — очередь и слова, без сети и базы.

Конец обхода: вид и слова по тому, что обход видел, и порядок причин. Слова — здесь литералами: их
увидит клиент; вид — для кода: `whole` — только без единой другой причины (Р20). Хост чужого сайта,
куда ведёт главная, — каноном (`address.page_host`).

Цель перенаправления в очереди (К17): `Frontier.moved` — страница шага перенаправила на другую
страницу сайта, её содержимое уже записано. Цель — в счёт лимита один раз, из ожидания снята в
любом ярусе, второй раз не выдаётся; ссылки цели — с глубиной страницы шага, меню цели главной —
вторым ярусом. Сам обход — A1727 (`test_crawl_loop.py`)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from frontier_site import SITE, START, L, Robots, a, crawl, items, own, section_print, through_json
from hang_guard import no_hang, watch_of

from ai_geo_audit.audits.address import page_host
from ai_geo_audit.crawl.ending import NOT_BEGUN, End, EndKind, Seen, end_of
from ai_geo_audit.crawl.frontier import Frontier, Item
from ai_geo_audit.crawl.links import PageLinks, page_links

AWAY = "elsewhere.test"
DOWN = End(EndKind.DOWN, "собрано частично: сайт недоступен", None)
CLOSED = End(EndKind.ROBOTS, "собрано частично: robots.txt закрывает сайт", None)
LATE = End(EndKind.TIME, "собрано частично: срок режима", None)
BOUNDS = End(EndKind.BOUNDS, "собрано частично: пределы очереди", None)
NO_LINKS = End(EndKind.NO_LINKS, "собрано частично: ссылки записанной страницы не получены", None)
WHOLE = End(EndKind.WHOLE, "сайт целиком", None)
LIMIT = End(EndKind.LIMIT, "лимит 5", None)

CASES = {
    "whole": (Seen(written=3, read=1), WHOLE),
    "limit": (Seen(written=5, read=5, queue="лимит 5"), LIMIT),
    "bounds": (Seen(written=3, read=3, queue="пределы очереди"), BOUNDS),
    "late": (Seen(written=3, read=3, late=True), LATE),
    "links-lost": (Seen(written=3, read=3, links_lost=True), NO_LINKS),
    "down": (Seen(written=1, read=0), DOWN),
    "elsewhere": (
        Seen(written=1, read=0, away=AWAY),
        End(EndKind.ELSEWHERE, "собрано частично: главная ведёт на другой сайт", AWAY),
    ),
    "elsewhere-no-host": (
        Seen(written=1, read=0, away=""),
        End(EndKind.ELSEWHERE, "собрано частично: главная ведёт на другой сайт", None),
    ),
    "closed": (Seen(written=0, read=0), CLOSED),
    # Порядок причин: первая названная сильнее.
    "late-before-first-page": (Seen(written=0, read=0, late=True), LATE),
    "down-over-late": (Seen(written=1, read=0, late=True), DOWN),
    "down-over-limit": (Seen(written=5, read=0, queue="лимит 5"), DOWN),
    "down-over-bounds": (Seen(written=3, read=0, queue="пределы очереди"), DOWN),
    "down-over-links-lost": (Seen(written=3, read=0, links_lost=True), DOWN),
    "late-over-links-lost": (Seen(written=3, read=3, late=True, links_lost=True), LATE),
    "limit-over-links-lost": (
        Seen(written=5, read=5, queue="лимит 5", links_lost=True),
        LIMIT,
    ),
    "bounds-over-links-lost": (
        Seen(written=3, read=3, queue="пределы очереди", links_lost=True),
        BOUNDS,
    ),
    "away-of-a-read-site": (Seen(written=3, read=2, away=AWAY), WHOLE),
}


@pytest.mark.parametrize("case", CASES)
def test_the_end_names_what_the_crawl_saw(case: str) -> None:
    """Вид, слова и деталь — по случаю; деталь есть только у «главная ведёт на другой сайт»."""
    seen, end = CASES[case]
    assert end_of(seen) == end


def test_every_kind_has_its_case_and_its_value_in_the_table() -> None:
    """Виды конца — восемь, значения — те, что читает граф ссылок; у каждого есть случай выше."""
    values = ["whole", "limit", "bounds", "time", "down", "elsewhere", "robots", "no_links"]
    assert [kind.value for kind in EndKind] == values
    assert {end.kind for _seen, end in CASES.values()} == set(EndKind)


def test_a_crawl_that_never_began_is_a_site_that_does_not_answer() -> None:
    """robots.txt «не прочитан» — «сайт недоступен», а не «robots.txt закрывает сайт»."""
    assert NOT_BEGUN == DOWN


def queue_end(limit: int, links: int) -> str:
    """Конец настоящей очереди: главная со ссылками `/a1`…, при лимите 3 robots.txt
    после неё закрывает их все."""
    robots = Robots()
    queue = Frontier(START, limit, own, robots)
    main = queue.next()
    assert main is not None
    body = "".join(a(f"/a{n}") for n in range(1, links + 1))
    queue.opened(main.path, page_links(body, main.url))
    if limit == 3:
        robots.starts.append("/a")
    crawl(queue, {})
    assert queue.end is not None
    return queue.end


@pytest.mark.parametrize(
    ("limit", "links", "end"),
    [(5, 2, WHOLE), (5, 9, LIMIT), (3, 9, BOUNDS)],
    ids=["whole", "limit", "bounds"],
)
def test_the_words_of_the_real_queue_are_understood(limit: int, links: int, end: End) -> None:
    """Конец, который даёт сама очередь, — не литерал теста: сменит слова она — увидит этот тест.
    «Пределы»: ссылок больше двух лимитов, остальные ждущие закрыл robots.txt."""
    assert end_of(Seen(written=3, read=3, queue=queue_end(limit, links))) == end


#: Метка из 63 знаков: четыре таких с точками — 255 знаков, длиннее имени домена.
LABEL = "a" * 63

HOSTS = {
    "plain": ("https://elsewhere.test/", "elsewhere.test"),
    "www-stays": ("http://www.elsewhere.test/a?b=1", "www.elsewhere.test"),
    "case-and-dot": ("https://ElseWhere.Test./", "elsewhere.test"),
    "port": ("https://elsewhere.test:443/", "elsewhere.test"),
    "foreign-port": ("https://elsewhere.test:8443/", None),
    "xn-stays": ("https://xn--strae-oqa.test/", "xn--strae-oqa.test"),
    "longest": (
        f"https://{'.'.join([LABEL] * 3)}.{'a' * 61}/",
        f"{'.'.join([LABEL] * 3)}.{'a' * 61}",
    ),
    "too-long": (f"https://{'.'.join([LABEL] * 4)}/", None),
    "no-host": ("https:///path", None),
    "bad-label": ("https://a..test/", None),
}


@pytest.mark.parametrize("case", HOSTS)
def test_page_host_is_canonical_or_none(case: str) -> None:
    """Хост строчными без порта и точки в конце, `www` и `xn--` на месте; 253 знака — ещё имя,
    длиннее, не разобран или порт не 80 и не 443 — нет."""
    url, host = HOSTS[case]
    assert page_host(url) == host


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
