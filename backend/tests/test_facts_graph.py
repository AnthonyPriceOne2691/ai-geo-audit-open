"""Граф ссылок (A1147, A1148, A1930, A1931): `GraphBuild` над записанными страницами — без базы.
Страница графа — путь, прочитана ли она, путь цели перенаправления на другую страницу сайта и свои
ссылки фактов `raw` (`links.internal`); `whole` — обойдено всё, и списки ссылок целы."""

from __future__ import annotations

import tracemalloc
from collections.abc import Sequence
from typing import Any

import pytest

from ai_geo_audit.facts import graph as graph_mod
from ai_geo_audit.facts.graph import GraphBuild, GraphPage, LinkGraph, Node, links_whole

MIB = 1024 * 1024


def read(path: str, *links: str) -> GraphPage:
    """Прочитанная страница со своими ссылками по порядку."""
    return GraphPage(path, read=True, target=None, links=links)


def moved(path: str, target: str) -> GraphPage:
    """Перенаправление на другую страницу сайта: строка пути запроса, ссылок нет."""
    return GraphPage(path, read=False, target=target, links=())


def link_graph(pages: Sequence[GraphPage], *, priority: Sequence[str], whole: bool) -> LinkGraph:
    """Граф страниц по порядку: пути — заранее, страницы — по одной, как у поставщика."""
    build = GraphBuild(page.path for page in pages)
    for page in pages:
        build.add(page)
    return build.done(priority=priority, whole=whole)


def depths(graph: LinkGraph, *paths: str) -> list[int | None]:
    """Глубины путей по порядку; узла нет — «ничего»."""
    return [None if (node := graph.node(path)) is None else node.depth for path in paths]


def test_a1147_depth_inbound_orphans() -> None:
    """A1147: `/` → `/a`, `/a` → `/b` и на себя, `/b` → `/c`, `/c` → `/a`; `/d` прочитана, ссылок
    на неё нет; приоритетный `/q` прочитан, ссылок на него нет. Глубины 0, 1, 2, 3; у `/d` и `/q`
    глубины нет, `/d` — сирота, `/q` — нет; входящих у `/a` — 2 (`/` и `/c`): ссылка на себя не в
    счёте; у `/` — 0, но главная не сирота."""
    pages = [
        read("/", "/a"),
        read("/a", "/b", "/a"),
        read("/b", "/c"),
        read("/c", "/a"),
        read("/d"),
        read("/q"),
    ]
    graph = link_graph(pages, priority=["/q"], whole=True)
    assert [graph.node(path) for path in ("/", "/a", "/b", "/c", "/d", "/q")] == [
        Node(depth=0, inbound=0, orphan=False),
        Node(depth=1, inbound=2, orphan=False),
        Node(depth=2, inbound=1, orphan=False),
        Node(depth=3, inbound=1, orphan=False),
        Node(depth=None, inbound=0, orphan=True),
        Node(depth=None, inbound=0, orphan=False),
    ]
    assert (graph.node("/none"), graph.uncrawled) == (None, 0)


def test_a1148_redirect_costs_no_click() -> None:
    """A1148: `/` → `/old`, `/old` — перенаправление на `/new` (две строки Ч4.4), `/new` → `/z`,
    записи `/z` нет. `/old` и `/new` — глубина 1: шаг перенаправления — 0 кликов; ссылка на `/old` —
    входящая и для `/new`; `/z` — в `uncrawled` 1, узла у него нет. Второй аудит: `/` ссылается на
    `/a`, затем на `/old`, `/a` → `/new`, `/old` — перенаправление на `/new`: `/new` — глубина 1, а
    не 2: через `/a` он встречен раньше, но путь через перенаправление короче; входящих — 2."""
    first = link_graph(
        [read("/", "/old"), moved("/old", "/new"), read("/new", "/z")], priority=[], whole=True
    )
    second = link_graph(
        [read("/", "/a", "/old"), read("/a", "/new"), moved("/old", "/new"), read("/new")],
        priority=[],
        whole=True,
    )
    assert (depths(first, "/old", "/new"), first.node("/z"), first.uncrawled) == ([1, 1], None, 1)
    assert first.node("/new") == Node(depth=1, inbound=1, orphan=False)
    assert depths(second, "/a", "/old", "/new") == [1, 1, 1]
    assert second.node("/new") == Node(depth=1, inbound=2, orphan=False)


