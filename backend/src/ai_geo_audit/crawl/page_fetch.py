"""Запрос страницы (Ч4.4): клиент защиты Ч4.1а под открытым именем; шаги перенаправлений — свои:
цель судится до запроса — своя страница (`own`), её разрешает robots.txt (`allows`), её не было в
цепочке, перенаправлений не больше `CRAWL_MAX_REDIRECTS`. Последний ответ — исход по коду и типу:
тело HTML читается под потолком Ч4.1а и сжимается в копию gzip; тело ошибки и не-HTML не читается.
Сбой — значением, а не исключением: «не прочитана» с причиной словами и признаком «повтор
поможет»; плохой сертификат — находка без второго запроса. Срок адреса — аргументом, на шаги и тело
целиком; срок ответа — у транспорта Ч4.1а.
"""

from __future__ import annotations

import asyncio
import enum
import zlib
from asyncio import sleep
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC
from email.utils import parsedate_to_datetime
from enum import StrEnum
from http.cookiejar import DefaultCookiePolicy
from time import monotonic, time
from typing import Final
from urllib.parse import urldefrag

import httpx

from ai_geo_audit import config
from ai_geo_audit.crawl.frontier_paths import ACTION, is_action
from ai_geo_audit.crawl.robots_read import CERTIFICATE, bot_headers, is_bad_certificate
from ai_geo_audit.net.transport import guarded_client
from ai_geo_audit.net.url_parts import join_url

#: Коды, по которым шаг идёт к цели `Location`.
FOLLOWED: Final = frozenset({301, 302, 303, 307, 308})
#: Типы тела, которое читается; ответ без `Content-Type` — тоже HTML.
HTML_TYPES: Final = frozenset({"text/html", "application/xhtml+xml"})
#: `Accept` клиента страниц — HTML первым.
ACCEPT: Final = "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8"
#: Уровень сжатия копии.
COPY_LEVEL: Final = 6
#: Член отказа `own` «чужой сайт» — по значению: `audits` слоем выше.
FOREIGN_MEMBER: Final = "foreign"

FOREIGN: Final = "на чужой сайт"
DISALLOWED: Final = "на путь, закрытый robots.txt"
NOT_PAGE: Final = "не на страницу сайта"
NO_LOCATION: Final = "без Location"
BAD_LOCATION: Final = "негодный адрес перенаправления"
CYCLE: Final = "цикл перенаправлений"
BAD_CERTIFICATE: Final = "сертификат не прошёл проверку"
BAD_URL: Final = "негодный адрес страницы"
RETRY_CODES: Final = frozenset({429, 503})
STOP_POLL_SECONDS: Final = 0.25


class PageWaitStoppedError(Exception):
    """Исполнитель остановил ожидание до повторного запроса страницы."""


def _retry_delay(value: str, pause: float) -> float:
    """Retry-After в секундах или датой HTTP. Негодное значение оставляет паузу режима."""
    value = value.strip()
    delay = pause
    if value.isascii() and value.isdigit():
        delay = float(value)
    elif value:
        try:
            when = parsedate_to_datetime(value)
            if when.tzinfo is None:
                # Устаревший формат HTTP asctime не содержит обозначения GMT.
                if when.ctime() != value:
                    return min(pause, config.crawl.max_delay_seconds)
                when = when.replace(tzinfo=UTC)
            delay = when.timestamp() - time()
        except (ValueError, TypeError, OverflowError, OSError):
            delay = pause
    return min(max(pause, delay), config.crawl.max_delay_seconds)


async def _wait_retry(delay: float, stopped: Callable[[], bool]) -> None:
    """Отмерить паузу монотонными часами с проверкой остановки перед отправкой."""
    until = monotonic() + delay
    while not stopped():
        left = until - monotonic()
        if left <= 0:
            return
        await sleep(min(left, STOP_POLL_SECONDS))
    raise PageWaitStoppedError


class Outcome(StrEnum):
    """Исход запроса страницы."""

    READ = "read"
    NOT_HTML = "not_html"
    ERROR = "error"
    REDIRECT = "redirect"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class Hop:
    """Ответ цепочки: адрес запроса, его путь (`own`; у адреса не страницы — нет), код,
    `Location` как дан, секунды от начала запроса до заголовков."""

    url: str
    path: str | None
    status: int
    location: str | None
    seconds: float


