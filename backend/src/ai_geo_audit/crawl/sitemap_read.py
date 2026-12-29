"""Чтение карт сайта (Ч4.3б): клиентом защиты Ч4.1а под открытым именем (`bot_headers()`
Ч4.2), каждый файл — `fetch_within` Ч4.2 с остатком срока; разбор файла — `sitemap_parse.parse`.
Запись чтения — значение, хранит её обход (по вопросу 10).

Откуда (по вопросу 6): строки `Sitemap` записи robots.txt — по порядку; ни одна не дала карты —
`/sitemap.xml`, затем `/sitemap_index.xml` начала аудита, только если robots.txt их разрешает, до
первой карты. Исход файла — одна попытка без повтора (по вопросу 7). Индекс — очередь файлов: свой
или на хосте индекса, каждый один раз, чередованием по семье имени (по вопросу 8), не длиннее
остатка предела файлов (К8): отрезанные не читаются и не помнятся. Страницы — через
`own` аргументом (по вопросу 3): путь — своя страница, иначе отсев по имени причины; повтор пути —
отсев «повтор». Пределы файлов, адресов и времени, «просят ли кончить» перед каждым запросом.
"""

from __future__ import annotations

import asyncio
import enum
import ssl
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final, cast

import httpx

from ai_geo_audit import config
from ai_geo_audit.crawl.robots_read import (
    CERTIFICATE,
    ChainDeadlineError,
    RobotsRecord,
    bot_headers,
    fetch_within,
)
from ai_geo_audit.crawl.sitemap_bounds import (
    ADDRESS_MAX,
    LONG,
    PAGES_MIB,
    PAGES_OVER,
    RedirectTooLongError,
    cut,
    encoded_long,
    final_url,
    long_address,
    web_url,
)
from ai_geo_audit.crawl.sitemap_parse import Entry, Kind, SitemapFile, parse
from ai_geo_audit.crawl.sitemap_queue import Families
from ai_geo_audit.crawl.sitemap_record import (
    FileRecord,
    Outcome,
    Page,
    SitemapRecord,
    Source,
    page_cost,
)
from ai_geo_audit.crawl.sitemap_state import Checkpoint, History, ReadingState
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

#: Исход ответа вне 2xx по коду; иной код — «не прочитан».
_BY_CODE: Final = {
    404: Outcome.ABSENT,
    410: Outcome.ABSENT,
    401: Outcome.CLOSED,
    403: Outcome.CLOSED,
}


