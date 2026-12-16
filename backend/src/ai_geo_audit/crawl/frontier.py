"""Очередь адресов аудита (Ч4.3в): `Frontier(start, limit, own, allows, priority)` — чистый объект
без сети, базы и времени.

Ярусы: 1 — приоритетные пути по порядку аудита; 2 — главная, затем меню главной по порядку
на странице; 3 — страницы карты по порядку записи чтения, по кругу разделов; 4 — ссылки открытых
страниц по глубине клика. Один путь — один раз: карта и ссылки — через `own`, выданный или закрытый
robots.txt путь не встаёт снова, ждущий поднимается в лучший ярус; «не страницы» — по расширению;
robots.txt — при находке нового пути и перед выдачей. Пределы — ждущих ярусов 3 и 4 и текста путей;
снимок — в любой миг, `Frontier.restore` продолжает тем же порядком.

Устройство — под пик памяти на любом входе. Ярусы 1 и 2 — очереди по порядку. Ярус 3 — разделы:
место в круге, счёт выдачи из яруса, свои ждущие по порядку карты; куча очереди круга — по счёту и
месту, куча срезов — по размеру и месту, в записи — сам раздел: место у раздела своё, до сравнения
разделов дело не доходит. Раздел помнится, пока у него есть ждущие или выданные, — отпечатком имени
(blake2b, 8 байт): имя бывает в 2047 знаков; раздел без них забывается, и память разделов — по
лимиту, а не по карте. Карта — до первой выдачи. Ярус 4 — куча по глубине и номеру находки. Снятые и
поднятые пути остаются в очередях и кучах и пропускаются при выдаче и срезе; мусор куч и начала
очередей разделов вычищается, когда его больше живого. Адрес выдачи и вопроса `allows` — схема и
хост `start` с путём: `join_url` увёл бы путь `//хост/…` на чужой хост (проба 2026-12-10).
"""

from __future__ import annotations

import enum
import heapq
import io
import json
from collections import Counter, deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, fields
from typing import Any, Final, NamedTuple
from urllib.parse import urlsplit

from ai_geo_audit.crawl.frontier_paths import digest, not_page, section_name
from ai_geo_audit.crawl.links import PageLinks

#: Путь своей страницы или причина отказа — `page_path` с каноном аудита.
Own = Callable[[str], str | enum.Enum]
#: Разрешает ли robots.txt адрес — запись Ч4.2.
Allows = Callable[[str], bool]

#: Знаков текста путей ждущих и выданных на единицу лимита.
PATH_MAX: Final = 2048
#: Ключ неизвестной глубины — после всех известных.
UNKNOWN: Final = 10**9
#: Мусор кучи или начала очереди раздела, который ещё терпим без чистки.
SLACK: Final = 64
REPEAT: Final = "повтор"
CLOSED: Final = "закрыт robots.txt"
NOT_PAGE: Final = "не страница"
FULL: Final = "очередь полна"
#: Конец «пусто»: ждущих нет, и пределы ничего не отбросили.
EMPTY: Final = ""
BOUNDS: Final = "пределы очереди"


@dataclass(frozen=True, slots=True)
class Item:
    """Выданный путь: адрес (схема и хост начала аудита с путём), путь, ярус и глубина клика
    (`None` — неизвестна)."""

    url: str
    path: str
    tier: int
    depth: int | None


@dataclass(frozen=True, slots=True)
class FrontierState:
    """Снимок очереди — значение из строк, чисел и кортежей; он же после JSON (словарь, списки
    вместо кортежей) — вход `Frontier.restore`."""

    start: str
    limit: int
    #: Выданные пути по порядку выдачи.
    issued: tuple[str, ...]
    #: Выданные без `opened`: путь, ярус и глубина — после `restore` выдаются снова первыми.
    in_flight: tuple[tuple[str, int, int | None], ...]
    #: Ждущие: путь, ярус, ключ и глубина — по ярусу и ключу.
    waiting: tuple[tuple[str, int, tuple[int, ...], int | None], ...]
    #: Разделы круга по месту: отпечаток имени и счёт выдачи из яруса 3.
    sections: tuple[tuple[str, int], ...]
    #: Отпечатки путей, закрытых robots.txt, по порядку.
    closed: tuple[str, ...]
    #: Номер следующей находки.
    seq: int
    counters: tuple[tuple[str, int], ...]
    end: str | None

    def json_bytes(self) -> bytes:
        """Снимок байтами JSON — для базы Ч4.5: поля — словарём без копии `asdict`, куски
        `iterencode` — сразу в буфер, текста JSON целиком нет (пик памяти — Non-functional);
        `json.loads` от них — вход `Frontier.restore`."""
        buffer = io.BytesIO()
        for chunk in json.JSONEncoder().iterencode(
            {item.name: getattr(self, item.name) for item in fields(self)}
        ):
            buffer.write(chunk.encode())
        return buffer.getvalue()


