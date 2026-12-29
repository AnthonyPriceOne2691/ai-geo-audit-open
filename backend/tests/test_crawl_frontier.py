"""Очередь адресов (Ч4.3в): примеры A582–A587, A589 и очередная часть A590 — ярусы и глубина, круг
разделов, «один путь — один раз», robots.txt при находке и перед выдачей, лимит и причины конца,
пределы ждущих и текста путей, снимок и продолжение. Сверх примеров — края без номера: глубина
ссылок, закрытые пути карты и приоритетные, главная в карте, лимит снимка, закрытая главная; путь
записи с `//` — на хосте старта (проба 2026-12-10); лимит не целым,
чужое начало, главная — путь `start`, меню не главной, глубина ждущей приоритетной, подъём без
«повтора», закрытые сверх двух лимитов, `opened` без выдачи и после `restore` до `next()`, старые
места кучи яруса 4, длинный раздел, сброс причины конца, закрытый перед выдачей без счёта
раздела. Четыре свойства шире строк примеров — `test_crawl_frontier_properties.py`.

`own` — настоящий `page_path` с каноном `site.example`, `allows` — функция теста со счётом вопросов
(L372), обход — `crawl` и `turns` (`frontier_site.py`); ожидания — словами спеки (L317), выдача
и снимки — всеми полями (L385)."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from typing import Any

import httpx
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
    closed_print,
    crawl,
    items,
    own,
    section_print,
    through_json,
    turns,
)
from hang_guard import no_hang, watch_of

from ai_geo_audit.crawl.frontier import Frontier, FrontierState, Item
from ai_geo_audit.crawl.links import PageLinks, page_links
from ai_geo_audit.crawl.page_fetch import Outcome, fetch_page

#: «Не страницы» In scope п. 2 — списком спеки, а не модуля (L317).
NOT_PAGES = [
    extension
    for kind in (
        ("jpg", "jpeg", "png", "gif", "webp", "avif", "svg", "ico", "bmp", "tif", "tiff"),
        ("css",),
        ("js", "mjs"),
        ("woff", "woff2", "ttf", "otf", "eot"),
        ("zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz"),
        ("mp3", "mp4", "m4a", "m4v", "avi", "mov", "wmv", "webm", "ogg", "ogv", "wav"),
        ("flac", "mkv"),
        ("pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "odp", "rtf"),
        ("xml", "json", "csv", "txt", "rss", "atom"),
    )
    for extension in kind
]


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: порча цикла очереди падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


A582_SITE = {"/": f"<nav>{a('/m1')}{a('/m2')}</nav>{a('/x')}", "/m1": a("/y")}
A582_ITEMS = items(
    ("/p2", 1, None),
    ("/p1", 1, None),
    ("/", 2, 0),
    ("/m1", 2, 1),
    ("/m2", 2, 1),
    ("/s1", 3, None),
    ("/s2", 3, None),
    ("/x", 4, 1),
    ("/y", 4, 2),
)


def a582(limit: int = L) -> Frontier:
    """Очередь A582: приоритетные `/p2`, `/p1`, карта `/s1`, `/s2`."""
    queue = Frontier(START, limit, own, Robots(), ["/p2", "/p1"])
    queue.add_sitemap([f"{SITE}/s1", f"{SITE}/s2"])
    return queue


def test_a582_tiers_and_depths() -> None:
    """A582: выдача `/p2`, `/p1`, `/`, `/m1`, `/m2`, `/s1`, `/s2`, `/x`, `/y`, конец пусто;
    глубина: `/` — 0, `/m1`, `/m2`, `/x` — 1, `/y` — 2, приоритетные и карта — нет."""
    queue = a582()
    assert crawl(queue, A582_SITE) == A582_ITEMS
    assert queue.end == ""


def test_a582_limit_5_ends_with_the_limit() -> None:
    """A582, лимит 5: `/p2`, `/p1`, `/`, `/m1`, `/m2`, конец «лимит 5»."""
    queue = a582(5)
    assert crawl(queue, A582_SITE) == A582_ITEMS[:5]
    assert queue.end == "лимит 5"


def test_a583_sections_take_turns_in_tier_3() -> None:
    """A583: ярус 3 — `/blog/1`, `/shop/1`, `/news/1`, `/?p=1`, `/blog/2`, `/shop/2`, `/blog/3`,
    `/blog/4`; в каждом начале выдачи яруса число страниц разделов с остатком разнится не больше чем
    на одну."""
    queue = Frontier(START, L, own, Robots())
    sitemap = ["/blog/1", "/blog/2", "/blog/3", "/shop/1", "/blog/4", "/news/1", "/shop/2", "/?p=1"]
    queue.add_sitemap([SITE + path for path in sitemap])
    tier_3 = ["/blog/1", "/shop/1", "/news/1", "/?p=1", "/blog/2", "/shop/2", "/blog/3", "/blog/4"]
    assert turns(queue, {}) == items(("/", 2, 0), *((path, 3, None) for path in tier_3))
    assert queue.end == ""


def test_a583_home_menu_lifts_map_pages_to_tier_2() -> None:
    """A583, второй случай: карта `/blog/1`…`/blog/4`, `/shop/1`…`/shop/4`, в `<nav>` главной —
    `/blog/1`, `/blog/2`: они ярусом 2, затем ярус 3 — `/blog/3`, `/shop/1`, `/blog/4`, `/shop/2`,
    `/shop/3`, `/shop/4`."""
    queue = Frontier(START, L, own, Robots())
    queue.add_sitemap([f"{SITE}/{part}/{k}" for part in ("blog", "shop") for k in range(1, 5)])
    home = f"<nav>{a('/blog/1')}{a('/blog/2')}</nav>"
    tier_3 = ["/blog/3", "/shop/1", "/blog/4", "/shop/2", "/shop/3", "/shop/4"]
    assert turns(queue, {"/": home}) == items(
        ("/", 2, 0), ("/blog/1", 2, 1), ("/blog/2", 2, 1), *((path, 3, None) for path in tier_3)
    )


def test_a584_depth_is_refined_by_home_links() -> None:
    """A584: выдача `/p`, `/`, `/a`, `/c`, `/q`, `/z`; `/a` и `/c` — 1 (`/c` найдена с приоритетной
    без глубины, затем с главной — уточнена и встала после `/a`), `/q` — 2, `/z` — нет: после всех
    известных."""
    site = {"/p": a("/c") + a("/z"), "/": a("/a") + a("/c"), "/a": a("/q")}
    queue = Frontier(START, L, own, Robots(), ["/p"])
    assert crawl(queue, site) == items(
        ("/p", 1, None), ("/", 2, 0), ("/a", 4, 1), ("/c", 4, 1), ("/q", 4, 2), ("/z", 4, None)
    )


def test_a584_home_as_priority_keeps_depth_0() -> None:
    """A584, второй случай: приоритетная `/`, карта `/s` со ссылкой `/t`, лимит 4 — `/`, `/s`,
    `/a`, `/b`, конец «лимит 4»: `/` — 0 и среди приоритетных, `/a` — 1, `/b` — 2, `/t` — после
    них."""
    site = {"/": a("/a"), "/a": a("/b"), "/s": a("/t")}
    queue = Frontier(START, 4, own, Robots(), ["/"])
    queue.add_sitemap([f"{SITE}/s"])
    assert crawl(queue, site) == items(("/", 1, 0), ("/s", 3, None), ("/a", 4, 1), ("/b", 4, 2))
    assert queue.end == "лимит 4"


def test_a585_each_path_is_issued_once() -> None:
    """A585: выдача `/a`, `/`, `/m`, `/m?x=1` — каждый путь один раз; `/m` — ярусом 2; «повтор» — 5;
    отсев `foreign` — 2."""
    home = (
        f"<nav>{a('https://www.site.example/a#top')}{a('http://site.example/m')}</nav>"
        + a("/m")
        + a("https://other.example/x")
        + a("https://blog.site.example/y")
    )
    queue = Frontier(START, L, own, Robots(), ["/a"])
    queue.add_sitemap([f"{SITE}/a", "HTTPS://SITE.EXAMPLE/m?x=1", f"{SITE}/m?x=1#f"])
    assert crawl(queue, {"/": home, "/m": a("/a")}) == items(
        ("/a", 1, None), ("/", 2, 0), ("/m", 2, 1), ("/m?x=1", 3, None)
    )
    assert queue.counters == {REPEAT: 5, "foreign": 2}


def test_a585_known_path_rises_to_the_menu_tier() -> None:
    """A585, второй случай: приоритетная `/a` со ссылкой `/k`, у главной `/k` — в меню: `/k` выдан
    ярусом 2 сразу после `/`, глубина 1, а не ярусом 4 после неизвестных."""
    site = {"/a": a("/k"), "/": f"<nav>{a('/k')}</nav>"}
    queue = Frontier(START, L, own, Robots(), ["/a"])
    assert crawl(queue, site) == items(("/a", 1, None), ("/", 2, 0), ("/k", 2, 1))


def test_a585_base_on_another_host_makes_links_foreign() -> None:
    """A585, третий случай: главная с `<base href="https://other.example/">` и ссылками `x`,
    `http://127.0.0.1/admin`, `http://localhost/`, `http://10.0.0.1/` — выдана только `/`, отсев
    `foreign` — 4."""
    home = '<base href="https://other.example/">' + "".join(
        a(href) for href in ("x", "http://127.0.0.1/admin", "http://localhost/", "http://10.0.0.1/")
    )
    queue = Frontier(START, L, own, Robots())
    assert crawl(queue, {"/": home}) == items(("/", 2, 0))
    assert queue.counters == {"foreign": 4}


LONG = "/" + "a" * 2048
A586_HOME = (
    a("/closed/a") + a("/closed/b") + a("/ok") + a("/f.pdf") + a("https://other.example/") + a(LONG)
)
A586_SITE = {"/": A586_HOME, "/ok": a("/closed/a")}


def test_a586_closed_and_not_pages_stay_out_of_the_limit() -> None:
    """A586: выдача `/`, `/ok`, конец пусто — сайт целиком, выдано 2; «закрыт robots.txt» — 2,
    «не страница» — 1, `foreign` — 1, `too_long` — 1; `allows` о `/closed/a` спрошен один раз — при
    находке, со страницы `/ok` он — «повтор»."""
    robots = Robots("/closed/")
    queue = Frontier(START, L, own, robots)
    assert crawl(queue, A586_SITE) == items(("/", 2, 0), ("/ok", 4, 1))
    assert queue.end == ""
    assert queue.counters == {CLOSED: 2, NOT_PAGE: 1, "foreign": 1, "too_long": 1, REPEAT: 1}
    assert robots.asked == {
        START: 2,
        f"{SITE}/closed/a": 1,
        f"{SITE}/closed/b": 1,
        f"{SITE}/ok": 2,
    }


def test_a586_limit_l_ends_and_next_is_none() -> None:
    """A586, второй сайт: главная со ссылками `/n1`…`/n(L + 100)` — выдано ровно L, конец «лимит L»,
    `next()` после конца — `None`."""
    queue = Frontier(START, L, own, Robots())
    home = "".join(a(f"/n{k}") for k in range(1, L + 101))
    assert crawl(queue, {"/": home}) == items(("/", 2, 0), *((f"/n{k}", 4, 1) for k in range(1, L)))
    assert queue.end == f"лимит {L}"
    assert queue.next() is None
    assert queue.end == f"лимит {L}"


def test_a586_allows_is_asked_again_before_issue() -> None:
    """A586, третий: `allows` закрывает `/ok` после `opened()` главной — `/ok` не выдан, выдано 1,
    конец пусто, «закрыт robots.txt» — 3, `allows` о `/ok` спрошен дважды: при находке и перед
    выдачей."""
    robots = Robots("/closed/")
    queue = Frontier(START, L, own, robots)
    first = crawl(queue, A586_SITE, stop=1)
    robots.starts.append("/ok")
    assert [*first, *crawl(queue, A586_SITE)] == items(("/", 2, 0))
    assert queue.end == ""
    assert queue.counters == {CLOSED: 3, NOT_PAGE: 1, "foreign": 1, "too_long": 1}
    assert robots.asked == {
        START: 2,
        f"{SITE}/closed/a": 1,
        f"{SITE}/closed/b": 1,
        f"{SITE}/ok": 2,
    }


def test_a586_limit_2_ends_by_queue_bounds() -> None:
    """A586, лимит 2: главная со ссылками `/a`…`/e`, `allows` закрывает `/a`…`/d` после `opened()`
    главной — выдана только `/`, `/e` — «очередь полна» 1, «закрыт robots.txt» — 4, конец «пределы
    очереди»."""
    robots = Robots()
    queue = Frontier(START, 2, own, robots)
    site = {"/": "".join(a(f"/{name}") for name in "abcde")}
    first = crawl(queue, site, stop=1)
    robots.starts.extend(["/a", "/b", "/c", "/d"])
    assert [*first, *crawl(queue, site)] == items(("/", 2, 0))
    assert queue.end == "пределы очереди"
    assert queue.counters == {FULL: 1, CLOSED: 4}
    assert robots.asked == {START: 2, **{f"{SITE}/{name}": 2 for name in "abcd"}, f"{SITE}/e": 1}


def test_a586_small_shop_asks_allows_once_per_closed_path() -> None:
    """A586, малый магазин, лимит 5: главная со ссылками `/f/1`…`/f/12` (закрыты) и `/p1`, `/p2`,
    `/p3` — выдача `/`, `/p1`, `/p2`, `/p3`, конец пусто, «закрыт robots.txt» — 12, «очередь полна»
    — 0, `allows` о каждом `/f/…` спрошен один раз — при находке."""
    robots = Robots("/f/")
    queue = Frontier(START, 5, own, robots)
    home = "".join(a(f"/f/{k}") for k in range(1, 13)) + a("/p1") + a("/p2") + a("/p3")
    assert crawl(queue, {"/": home}) == items(
        ("/", 2, 0), ("/p1", 4, 1), ("/p2", 4, 1), ("/p3", 4, 1)
    )
    assert queue.end == ""
    assert queue.counters == {CLOSED: 12}
    assert robots.asked == {
        START: 2,
        **{f"{SITE}/f/{k}": 1 for k in range(1, 13)},
        **{f"{SITE}/p{k}": 2 for k in (1, 2, 3)},
    }


ACTION = "действие на сайте"
ACTION_PATHS = (
    "/shop?add-to-cart=17",
    "/cart?item=2&ReMoVe_ItEm=1",
    "/product?ADD_TO_WISHLIST=",
    "/post?ReplyToCom",
    "/account/LoGoUt",
    "/log-out/",
    "/user/SIGNOUT?next=/",
    "/WP-Login.PHP?action=login",
    "/shop?%61dd-to-cart=1",
    "/account/%6Cogout",
)
SAFE_PATHS = (
    "/blog/how-to-logout",
    "/cart",
    "/?utm_source=logout",
    "/logout/help",
    "/shop?not-add-to-cart=1",
    "/shop?name=remove_item",
    "/shop?replytocom_extra=1",
    "/wp-login.php.html",
)


@pytest.mark.parametrize("path", ACTION_PATHS)
def test_a586_action_links_and_sitemap_do_not_use_the_limit(path: str) -> None:
    """Действия из карты и меню отсеиваются до постановки в очередь."""
    robots = Robots()
    queue = Frontier(START, 2, own, robots)
    queue.add_sitemap([SITE + path])
    assert queue.snapshot().waiting == (("/", 2, (0,), 0),)
    assert queue.counters == {ACTION: 1}
    home = f"<nav>{a(path)}</nav>{a('/ok')}"
    assert crawl(queue, {"/": home}) == items(("/", 2, 0), ("/ok", 4, 1))
    assert queue.counters == {ACTION: 2}
    assert queue.end == "лимит 2"
    assert robots.asked == {START: 2, f"{SITE}/ok": 2}


def test_a587_action_filter_keeps_safe_paths_and_counts_after_restore() -> None:
    """Снимок сохраняет отсев и порядок обычных страниц без расхода мест на действия."""
    queue = Frontier(START, 1 + len(SAFE_PATHS), own, Robots())
    home = "".join(map(a, (*ACTION_PATHS, *SAFE_PATHS)))
    assert crawl(queue, {"/": home}, stop=1) == items(("/", 2, 0))
    saved = queue.snapshot()
    assert saved.counters == ((ACTION, len(ACTION_PATHS)),)
    assert tuple(row[0] for row in saved.waiting) == SAFE_PATHS
    assert saved.seq == 1 + len(SAFE_PATHS)
    restored = Frontier.restore(through_json(saved), own, Robots())
    assert restored.snapshot() == saved
    assert crawl(restored, {}) == items(*((path, 4, 1) for path in SAFE_PATHS))
    assert restored.counters == {ACTION: len(ACTION_PATHS)}
    assert restored.end == f"лимит {1 + len(SAFE_PATHS)}"


@pytest.mark.parametrize("path", ["/logout", "/shop?add-to-cart=1"])
def test_a586_explicit_priority_keeps_action_path_and_obeys_robots(path: str) -> None:
    """Выбранная человеком страница сохраняет приоритет и проверку robots.txt."""
    queue = Frontier(START, 2, own, Robots(), [path])
    assert crawl(queue, {}) == items((path, 1, None), ("/", 2, 0))
    assert queue.counters == {}
    closed = Frontier(START, 2, own, Robots(paths=[path]), [path])
    assert crawl(closed, {}) == items(("/", 2, 0))
    assert closed.counters == {CLOSED: 1}


@pytest.mark.parametrize("path", ACTION_PATHS)
async def test_a586_redirect_stops_before_requesting_action(path: str) -> None:
    """После разрешённого перехода цель-действие остаётся без запроса."""
    requested: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        if request.url.path == "/":
            return httpx.Response(302, headers={"Location": "/cart"})
        if str(request.url) == f"{SITE}/cart":
            return httpx.Response(307, headers={"Location": path})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        result = await fetch_page(client, START, own=own, allows=Robots(), seconds=5)
    assert requested == [START, f"{SITE}/cart"]
    assert (result.outcome, result.reason) == (Outcome.REDIRECT, ACTION)
    assert (result.final_path, result.status, result.retry) == ("/cart", 307, False)
    assert [(hop.path, hop.status) for hop in result.chain] == [("/", 302), ("/cart", 307)]


def test_a586_limit_0_is_refused() -> None:
    """A586, лимит 0: отказ создания — `ValueError`."""
    with pytest.raises(ValueError, match="лимит"):
        Frontier(START, 0, own, Robots())


@pytest.mark.parametrize("cut", [3, 8])
def test_a587_restore_continues_the_same_order(cut: int) -> None:
    """A587: снимок очереди A582 после открытия третьей и восьмой выданной — восстановленная очередь
    выдаёт остаток выдачи A582 тем же порядком и с теми же глубинами, и из снимка после JSON;
    `restore(s).snapshot() == s` и после JSON."""
    whole = a582()
    crawl(whole, A582_SITE)
    queue = a582()
    head = crawl(queue, A582_SITE, stop=cut)
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, Robots())
        assert restored.snapshot() == saved
        assert [*head, *crawl(restored, A582_SITE)] == A582_ITEMS
        assert restored.snapshot() == whole.snapshot()


def test_a587_restore_between_next_and_opened_issues_it_again() -> None:
    """A587: снимок между `next()` четвёртой и её `opened()` — после `restore` снова выдаётся
    четвёртая, выдано всего столько же, сколько без обрыва; и из снимка после JSON."""
    whole = a582()
    crawl(whole, A582_SITE)
    queue = a582()
    head = crawl(queue, A582_SITE, stop=3)
    fourth = queue.next()
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, Robots())
        assert restored.snapshot() == saved
        rest = crawl(restored, A582_SITE)
        assert (rest[0], [*head, *rest]) == (fourth, A582_ITEMS)
        assert restored.snapshot() == whole.snapshot()


def test_a587_snapshot_after_the_end_stays_ended() -> None:
    """A587: снимок после конца — после `restore` `next()` — `None`, причина конца та же; и из
    снимка после JSON."""
    queue = a582()
    crawl(queue, A582_SITE)
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, Robots())
        assert restored.next() is None
        assert restored.snapshot() == saved


def test_a587_priority_links_continue_in_the_same_order() -> None:
    """A587, второй случай: приоритетная `/p` со ссылками `/z`, `/w`, `/z` — со ссылкой `/z1`,
    снимок после открытия `/p` — `/p`, `/`, `/z`, `/w`, `/z1`, как без обрыва, и из снимка после
    JSON; `restore(s).snapshot() == s`, в конце — то же состояние, что без обрыва."""
    site = {"/p": a("/z") + a("/w"), "/z": a("/z1")}
    expected = items(
        ("/p", 1, None), ("/", 2, 0), ("/z", 4, None), ("/w", 4, None), ("/z1", 4, None)
    )
    whole = Frontier(START, L, own, Robots(), ["/p"])
    assert crawl(whole, site) == expected
    queue = Frontier(START, L, own, Robots(), ["/p"])
    head = crawl(queue, site, stop=1)
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, Robots())
        assert restored.snapshot() == saved
        assert [*head, *crawl(restored, site)] == expected
        assert restored.snapshot() == whole.snapshot()


def test_snapshot_bytes_are_json_of_the_same_dict_and_restore_continues() -> None:
    """Край снимка: `json_bytes()` — те же байты, что `json.dumps` копии `asdict`, у снимка с
    выданной без `opened`, ждущими ярусов 3 и 4, разделами, закрытым и счётчиками; `restore` из
    них продолжает тем же порядком, что без обрыва."""

    def made() -> Frontier:
        queue = Frontier(START, L, own, Robots("/c"), ["/p2", "/p1"])
        queue.add_sitemap([f"{SITE}/s1", f"{SITE}/c1", f"{SITE}/x.pdf", f"{SITE}/s2"])
        return queue

    whole = made()
    expected = crawl(whole, A582_SITE)
    queue = made()
    head = crawl(queue, A582_SITE, stop=4)
    queue.next()
    saved = queue.snapshot()
    data = saved.json_bytes()
    assert data == json.dumps(dataclasses.asdict(saved)).encode()
    restored = Frontier.restore(json.loads(data), own, Robots("/c"))
    assert [*head, *crawl(restored, A582_SITE)] == expected
    assert restored.snapshot() == whole.snapshot()


def test_a589_not_pages_by_extension() -> None:
    """A589: карта `/a.html`…`/s.aspx` — ярус 3 — `/a.html`, `/b.htm`, `/c.php`, `/d`, `/e/`,
    `/q.html?file=x.pdf`, `/r.pdf/`, `/s.aspx`; «не страница» — 11."""
    sitemap = [
        "/a.html",
        "/b.htm",
        "/c.php",
        "/d",
        "/e/",
        "/f.PDF",
        "/g.jpg?w=1",
        "/h.css",
        "/i.js",
        "/j.woff2",
        "/k.zip",
        "/l.tar.gz",
        "/m.mp4",
        "/n.docx",
        "/o.xml",
        "/p.json",
        "/q.html?file=x.pdf",
        "/r.pdf/",
        "/s.aspx",
    ]
    queue = Frontier(START, L, own, Robots())
    queue.add_sitemap([SITE + path for path in sitemap])
    pages = ["/a.html", "/b.htm", "/c.php", "/d", "/e/", "/q.html?file=x.pdf", "/r.pdf/", "/s.aspx"]
    assert crawl(queue, {}) == items(("/", 2, 0), *((path, 3, None) for path in pages))
    assert queue.counters == {NOT_PAGE: 11}


def test_a589_each_listed_extension_in_upper_case() -> None:
    """A589: по одному пути на каждое расширение списка In scope п. 2 в верхнем регистре — каждый
    «не страница»; список — из спеки, а не из модуля (L317)."""
    assert len(NOT_PAGES) == 57
    queue = Frontier(START, L, own, Robots())
    queue.add_sitemap([f"{SITE}/file.{extension.upper()}" for extension in NOT_PAGES])
    assert crawl(queue, {}) == items(("/", 2, 0))
    assert queue.counters == {NOT_PAGE: 57}


def test_a590_pending_stop_at_two_limits() -> None:
    """A590: лимит L, главная со ссылками на 2L + 200 новых путей вне меню — ждут 2L (два лимита),
    «очередь полна» — 200; первая из них — страница ещё с 6 новыми: после неё встаёт одна,
    «очередь полна» — 205."""
    site = {
        "/": "".join(a(f"/l{k}") for k in range(1, 2 * L + 201)),
        "/l1": "".join(a(f"/new{k}") for k in range(6)),
    }
    queue = Frontier(START, L, own, Robots())
    assert crawl(queue, site, stop=1) == items(("/", 2, 0))
    links = tuple((f"/l{k}", 4, (1, k), 1) for k in range(1, 2 * L + 1))
    assert queue.snapshot() == FrontierState(
        start=START,
        limit=L,
        issued=("/",),
        in_flight=(),
        waiting=links,
        sections=(),
        closed=(),
        seq=2 * L + 1,
        counters=((FULL, 200),),
        end=None,
    )
    assert crawl(queue, site, stop=1) == items(("/l1", 4, 1))
    assert queue.snapshot() == FrontierState(
        start=START,
        limit=L,
        issued=("/", "/l1"),
        in_flight=(),
        waiting=(*links[1:], ("/new0", 4, (2, 2 * L + 1), 2)),
        sections=(),
        closed=(),
        seq=2 * L + 2,
        counters=((FULL, 205),),
        end=None,
    )


def test_a590_map_cut_takes_the_tail_of_the_largest_section() -> None:
    """A590, второй случай: лимит L, карта на 3L страниц — `/a/1`…`/a/(2L + 200)`, `/b/1`…
    `/b/(L − 200)`: из карты ждут 2L — `/b` все L − 200, `/a` первые L + 200; «очередь полна» —
    L."""
    queue = Frontier(START, L, own, Robots())
    queue.add_sitemap(
        [f"{SITE}/a/{k}" for k in range(1, 2 * L + 201)]
        + [f"{SITE}/b/{k}" for k in range(1, L - 199)]
    )
    # Номер находки есть и у срезанных потом: `/b/1` — находка номер 2L + 201.
    assert queue.snapshot() == FrontierState(
        start=START,
        limit=L,
        issued=(),
        in_flight=(),
        waiting=(
            ("/", 2, (0,), 0),
            *((f"/a/{k}", 3, (k,), None) for k in range(1, L + 201)),
            *((f"/b/{k}", 3, (2 * L + 200 + k,), None) for k in range(1, L - 199)),
        ),
        sections=((section_print("a"), 0), (section_print("b"), 0)),
        closed=(),
        seq=3 * L + 1,
        counters=((FULL, L),),
        end=None,
    )


def test_a590_path_text_stops_at_limit_times_2048() -> None:
    """A590, третий случай: лимит L, главная с L + 100 ссылками на разные пути по 2048 знаков —
    длинных путей встают L − 1, «очередь полна» — 101; выдано до конца L, конец «лимит L»."""
    longs = [f"/{k:04d}" + "a" * 2043 for k in range(L + 100)]
    assert {len(path) for path in longs} == {2048}
    site = {"/": "".join(a(path) for path in longs)}
    queue = Frontier(START, L, own, Robots())
    assert crawl(queue, site, stop=1) == items(("/", 2, 0))
    assert queue.snapshot() == FrontierState(
        start=START,
        limit=L,
        issued=("/",),
        in_flight=(),
        waiting=tuple((path, 4, (1, k), 1) for k, path in enumerate(longs[: L - 1], start=1)),
        sections=(),
        closed=(),
        seq=L,
        counters=((FULL, 101),),
        end=None,
    )
    assert crawl(queue, site) == items(*((path, 4, 1) for path in longs[: L - 1]))
    assert queue.end == f"лимит {L}"


DEPTH_SITE = {
    "/": a("/home-1") + a("/a"),
    "/a": a("/a-1") + a("/a-2") + a("/b") + a("/closed/x") + a("/doc.pdf"),
    "/b": a("/b-1") + a("/a-1"),
    "/home-1": a("/deep"),
}
DEPTH_ITEMS = items(
    ("/", 2, 0),
    ("/a", 3, 1),
    ("/b", 3, 2),
    ("/home-1", 4, 1),
    ("/a-1", 4, 2),
    ("/a-2", 4, 2),
    ("/deep", 4, 2),
    ("/b-1", 4, 3),
)


@pytest.mark.parametrize(("limit", "count", "end"), [(L, 8, ""), (7, 7, "лимит 7")])
def test_links_go_by_depth_not_by_order_of_finding(limit: int, count: int, end: str) -> None:
    """Края глубины: карта `/a`, `/b`, закрыт `/closed/` — `/a` получает
    глубину 1 ссылкой с главной, `/b` — 2 ссылкой с `/a`; ярус 4 — по глубине: при лимите 7 седьмой
    — `/deep` (глубина 2), а не найденный раньше `/b-1` (3); «повтор» — 3, «закрыт robots.txt» — 1,
    «не страница» — 1."""
    queue = Frontier(START, limit, own, Robots("/closed/"))
    queue.add_sitemap([f"{SITE}/a", f"{SITE}/b"])
    assert crawl(queue, DEPTH_SITE) == DEPTH_ITEMS[:count]
    assert queue.end == end
    assert queue.counters == {REPEAT: 3, CLOSED: 1, NOT_PAGE: 1}


def test_closed_map_path_is_asked_at_add_sitemap() -> None:
    """Край карты: закрыт `/closed/`, карта `/blog/a`, `/closed/b` — `allows` о
    `/closed/b` спрошен в `add_sitemap`, до первой `next()`, путь не ждёт, раздела у него нет;
    выдача `/`, `/blog/a`."""
    robots = Robots("/closed/")
    queue = Frontier(START, L, own, robots)
    queue.add_sitemap([f"{SITE}/blog/a", f"{SITE}/closed/b"])
    assert robots.asked == {START: 1, f"{SITE}/blog/a": 1, f"{SITE}/closed/b": 1}
    assert queue.snapshot() == FrontierState(
        start=START,
        limit=L,
        issued=(),
        in_flight=(),
        waiting=(("/", 2, (0,), 0), ("/blog/a", 3, (1,), None)),
        sections=((section_print("blog"), 0),),
        closed=(closed_print("/closed/b"),),
        seq=2,
        counters=((CLOSED, 1),),
        end=None,
    )
    assert crawl(queue, {}) == items(("/", 2, 0), ("/blog/a", 3, None))
    assert queue.end == ""


def test_closed_priority_path_is_asked_at_creation() -> None:
    """Край приоритетных: закрытая приоритетная — `allows` о ней спрошен при создании,
    путь не ждёт; выдача — открытая приоритетная и главная."""
    robots = Robots("/closed/")
    queue = Frontier(START, L, own, robots, ["/closed/p", "/x"])
    assert robots.asked == {f"{SITE}/closed/p": 1, f"{SITE}/x": 1, START: 1}
    assert queue.snapshot() == FrontierState(
        start=START,
        limit=L,
        issued=(),
        in_flight=(),
        waiting=(("/x", 1, (0,), None), ("/", 2, (1,), 0)),
        sections=(),
        closed=(closed_print("/closed/p"),),
        seq=2,
        counters=((CLOSED, 1),),
        end=None,
    )
    assert crawl(queue, {}) == items(("/x", 1, None), ("/", 2, 0))


def test_home_in_the_map_is_issued_once() -> None:
    """Край карты: карта `/`, `/a` — выдача `/`, `/a`, «повтор» — 1."""
    queue = Frontier(START, L, own, Robots())
    queue.add_sitemap([START, f"{SITE}/a"])
    assert crawl(queue, {}) == items(("/", 2, 0), ("/a", 3, None))
    assert queue.end == ""
    assert queue.counters == {REPEAT: 1}


def test_restore_keeps_the_limit_of_the_snapshot() -> None:
    """Край снимка: приоритетные `/p2`, `/p1`, карта `/s1`, `/s2`, меню главной
    `/m1`, `/m2`, лимит 5; снимок после открытия `/`, `restore` — дальше `/m1`, `/m2`, конец
    «лимит 5»; и из снимка после JSON."""
    queue = a582(5)
    head = crawl(queue, A582_SITE, stop=3)
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, Robots())
        assert [*head, *crawl(restored, A582_SITE)] == A582_ITEMS[:5]
        assert restored.end == "лимит 5"


def test_closed_home_ends_empty_with_nothing_issued() -> None:
    """Край главной: главная закрыта robots.txt, карты нет — выдано 0, конец пусто,
    «закрыт robots.txt» — 1; исход «запрещено» даёт не очередь, а Ч4.5."""
    queue = Frontier(START, L, own, Robots("/"))
    assert crawl(queue, {}) == []
    assert queue.snapshot() == FrontierState(
        start=START,
        limit=L,
        issued=(),
        in_flight=(),
        waiting=(),
        sections=(),
        closed=(closed_print("/"),),
        seq=0,
        counters=((CLOSED, 1),),
        end="",
    )


def test_path_with_double_slash_stays_on_the_start_host() -> None:
    """Край адреса (проба 2026-12-10): путь записи, начинающийся с `//` или `///`, остаётся на хосте
    старта — адрес выдачи и вопроса `allows` — склейка схемы и хоста `start` с путём; вопроса о
    другом хосте нет."""
    robots = Robots()
    queue = Frontier(START, L, own, robots)
    queue.add_sitemap([f"{SITE}//other.example/x", f"{SITE}///other.example/x"])
    assert crawl(queue, {"/": a(f"{SITE}//other.example/y")}) == [
        Item(START, "/", 2, 0),
        Item(f"{SITE}//other.example/x", "//other.example/x", 3, None),
        Item(f"{SITE}///other.example/x", "///other.example/x", 3, None),
        Item(f"{SITE}//other.example/y", "//other.example/y", 4, 1),
    ]
    assert robots.asked == {
        START: 2,
        f"{SITE}//other.example/x": 2,
        f"{SITE}///other.example/x": 2,
        f"{SITE}//other.example/y": 2,
    }


@pytest.mark.parametrize("limit", [-1, 2.0, True, "5", None])
def test_limit_must_be_an_int_from_1(limit: Any) -> None:
    """Край создания (In scope п. 2): лимит — целое от 1, иное — отказ создания."""
    with pytest.raises(ValueError, match="лимит"):
        Frontier(START, limit, own, Robots())


def test_start_must_be_an_own_page() -> None:
    """Край создания: `start` — своя страница аудита по `own`; чужой хост — отказ создания."""
    with pytest.raises(ValueError, match="начало"):
        Frontier("https://other.example/", L, own, Robots())


def test_home_is_the_path_of_start_with_its_host() -> None:
    """Край главной: главная — путь `start` (среди приоритетных — глубина 0), адрес выдачи — схема
    и хост `start` с путём."""
    queue = Frontier("https://www.site.example/ru/", L, own, Robots(), ["/ru/"])
    assert crawl(queue, {"/ru/": a("/ru/a")}) == [
        Item("https://www.site.example/ru/", "/ru/", 1, 0),
        Item("https://www.site.example/ru/a", "/ru/a", 4, 1),
    ]


def test_menu_of_another_page_goes_to_tier_4() -> None:
    """Край меню (In scope п. 2): в ярус 2 — меню только главной; меню другой страницы — ярус 4 с
    глубиной страницы + 1."""
    site = {"/": a("/a"), "/a": f"<nav>{a('/n')}</nav>"}
    queue = Frontier(START, L, own, Robots())
    assert crawl(queue, site) == items(("/", 2, 0), ("/a", 4, 1), ("/n", 4, 2))


def test_waiting_priority_path_takes_the_depth_of_a_link() -> None:
    """Край глубины (In scope п. 2): ждущая приоритетная, найденная ссылкой с главной, — глубина 1,
    ярус тот же; находка — «повтор»."""
    queue = Frontier(START, L, own, Robots(), ["/", "/p"])
    assert crawl(queue, {"/": a("/p")}) == items(("/", 1, 0), ("/p", 1, 1))
    assert queue.counters == {REPEAT: 1}


def test_lift_and_new_key_are_not_repeats() -> None:
    """Край счёта: подъём ждущего в ярус меню и новый ключ яруса 4 с меньшей глубиной — не
    «повтор»."""
    queue = Frontier(START, L, own, Robots(), ["/a"])
    crawl(queue, {"/a": a("/k"), "/": f"<nav>{a('/k')}</nav>"})
    assert queue.counters == {}
    queue = Frontier(START, L, own, Robots(), ["/p"])
    crawl(queue, {"/p": a("/c"), "/": a("/c")})
    assert queue.counters == {}


def test_closed_past_two_limits_asks_allows_again() -> None:
    """Край памяти закрытых (In scope п. 2): отпечатков — не больше двух лимитов; закрытый сверх
    них, найденный снова, снова спрашивает `allows` и снова входит в счёт, прочие — «повтор»."""
    robots = Robots("/c")
    queue = Frontier(START, 1, own, robots)
    closed = [f"{SITE}/c{k}" for k in (1, 2, 3)]
    queue.add_sitemap(closed)
    queue.add_sitemap(closed)
    assert robots.asked == {START: 1, closed[0]: 1, closed[1]: 1, closed[2]: 2}
    assert queue.snapshot() == FrontierState(
        start=START,
        limit=1,
        issued=(),
        in_flight=(),
        waiting=(("/", 2, (0,), 0),),
        sections=(),
        closed=(closed_print("/c1"), closed_print("/c2")),
        seq=1,
        counters=((CLOSED, 4), (REPEAT, 2)),
        end=None,
    )


def test_opened_of_a_path_not_in_flight_is_refused() -> None:
    """Край `opened`: ссылки — только у выданной без `opened`; открытая второй раз и невыданная —
    `KeyError`."""
    queue = Frontier(START, L, own, Robots())
    crawl(queue, {}, stop=1)
    nothing = PageLinks((), (), {}, ())
    for path in ("/", "/never"):
        with pytest.raises(KeyError):
            queue.opened(path, nothing)


def test_in_flight_page_opened_after_restore_is_not_issued_again() -> None:
    """Край снимка (In scope п. 2): выданная без `opened` до обрыва и открытая после `restore` до
    первой `next()` снова не выдаётся — выдача идёт дальше тем же порядком, что без обрыва; и из
    снимка после JSON."""
    whole = a582()
    crawl(whole, A582_SITE)
    queue = a582()
    head = crawl(queue, A582_SITE, stop=3)
    fourth = queue.next()
    assert fourth is not None
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, Robots())
        restored.opened(fourth.path, page_links(A582_SITE.get(fourth.path, ""), fourth.url))
        assert [*head, fourth, *crawl(restored, A582_SITE)] == A582_ITEMS
        assert restored.snapshot() == whole.snapshot()


def test_links_lifted_by_the_home_menu_leave_the_link_heap_in_order() -> None:
    """Край кучи яруса 4 (In scope п. 2): ссылки `/k0`…`/k80` приоритетной `/p` ждут в ярусе 4 без
    глубины; меню главной поднимает в ярус 2 четыре из каждых пяти, пятые главная находит вне меню
    в обратном порядке — глубина 1 с новым номером; старые места кучи вычищаются, порядок яруса 4 —
    по глубине и номеру: пятые — в порядке находки, затем `/n` (разбор T0 2026-12-10)."""
    keys = [f"/k{k}" for k in range(81)]
    lifted = [key for k, key in enumerate(keys) if k % 5 != 1]
    fifths = [key for k, key in enumerate(keys) if k % 5 == 1][::-1]
    home = f"<nav>{''.join(map(a, lifted))}</nav>{''.join(map(a, fifths))}{a('/n')}"
    queue = Frontier(START, L, own, Robots(), ["/p"])
    tier_4 = ((key, 4, 1) for key in [*fifths, "/n"])
    expected = items(("/p", 1, None), ("/", 2, 0), *((key, 2, 1) for key in lifted), *tier_4)
    assert crawl(queue, {"/p": "".join(map(a, keys)), "/": home}) == expected
    assert queue.counters == {}


def test_long_section_is_issued_in_map_order_and_restored_after_its_head_moved() -> None:
    """Край длинного раздела (In scope п. 2): карта из ста страниц одного раздела — выдача главной и
    всех ста по порядку карты; снимок после 70 выданных — `restore` выдаёт остаток тем же порядком,
    в конце — то же состояние, что без обрыва; и из снимка после JSON."""
    pages = [f"/blog/{k}" for k in range(100)]

    def made() -> Frontier:
        queue = Frontier(START, L, own, Robots())
        queue.add_sitemap([SITE + path for path in pages])
        return queue

    expected = items(("/", 2, 0), *((path, 3, None) for path in pages))
    whole = made()
    assert crawl(whole, {}) == expected
    queue = made()
    head = crawl(queue, {}, stop=70)
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, Robots())
        assert [*head, *crawl(restored, {})] == expected
        assert restored.snapshot() == whole.snapshot()


def test_issue_after_an_empty_end_clears_the_end() -> None:
    """Край конца (decisions 2026-12-10): `next()` — `None` с концом пусто, пока выданная главная не
    открыта; после `opened()` с ссылкой `/x` выдача идёт дальше и причина конца снова `None`, затем
    — снова пусто."""
    queue = Frontier(START, L, own, Robots())
    assert queue.next() == Item(START, "/", 2, 0)
    assert (queue.next(), queue.end) == (None, "")
    queue.opened("/", page_links(a("/x"), START))
    assert (queue.next(), queue.end) == (Item(f"{SITE}/x", "/x", 4, 1), None)
    assert (queue.next(), queue.end) == (None, "")


def test_path_closed_before_issue_adds_nothing_to_its_section_count() -> None:
    """Край круга: карта `/a/1`, `/b/1`, `/a/2`, `/b/2`, robots.txt закрыл
    `/a/1` после находки — его раздел счёта выдачи не получает, и следующей идёт `/a/2`, а не
    `/b/1`; «закрыт robots.txt» — 1."""
    queue = Frontier(START, L, own, Robots(late=["/a/1"]))
    queue.add_sitemap([f"{SITE}/a/1", f"{SITE}/b/1", f"{SITE}/a/2", f"{SITE}/b/2"])
    expected = items(("/", 2, 0), ("/a/2", 3, None), ("/b/1", 3, None), ("/b/2", 3, None))
    assert crawl(queue, {}) == expected
    assert queue.counters == {CLOSED: 1}
