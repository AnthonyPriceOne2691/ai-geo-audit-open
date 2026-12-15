"""Края очереди (Ч4.3в) без номера примера: карта до первой
выдачи, разделы по ждущим и выданным, `allows` перед повтором после `restore` и сброс причины конца
при повторе, приоритетные — как их задал аудитор; границы текста путей при срезе, закрытии перед
выдачей и `restore`, предел ждущих только яруса 4, ключ яруса 4 при равной глубине, порядок повтора,
круг после `restore`, срез при равных и мусор кучи размеров, раздел до `?`, сегмент без точки,
порядок ждущих в снимке, неизвестная глубина. Ожидания — словами спеки, обход — `crawl`
(`frontier_site.py`)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from frontier_site import (
    CLOSED,
    FULL,
    NOT_PAGE,
    REPEAT,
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

from ai_geo_audit.crawl.frontier import SLACK, Frontier, Item

#: Карта по сто страниц разделов `a` и `b` вперемежку.
TWO_SECTIONS = [f"/{name}/{k}" for k in range(100) for name in "ab"]


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: порча цикла очереди падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


def mapped(limit: int, *paths: str) -> Frontier:
    """Очередь с лимитом `limit` и картой из путей `paths`."""
    queue = Frontier(START, limit, own, Robots())
    queue.add_sitemap([SITE + path for path in paths])
    return queue


def test_map_after_the_first_issue_is_refused() -> None:
    """Край карты (In scope п. 2): карта — до первой выдачи, частями тоже; после неё и у очереди
    после `restore` — `ValueError`, очередь не меняется."""
    queue = mapped(L, "/a")
    queue.add_sitemap([f"{SITE}/b"])
    queue.next()
    saved = queue.snapshot()
    assert [row[0] for row in saved.waiting] == ["/a", "/b"]
    for target in (queue, Frontier.restore(saved, own, Robots())):
        with pytest.raises(ValueError, match="карта"):
            target.add_sitemap([f"{SITE}/c"])
        assert target.snapshot() == saved


def test_flat_map_remembers_sections_of_pending_pages_only() -> None:
    """Край разделов (In scope п. 2): плоская карта на 2L + 100 путей, каждый путь — свой раздел, —
    ждут первые 2L, разделов в снимке столько же, а не по карте; «очередь полна» — 100."""
    state = mapped(L, *(f"/f{k}" for k in range(1, 2 * L + 101))).snapshot()
    assert state.sections == tuple((section_print(f"f{k}"), 0) for k in range(1, 2 * L + 1))
    assert [row[0] for row in state.waiting] == ["/", *(f"/f{k}" for k in range(1, 2 * L + 1))]
    assert state.counters == ((FULL, 100),)


def test_section_without_pending_or_issued_pages_is_forgotten() -> None:
    """Край разделов (In scope п. 2): карта `/a/1`, `/b/1`; меню главной поднимает `/a/1` — раздел
    `a` забыт; robots.txt закрыл `/a/1` перед выдачей — тоже: в снимке после выдачи только `b` со
    счётом 1."""
    queue = mapped(L, "/a/1", "/b/1")
    lifted = items(("/", 2, 0), ("/a/1", 2, 1), ("/b/1", 3, None))
    assert crawl(queue, {"/": f"<nav>{a('/a/1')}</nav>"}) == lifted
    closed = Frontier(START, L, own, Robots(late=["/a/1"]))
    closed.add_sitemap([f"{SITE}/a/1", f"{SITE}/b/1"])
    assert crawl(closed, {}) == items(("/", 2, 0), ("/b/1", 3, None))
    for done in (queue, closed):
        assert done.snapshot().sections == ((section_print("b"), 1),)


def test_page_in_flight_closed_after_restore_is_not_issued_again() -> None:
    """Край снимка (In scope п. 2): лимит 3, главная со ссылками `/a`, `/b`, `/c`, снимок после
    выдачи `/a` без `opened`, robots.txt закрыл `/a` — после `restore` `allows` спрошен снова, `/a`
    не выдана, «закрыт robots.txt» — 1, место в лимите остаётся: выдана `/b`, конец «лимит 3»; и из
    снимка после JSON."""
    site = {"/": a("/a") + a("/b") + a("/c")}
    queue = Frontier(START, 3, own, Robots())
    crawl(queue, site, stop=1)
    queue.next()
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        robots = Robots("/a")
        restored = Frontier.restore(state, own, robots)
        assert crawl(restored, site) == items(("/b", 4, 1))
        assert (restored.end, restored.counters) == ("лимит 3", {CLOSED: 1})
        assert (restored.snapshot().in_flight, robots.asked) == (
            (),
            {f"{SITE}/a": 1, f"{SITE}/b": 1},
        )


def test_issue_again_after_restore_clears_the_end() -> None:
    """Край конца (In scope п. 2): снимок с концом пусто, пока главная выдана без `opened`, — после
    `restore` главная выдана снова, причина конца — `None`; и из снимка после JSON."""
    queue = Frontier(START, L, own, Robots())
    home = queue.next()
    assert (queue.next(), queue.end) == (None, "")
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, Robots())
        assert (restored.next(), restored.end) == (home, None)


def test_pages_in_flight_are_issued_again_in_their_order() -> None:
    """Край снимка (In scope п. 2): две выданные без `opened` — `/a`, затем `/b` — после `restore`
    выдаются снова тем же порядком."""
    queue = Frontier(START, L, own, Robots())
    crawl(queue, {"/": a("/a") + a("/b")}, stop=1)
    issued = [queue.next(), queue.next()]
    restored = Frontier.restore(queue.snapshot(), own, Robots())
    assert [restored.next(), restored.next()] == issued == items(("/a", 4, 1), ("/b", 4, 1))


def test_restore_keeps_the_counts_of_the_circle() -> None:
    """Край снимка (In scope п. 2): карта `/a/1`, `/a/2`, `/b/1`, `/b/2`, снимок после выдачи `/a/1`
    — счёт раздела `a` в снимке — 1, `restore` продолжает кругом: `/b/1`, `/a/2`, `/b/2`."""
    queue = mapped(L, "/a/1", "/a/2", "/b/1", "/b/2")
    assert crawl(queue, {}, stop=2) == items(("/", 2, 0), ("/a/1", 3, None))
    saved = queue.snapshot()
    assert saved.sections == ((section_print("a"), 1), (section_print("b"), 0))
    restored = Frontier.restore(saved, own, Robots())
    tier_3 = items(("/b/1", 3, None), ("/a/2", 3, None), ("/b/2", 3, None))
    assert crawl(restored, {}) == tier_3


def test_snapshot_lists_pending_pages_by_tier_and_key() -> None:
    """Край снимка (In scope п. 2): ждущие в снимке — по ярусу и ключу: меню главной `/m`, найденное
    после страницы карты `/s1`, — раньше неё; счётчики — по ключу, а не по порядку счёта."""
    queue = mapped(L, "/s1")
    crawl(queue, {"/": f"<nav>{a('/m')}</nav>{a('/f.pdf')}{a('https://other.example/')}"}, stop=1)
    assert queue.snapshot().waiting == (("/m", 2, (2,), 1), ("/s1", 3, (1,), None))
    assert queue.snapshot().counters == (("foreign", 1), (NOT_PAGE, 1))


def test_path_text_fits_exactly_limit_times_2048() -> None:
    """Край текста путей (In scope п. 2): лимит 2, главная закрыта robots.txt, приоритетная и путь
    карты по 2048 знаков — ровно «лимит × 2048»: оба выданы, конец «лимит 2»; с открытой главной —
    на знак больше: путь карты не встаёт, «очередь полна» — 1."""
    first, second = "/" + "p" * 2047, "/" + "s" * 2047
    for robots, expected, counters in (
        (Robots(paths=["/"]), items((first, 1, None), (second, 3, None)), {CLOSED: 1}),
        (Robots(), items((first, 1, None), ("/", 2, 0)), {FULL: 1}),
    ):
        queue = Frontier(START, 2, own, robots, [first])
        queue.add_sitemap([SITE + second])
        assert crawl(queue, {}) == expected
        assert (queue.end, queue.counters) == ("лимит 2", counters)


def test_cut_and_closing_before_issue_free_the_path_text() -> None:
    """Край текста путей (In scope п. 2): лимит 2, срез снимает из карты `/a/1`, `a` в 2048 знаков,
    `/b/1`, `/c/1`, `/d/1` длинный путь — меню главной в 2048 знаков встаёт и выдаётся, «очередь
    полна» — 1; приоритетная в 2048 знаков, закрытая robots.txt перед выдачей, — ссылка главной в
    2048 знаков встаёт и выдаётся, «закрыт robots.txt» — 1."""
    long_a, menu, first = "/a/" + "x" * 2045, "/m/" + "y" * 2045, "/" + "p" * 2047
    queue = mapped(2, "/a/1", long_a, "/b/1", "/c/1", "/d/1")
    assert crawl(queue, {"/": f"<nav>{a(menu)}</nav>"}) == items(("/", 2, 0), (menu, 2, 1))
    assert (queue.end, queue.counters) == ("лимит 2", {FULL: 1})
    queue = Frontier(START, 2, own, Robots(late=[first]), [first])
    assert crawl(queue, {"/": a(menu)}) == items(("/", 2, 0), (menu, 4, 1))
    assert (queue.end, queue.counters) == ("лимит 2", {CLOSED: 1})


def test_restore_counts_the_text_of_issued_paths() -> None:
    """Край снимка (In scope п. 2): лимит 3, главная со ссылками на два пути по 2048 знаков, первый
    — со ссылкой на третий такой же; снимок после открытия главной — `restore` считает знаки и
    выданных: третий не встаёт, «очередь полна» — 1, в конце — то же состояние, что без обрыва."""
    first, second, third = ("/" + char * 2047 for char in "pqr")
    site = {"/": a(first) + a(second), first: a(third)}
    whole = Frontier(START, 3, own, Robots())
    crawl(whole, site)
    queue = Frontier(START, 3, own, Robots())
    crawl(queue, site, stop=1)
    restored = Frontier.restore(queue.snapshot(), own, Robots())
    crawl(restored, site)
    assert restored.snapshot() == whole.snapshot()
    assert whole.counters == {FULL: 1}


@pytest.mark.parametrize(
    ("limit", "priority", "site", "expected", "counters"),
    [
        (L, ["/f.pdf"], {}, items(("/f.pdf", 1, None), ("/", 2, 0)), {}),
        (
            L,
            [],
            {"/": a("/a") + a("/b"), "/a": a("/c"), "/b": a("/d") + a("/c")},
            items(("/", 2, 0), ("/a", 4, 1), ("/b", 4, 1), ("/c", 4, 2), ("/d", 4, 2)),
            {REPEAT: 1},
        ),
        (
            3,
            ["/p"],
            {"/p": "".join(a(f"/x{k}") for k in range(1, 7)), "/": f"<nav>{a('/m')}</nav>"},
            items(("/p", 1, None), ("/", 2, 0), ("/m", 2, 1)),
            {},
        ),
    ],
    ids=["priority-file", "equal-depth", "menu-past-tier-4"],
)
def test_issue_order_edges(
    limit: int,
    priority: list[str],
    site: dict[str, str],
    expected: list[Item],
    counters: dict[str, int],
) -> None:
    """Края выдачи (In scope п. 2): приоритетная `/f.pdf` — не «не страница»: её выбрал человек;
    `/c`, найденная с `/a` и снова с `/b` той же глубины, ключа не меняет — выдана раньше `/d`,
    «повтор» — 1; ярус 4 полон шестью ссылками приоритетной при лимите 3 — меню главной `/m` всё
    равно встаёт: предел ждущих — только у яруса 4."""
    queue = Frontier(START, limit, own, Robots(), priority)
    assert crawl(queue, site) == expected
    assert queue.counters == counters


def test_unknown_depth_goes_after_any_known_depth() -> None:
    """Край глубины (In scope п. 2): ссылка `/u` приоритетной `/p` — глубина неизвестна — выдана
    после цепочки главной `/c1`…`/c100` глубин 1…100."""
    site = {"/p": a("/u"), "/": a("/c1"), **{f"/c{k}": a(f"/c{k + 1}") for k in range(1, 100)}}
    chain = ((f"/c{k}", 4, k) for k in range(1, 101))
    queue = Frontier(START, L, own, Robots(), ["/p"])
    assert crawl(queue, site) == items(("/p", 1, None), ("/", 2, 0), *chain, ("/u", 4, None))


@pytest.mark.parametrize(
    ("sitemap", "tier_3"),
    [
        (TWO_SECTIONS, TWO_SECTIONS),
        (["/?p=1", "/?p=2", "/blog?x", "/blog/1"], ["/?p=1", "/blog?x", "/?p=2", "/blog/1"]),
        (["/news/rss", "/feed/json"], ["/news/rss", "/feed/json"]),
    ],
    ids=["two-long-sections", "query", "no-dot"],
)
def test_map_pages_take_turns_by_section(sitemap: list[str], tier_3: list[str]) -> None:
    """Края круга (In scope п. 2): по сто страниц разделов `a` и `b` вперемежку — по очереди, и
    через пересборки куч круга; `/?p=1` и `/?p=2` — корень, `/blog?x` и `/blog/1` — `blog`;
    `/news/rss`, `/feed/json` — сегмент без точки: страницы."""
    queue = mapped(L, *sitemap)
    assert crawl(queue, {}) == items(("/", 2, 0), *((path, 3, None) for path in tier_3))
    assert queue.counters == {}


@pytest.mark.parametrize(
    ("sitemap", "waiting"),
    [
        ("/a/1 /b/1 /c/1 /d/1 /e/1", "/a/1 /b/1 /c/1 /d/1"),
        ("/a/1 /a/2 /a/3 /a/4 /a/5 /b/1 /b/2 /b/3 /c/1", "/a/1 /a/2 /b/1 /c/1"),
        ("/b/1 /b/2 /a/1 /a/2 /a/3 /a/4 /a/5 /b/3 /c/1", "/b/1 /b/2 /a/1 /c/1"),
        (" ".join(f"/a/{n}" for n in range(1, 10 + SLACK)) + " /b/1", "/a/1 /a/2 /a/3 /b/1"),
    ],
    ids=["tie", "stale-sizes", "stale-sizes-2", "rebuilt-sizes"],
)
def test_cut_takes_the_tail_of_the_largest_section(sitemap: str, waiting: str) -> None:
    """Край среза (In scope п. 2): лимит 2 — ждут четыре страницы карты; срез — хвост самого
    большого раздела, при равных — позже в круге; записи кучи размеров, устаревшие после срезов,
    пропускаются; срез тот же и после пересборки кучи на последней из 9 + SLACK страниц `a`."""
    paths = sitemap.split()
    queue = mapped(2, *paths)
    assert [row[0] for row in queue.snapshot().waiting] == ["/", *waiting.split()]
    assert queue.counters == {FULL: len(paths) - 4}