@dataclass(frozen=True, slots=True)
class PageFetch:
    """Итог запроса страницы. `url`, `path` — адрес запроса и его путь; `final_url`, `final_path`
    — последнего запроса; `status` и `headers` — ответа последнего запроса, пары `multi_items()`
    по порядку, с повторами; `outcome`, `reason` — исход и причина словами, у «прочитана» — пусто;
    `cause` — «сертификат»; `chain` — ответы по порядку; `seconds` — всего, `final_seconds` —
    последнего запроса от его начала до конца тела; `body_bytes` — байт распакованного тела;
    `truncated` — отметка потолка Ч4.1а; `copy` — тело в gzip без отметки времени; `retry` —
    «повтор поможет»: сбой сети и сроки."""

    url: str
    path: str | None
    final_url: str
    final_path: str | None
    status: int | None
    outcome: Outcome
    reason: str = ""
    cause: str | None = None
    chain: tuple[Hop, ...] = ()
    headers: tuple[tuple[str, str], ...] = ()
    seconds: float = 0.0
    final_seconds: float = 0.0
    body_bytes: int = 0
    truncated: bool = False
    copy: bytes | None = None
    retry: bool = False


def page_client() -> httpx.AsyncClient:
    """Клиент страниц: клиент защиты Ч4.1а под открытым именем, `Accept` — HTML первым, без
    перехода httpx по перенаправлениям; банка кук не принимает ни одной куки. Один на обход
    аудита: соединения к сайту переиспользуются."""
    client = guarded_client(headers={**bot_headers(), "Accept": ACCEPT}, follow_redirects=False)
    client.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=[]))
    return client


async def fetch_page(
    client: httpx.AsyncClient,
    url: str,
    *,
    own: Callable[[str], str | enum.Enum],
    allows: Callable[[str], bool],
    seconds: float,
    pause: float | None = None,
    stopped: Callable[[], bool] = bool,
) -> PageFetch:
    """Страница по адресу — значение, без исключений из-за поведения сайта. `own` — путь своей
    страницы или причина отказа (член перечисления); `allows` — разрешает ли robots.txt адрес.
    `seconds` охватывает перенаправления, ожидание, один повтор и тело. `pause` задаёт нижнюю
    границу ожидания, по умолчанию срочную. Остановка прерывает его через PageWaitStoppedError.
    """
    walk = _Walk(client, url, own, allows)
    floor = config.crawl.urgent_pause_seconds if pause is None else pause
    try:
        async with asyncio.timeout(seconds) as limit:
            await walk.run(floor, stopped)
    except TimeoutError:
        if not limit.expired():
            raise
        shown = f"{seconds:g}".replace(".", ",")
        walk.fail(f"адрес дольше {shown} с с перенаправлениями — оборван", retry=True)
    return walk.value()


def _is_html(content_type: str | None) -> bool:
    """Тип HTML без регистра и параметров; без `Content-Type` — HTML."""
    if content_type is None:
        return True
    return content_type.partition(";")[0].strip().lower() in HTML_TYPES


def _target(base: str, location: str) -> str | None:
    """Цель `Location` от адреса шага без якоря; битая — `None`."""
    joined = join_url(base, location)
    if joined is None:
        return None
    try:
        httpx.URL(joined)
    except httpx.InvalidURL:
        return None
    return urldefrag(joined).url