def test_a1148_link_to_redirect_is_inbound_for_its_target() -> None:
    """A1148, третий аудит: `/` → `/old` и `/r1`; `/old` — перенаправление на `/new`, `/new` →
    `/old` — ссылка на себя; `/lost` без ссылок на него — перенаправление на `/gone`: само
    перенаправление входящей не даёт, `/gone` — сирота; `/r1` и `/r2` ведут друг на друга — счёт
    кончается, у обоих по 1."""
    pages = [
        read("/", "/old", "/r1"),
        moved("/old", "/new"),
        read("/new", "/old"),
        moved("/lost", "/gone"),
        read("/gone"),
        moved("/r1", "/r2"),
        moved("/r2", "/r1"),
    ]
    graph = link_graph(pages, priority=[], whole=True)
    assert [graph.node(path) for path in ("/new", "/gone", "/r1", "/r2")] == [
        Node(depth=1, inbound=1, orphan=False),
        Node(depth=None, inbound=0, orphan=True),
        Node(depth=1, inbound=1, orphan=False),
        Node(depth=1, inbound=1, orphan=False),
    ]


def test_a1148_main_page_that_redirects() -> None:
    """A1148, четвёртый аудит: `/` — перенаправление на `/ru/`, `/ru/` → `/about`, `/about` —
    перенаправление на `/about/`. `/ru/` — глубина 0 и не сирота, хотя ссылок на неё нет; у
    `/about/` — входящая через `/about`."""
    pages = [
        moved("/", "/ru/"),
        moved("/about", "/about/"),
        read("/about/"),
        read("/ru/", "/about"),
    ]
    graph = link_graph(pages, priority=[], whole=True)
    assert [graph.node(path) for path in ("/ru/", "/about/")] == [
        Node(depth=0, inbound=0, orphan=False),
        Node(depth=1, inbound=1, orphan=False),
    ]


@pytest.mark.parametrize("links", [["/a"], ["/a", "/c"]], ids=["на первую", "и на последнюю"])
@pytest.mark.parametrize(
    "steps",
    [[moved("/a", "/c")], [moved("/a", "/b"), moved("/b", "/c")]],
    ids=["цель сразу конечная", "две строки подряд"],
)
def test_link_reaches_the_end_of_a_redirect_chain(steps: list[GraphPage], links: list[str]) -> None:
    """Сверх примеров: `/a` → `/b` → `/c` — два перенаправления, ссылка на `/a`. Запись Ч4.4
    ставит целью `/a` сразу конечный адрес; записан и `/b` своей строкой — счёт идёт по целям до
    конца. У `/c` входящая одна и тогда, когда `/` ссылается и на неё саму."""
    graph = link_graph([read("/", *links), *steps, read("/c")], priority=[], whole=True)
    assert graph.node("/c") == Node(depth=1, inbound=1, orphan=False)


def test_target_of_a_priority_redirect_is_not_an_orphan() -> None:
    """П. 10: приоритетный `/q` перенаправляет на `/q/`, ссылок нет ни на один — `/q/` не сирота;
    `/d` без ссылок — сирота."""
    pages = [read("/"), read("/d"), moved("/q", "/q/"), read("/q/")]
    graph = link_graph(pages, priority=["/q"], whole=True)
    assert [graph.node(path) for path in ("/d", "/q/")] == [
        Node(depth=None, inbound=0, orphan=True),
        Node(depth=None, inbound=0, orphan=False),
    ]


def test_graph_without_main_page_has_no_depths() -> None:
    """Сверх примеров: записи главной `/` нет — глубины нет ни у кого; ссылки на чужое и пустой
    список страниц — граф без узлов."""
    graph = link_graph([read("/a", "/b"), read("/b")], priority=[], whole=True)
    assert [graph.node(path) for path in ("/a", "/b")] == [
        Node(depth=None, inbound=0, orphan=True),
        Node(depth=None, inbound=1, orphan=False),
    ]
    empty = link_graph([], priority=[], whole=True)
    assert (empty.node("/"), empty.uncrawled) == (None, 0)


