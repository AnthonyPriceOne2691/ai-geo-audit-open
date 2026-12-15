"""Сайт для запроса страниц (Ч4.4): ответы по адресу целиком — со схемой и запросом, по порядку
запросов к нему, последний повторяется; у ответа код, заголовки парами — с повторами и байтами вне
ASCII, тело одним куском, кусками или каплей с паузой, задержка до заголовков — или исключение
вместо ответа. Сайт встаёт внутренним транспортом клиента защиты Ч4.1а с ложным DNS
(`install_pages`): защита адреса, потолок, сроки и распаковка — настоящие. Счёт — запросы по
адресам, отданные заголовки и прочитанные байты тела по адресам."""

from __future__ import annotations

import asyncio
import zlib
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
import pytest
from net_fakes import FakeDns, install_dns

from ai_geo_audit.net import transport

#: Сайт аудита и его страница по умолчанию.
SITE = "https://site.example"
HTML = b"<html><body>x</body></html>"
#: Заголовок ответа: имя и значение строкой или байтами, как на сети.
Header = tuple[str, str | bytes]
HTML_TYPE: Header = ("Content-Type", "text/html; charset=utf-8")
MIB = 1024 * 1024


@dataclass(frozen=True)
class PageReply:
    """Ответ Сайта: код, заголовки по порядку, тело; `piece` — кусок сети в байтах, 0 — тело одним
    куском; `pause` — пауза перед каждым куском, с; `delay` — задержка до заголовков, с.
    `Content-Length` Сайт добавляет в конец, если его не назвали."""

    status: int = 200
    headers: tuple[Header, ...] = ()
    body: bytes = b""
    piece: int = 0
    pause: float = 0.0
    delay: float = 0.0


def page(
    body: bytes = HTML, *headers: Header, status: int = httpx.codes.OK, delay: float = 0.0
) -> PageReply:
    """Ответ с телом; без своих заголовков — HTML в UTF-8."""
    return PageReply(status, headers or (HTML_TYPE,), body, delay=delay)


def moved(location: str | None, *extra: Header, status: int = 301, delay: float = 0.0) -> PageReply:
    """Перенаправление на `location`; `None` — без `Location`."""
    headers = extra if location is None else (("Location", location), *extra)
    return PageReply(status, headers, delay=delay)


def zero_gzip(size: int) -> bytes:
    """gzip из `size` нулевых байт — сжатием по МиБ, без несжатого тела целиком в памяти."""
    packer = zlib.compressobj(9, zlib.DEFLATED, zlib.MAX_WBITS | 16)
    block = bytes(MIB)
    parts = [packer.compress(block) for _ in range(size // MIB)]
    return b"".join([*parts, packer.flush()])


class _Body(httpx.AsyncByteStream):
    """Тело ответа кусками: отданные читающему байты — в счёт Сайта по адресу."""

    def __init__(self, site: PageSite, url: str, reply: PageReply) -> None:
        self.site, self.url, self.reply = site, url, reply

    async def __aiter__(self) -> AsyncIterator[bytes]:
        body = self.reply.body
        piece = self.reply.piece or len(body) or 1
        for start in range(0, len(body), piece):
            await asyncio.sleep(self.reply.pause)
            chunk = body[start : start + piece]
            self.site.read[self.url] += len(chunk)
            yield chunk


class PageSite(httpx.AsyncBaseTransport):
    """Сайт: `serve` — ответы адреса по порядку; `requests` — запросы, дошедшие до внутреннего
    транспорта; `answered` — адреса, чьи заголовки отданы; `read` — прочитанные байты тела по
    адресам; `verify` — проверка сертификата у каждого созданного транспорта; `dns` — ложный DNS.
    Адрес без ответов — `KeyError`: тест забыл его назвать."""

    def __init__(self, dns: FakeDns) -> None:
        self.dns = dns
        self.routes: dict[str, list[PageReply | BaseException]] = {}
        self.requests: list[httpx.Request] = []
        self.answered: list[str] = []
        self.read: Counter[str] = Counter()
        self.verify: list[bool] = []

    def serve(self, url: str, *replies: PageReply | BaseException) -> None:
        """Ответы адреса по порядку запросов, последний — и дальше."""
        self.routes[url] = list(replies)

    def asked(self, url: str) -> int:
        """Сколько раз адрес запрошен."""
        return sum(str(sent.url) == url for sent in self.requests)

    def sent_to(self, url: str) -> httpx.Request:
        """Единственный запрос адреса."""
        [sent] = [request for request in self.requests if str(request.url) == url]
        return sent

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen = self.asked(url)
        self.requests.append(request)
        replies = self.routes[url]
        reply = replies[min(seen, len(replies) - 1)]
        if isinstance(reply, BaseException):
            raise reply
        await asyncio.sleep(reply.delay)
        self.answered.append(url)
        headers = list(reply.headers)
        if all(name.lower() != "content-length" for name, _ in headers):
            headers.append(("Content-Length", str(len(reply.body))))
        stream = _Body(self, url, reply)
        return httpx.Response(reply.status, headers=headers, stream=stream, request=request)


def install_pages(monkeypatch: pytest.MonkeyPatch) -> PageSite:
    """Сайт вместо внутреннего транспорта клиента защиты и ложный DNS на время теста."""
    site = PageSite(install_dns(monkeypatch))

    def inner(verify: bool) -> PageSite:
        site.verify.append(verify)
        return site

    monkeypatch.setattr(transport, "_public_only_transport", inner)
    return site
