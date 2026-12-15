"""Сайт и обход для тестов очереди (Ч4.3в), общие для примеров (`test_crawl_frontier.py`), краёв
(`test_crawl_frontier_edges.py`) и свойств (`test_crawl_frontier_properties.py`): адрес и начало
сайта, причины счётчиков, лимит L, `allows` со счётом вопросов (L372), `own` аудита, ссылка `<a>`,
ожидаемая выдача, отпечатки снимка, обход до конца и обход с судом круга разделов (A583), снимок
после JSON."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

import params_sample

from ai_geo_audit.audits.address import PageRefusal, page_path
from ai_geo_audit.crawl.frontier import Frontier, FrontierState, Item
from ai_geo_audit.crawl.links import page_links

SITE = "https://site.example"
START = f"{SITE}/"
REPEAT = "повтор"
CLOSED = "закрыт robots.txt"
NOT_PAGE = "не страница"
FULL = "очередь полна"
#: L — наименьший вариант лимита страниц набора `ONE` (обозначения спеки), а не число. Тесты
#: фронтира вычитают из L до 200 (срез `/b` — L − 200 путей): наименьший вариант обоих наборов
#: больше.
L = min(params_sample.ONE.page_limits)
assert min(params_sample.ONE.page_limits + params_sample.TWO.page_limits) > 200


class Robots:
    """`allows` теста со счётом вопросов по адресу (L372): закрыты пути с началом из `starts` и
    пути из `paths`; путь из `late` открыт при первом вопросе и закрыт при следующих — robots.txt
    сменился после находки."""

    def __init__(self, *starts: str, paths: Iterable[str] = (), late: Iterable[str] = ()) -> None:
        self.starts = list(starts)
        self.paths = frozenset(paths)
        self.late = frozenset(late)
        self.asked: Counter[str] = Counter()

    def __call__(self, url: str) -> bool:
        self.asked[url] += 1
        path = url.removeprefix(SITE)
        changed = path in self.late and self.asked[url] > 1
        return not (changed or path in self.paths or path.startswith(tuple(self.starts)))


def own(url: str) -> str | PageRefusal:
    """`own` аудита: `page_path` с каноном `site.example`."""
    return page_path(url, "site.example")


def a(href: str) -> str:
    """Ссылка `<a>` с адресом `href`."""
    return f'<a href="{href}">ссылка</a>'


def items(*rows: tuple[str, int, int | None]) -> list[Item]:
    """Ожидаемая выдача: путь, ярус и глубина; адрес — `https://site.example` с путём."""
    return [Item(SITE + path, path, tier, depth) for path, tier, depth in rows]


def section_print(name: str) -> str:
    """Раздел в снимке — отпечаток имени, blake2b в 8 байт."""
    return hashlib.blake2b(name.encode(), digest_size=8).hexdigest()


def closed_print(path: str) -> str:
    """Закрытый путь в снимке — отпечаток, blake2b в 16 байт (In scope п. 2)."""
    return hashlib.blake2b(path.encode(), digest_size=16).hexdigest()


def crawl(queue: Frontier, site: Mapping[str, str], stop: int | None = None) -> list[Item]:
    """Выдача до конца или до `stop` выданных: каждая выданная открывается ссылками своей страницы
    из `site`, нет страницы — без ссылок."""
    issued: list[Item] = []
    while len(issued) != stop and (item := queue.next()) is not None:
        issued.append(item)
        queue.opened(item.path, page_links(site.get(item.path, ""), item.url))
    return issued


def section(path: str) -> str:
    """Раздел — первый сегмент пути до `?`: `/blog/a` — `blog`, `/` и `/?p=1` — корень."""
    return path.partition("?")[0].split("/")[1]


def turns(queue: Frontier, site: Mapping[str, str]) -> list[Item]:
    """`crawl` с судом круга (A583): после каждой выданной из яруса 3 число выданных из него страниц
    разделов, где ещё ждут страницы яруса 3, разнится не больше чем на одну."""
    issued: list[Item] = []
    given_by: Counter[str] = Counter()
    while (item := queue.next()) is not None:
        issued.append(item)
        if item.tier == 3:
            given_by[section(item.path)] += 1
            left = {section(row[0]) for row in queue.snapshot().waiting if row[1] == 3}
            counts = [given_by[name] for name in left]
            assert not counts or max(counts) - min(counts) <= 1, (issued, given_by)
        queue.opened(item.path, page_links(site.get(item.path, ""), item.url))
    return issued


def through_json(state: FrontierState) -> dict[str, Any]:
    """Снимок после JSON — словарь, списки вместо кортежей: так он вернётся из базы Ч4.5."""
    return dict(json.loads(json.dumps(dataclasses.asdict(state))))