class _Walk:
    """Цепочка шагов одного адреса: ответы, последний запрос и итог."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        url: str,
        own: Callable[[str], str | enum.Enum],
        allows: Callable[[str], bool],
    ) -> None:
        self.client, self.url, self.own, self.allows = client, url, own, allows
        self.clock = asyncio.get_running_loop().time
        self.started = self.target_started = self.clock()
        self.finished: float | None = None
        self.target = url
        self.response: httpx.Response | None = None
        self.chain: list[Hop] = []
        self.outcome = Outcome.FAILED
        self.reason = ""
        self.cause: str | None = None
        self.retry = False
        self.retried = False
        self.body_bytes = 0
        self.truncated = False
        self.copy: bytes | None = None

    async def run(self, pause: float, stopped: Callable[[], bool]) -> None:
        """Шаги до конца цепочки; сбой без ответа — «не прочитана» с причиной по классу ошибки."""
        try:
            await self._steps(pause, stopped)
        except httpx.TransportError as error:
            if is_bad_certificate(error):
                self.fail(BAD_CERTIFICATE, cause=CERTIFICATE)
            else:
                self.fail(str(error) or type(error).__name__, retry=True)
        except httpx.RequestError as error:
            self.fail(str(error) or type(error).__name__)
        except httpx.InvalidURL:
            self.fail(BAD_URL)

    async def _steps(self, pause: float, stopped: Callable[[], bool]) -> None:
        """Каждый ответ входит в цепочку. Один повтор разрешён на весь адрес."""
        seen = {urldefrag(self.url).url}
        target: str | None = self.url
        while target is not None:
            self.target, self.response = target, None
            self.target_started = self.clock()
            request = self.client.build_request("GET", target)
            response = await self.client.send(request, stream=True)
            self.response = response
            try:
                location = response.headers.get("location")
                path = self._path(target)
                spent = self.clock() - self.target_started
                self.chain.append(Hop(target, path, response.status_code, location, spent))
                repeat = not self.retried and response.status_code in RETRY_CODES
                if not repeat:
                    target = self._next(response.status_code, location, seen)
                    if target is None:
                        await self._last(response)
            finally:
                await response.aclose()
            if repeat:
                self.retried = True
                delay = _retry_delay(response.headers.get("retry-after", ""), pause)
                await _wait_retry(delay, stopped)
                continue
            if target is not None:
                seen.add(target)
        self.finished = self.clock()

    def _next(self, code: int, location: str | None, seen: set[str]) -> str | None:
        """Адрес следующего шага или `None`: цепочка кончилась, у 3xx — с причиной."""
        if not 300 <= code < 400:
            return None
        reason = self._refusal(code, location, seen)
        if reason is not None:
            self.outcome, self.reason = Outcome.REDIRECT, reason
            return None
        assert location is not None
        return _target(self.target, location)

    def _refusal(self, code: int, location: str | None, seen: set[str]) -> str | None:
        """Причина не идти к цели; `None` — идти."""
        if code not in FOLLOWED:
            return f"код {code} дальше не ведёт"
        if not location:
            return NO_LOCATION
        target = _target(self.target, location)
        if target is None:
            return BAD_LOCATION
        return self._target_refusal(target, seen)

    def _target_refusal(self, target: str, seen: set[str]) -> str | None:
        """Цель — до запроса: своя страница, robots.txt, не было в цепочке, предел шагов."""
        path = self.own(target)
        if isinstance(path, enum.Enum):
            return FOREIGN if path.value == FOREIGN_MEMBER else f"{NOT_PAGE}: {path.value}"
        if is_action(path):
            return ACTION
        if not self.allows(target):
            return DISALLOWED
        if target in seen:
            return CYCLE
        # Повтор того же GET добавляет ответ в цепочку и не расходует перенаправление.
        if len(seen) > self.client.max_redirects:
            return f"перенаправлений больше {self.client.max_redirects}"
        return None

    async def _last(self, response: httpx.Response) -> None:
        """Последний ответ: 3xx — исход дан судом цели; 2xx HTML — тело и копия; 2xx иного типа
        — «не HTML»; иной код — «ошибка ответа»."""
        code = response.status_code
        content_type = response.headers.get("content-type")
        if 300 <= code < 400:
            return
        if not 200 <= code < 300:
            self.outcome, self.reason = Outcome.ERROR, f"сайт ответил {code}"
        elif not _is_html(content_type):
            self.outcome, self.reason = Outcome.NOT_HTML, f"тип {content_type} — не HTML"
        else:
            await self._read(response)

    async def _read(self, response: httpx.Response) -> None:
        """Тело под потолком Ч4.1а — счётом байт и копией gzip по ходу чтения."""
        packer = zlib.compressobj(COPY_LEVEL, zlib.DEFLATED, zlib.MAX_WBITS | 16)
        parts: list[bytes] = []
        size = 0
        async for chunk in response.aiter_raw():
            size += len(chunk)
            parts.append(packer.compress(chunk))
        parts.append(packer.flush())
        self.outcome = Outcome.READ
        self.body_bytes, self.copy = size, b"".join(parts)
        self.truncated = "guard_truncated" in response.extensions

    def _path(self, url: str) -> str | None:
        """Путь своей страницы; у адреса не страницы — нет."""
        path = self.own(url)
        return None if isinstance(path, enum.Enum) else path

    def fail(self, reason: str, *, cause: str | None = None, retry: bool = False) -> None:
        """«Не прочитана» с причиной: тела и копии нет."""
        self.outcome, self.reason, self.cause = Outcome.FAILED, reason, cause
        self.retry = retry and not self.retried
        self.body_bytes, self.truncated, self.copy = 0, False, None
        self.finished = self.clock()

    def value(self) -> PageFetch:
        """Итог: последний запрос — адрес, путь, ответ и его заголовки."""
        response, finished = self.response, self.finished or self.clock()
        return PageFetch(
            url=self.url,
            path=self._path(self.url),
            final_url=self.target,
            final_path=self._path(self.target),
            status=None if response is None else response.status_code,
            outcome=self.outcome,
            reason=self.reason,
            cause=self.cause,
            chain=tuple(self.chain),
            headers=() if response is None else tuple(response.headers.multi_items()),
            seconds=self.clock() - self.started,
            final_seconds=finished - self.target_started,
            body_bytes=self.body_bytes,
            truncated=self.truncated,
            copy=self.copy,
            retry=self.retry,
        )