def test_a1930_partial_graph_keeps_only_found_links() -> None:
    """A1930: граф неполон — у `/b` без найденных ссылок входящие и «сирота» неизвестны, у главной
    и приоритетной `/q` тоже; у `/a` входящая найдена: 1, не сирота. Глубины и `uncrawled` — как в
    целом графе, числа сирот нет."""
    pages = [read("/", "/a", "/x"), read("/a"), read("/b"), read("/q")]
    graph = link_graph(pages, priority=["/q"], whole=False)
    assert [graph.node(path) for path in ("/", "/a", "/b", "/q")] == [
        Node(depth=0, inbound=None, orphan=None),
        Node(depth=1, inbound=1, orphan=False),
        Node(depth=None, inbound=None, orphan=None),
        Node(depth=None, inbound=None, orphan=None),
    ]
    assert (graph.orphans, graph.uncrawled) == (None, 1)


def test_a1931_unrecorded_page_keeps_graph_whole() -> None:
    """A1931: ссылка на `/x` без записи (закрыт robots.txt) — в счёт `uncrawled`, вывод о `/b`
    остаётся: входящих 0, сирота."""
    graph = link_graph([read("/", "/a", "/x"), read("/a"), read("/b")], priority=[], whole=True)
    assert graph.node("/b") == Node(depth=None, inbound=0, orphan=True)
    assert (graph.orphans, graph.uncrawled) == (1, 1)


def test_graph_holds_numbers_not_links() -> None:
    """Сверх примеров: 400 страниц по 300 ссылок друг на друга. Ссылки отданной страницы граф не
    держит: пик сборки — до 2 МиБ, а строки этих ссылок весят больше 8 МиБ."""
    paths = [f"/katalog/razdel/tovar-s-dlinnym-nazvaniem-{at}/" for at in range(400)]
    tracemalloc.start()
    try:
        build = GraphBuild(paths)
        for at, path in enumerate(paths):
            links = [
                f"/katalog/razdel/tovar-s-dlinnym-nazvaniem-{(at + k) % 400}/" for k in range(300)
            ]
            build.add(read(path, *links))
        graph = build.done(priority=[], whole=True)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert (graph.node(paths[0]), peak < 2 * MIB) == (Node(None, 299, False), True)


def test_uncrawled_count_stops_at_its_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Сверх примеров: разных путей без записи больше предела — счёт стоит на нём, повтор пути его
    не двигает."""
    monkeypatch.setattr(graph_mod, "UNCRAWLED_MAX", 2)
    pages = [read("/", "/x", "/x", "/a"), read("/a", "/x", "/y")]
    assert link_graph(pages, priority=[], whole=True).uncrawled == 2
    assert link_graph([*pages, read("/b", "/z")], priority=[], whole=True).uncrawled == 2


@pytest.mark.parametrize(
    ("page", "whole"),
    [
        ({}, True),
        ({"cut": ["хосты", "JSON-LD", "заголовки"]}, True),
        ({"cut": ["ссылки"]}, False),
        ({"cut": ["текст"]}, False),
        ({"cut": ["картинки", "links"]}, False),
        ({"truncated": True}, False),
        ({"parsed": False}, False),
        ({"read": False, "parsed": False, "truncated": True}, True),
    ],
    ids=["целая", "чужие хосты", "ссылки", "текст", "ключ links", "тело", "без фактов", "файл"],
)
def test_a1930_links_whole(page: dict[str, Any], whole: bool) -> None:
    """A1930: список ссылок прочитанной страницы неполон — признак «ссылки», «текст» или снятый ключ
    `links`, усечённое тело, строки фактов нет или она — сбой. Чужие хосты сверх предела свои ссылки
    не режут (A1932); у непрочитанной ссылок нет — усечённый файл граф неполным не делает."""
    seen: dict[str, Any] = {"read": True, "parsed": True, "truncated": False, "cut": []}
    assert links_whole(**{**seen, **page}) is whole
