"""Граф ссылок аудита (Ч5.2б): глубина клика, входящие, сироты и ссылки на незаписанное.

Узлы — пути записанных страниц; рёбра — свои ссылки фактов `raw` (вес 1) и перенаправление строки
Ч4.4 на другую страницу сайта (путь запроса → путь цели, вес 0). Глубина — кратчайший путь от `/`
обходом в ширину с очередью о двух концах: ребро веса 0 — в начало очереди; недостижимая — глубины
нет. Входящие — число разных записанных страниц со ссылкой на эту, без самой себя; ссылка на путь с
перенаправлением — входящая и для его цели, само перенаправление входящей не даёт. Сирота —
прочитанная страница без входящих; главная, приоритетные пути и цели их перенаправлений сиротами не
считаются. Ссылка на путь без записи — в счёт `uncrawled` (разных путей, до `UNCRAWLED_MAX`).
Память — массивы целых: ссылки страницы становятся номерами сразу, строк граф не держит — у большого
сайта они весят больше лимита копии воркера. Поэтому пути записанных страниц известны до первой
ссылки.

Граф неполон, когда обойдено не всё или у прочитанной страницы список ссылок неполон: ссылка могла
стоять на странице, которую не обошли, или в отрезанном хвосте. Найденные входящие известны и тогда;
входящие 0 и «сирота» — неизвестны, числа сирот нет.
"""

from __future__ import annotations

import hashlib
from array import array
from collections import deque
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, NamedTuple

#: Глубины нет — недостижимая страница.
_FAR: Final = -1
_MAIN: Final = "/"
#: Разных путей без записи в счёте — не больше: дальше счёт стоит, а память не растёт.
UNCRAWLED_MAX: Final = 200_000
#: Признаки обрезки фактов, при которых свои ссылки страницы могут быть неполны.
CUT_LINKS: Final = frozenset({"ссылки", "текст", "links"})


class GraphPage(NamedTuple):
    """Записанная страница: путь, прочитана ли, путь цели перенаправления, свои ссылки."""

    path: str
    read: bool
    target: str | None
    links: Sequence[str]


class Node(NamedTuple):
    """Узел графа: глубина в кликах (нет — недостижима), входящие, сирота ли; в неполном графе у
    узла без найденных входящих оба — «неизвестно»."""

    depth: int | None
    inbound: int | None
    orphan: bool | None


@dataclass(frozen=True, slots=True)
class LinkGraph:
    """Граф аудита: номер узла по пути и массивы глубин, входящих и сирот; `uncrawled` — число
    разных путей без записи, на которые есть ссылка; `whole` — граф полон."""

    index: Mapping[str, int]
    depth: array[int]
    inbound: array[int]
    orphan: bytearray
    uncrawled: int
    whole: bool

    @property
    def orphans(self) -> int | None:
        """Число сирот; в неполном графе — неизвестно."""
        return sum(self.orphan) if self.whole else None

    def node(self, path: str) -> Node | None:
        """Узел пути; путь без записи — «ничего»."""
        at = self.index.get(path)
        if at is None:
            return None
        depth = None if self.depth[at] == _FAR else self.depth[at]
        if not self.whole and self.inbound[at] == 0:
            return Node(depth, None, None)
        return Node(depth, self.inbound[at], bool(self.orphan[at]))


def links_whole(*, read: bool, parsed: bool, truncated: bool, cut: Collection[str]) -> bool:
    """Цел ли список ссылок записанной страницы: у непрочитанной ссылок нет; у прочитанной факты
    есть, тело не усечено, и среди признаков обрезки нет тех, что режут свои ссылки."""
    return not read or (parsed and not truncated and CUT_LINKS.isdisjoint(cut))


class GraphBuild:
    """Сборка графа по страницам потоком: `paths` — пути всех записанных страниц, по порядку."""

    def __init__(self, paths: Iterable[str]) -> None:
        self.index = {path: at for at, path in enumerate(paths)}
        size = len(self.index)
        self.read, self.target = bytearray(size), array("q", [_FAR]) * size
        self.starts, self.ends = array("q", [0]) * size, array("i")
        self.counts = array("q", [0]) * size
        self.missing: set[int] = set()

    def add(self, page: GraphPage) -> None:
        """Страница графа — один раз на путь: ссылки — номерами узлов, без повторов и самой себя;
        ссылка на путь без записи — дайджестом."""
        at = self.index[page.path]
        linked: set[int] = set()
        for link in page.links:
            end = self.index.get(link)
            if end is None:
                self._miss(link)
            elif end != at:
                linked.add(end)
        self.starts[at], self.counts[at] = len(self.ends), len(linked)
        self.ends.extend(sorted(linked))
        self.read[at] = page.read
        target = None if page.target is None else self.index.get(page.target)
        if target is not None and target != at:
            self.target[at] = target

    def _miss(self, link: str) -> None:
        if len(self.missing) < UNCRAWLED_MAX:
            self.missing.add(int.from_bytes(hashlib.blake2b(link.encode(), digest_size=8).digest()))

    def done(self, *, priority: Iterable[str], whole: bool) -> LinkGraph:
        """Граф: глубина от `/`, входящие, сироты; `whole` — обойдено всё, и списки ссылок целы."""
        kept, inbound = self.reached((*priority, _MAIN)), self._inbound()
        orphan = bytearray(
            read and not inbound[at] and at not in kept for at, read in enumerate(self.read)
        )
        depth = self._depths(self.index.get(_MAIN))
        return LinkGraph(self.index, depth, inbound, orphan, len(self.missing), whole)

    def reached(self, paths: Iterable[str]) -> set[int]:
        """Узлы путей и целей их перенаправлений до конечной; путь без записи узла не даёт. Цели
        известны, когда отданы все страницы."""
        return self._ends(at for path in paths if (at := self.index.get(path)) is not None)

    def _inbound(self) -> array[int]:
        """Входящие узлов: страница со ссылкой — в счёт и пути ссылки, и целей его перенаправлений,
        один раз на узел и не себе самой."""
        inbound = array("q", [0]) * len(self.index)
        for at in range(len(self.index)):
            for end in self._ends(self._linked(at)):
                if end != at:
                    inbound[end] += 1
        return inbound

    def _linked(self, at: int) -> array[int]:
        """Узлы ссылок страницы."""
        return self.ends[self.starts[at] : self.starts[at] + self.counts[at]]

    def _ends(self, ends: Iterable[int]) -> set[int]:
        """Узлы и цели их перенаправлений до конечной; круг кончается на узле, что уже взят."""
        found: set[int] = set()
        for end in ends:
            at = end
            while at != _FAR and at not in found:
                found.add(at)
                at = self.target[at]
        return found

    def _depths(self, main: int | None) -> array[int]:
        """Кратчайшие пути от главной: очередь о двух концах, перенаправление — 0 кликов, в начало,
        ссылка — 1, в конец."""
        depth = array("q", [_FAR]) * len(self.index)
        if main is None:
            return depth
        depth[main] = 0
        queue = deque([main])
        while queue:
            at = queue.popleft()
            target = self.target[at]
            if target != _FAR and (depth[target] == _FAR or depth[at] < depth[target]):
                depth[target] = depth[at]
                queue.appendleft(target)
            for end in self._linked(at):
                if depth[end] == _FAR or depth[at] + 1 < depth[end]:
                    depth[end] = depth[at] + 1
                    queue.append(end)
        return depth
