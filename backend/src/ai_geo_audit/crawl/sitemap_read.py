"""Чтение карт сайта (Ч4.3б): клиентом защиты Ч4.1а под открытым именем (`bot_headers()`
Ч4.2), каждый файл — `fetch_within` Ч4.2 с остатком срока; разбор файла — `sitemap_parse.parse`.
Запись чтения — значение, хранит её обход (по вопросу 10).

Откуда (по вопросу 6): строки `Sitemap` записи robots.txt — по порядку; ни одна не дала карты —
`/sitemap.xml`, затем `/sitemap_index.xml` начала аудита, только если robots.txt их разрешает, до
первой карты. Исход файла — одна попытка без повтора (по вопросу 7). Индекс — очередь файлов: свой
или на хосте индекса, каждый один раз, чередованием по семье имени (по вопросу 8). Страницы — через
`own` аргументом (по вопросу 3): путь — своя страница, иначе отсев по имени причины; повтор пути —
отсев «повтор». Пределы файлов, адресов и времени, «просят ли кончить» перед каждым запросом.
"""

from __future__ import annotations

import asyncio
import enum
import ssl
import string
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import zip_longest
from typing import Final

import httpx

from ai_geo_audit import config
from ai_geo_audit.crawl.robots_read import (
    CERTIFICATE,
    ChainDeadlineError,
    RobotsRecord,
    bot_headers,
    fetch_within,
)
from ai_geo_audit.crawl.sitemap_parse import TOO_MANY, Entry, Kind, SitemapFile, parse
from ai_geo_audit.net.addresses import WEB_SCHEMES
from ai_geo_audit.net.transport import guarded_client
from ai_geo_audit.net.url_parts import clean_url, join_url, split_url

#: Типичные адреса карты от начала аудита — по порядку, до первой карты (по вопросу 6).
GUESSES: Final = ("/sitemap.xml", "/sitemap_index.xml")
#: Отсев страницы: путь уже взят, остаётся первый.
REPEAT: Final = "повтор"
#: Отсев файла индекса: не свой и не на хосте индекса — без запроса.
FOREIGN_MAP: Final = "карта чужого сайта"
#: Причина файла: строка `Sitemap`, которую `clean_url` не делает адресом `http` или `https`.
BAD_LINE: Final = "не прочитан: негодный адрес карты"
#: Причина типичного адреса, который robots.txt не разрешает своему имени, — без запроса.
DISALLOWED: Final = "не прочитан: robots.txt запрещает"
#: Причина файла, чей запрос оборвал остаток времени чтения.
TIME_OUT: Final = "не прочитан: время чтения карт вышло"
#: Причина конца чтения по «просят ли кончить».
HALTED: Final = "прервано: просили остановиться"

#: Коды, по которым httpx идёт при `Location`: такой код последним ответом — без `Location` (L321).
_FOLLOWED: Final = frozenset({301, 302, 303, 307, 308})
#: Начало текста httpx 0.28.1 у негодного `Location` (проба 8 шага 0 Ч4.2).
_BAD_LOCATION: Final = "Invalid URL in location header"
#: Начала признаков разбора, которые гасят полноту записи, сверх предела записей `TOO_MANY`
#: (решения ведущей 2026-12-07 и 2026-12-08).
_XML_BROKEN: Final = "XML не разобран"
_GZIP_BROKEN: Final = "сжатый файл (gzip) не распаковывается"
_JUNK_AFTER: Final = "после сжатых данных — не gzip"
_GAP_SIGNS: Final = (TOO_MANY, _XML_BROKEN, _GZIP_BROKEN, _JUNK_AFTER)
#: Цифры — прочь из имени файла: имя без них и без расширения — семья (по вопросу 8).
_NO_DIGITS: Final = str.maketrans("", "", string.digits)


class Source(StrEnum):
    """Откуда взят адрес файла карты."""

    ROBOTS = "robots.txt"
    GUESS = "типичный адрес"
    INDEX = "индекс"


class Outcome(StrEnum):
    """Исход файла карты: 2xx — «прочитан» или «не карта»; 404 и 410 — «нет»; 401 и 403 —
    «закрыт»; иное — «не прочитан» с причиной словами."""

    READ = "прочитан"
    NOT_MAP = "не карта"
    ABSENT = "нет"
    CLOSED = "закрыт"
    NOT_READ = "не прочитан"