def files_for_limit(limit: int) -> int:
    """Файлов карты за чтение от лимита аудита (решения ведущей 2026-12-08): файл на 50 страниц,
    не меньше 20 и не больше `CRAWL_SITEMAP_MAX_FILES` — потолок ниже 20 сильнее; зовёт обход."""
    return min(config.crawl.sitemap_max_files, max(20, -(-limit // 50)))


@dataclass(frozen=True, slots=True)
class ReadingContext:
    """История чтения, фиксация файлов и проверка перед каждым запросом."""

    history: History = ()
    checkpoint: Checkpoint | None = None
    before_request: Callable[[httpx.Request], Awaitable[None]] | None = None


async def read_sitemaps(
    start: str,
    robots: RobotsRecord,
    own: Callable[[str], str | enum.Enum],
    *,
    seconds: float | None = None,
    halt: Callable[[], bool] | None = None,
    pause: float,
    files: int | None = None,
    context: ReadingContext | None = None,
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
        if context is not None:
            reading.restore(context.history)
            reading.checkpoint = context.checkpoint
            if context.before_request is not None:
                client.event_hooks["request"].append(context.before_request)
        await reading.run(start, robots, lines)
    return SitemapRecord(
        tuple(map(cut, lines)),
        tuple(reading.files),
        tuple(reading.pages),
        dict(reading.dropped),
        reading.end,
        reading.interrupted,
    )


class _Reading(ReadingState):
    """Одно чтение одним клиентом: срок от начала, очередь файлов (адрес после `clean_url` — один
    раз), файлы по порядку, свои страницы и их пути, отсев, счёт запросов, причина конца; шаги
    запроса — для границы адреса перенаправления."""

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
        client.event_hooks["request"].append(self._bounded)
        super().__init__(seconds, max_files)
        self.pause = pause
        self.steps = 0

    async def run(self, start: str, robots: RobotsRecord, lines: tuple[str, ...]) -> None:
        """Строки `Sitemap` по порядку, негодная — файлом без запроса на своём месте; ни одна не
        дала карты — типичные адреса, по одному, до первой карты."""
        if not self.requests:
            self._lines(lines)
        await self._drain()
        for path in GUESSES[self.guesses :]:
            if self.found or self.end:
                return
            self.guesses += 1
            self._guess(join_url(start, path) or path, robots)
            await self._drain()

    def _lines(self, lines: tuple[str, ...]) -> None:
        for line in lines:
            url = web_url(line)
            if url is None:
                self.queue.append(FileRecord(cut(line), Source.ROBOTS, Outcome.NOT_READ, BAD_LINE))
            else:
                self._enqueue(url, Source.ROBOTS)

    def _guess(self, url: str, robots: RobotsRecord) -> None:
        """Типичный адрес: уже запрошенный — мимо; не разрешённый robots.txt — файл без запроса."""
        if url in self.seen:
            return
        if robots.allows(url):
            self._enqueue(url, Source.GUESS)
        else:
            self.queue.append(FileRecord(url, Source.GUESS, Outcome.NOT_READ, DISALLOWED))

    def _enqueue(self, url: str, source: Source) -> None:
        """Файл — в конец очереди и в счёт поставленных, если его адреса ещё не было."""
        if url not in self.seen:
            self.seen.add(url)
            self.queue.append((url, source))
            self.enqueued += 1

    def _exclude_read(self, addresses: set[str]) -> None:
        """Освободить места конечных адресов, сохранив порядок остальных файлов и записей."""
        if not addresses or not self.queue:
            return
        for _ in range(len(self.queue)):
            item = self.queue.popleft()
            if isinstance(item, tuple) and _url_key(item[0]) in addresses:
                self.seen.remove(item[0])
            else:
                self.queue.append(item)
        self.enqueued = len(self.seen)

    async def _drain(self) -> None:
        """Очередь по порядку, пока чтение не кончено; срезанный индекс — на месте отрезанного
        файла проверки перед запросом (К8): конец «файлов больше», как прежде, если раньше не
        попросили кончить и срок не вышел."""
        self._redirects = {
            _url_key(file.final_url)
            for file in self.files
            if file.outcome is Outcome.READ and file.final_url and file.final_url != file.url
        }
        self._exclude_read(self._redirects)
        while self.queue and not self.end:
            item = self.queue.popleft()
            if isinstance(item, FileRecord):
                self.files.append(item)
            else:
                await self._visit(*item)
        if self.over and not self.end and not self._ended():
            # Удаление повтора освободило место, но ранее отсечённая карта уже потеряна.
            self.end = f"не дочитан: файлов больше {self.max_files}"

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
        await self.persist()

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
        self.steps = 0
        try:
            return await fetch_within(self.client, url, seconds=min(budget, page))
        except httpx.RequestError as error:
            if isinstance(error, ChainDeadlineError) and budget <= page:
                self.end = self._late()
                return FileRecord(url, source, Outcome.NOT_READ, TIME_OUT)
            return _not_read(url, source, *_failure(error, self.client.max_redirects))
        except httpx.InvalidURL:
            return _not_read(url, source, "негодный адрес sitemap")

    async def _bounded(self, request: httpx.Request) -> None:
        """Хук запроса клиента: шаг перенаправления на адрес за границей (так, как его шлёт httpx) —
        `RedirectTooLongError` до запроса; первый шаг файла — мимо: его адрес прошёл очередь."""
        self.steps += 1
        if self.steps > 1 and len(str(request.url)) >= ADDRESS_MAX:
            raise RedirectTooLongError(request)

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
            if file.final_url and file.final_url != url:
                final = _url_key(file.final_url)
                self._redirects.add(final)
                self._exclude_read({final})
            # Дочерние карты сверяем с хостом ответа после всех перенаправлений.
            self._take(str(response.url), parsed)

    def _take(self, url: str, parsed: SitemapFile) -> None:
        """Записи прочитанного файла: отсев разбора — суммой по значению причины; индекс — файлы в
        очередь, карта и текстовая карта — страницы."""
        self.dropped.update({drop.value: count for drop, count in parsed.dropped.items()})
        if parsed.kind is Kind.INDEX:
            self._queue_index(url, parsed.entries)
        else:
            self._take_pages(parsed.entries)

    def _queue_index(self, index: str, entries: tuple[Entry, ...]) -> None:
        """Файлы индекса, первый проход (К8): по всему файлу — отсев и семьи годных; годный — свой
        или на хосте индекса, ещё не виденный; адрес за границей после кодирования — отсев `LONG`;
        иной — отсев «карта чужого сайта», без запроса."""
        host = _host(index)
        # Конечные адреса перенаправлений не занимают отдельных мест в seen.
        families = Families(len(entries))
        for at, entry in enumerate(entries):
            url = clean_url(entry.url)
            if url is not None and encoded_long(url):
                self.dropped[LONG] += 1
            elif url is None or not self._ours(url, host):
                self.dropped[FOREIGN_MAP] += 1
            elif url not in self.seen and _url_key(url) not in self._redirects:
                families.add(at, url)
        self._take_index(entries, families)

    def _take_index(self, entries: tuple[Entry, ...], families: Families) -> None:
        """Второй проход (К8): годные по кругу семей — в конец очереди, каждый один раз (повтор
        внутри индекса круга не занимает), пока поставленных меньше предела файлов; годный сверх —
        срез."""
        for at in families.rounds(lambda at: _index_url(entries[at]) not in self.seen):
            if self.enqueued >= self.max_files:
                self.over = True
                return
            self._enqueue(_index_url(entries[at]), Source.INDEX)

    def _ours(self, url: str, host: str | None) -> bool:
        """Файл индекса читается: свой (`own` дал путь) или на хосте индекса (протокол :239)."""
        return not isinstance(self.own(url), enum.Enum) or _host(url) == host

    def _take_pages(self, entries: tuple[Entry, ...]) -> None:
        """Страницы карты: адрес за границей после кодирования — отсев `LONG`, в предел не идёт;
        путь от `own` — своя, причина — в отсев по значению члена; путь уже взят — «повтор»; своя
        сверх `CRAWL_SITEMAP_MAX_URLS` или сверх бюджета страниц `PAGES_MIB` (К7) кончает
        чтение."""
        cap = self.max_urls
        for entry in entries:
            if long_address(entry.url):
                self.dropped[LONG] += 1
                continue
            path = self.own(entry.url)
            if isinstance(path, enum.Enum):
                self.dropped[str(path.value)] += 1
            elif path in self.paths:
                self.dropped[REPEAT] += 1
            elif len(self.pages) >= cap:
                self.end = f"не дочитан: адресов больше {cap}"
                return
            else:
                page = Page(entry.url, path, entry.lastmod)
                self.held += page_cost(page)
                if self.held > PAGES_MIB * 1024 * 1024:
                    self.end = PAGES_OVER.format(mib=PAGES_MIB)
                    return
                self.paths.add(path)
                self.pages.append(page)


def _url_key(url: str) -> str:
    """Сравнивать адреса в представлении HTTPX с сохранением регистра пути и запроса."""
    try:
        return str(httpx.URL(url))
    except httpx.InvalidURL:
        # Негодный адрес обработает штатный путь запроса файла.
        return url


def _index_url(entry: Entry) -> str:
    """Адрес годной записи индекса — заново, как на первом проходе: там он не `None`."""
    return cast("str", clean_url(entry.url))


def _host(url: str) -> str | None:
    """Имя хоста адреса строчными; нет его или адрес битый — `None`."""
    parts = split_url(url)
    return parts.hostname if parts is not None else None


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
    """Файл «не прочитан» без ответа — с причиной словами, до `TEXT_MAX` знаков."""
    return FileRecord(url, source, Outcome.NOT_READ, cut(f"не прочитан: {reason}"), cause=cause)


def _by_code(url: str, source: Source, response: httpx.Response) -> FileRecord:
    """Исход ответа вне 2xx: 404 и 410 — «нет», 401 и 403 — «закрыт»; иной код — «не прочитан»,
    у пяти кодов перенаправления — «без Location»: 3xx здесь последний ответ (L321)."""
    code = response.status_code
    outcome = _BY_CODE.get(code, Outcome.NOT_READ)
    told = f"не прочитан: sitemap ответил {code}" + (" без Location" if code in _FOLLOWED else "")
    reason = told if outcome is Outcome.NOT_READ else ""
    final, signs = final_url(response.url)
    return FileRecord(url, source, outcome, reason, status=code, final_url=final, signs=signs)


def _parsed(url: str, source: Source, response: httpx.Response, parsed: SitemapFile) -> FileRecord:
    """Файл с телом 2xx: «прочитан» или «не карта»; вид, записи, записи с `lastmod`, признаки и
    «обрезан» — из разбора; конечный адрес за границей — пусто и признак после признаков разбора."""
    final, sign = final_url(response.url)
    signs = parsed.signs
    if "guard_truncated" in response.extensions:
        # Транспорт остановился на пределе, поэтому конец gzip мог не попасть в разбор.
        signs = tuple(item for item in signs if item != "сжатый файл (gzip) оборван")
    return FileRecord(
        url,
        source,
        Outcome.NOT_MAP if parsed.kind is Kind.NONE else Outcome.READ,
        status=response.status_code,
        final_url=final,
        kind=parsed.kind,
        entries=len(parsed.entries),
        with_lastmod=sum(1 for entry in parsed.entries if entry.lastmod),
        signs=(*signs, *sign),
        truncated=parsed.truncated or "guard_truncated" in response.extensions,
    )
