"""Клиент → разбор (A573): тело ответа клиента защиты Ч4.1а с `Content-Encoding: gzip` — карта,
сжатая дважды, и карта двумя членами gzip — разбор `parse` при кусках сети целиком, по 1 и 7 байт.
Каждый тест — под сторожем `WATCH` с."""

from __future__ import annotations

import gzip
from collections.abc import Iterator

import httpx
import pytest
from hang_guard import WATCH, no_hang
from net_fakes import Site, install_dns

from ai_geo_audit.crawl.sitemap_parse import Entry, Kind, SitemapFile, parse
from ai_geo_audit.net.transport import GuardedTransport

NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
LIMIT = 10 * 1024 * 1024
MAP = (
    f'<urlset xmlns="{NS}"><url><loc>https://site.example/a</loc></url>'
    "<url><loc>https://site.example/b</loc><lastmod>2026-11-30</lastmod></url>"
    "<url><loc><![CDATA[https://site.example/c?x=1&y=2]]></loc></url></urlset>"
).encode()
ENTRIES = (
    Entry("https://site.example/a"),
    Entry("https://site.example/b", "2026-11-30"),
    Entry("https://site.example/c?x=1&y=2"),
)
HALF = len(MAP) // 2
BODIES = {
    "сжатая дважды": gzip.compress(gzip.compress(MAP, mtime=0), mtime=0),
    "два члена": gzip.compress(MAP[:HALF], mtime=0) + gzip.compress(MAP[HALF:], mtime=0),
}


@pytest.fixture(autouse=True)
def watched() -> Iterator[None]:
    """Каждый тест модуля — под сторожем `WATCH` с: зависший цикл тела или разбора падает своей
    причиной, а не уходит в срок порчи (CI №79)."""
    with no_hang(WATCH):
        yield


@pytest.mark.parametrize("piece", [0, 1, 7], ids=["целиком", "по байту", "по 7 байт"])
@pytest.mark.parametrize("body", list(BODIES.values()), ids=list(BODIES))
async def test_a573_client_then_parse(
    monkeypatch: pytest.MonkeyPatch, body: bytes, piece: int
) -> None:
    """A573, клиент → `parse`: карта, сжатая дважды, и карта двумя членами gzip с
    `Content-Encoding: gzip` — кусками сети целиком, по 1 и 7 байт: записи карты целиком, признаков
    нет; у сжатой дважды второй слой снят по сигнатуре, у двух членов «XML не разобран» нет."""
    install_dns(monkeypatch)
    site = Site({"site.example/sitemap.xml": (200, {"Content-Encoding": "gzip"})})
    site.body, site.piece = body, piece
    async with httpx.AsyncClient(transport=GuardedTransport(site)) as client:
        response = await client.get("https://site.example/sitemap.xml")
    cut = "guard_truncated" in response.extensions
    assert parse(response.content, limit=LIMIT, cut=cut) == SitemapFile(Kind.MAP, ENTRIES)