#: Исход ответа вне 2xx по коду; иной код — «не прочитан».
_BY_CODE: Final = {
    404: Outcome.ABSENT,
    410: Outcome.ABSENT,
    401: Outcome.CLOSED,
    403: Outcome.CLOSED,
}
#: Источник и исход файла, которые гасят полноту записи (решения ведущей 2026-12-08): файл
#: объявлен сайтом, а его страниц мы не знаем; «не карта» и «закрыт» типичного адреса и «нет»
#: любого её не гасят.
_GAP_OUTCOMES: Final = frozenset(
    {
        (Source.INDEX, Outcome.NOT_MAP),
        (Source.INDEX, Outcome.CLOSED),
        (Source.ROBOTS, Outcome.NOT_MAP),
        (Source.ROBOTS, Outcome.CLOSED),
    }
)


@dataclass(frozen=True, slots=True)
class FileRecord:
    """Файл карты в записи чтения. `url` — адрес файла после `clean_url` (у негодной строки —
    как дана); `reason` — пусто, кроме «не прочитан»: там текст целиком, «не прочитан: …»;
    `status` и `final_url` — у ответа; `kind`, `entries` (записей), `with_lastmod` (записей с
    `lastmod`), `signs`, `truncated` — у разобранного тела 2xx; `cause` — «сертификат»."""

    url: str
    source: Source
    outcome: Outcome
    reason: str = ""
    status: int | None = None
    final_url: str | None = None
    kind: Kind | None = None
    entries: int = 0
    with_lastmod: int = 0
    signs: tuple[str, ...] = ()
    truncated: bool = False
    cause: str | None = None


@dataclass(frozen=True, slots=True)
class Page:
    """Своя страница карты: адрес как в карте, путь от `own`, `lastmod` строкой как дан."""

    url: str
    path: str
    lastmod: str | None = None


@dataclass(frozen=True, slots=True)
class SitemapRecord:
    """Запись чтения: строки `Sitemap` robots.txt как даны, файлы по порядку запросов (и без
    запроса — негодная строка, запрет robots.txt), свои страницы по порядку, отсев по причинам —
    причины `own` по значению члена (`foreign`, `scheme` …), «повтор», «карта чужого сайта» и
    отсев разбора файлов (`Drop`) суммой; причина конца чтения — пусто или «не дочитан: файлов
    больше N», «не дочитан: адресов больше N», «не дочитан: дольше N с» (дробь с запятой),
    `HALTED`; отметка «прервано»."""

    lines: tuple[str, ...] = ()
    files: tuple[FileRecord, ...] = ()
    pages: tuple[Page, ...] = ()
    dropped: dict[str, int] = field(default_factory=dict)
    end: str = ""
    interrupted: bool = False

    @property
    def found(self) -> bool:
        """Найдена — хоть один файл «прочитан»."""
        return any(file.outcome is Outcome.READ for file in self.files)

    @property
    def complete(self) -> bool:
        """Полная — найдена, причины конца чтения нет, и ни один файл её не гасит: «не прочитан»,
        «обрезан», признак предела записей, «XML не разобран», битого сжатия или не gzip после
        сжатого; «не карта» и «закрыт» из индекса или robots.txt. Не гасят: «нет»; «не карта» и
        «закрыт» типичного адреса; отсев «карта чужого сайта» (спека, In scope; решения ведущей
        2026-12-07 и 2026-12-08)."""
        return _complete(self)


def _complete(record: SitemapRecord) -> bool:
    """Тело `SitemapRecord.complete` — вне `property`: декорированную функцию mutmut 3.8.1 не
    портит (правило ведущей 2026-12-02)."""
    return record.found and not record.end and not any(map(_gap, record.files))


def _gap(file: FileRecord) -> bool:
    """Гасит ли файл полноту: «не прочитан», «обрезан», признак из `_GAP_SIGNS`, исход из
    `_GAP_OUTCOMES` у своего источника."""
    return (
        file.outcome is Outcome.NOT_READ
        or file.truncated
        or (file.source, file.outcome) in _GAP_OUTCOMES
        or any(sign.startswith(_GAP_SIGNS) for sign in file.signs)
    )


