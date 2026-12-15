"""Очередь адресов (Ч4.3в): четыре свойства шире строк примеров (In scope п. 2; hypothesis,
`deadline=None`) — круг разделов, «один путь — один раз», лимит и конец, снимок в любой точке.
Стратегия — случайные карты по разделам и графы ссылок с меню, подъёмом ждущего из меню, закрытыми
robots.txt путями и лимитами до `WIDE_LIMIT`. Примеры и края — `test_crawl_frontier.py`, сайт и
обход —
`frontier_site.py`."""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Iterator

import pytest
from frontier_site import FULL, SITE, START, Robots, a, crawl, own, through_json, turns
from hang_guard import no_hang, watch_of
from hypothesis import given, settings
from hypothesis import strategies as st

from ai_geo_audit.crawl.frontier import Frontier


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: порча цикла очереди падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


#: Пути свойств: главная и четыре раздела по шесть страниц.
PATHS = ("/", *(f"/s{part}/{page}" for part in range(4) for page in range(6)))
#: Лимиты свойств: чаще малые — срабатывают пределы ярусов и срез, реже — до широкого края.
SMALL_LIMIT, WIDE_LIMIT = 5, 50


@dataclasses.dataclass(frozen=True)
class Site:
    """Сайт свойства: ссылки страниц (путь и «в меню ли»), карта, приоритетные, пути, закрытые
    robots.txt с находки (`closed`) и после неё (`late`), лимит."""

    links: dict[str, list[tuple[str, bool]]]
    sitemap: list[str]
    priority: list[str]
    closed: frozenset[str]
    late: frozenset[str]
    limit: int

    def pages(self) -> dict[str, str]:
        """HTML страниц: ссылка в меню — в своём `<nav>`."""
        return {
            page: "".join(f"<nav>{a(path)}</nav>" if menu else a(path) for path, menu in found)
            for page, found in self.links.items()
        }

    def build(self) -> tuple[Frontier, Robots]:
        """Очередь сайта со своим `allows`; карта — до первой `next()`."""
        robots = Robots(paths=self.closed, late=self.late)
        queue = Frontier(START, self.limit, own, robots, self.priority)
        queue.add_sitemap([SITE + path for path in self.sitemap])
        return queue, robots


@st.composite
def sites(draw: st.DrawFn, *, closing: bool = True) -> Site:
    """Случайный сайт: граф ссылок с меню, карта по разделам, у главной — меню из страниц карты
    (подъём ждущего), закрытые с находки и после неё пути, лимит до `WIDE_LIMIT` и чаще до
    `SMALL_LIMIT` — срабатывают пределы ярусов и срез яруса 3. `closing` — ещё и сайты, где
    robots.txt после находки закрыл всё, кроме главной и немногих, при лимите от 2 до
    `SMALL_LIMIT`: без них конца «пределы очереди» не бывает (проба
    2026-12-10, `property_coverage`)."""
    path = st.sampled_from(PATHS)
    found = st.lists(st.tuples(path, st.booleans()), max_size=6)
    shut = closing and draw(st.booleans())
    sitemap = draw(st.lists(path, max_size=30))
    lifted = draw(st.lists(st.sampled_from(sitemap), max_size=4)) if sitemap else []
    links = draw(st.dictionaries(path, found))
    home = st.lists(st.tuples(path, st.booleans()), max_size=12 if shut else 6)
    links["/"] = [(page, True) for page in lifted] + draw(home)
    if shut:
        late = frozenset(PATHS) - draw(st.frozensets(path, max_size=4)) - {"/"}
        limit = draw(st.integers(2, SMALL_LIMIT))
    else:
        late = draw(st.frozensets(path, max_size=3))
        limit = draw(st.one_of(st.integers(1, SMALL_LIMIT), st.integers(1, WIDE_LIMIT)))
    return Site(
        links=links,
        sitemap=sitemap,
        priority=draw(st.lists(path, max_size=3, unique=True)),
        closed=draw(st.frozensets(path, max_size=3)),
        late=late,
        limit=limit,
    )


@settings(max_examples=300, deadline=None)
@given(site=sites(closing=False))
def test_sections_take_turns_for_any_map(site: Site) -> None:
    """Свойство круга разделов (In scope п. 2): любая карта с подъёмом из меню главной,
    закрытыми путями и срезом яруса 3 — после каждой выданной из яруса 3 число выданных из него
    страниц разделов, где ещё ждут страницы, разнится не больше чем на одну. Примеров 300: ярус 3
    из двух разделов и больше — у каждого седьмого (проба 2026-12-10, `property_coverage`)."""
    queue, _robots = site.build()
    turns(queue, site.pages())


@settings(deadline=None)
@given(site=sites())
def test_each_path_is_issued_once_for_any_graph(site: Site) -> None:
    """Свойство «один путь — один раз» (In scope п. 2): любой граф ссылок с меню, карта и
    приоритетные — путь выдан не больше одного раза, адрес — `https://site.example` с путём."""
    queue, _robots = site.build()
    issued = crawl(queue, site.pages())
    assert len({item.path for item in issued}) == len(issued)
    assert all(item.url == SITE + item.path for item in issued)


@settings(deadline=None)
@given(site=sites())
def test_issued_within_the_limit_and_every_open_path_on_empty_end(site: Site) -> None:
    """Свойство лимита и конца (In scope п. 2): выдано не больше лимита; «лимит N» — выдано N;
    «пределы очереди» — «очередь полна» больше нуля; конец пусто — выдан каждый найденный путь,
    который robots.txt не закрыл."""
    queue, _robots = site.build()
    issued = crawl(queue, site.pages())
    paths = {item.path for item in issued}
    found = {"/", *site.priority, *site.sitemap}
    found |= {link for path in paths for link, _menu in site.links.get(path, [])}
    assert len(issued) <= site.limit
    if queue.end == "":
        assert paths == found - site.closed - site.late
    elif queue.end == "пределы очереди":
        assert queue.counters[FULL] > 0
    else:
        assert (queue.end, len(issued)) == (f"лимит {site.limit}", site.limit)


@settings(deadline=None)
@given(site=sites(), cut=st.integers(0, 50), between=st.booleans())
def test_snapshot_at_any_point_continues_the_same_order(
    site: Site, cut: int, between: bool
) -> None:
    """Свойство снимка (In scope п. 2): снимок в случайной точке — после открытия или между
    `next()` и `opened()` — `restore` выдаёт остаток тем же порядком, и из снимка после JSON;
    `restore(s).snapshot() == s`, в конце — то же состояние, что без обрыва."""
    pages = site.pages()
    whole, _robots = site.build()
    expected = crawl(whole, pages)
    queue, robots = site.build()
    head = crawl(queue, pages, stop=cut)
    if between:
        queue.next()
    saved = queue.snapshot()
    for state in (saved, through_json(saved)):
        restored = Frontier.restore(state, own, copy.deepcopy(robots))
        assert restored.snapshot() == saved
        assert [*head, *crawl(restored, pages)] == expected
        assert restored.snapshot() == whole.snapshot()