class _Wait(NamedTuple):
    tier: int
    seq: int
    depth: int | None


@dataclass(slots=True)
class _Section:
    """Раздел яруса карты: место в круге, счёт выдачи, число ждущих и их пути по порядку карты;
    живые — не раньше `head`."""

    place: int
    given: int = 0
    size: int = 0
    head: int = 0
    pages: list[str] = field(default_factory=list)


class Frontier:
    """Очередь адресов одного аудита: `next()` — лучший ждущий путь, `opened()` — ссылки открытой
    страницы, `moved()` — цель перенаправления, `add_sitemap()` — страницы карты, `snapshot()` и
    `restore()` — обрыв и продолжение."""

    def __init__(
        self, start: str, limit: int, own: Own, allows: Allows, priority: Iterable[str] = ()
    ) -> None:
        """`start` — адрес главной, своя страница аудита; `limit` — целое от 1; `priority` — пути
        Ч3.1 как есть. Иначе — `ValueError`."""
        self._setup(start, limit, own, allows)
        chosen = tuple(priority)
        for path in chosen:
            self._put(path, 1, 0 if path == self.home else None)
        if self.home not in chosen:
            self._put(self.home, 2, 0)

    def _setup(self, start: str, limit: int, own: Own, allows: Allows) -> None:
        home = own(start)
        if type(limit) is not int or limit < 1 or not isinstance(home, str):
            raise ValueError("лимит — целое от 1, начало — своя страница аудита")
        parts = urlsplit(start)
        self.start, self.limit, self.own, self.allows, self.home = start, limit, own, allows, home
        self.origin = f"{parts.scheme}://{parts.netloc}"
        self.end: str | None = None
        self.seq = 0
        self.used = 0
        self.counters: Counter[str] = Counter()
        self.waiting: dict[str, _Wait] = {}
        self.issued: dict[str, None] = {}
        self.in_flight: dict[str, tuple[int, int | None]] = {}
        self.redo: deque[str] = deque()
        self.closed: dict[str, None] = {}
        self.first: deque[str] = deque()
        self.second: deque[str] = deque()
        self.sections: dict[str, _Section] = {}
        self.places = 0
        self.count3 = 0
        self.turns: list[tuple[int, int, _Section]] = []
        self.sizes: list[tuple[int, int, _Section]] = []
        self.links: list[tuple[int, int, str]] = []
        self.count4 = 0

    def add_sitemap(self, urls: Iterable[str]) -> None:
        """Страницы карты по порядку записи чтения — в ярус 3, до первой выдачи, иначе `ValueError`;
        раздел встаёт в круг с первой ждущей страницей; сверх двух лимитов яруса — срез."""
        if self.issued:
            raise ValueError(f"карта — до первой выдачи, а выдано уже {len(self.issued)}")
        for url in urls:
            path = self._path(url)
            if path is not None:
                self._put(path, 3, None)
                for _ in range(self.count3 - 2 * self.limit):
                    self._cut()

    def next(self) -> Item | None:
        """Лучший ждущий путь или `None`, причина конца — в `end`: «лимит N», пусто (`""`) или
        «пределы очереди». Выданные без `opened` после `restore` — снова первыми, после `allows`:
        закрытый не выдаётся, место в лимите остаётся."""
        for _ in range(len(self.redo)):
            path = self.redo.popleft()
            if path not in self.in_flight:
                continue
            tier, depth = self.in_flight[path]
            if self.allows(self._url(path)):
                self.end = None
                return Item(self._url(path), path, tier, depth)
            del self.in_flight[path]
            self.counters[CLOSED] += 1
        if len(self.issued) >= self.limit:
            self.end = f"лимит {self.limit}"
            return None
        for _ in range(len(self.waiting)):
            path, wait = self._take()
            allowed = self.allows(self._url(path))
            if wait.tier == 3:
                self._turn(path, allowed)
            if allowed:
                self.issued.setdefault(path)
                self.in_flight[path] = (wait.tier, wait.depth)
                self.end = None
                return Item(self._url(path), path, wait.tier, wait.depth)
            self.used -= len(path)
            self._close(path)
        self.end = BOUNDS if self.counters[FULL] else EMPTY
        return None

    def opened(self, path: str, links: PageLinks) -> None:
        """Ссылки открытой страницы `path` — выданной без `opened`, иначе `KeyError`: у главной меню
        — в ярус 2, остальные — в ярус 4 с глубиной страницы + 1."""
        _tier, depth = self.in_flight.pop(path)
        below = None if depth is None else depth + 1
        menu = frozenset(links.menu) if path == self.home else frozenset()
        for url in links.links:
            found = self._path(url)
            if found is not None:
                self._put(found, 2 if url in menu else 4, below)

    def moved(self, path: str, target: str, links: PageLinks) -> None:
        """Страница `path` перенаправила на свою страницу `target`, и та уже прочитана (Ч4.5):
        цель — выданная и открытая, в счёт лимита один раз, ждущая снята из ожидания. Ссылки цели —
        как у `opened`: с глубиной `path`, у главной меню — в ярус 2."""
        if path not in self.in_flight:
            raise KeyError(path)
        if target in self.waiting:
            self._drop(target)
        elif target not in self.issued:
            self.used += len(target)
        self.issued.setdefault(target)
        if target != path:
            self.in_flight.pop(target, None)
        self.opened(path, links)

    def snapshot(self) -> FrontierState:
        """Снимок в любой миг."""
        rows = sorted(
            (wait.tier, _key(wait), path, wait.depth) for path, wait in self.waiting.items()
        )
        return FrontierState(
            start=self.start,
            limit=self.limit,
            issued=tuple(self.issued),
            in_flight=tuple((path, tier, depth) for path, (tier, depth) in self.in_flight.items()),
            waiting=tuple((path, tier, key, depth) for tier, key, path, depth in rows),
            sections=tuple((name, section.given) for name, section in self.sections.items()),
            closed=tuple(self.closed),
            seq=self.seq,
            counters=tuple(sorted(self.counters.items())),
            end=self.end,
        )

    @classmethod
    def restore(
        cls, state: FrontierState | Mapping[str, Any], own: Own, allows: Allows
    ) -> Frontier:
        """Очередь из снимка — и из снимка после JSON — с теми же `own` и `allows`: продолжает тем
        же порядком, что без обрыва."""
        saved = state if isinstance(state, FrontierState) else FrontierState(**state)
        frontier = cls.__new__(cls)
        frontier._setup(saved.start, saved.limit, own, allows)
        for name, given in saved.sections:
            frontier._enter(name).given = given
        frontier.issued = dict.fromkeys(saved.issued)
        frontier.in_flight = {path: (tier, depth) for path, tier, depth in saved.in_flight}
        frontier.redo = deque(frontier.in_flight)
        for path, tier, key, depth in saved.waiting:
            frontier._place(path, _Wait(tier, key[-1], depth))
        frontier.used = sum(map(len, frontier.issued)) + sum(map(len, frontier.waiting))
        frontier.closed = dict.fromkeys(saved.closed)
        frontier.seq = saved.seq
        frontier.counters = Counter(dict(saved.counters))
        frontier.end = saved.end
        return frontier

    def _url(self, path: str) -> str:
        return self.origin + path

    def _path(self, url: str) -> str | None:
        """Путь своей страницы или `None` со счётом: отказ `own` — по значению причины, файл —
        «не страница»."""
        path = self.own(url)
        if isinstance(path, enum.Enum):
            self.counters[str(path.value)] += 1
            return None
        if not_page(path):
            self.counters[NOT_PAGE] += 1
            return None
        return path

    def _put(self, path: str, tier: int, depth: int | None) -> None:
        """Найденный путь: новый — в ярус `tier`; ждущий — выше ярусом или, в ярусе 4, меньшей
        глубиной с новым номером; иначе «повтор», глубина ждущего уточняется."""
        old = self.waiting.get(path)
        if old is None:
            if path in self.issued or digest(path, 16) in self.closed:
                self.counters[REPEAT] += 1
            else:
                self._new(path, tier, depth)
        elif tier < old.tier or (tier == old.tier == 4 and _rank(depth) < _rank(old.depth)):
            best = _least(old.depth, depth)
            self._pop(path)
            if old.tier == 3:
                self._forget(path)
            self._wait(path, tier, best)
        else:
            self.waiting[path] = old._replace(depth=_least(old.depth, depth))
            self.counters[REPEAT] += 1

    def _new(self, path: str, tier: int, depth: int | None) -> None:
        """Новый путь: robots.txt «нельзя» — в закрытые, мест не занимает; сверх пределов —
        «очередь полна»."""
        if not self.allows(self._url(path)):
            self._close(path)
        elif (tier == 4 and self.count4 >= 2 * self.limit) or (
            self.used + len(path) > self.limit * PATH_MAX
        ):
            self.counters[FULL] += 1
        else:
            self.used += len(path)
            self._wait(path, tier, depth)

    def _wait(self, path: str, tier: int, depth: int | None) -> None:
        """Путь — в ожидание яруса `tier` со следующим номером находки."""
        wait = _Wait(tier, self.seq, depth)
        self.seq += 1
        self._place(path, wait)

    def _place(self, path: str, wait: _Wait) -> None:
        self.waiting[path] = wait
        if wait.tier == 1:
            self.first.append(path)
        elif wait.tier == 2:
            self.second.append(path)
        elif wait.tier == 3:
            self._join(path)
        else:
            self.count4 += 1
            heapq.heappush(self.links, (_rank(wait.depth), wait.seq, path))
            if len(self.links) > 2 * self.count4 + SLACK:
                self.links = [entry for entry in self.links if self._live4(entry)]
                heapq.heapify(self.links)

    def _enter(self, name: str) -> _Section:
        """Раздел круга по отпечатку имени; новый — на следующее место, после всех."""
        section = self.sections.get(name)
        if section is None:
            section = self.sections[name] = _Section(self.places)
            self.places += 1
        return section

    def _forget(self, path: str) -> None:
        """Раздел пути без ждущих и выданных забывается: найденный снова, встанет в конец круга."""
        name = section_name(path)
        section = self.sections[name]
        if not section.size and not section.given:
            del self.sections[name]

    def _join(self, path: str) -> None:
        """Путь — в конец очереди своего раздела; раздел с первой ждущей — в очередь круга."""
        section = self._enter(section_name(path))
        section.pages.append(path)
        section.size += 1
        self.count3 += 1
        heapq.heappush(self.sizes, (-section.size, -section.place, section))
        if section.size == 1:
            heapq.heappush(self.turns, (section.given, section.place, section))
        self._tidy()

    def _pop(self, path: str) -> _Wait:
        """Снять ждущий путь со счётом его яруса."""
        wait = self.waiting.pop(path)
        if wait.tier == 3:
            section = self.sections[section_name(path)]
            section.size -= 1
            self.count3 -= 1
            if section.size:
                heapq.heappush(self.sizes, (-section.size, -section.place, section))
                self._tidy()
            else:
                section.pages.clear()
        elif wait.tier == 4:
            self.count4 -= 1
        return wait

    def _drop(self, path: str) -> None:
        """Снять ждущий путь не выдачей: ярусы 1 и 2 пропусков не знают — путь уходит и из их
        очереди, раздел яруса 3 без ждущих и выданных забывается."""
        tier = self._pop(path).tier
        if tier == 1:
            self.first.remove(path)
        elif tier == 2:
            self.second.remove(path)
        elif tier == 3:
            self._forget(path)

    def _take(self) -> tuple[str, _Wait]:
        """Лучший ждущий — снятый из ожидания; зовётся, пока ждущие есть."""
        for queue in (self.first, self.second):
            if queue:
                path = queue.popleft()
                return path, self._pop(path)
        return self._take3() or self._take4()

    def _take3(self) -> tuple[str, _Wait] | None:
        """Ярус 3: раздел с наименьшим счётом выдачи, при равных — раньше в круге; его первый живой
        путь."""
        for given, _place, section in (heapq.heappop(self.turns) for _ in range(len(self.turns))):
            if section.given == given and section.size:
                path = self._head(section)
                return path, self._pop(path)
        return None

    def _take4(self) -> tuple[str, _Wait]:
        """Ярус 4: меньшая глубина, при равной — раньше найден; зовётся, пока он не пуст."""
        popped = (heapq.heappop(self.links) for _ in range(len(self.links)))
        path = next(entry[2] for entry in popped if self._live4(entry))
        return path, self._pop(path)

    def _head(self, section: _Section) -> str:
        """Первый живой путь раздела от головы, не дальше длины очереди; мёртвое начало очереди
        срезается, когда его больше половины."""
        pages = section.pages
        heads = (section.head + step for step in range(len(pages)))
        head = next(index for index in heads if self._live3(pages[index]))
        path = pages[head]
        section.head = head + 1
        if section.head > SLACK and 2 * section.head > len(pages):
            del pages[: section.head]
            section.head = 0
        return path

    def _turn(self, path: str, issued: bool) -> None:
        """Место в круге — при выдаче: выданный из яруса карты прибавляет разделу счёт; раздел с
        ждущими — снова в очередь круга, без ждущих и выданных — забыт."""
        section = self.sections[section_name(path)]
        if issued:
            section.given += 1
        if section.size:
            heapq.heappush(self.turns, (section.given, section.place, section))
            self._tidy()
        else:
            self._forget(path)

    def _cut(self) -> None:
        """Срез яруса 3: хвост самого большого раздела, при равных — позже в круге."""
        pages = self._largest().pages
        popped = (pages.pop() for _ in range(len(pages)))
        path = next(page for page in popped if self._live3(page))
        self._pop(path)
        self._forget(path)
        self.used -= len(path)
        self.counters[FULL] += 1

    def _largest(self) -> _Section:
        """Самый большой раздел яруса 3, при равных — позже в круге; мусор кучи снят по пути."""
        popped = (heapq.heappop(self.sizes) for _ in range(len(self.sizes)))
        return next(section for size, _place, section in popped if section.size == -size)

    def _tidy(self) -> None:
        """Кучи круга — заново из разделов с ждущими, когда мусора в них больше живого."""
        bound = 2 * self.count3 + SLACK
        if len(self.turns) > bound or len(self.sizes) > bound:
            filled = [section for section in self.sections.values() if section.size]
            self.turns = [(section.given, section.place, section) for section in filled]
            self.sizes = [(-section.size, -section.place, section) for section in filled]
            heapq.heapify(self.turns)
            heapq.heapify(self.sizes)

    def _live3(self, path: str) -> bool:
        wait = self.waiting.get(path)
        return wait is not None and wait.tier == 3

    def _live4(self, entry: tuple[int, int, str]) -> bool:
        wait = self.waiting.get(entry[2])
        return wait is not None and wait.tier == 4 and wait.seq == entry[1]

    def _close(self, path: str) -> None:
        """Путь, закрытый robots.txt: отпечаток — до двух лимитов, счёт — по путям."""
        if len(self.closed) < 2 * self.limit:
            self.closed.setdefault(digest(path, 16))
        self.counters[CLOSED] += 1


def _key(wait: _Wait) -> tuple[int, ...]:
    """Ключ порядка в ярусе: у яруса 4 — глубина и номер находки, у прочих — номер."""
    return (_rank(wait.depth), wait.seq) if wait.tier == 4 else (wait.seq,)


def _rank(depth: int | None) -> int:
    return UNKNOWN if depth is None else depth


def _least(first: int | None, second: int | None) -> int | None:
    """Меньшая из известных глубин; обе неизвестны — `None`."""
    if first is None:
        return second
    if second is None:
        return first
    return min(first, second)