def files_for_limit(limit: int) -> int:
    """Файлов карты за чтение от лимита аудита (решения ведущей 2026-12-08): файл на 50 страниц,
    не меньше 20 и не больше `CRAWL_SITEMAP_MAX_FILES` — потолок ниже 20 сильнее; зовёт обход."""
    return min(config.crawl.sitemap_max_files, max(20, -(-limit // 50)))


async def read_sitemaps(
    start: str,
    robots: RobotsRecord,
    own: Callable[[str], str | enum.Enum],
    *,
    seconds: float | None = None,
    halt: Callable[[], bool] | None = None,
    pause: float,
    files: int | None = None,
) -> SitemapRecord:
    """Карты сайта начала аудита `start` — запись, без исключения. `robots` — запись Ч4.2:
    строки `Sitemap` и `allows` типичных адресов; `own` — путь своей страницы или причина отказа
    (член перечисления, в отсев — его значение); `seconds` — срок чтения мимо
    `CRAWL_SITEMAP_SECONDS`; `halt` — «просят ли кончить», перед каждым запросом; `pause` — пауза
    между запросами чтения (`pause_for` Ч4.2), перед первым — нет. Пределы: `files` — запросов
    файлов (с ответом и без; `files_for_limit`), без него — `CRAWL_SITEMAP_MAX_FILES`;
    `CRAWL_SITEMAP_MAX_URLS` — своих страниц после отсева (повтор и чужие в предел не идут)."""
    lines = robots.robots.sitemaps if robots.robots is not None else ()
    total = config.crawl.sitemap_seconds if seconds is None else seconds
    cap = config.crawl.sitemap_max_files if files is None else files
    async with guarded_client(headers=bot_headers()) as client:
        reading = _Reading(client, own, halt, pause, total, cap)
        await reading.run(start, robots, lines)
    return SitemapRecord(
        lines,
        tuple(reading.files),
        tuple(reading.pages),
        dict(reading.dropped),
        reading.end,
        reading.interrupted,
    )


class _Reading:
    """Одно чтение одним клиентом: срок от начала, очередь файлов (адрес после `clean_url` — один
    раз), файлы по порядку, свои страницы и их пути, отсев, счёт запросов, причина конца."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        own: Callable[[str], str | enum.Enum],
        halt: Callable[[], bool] | None,
        pause: float,
        seconds: float,
        max_files: int,
    ) -> None:
        self.client, self.own, self.halt = client, own, halt
        self.pause, self.seconds, self.max_files = pause, seconds, max_files
        self.deadline = asyncio.get_running_loop().time() + seconds
        self.queue: deque[FileRecord | tuple[str, Source]] = deque()
        self.seen: set[str] = set()
        self.files: list[FileRecord] = []
        self.pages: list[Page] = []
        self.paths: set[str] = set()
        self.dropped: Counter[str] = Counter()
        self.requests = 0
        self.found = False
        self.end = ""
        self.interrupted = False

    async def run(self, start: str, robots: RobotsRecord, lines: tuple[str, ...]) -> None:
        """Строки `Sitemap` по порядку, негодная — файлом без запроса на своём месте; ни одна не
        дала карты — типичные адреса, по одному, до первой карты."""
        for line in lines:
            url = _web_url(line)
            if url is None:
                self.queue.append(FileRecord(line, Source.ROBOTS, Outcome.NOT_READ, BAD_LINE))
            else:
                self._enqueue(url, Source.ROBOTS)
        await self._drain()
        for path in GUESSES:
            if self.found or self.end:
                return
            self._guess(join_url(start, path) or path, robots)
            await self._drain()

    def _guess(self, url: str, robots: RobotsRecord) -> None:
        """Типичный адрес: уже запрошенный — мимо; не разрешённый robots.txt — файл без запроса."""
        if url in self.seen:
            return
        if robots.allows(url):
            self._enqueue(url, Source.GUESS)
        else:
            self.queue.append(FileRecord(url, Source.GUESS, Outcome.NOT_READ, DISALLOWED))

    def _enqueue(self, url: str, source: Source) -> None:
        """Файл — в конец очереди, если его адреса ещё не было."""
        if url not in self.seen:
            self.seen.add(url)
            self.queue.append((url, source))

    async def _drain(self) -> None:
        """Очередь по порядку, пока чтение не кончено."""
        while self.queue and not self.end:
            item = self.queue.popleft()
            if isinstance(item, FileRecord):
                self.files.append(item)
            else:
                await self._visit(*item)

    async def _visit(self, url: str, source: Source) -> None:
        """Файл очереди: проверки перед запросом — до паузы и после неё (кончить могут попросить
        и во время паузы); пауза — кроме первого запроса и не дольше остатка срока; запрос и
        исход."""
        if self._ended():
            return
        if self.requests:
            await asyncio.sleep(min(self.pause, self._left()))
            if self._ended():
                return
        self.requests += 1
        got = await self._fetch(url, source, self._left())
        if isinstance(got, FileRecord):
            self.files.append(got)
        else:
            self._answered(url, source, got)

    def _ended(self) -> bool:
        """Проверки перед запросом (`_stop`): причина конца — в `end`, отметка «прервано» — у
        «просят ли кончить»; причина есть — запроса нет."""
        self.end = self._stop()
        self.interrupted = self.end == HALTED
        return bool(self.end)

    def _stop(self) -> str:
        """Причина конца перед запросом, по порядку: «просят ли кончить», срок, предел файлов;
        пусто — запрос можно."""
        if self.halt is not None and self.halt():
            return HALTED
        if self._left() <= 0:
            return self._late()
        cap = self.max_files
        return f"не дочитан: файлов больше {cap}" if self.requests >= cap else ""

    def _left(self) -> float:
        """Остаток срока чтения, секунд."""
        return self.deadline - asyncio.get_running_loop().time()

    def _late(self) -> str:
        """Причина конца по сроку; дробь — с запятой, как у `fetch_within`."""
        shown = f"{self.seconds:g}".replace(".", ",")
        return f"не дочитан: дольше {shown} с"

    async def _fetch(self, url: str, source: Source, budget: float) -> httpx.Response | FileRecord:
        """Запрос — не дольше остатка срока `budget` и `CRAWL_PAGE_SECONDS`: ответ или файл «не
        прочитан». Оборвал остаток — «время чтения карт вышло» и конец чтения; оборвал предел
        адреса — его текстом, чтение идёт дальше. `InvalidURL` — не `HTTPError` (проба 8 шага 0
        Ч4.2)."""
        page = config.crawl.page_seconds
        try:
            return await fetch_within(self.client, url, seconds=min(budget, page))
        except httpx.RequestError as error:
            if isinstance(error, ChainDeadlineError) and budget <= page:
                self.end = self._late()
                return FileRecord(url, source, Outcome.NOT_READ, TIME_OUT)
            return _not_read(url, source, *_failure(error, self.client.max_redirects))
        except httpx.InvalidURL:
            return _not_read(url, source, "негодный адрес sitemap")

    def _answered(self, url: str, source: Source, response: httpx.Response) -> None:
        """Исход ответа: вне 2xx — по коду; 2xx — разбор, записи прочитанного — в работу."""
        if not response.is_success:
            self.files.append(_by_code(url, source, response))
            return
        parsed = parse(
            response.content,
            limit=config.crawl.max_response_bytes,
            cut="guard_truncated" in response.extensions,
        )
        file = _parsed(url, source, response, parsed)
        self.files.append(file)
        if file.outcome is Outcome.READ:
            self.found = True
            self._take(url, parsed)

    def _take(self, url: str, parsed: SitemapFile) -> None:
        """Записи прочитанного файла: отсев разбора — суммой по значению причины; индекс — файлы в
        очередь, карта и текстовая карта — страницы."""
        self.dropped.update({drop.value: count for drop, count in parsed.dropped.items()})
        if parsed.kind is Kind.INDEX:
            self._queue_index(url, parsed.entries)
        else:
            self._take_pages(parsed.entries)

    def _queue_index(self, index: str, entries: tuple[Entry, ...]) -> None:
        """Файлы индекса — в конец очереди чередованием по семье имени, каждый один раз: свой или
        на хосте индекса; иной — отсев «карта чужого сайта», без запроса."""
        host = _host(index)
        fresh: list[str] = []
        for entry in entries:
            url = clean_url(entry.url)
            if url is None or not self._ours(url, host):
                self.dropped[FOREIGN_MAP] += 1
            elif url not in self.seen:
                self.seen.add(url)
                fresh.append(url)
        self.queue.extend((url, Source.INDEX) for url in _interleaved(fresh))

    def _ours(self, url: str, host: str | None) -> bool:
        """Файл индекса читается: свой (`own` дал путь) или на хосте индекса (протокол :239)."""
        return not isinstance(self.own(url), enum.Enum) or _host(url) == host

    def _take_pages(self, entries: tuple[Entry, ...]) -> None:
        """Страницы карты: путь от `own` — своя, причина — в отсев по значению члена; путь уже
        взят — «повтор»; своя сверх `CRAWL_SITEMAP_MAX_URLS` кончает чтение."""
        cap = config.crawl.sitemap_max_urls
        for entry in entries:
            path = self.own(entry.url)
            if isinstance(path, enum.Enum):
                self.dropped[str(path.value)] += 1
            elif path in self.paths:
                self.dropped[REPEAT] += 1
            elif len(self.pages) >= cap:
                self.end = f"не дочитан: адресов больше {cap}"
                return
            else:
                self.paths.add(path)
                self.pages.append(Page(entry.url, path, entry.lastmod))


def _web_url(line: str) -> str | None:
    """Адрес `http` или `https` с хостом, как его прочтёт браузер (`clean_url`), — или `None`."""
    url = clean_url(line)
    parts = split_url(url) if url is not None else None
    if parts is None or parts.scheme not in WEB_SCHEMES or not parts.netloc:
        return None
    return url


def _host(url: str) -> str | None:
    """Имя хоста адреса строчными; нет его или адрес битый — `None`."""
    parts = split_url(url)
    return parts.hostname if parts is not None else None


def _interleaved(urls: list[str]) -> list[str]:
    """Чередование по семье имени (по вопросу 8): по файлу каждой семьи по кругу, семьи — в
    порядке первого появления."""
    families: dict[str, list[str]] = {}
    for url in urls:
        families.setdefault(_family(url), []).append(url)
    return [url for row in zip_longest(*families.values()) for url in row if url is not None]


def _family(url: str) -> str:
    """Семья файла — имя без расширения и цифр: `p-1.xml` и `p-2.xml` — семья `p-`."""
    name = url.partition("?")[0].partition("#")[0].rpartition("/")[2]
    return (name.rpartition(".")[0] or name).translate(_NO_DIGITS)


def _failure(error: httpx.RequestError, redirects: int) -> tuple[str, str | None]:
    """Причина «не прочитан» словами и причина «сертификат» по ошибке запроса: перенаправлений
    больше предела, негодный `Location`, плохой сертификат; иное — отказ защиты, нераспакованное
    тело, сбой сети и срок адреса — текстом ошибки, без текста — именем класса."""
    if isinstance(error, httpx.TooManyRedirects):
        return f"перенаправлений больше {redirects}", None
    if str(error).startswith(_BAD_LOCATION):
        return "негодный адрес перенаправления", None
    if _certificate(error):
        return "сертификат sitemap не прошёл проверку", CERTIFICATE
    return str(error) or type(error).__name__, None


def _certificate(error: BaseException) -> bool:
    """`ssl.SSLCertVerificationError` в цепочке причин (L318): у httpx 0.28.1 — в `__context__`
    у `httpcore.ConnectError` под `__cause__` у `httpx.ConnectError` (проба 9 шага 0 Ч4.2)."""
    chain: BaseException | None = error
    while chain is not None and not isinstance(chain, ssl.SSLCertVerificationError):
        chain = chain.__cause__ or chain.__context__
    return chain is not None


def _not_read(url: str, source: Source, reason: str, cause: str | None = None) -> FileRecord:
    """Файл «не прочитан» без ответа — с причиной словами."""
    return FileRecord(url, source, Outcome.NOT_READ, f"не прочитан: {reason}", cause=cause)


def _by_code(url: str, source: Source, response: httpx.Response) -> FileRecord:
    """Исход ответа вне 2xx: 404 и 410 — «нет», 401 и 403 — «закрыт»; иной код — «не прочитан»,
    у пяти кодов перенаправления — «без Location»: 3xx здесь последний ответ (L321)."""
    code = response.status_code
    outcome = _BY_CODE.get(code, Outcome.NOT_READ)
    told = f"не прочитан: sitemap ответил {code}" + (" без Location" if code in _FOLLOWED else "")
    reason = told if outcome is Outcome.NOT_READ else ""
    return FileRecord(url, source, outcome, reason, status=code, final_url=str(response.url))


def _parsed(url: str, source: Source, response: httpx.Response, parsed: SitemapFile) -> FileRecord:
    """Файл с телом 2xx: «прочитан» или «не карта»; вид, записи, записи с `lastmod`, признаки и
    «обрезан» — из разбора."""
    return FileRecord(
        url,
        source,
        Outcome.NOT_MAP if parsed.kind is Kind.NONE else Outcome.READ,
        status=response.status_code,
        final_url=str(response.url),
        kind=parsed.kind,
        entries=len(parsed.entries),
        with_lastmod=sum(1 for entry in parsed.entries if entry.lastmod),
        signs=parsed.signs,
        truncated=parsed.truncated,
    )
