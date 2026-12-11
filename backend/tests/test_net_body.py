"""Тело ответа (A433, A434, A436, A573): потолок по распакованным байтам и отметка
`guard_truncated`, бомба gzip — по куску на шаг и малым пиком памяти, gzip и deflate с обёрткой zlib
и без — целиком и мелкими кусками сети; непрошеное сжатие — отказ, `identity` и пустое — не сжатие,
`Accept-Encoding` — только из того, что распаковываем; charset, которым текст не читается, — убран с
параметрами, прочие заголовки — на месте; члены gzip подряд — целиком, потолок — на их сумму, мусор
после члена не копится и кончает чтение, битый член не первым — тоже, сжатого по сети — не больше
потолка и запаса. Сверх примеров спеки: обрезанный ответ закрывает свой внутренний поток, имя
сжатия — без регистра, у deflate членов нет, край сырого потолка, годный ответ дочитан до конца
сети, выдачи членов по байту склеены до шага. Сайт — подмена внутреннего транспорта; потолок —
аргументом или из настроек. Каждый тест — под сторожем `WATCH` с, сторож памяти склейки членов —
`BODY_WATCH` с."""

from __future__ import annotations

import asyncio
import gzip
import hashlib
import time
import tracemalloc
import zlib
from collections.abc import AsyncIterator, Callable, Iterator

import httpx
import pytest
from hang_guard import body_watched, no_hang, watch_of
from net_fakes import FakeDns, Site, install_dns

from ai_geo_audit.net.body import CappedStream, UnboundedEncodingError
from ai_geo_audit.net.transport import GuardedTransport

URL = "https://site.example/"
#: Обычная страница около 150 КБ.
PAGE = ("<p>страница</p>" * 6500).encode()


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест модуля — под сторожем `WATCH` с, сторож памяти (`body_watched`) — `BODY_WATCH` с:
    порча условия выхода из цикла распаковки падает своей причиной, а не уходит в срок порчи
    (CI №79, порча 16 `_next_member`)."""
    with no_hang(watch_of(request.function)):
        yield


@pytest.fixture
def dns(monkeypatch: pytest.MonkeyPatch) -> FakeDns:
    """Ложный DNS на время теста."""
    return install_dns(monkeypatch)


def site_with(body: bytes, **headers: str) -> Site:
    """Сайт: ответ на `/` с телом `body` и заголовками (`Content_Encoding` → `Content-Encoding`)."""
    site = Site({"site.example/": (200, {k.replace("_", "-"): v for k, v in headers.items()})})
    site.body = body
    return site


def over(site: Site, limit: int | None = None) -> httpx.AsyncClient:
    """Клиент над Сайтом с транспортом защиты; `limit` — потолок, иначе из настроек."""
    return httpx.AsyncClient(transport=GuardedTransport(site, max_response_bytes=limit))


async def streamed(client: httpx.AsyncClient) -> list[int]:
    """Длины кусков тела, как их отдаёт поток ответа."""
    async with client.stream("GET", URL) as response:
        return [len(chunk) async for chunk in response.aiter_raw()]


async def test_a433_body_is_cut_at_the_cap_and_marked(dns: FakeDns) -> None:
    """A433: 5000 байт при потолке 1000 — 1000 байт и отметка `guard_truncated` — 1000."""
    async with over(site_with(b"x" * 5000), 1000) as client:
        response = await client.get(URL)
    assert (len(response.content), response.extensions["guard_truncated"]) == (1000, 1000)


class ClosedFlag(httpx.AsyncByteStream):
    """Внутренний поток: 5000 байт одним куском; `closed` — позван ли его `aclose`. Свой `aclose`, а
    не соединение настоящей службы: поток httpcore закрывают и финализаторы асинхронных генераторов
    — без `aclose` обёртки служба видит закрытие на миллисекунду позже (проба 18)."""

    def __init__(self) -> None:
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"x" * 5000

    async def aclose(self) -> None:
        self.closed = True


async def test_cut_response_closes_the_inner_stream(dns: FakeDns) -> None:
    """5000 байт при потолке 1000 — 1000 байт, отметка, и закрытый ответ закрыл внутренний поток
    ещё при живом клиенте: иначе соединение обрезанного ответа отпускает сборщик, а не обёртка.
    Сверх примеров спеки."""
    inner_stream = ClosedFlag()
    inner = httpx.MockTransport(lambda sent: httpx.Response(200, stream=inner_stream, request=sent))
    async with httpx.AsyncClient(transport=GuardedTransport(inner, max_response_bytes=1000)) as c:
        response = await c.get(URL)
        closed_while_client_lives = inner_stream.closed
    assert (len(response.content), response.extensions["guard_truncated"]) == (1000, 1000)
    assert closed_while_client_lives


async def test_a433_gzip_bomb_is_cut_by_decompressed_bytes(dns: FakeDns) -> None:
    """A433: 30 МБ нулей в gzip — меньше 50 КБ по сети — при потолке 1 МБ: ровно 1 000 000 байт,
    отметка."""
    bomb = gzip.compress(bytes(30_000_000))
    assert len(bomb) < 50_000
    async with over(site_with(bomb, Content_Encoding="gzip"), 1_000_000) as client:
        response = await client.get(URL)
    assert (len(response.content), response.extensions["guard_truncated"]) == (1_000_000,) * 2


async def test_a433_bomb_streams_in_steps_at_the_default_cap(dns: FakeDns) -> None:
    """A433: та же бомба при умолчании, чтение потоком — куски не больше 65 536 байт, всего
    10 485 760, пик памяти (`tracemalloc`) меньше 5 МБ."""
    site = site_with(gzip.compress(bytes(30_000_000)), Content_Encoding="gzip")
    tracemalloc.start()
    try:
        async with over(site) as client:
            sizes = await streamed(client)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert (max(sizes), sum(sizes)) == (65_536, 10_485_760)
    assert peak < 5 * 1024 * 1024


async def test_a433_inflate_step_is_not_longer_than_the_cap(dns: FakeDns) -> None:
    """A433: 2 МБ нулей в gzip при потолке 1000 — куски не больше 1000, всего 1000."""
    async with over(site_with(gzip.compress(bytes(2_000_000)), Content_Encoding="gzip"), 1000) as c:
        sizes = await streamed(c)
    assert (max(sizes), sum(sizes)) == (1000, 1000)


async def test_a433_ordinary_gzip_page_arrives_whole(dns: FakeDns) -> None:
    """A433: обычная страница около 150 КБ в gzip — целиком, без `content-encoding` и
    `content-length`, `Content-Type` на месте; сайт получил `Accept-Encoding: gzip, deflate`."""
    site = site_with(gzip.compress(PAGE), Content_Encoding="gzip", Content_Type="text/html")
    async with over(site) as client:
        response = await client.get(URL)
    assert response.content == PAGE
    assert not {"content-encoding", "content-length"} & set(response.headers.keys())
    assert response.headers["Content-Type"] == "text/html"
    assert site.requests[0].headers["Accept-Encoding"] == "gzip, deflate"


PACKED: dict[str, tuple[str, Callable[[bytes], bytes]]] = {
    "gzip": ("gzip", gzip.compress),
    "deflate с обёрткой zlib": ("deflate", zlib.compress),
    "deflate без обёртки": ("deflate", lambda raw: zlib.compress(raw)[2:-4]),
}


@pytest.mark.parametrize("piece", [0, 1, 13], ids=["целиком", "по байту", "по 13 байт"])
@pytest.mark.parametrize(("coding", "pack"), list(PACKED.values()), ids=list(PACKED))
async def test_a433_compressed_body_whole_and_in_small_pieces(
    dns: FakeDns, coding: str, pack: Callable[[bytes], bytes], piece: int
) -> None:
    """A433: gzip, deflate с обёрткой zlib и без — тело целиком и кусками сети по байту и по 13
    байт: вид deflate решают первые два байта, а не первая попытка (проба 15)."""
    site = site_with(pack(PAGE), Content_Encoding=coding)
    site.piece = piece
    async with over(site) as client:
        assert (await client.get(URL)).content == PAGE


#: Блок deflate без сжатия на 23 байта: первые байты `01 17` кратны 31, а метод — не 8.
STORED = bytes.fromhex("01 17 00 e8 ff") + b"stored block of 23 byte"
RAW_HEADS = {
    "в два байта": (b"\x4a\x04", b"a"),
    "первые байты кратны 31": (STORED, b"stored block of 23 byte"),
}


@pytest.mark.parametrize(("sent", "page"), list(RAW_HEADS.values()), ids=list(RAW_HEADS))
async def test_a433_raw_deflate_is_told_by_both_header_rules(
    dns: FakeDns, sent: bytes, page: bytes
) -> None:
    """A433: deflate без обёртки — оборванный поток в два байта даёт свой знак, блок без сжатия с
    первыми байтами, кратными 31, но не методом 8 — тело: вид решают оба условия заголовка zlib и
    первые же два байта (проба 16)."""
    async with over(site_with(sent, Content_Encoding="deflate")) as client:
        assert (await client.get(URL)).content == page


async def test_a433_body_under_the_cap_has_no_mark(dns: FakeDns) -> None:
    """A433: ответ 500 байт при потолке 1000 — 500 байт без отметки, `Content-Length` на месте."""
    async with over(site_with(b"x" * 500), 1000) as client:
        response = await client.get(URL)
    assert (len(response.content), response.headers["Content-Length"]) == (500, "500")
    assert "guard_truncated" not in response.extensions


async def test_a433_stream_marks_its_own_dict_without_the_transport() -> None:
    """A433: поток с потолком без транспорта — 4 байта из 10 и отметка в своём `marks`."""
    deadline = (5.0, asyncio.get_running_loop().time() + 5)
    stream = CappedStream(
        httpx.ByteStream(b"x" * 10),
        limit=4,
        decoder=None,
        deadline=deadline,
        request=httpx.Request("GET", URL),
    )
    assert b"".join([chunk async for chunk in stream]) == b"xxxx"
    assert stream.marks == {"guard_truncated": 4}


@pytest.mark.parametrize("coding", ["br", "zstd", "gzip, gzip", "compress"])
async def test_a434_unasked_compression_with_a_body_is_refused(dns: FakeDns, coding: str) -> None:
    """A434: непустое тело с `Content-Encoding` — `br`, `zstd`, `gzip, gzip`, `compress` — отказ
    словами; это `httpx.DecodingError`."""
    async with over(site_with(b"packed", Content_Encoding=coding)) as client:
        with pytest.raises(UnboundedEncodingError) as caught:
            await client.get(URL)
    assert str(caught.value) == (
        f"сайт сжал ответ https://site.example/ в «{coding}»: такое сжатие не просили и "
        "распаковать с пределом не можем"
    )
    assert isinstance(caught.value, httpx.DecodingError)


@pytest.mark.parametrize("coding", ["GZIP", "Gzip"])
async def test_compression_name_is_case_insensitive(dns: FakeDns, coding: str) -> None:
    """Имя сжатия — без регистра (RFC 9110 §8.4.1): `Content-Encoding: GZIP` и `Gzip` — тело
    целиком, без `content-encoding`, а не отказ непрошеному сжатию. Сверх примеров спеки."""
    async with over(site_with(gzip.compress(PAGE), Content_Encoding=coding)) as client:
        response = await client.get(URL)
    assert response.content == PAGE
    assert "content-encoding" not in response.headers


async def test_a434_unasked_compression_with_an_empty_body_passes(dns: FakeDns) -> None:
    """A434: `br` с пустым телом — 200, тело пустое."""
    async with over(site_with(b"", Content_Encoding="br")) as client:
        response = await client.get(URL)
    assert (response.status_code, response.content) == (200, b"")


BROKEN = {
    "gzip": ("gzip", b"not gzip at all", "incorrect header check"),
    "deflate": ("deflate", b"not gzip at all", "invalid block type"),
    "метка gzip, данные zlib": ("gzip", zlib.compress(b"plain"), "incorrect header check"),
}


@pytest.mark.parametrize(("coding", "sent", "reason"), list(BROKEN.values()), ids=list(BROKEN))
async def test_a434_broken_compression_is_a_decoding_error(
    dns: FakeDns, coding: str, sent: bytes, reason: str
) -> None:
    """A434: битый gzip, битый deflate и данные zlib под меткой gzip — `httpx.DecodingError`
    «сжатый ответ (gzip) не распаковывается: …» с причиной zlib: метка gzip — только gzip, вид по
    заголовку не угадывается."""
    async with over(site_with(sent, Content_Encoding=coding)) as client:
        with pytest.raises(httpx.DecodingError) as caught:
            await client.get(URL)
    assert str(caught.value) == (
        f"сжатый ответ ({coding}) не распаковывается: Error -3 while decompressing data: {reason}"
    )


NOT_PACKED = {
    "identity": ("identity", b"plain"),
    "пустой": ("", b"plain"),
    "identity, gzip": ("identity, gzip", gzip.compress(b"plain")),
}


@pytest.mark.parametrize(("coding", "sent"), list(NOT_PACKED.values()), ids=list(NOT_PACKED))
async def test_a434_identity_and_empty_coding_are_not_compression(
    dns: FakeDns, coding: str, sent: bytes
) -> None:
    """A434: `Content-Encoding` — `identity`, пустой, `identity, gzip` — тело читается: `identity`
    и пустое значение сжатием не считаются, список — через запятую."""
    async with over(site_with(sent, Content_Encoding=coding)) as client:
        assert (await client.get(URL)).content == b"plain"


ASKED = {
    "gzip, deflate, br, zstd": "gzip, deflate",
    "br;q=1.0, gzip;q=0.5": "gzip;q=0.5",
    "identity": "identity",
    "br": "gzip, deflate",
}


@pytest.mark.parametrize(("asked", "sent"), list(ASKED.items()), ids=list(ASKED))
async def test_a434_site_gets_only_what_we_inflate(dns: FakeDns, asked: str, sent: str) -> None:
    """A434: вызывающий шлёт `Accept-Encoding` — сайт получает только то, что распаковываем с
    пределом; не осталось ничего — `gzip, deflate`."""
    site = site_with(b"ok")
    async with over(site) as client:
        await client.get(URL, headers={"Accept-Encoding": asked})
    assert site.requests[0].headers["Accept-Encoding"] == sent


@pytest.mark.parametrize("charset", ["zlib", "base64", "rot13", "undefined", "idna"])
async def test_a436_charset_that_reads_no_text_is_dropped(dns: FakeDns, charset: str) -> None:
    """A436: `charset` — `zlib`, `base64`, `rot13`, `undefined`, `idna` — `response.text` читается
    (utf-8) без ошибки, `Content-Type` — `text/html`."""
    site = site_with("привет".encode(), Content_Type=f"text/html; charset={charset}")
    async with over(site) as client:
        response = await client.get(URL)
    assert (response.text, response.headers["Content-Type"]) == ("привет", "text/html")


async def test_a436_all_parameters_go_with_the_unreadable_charset(dns: FakeDns) -> None:
    """A436: `text/html; q=1; charset=zlib` — `Content-Type` — `text/html`, без параметров."""
    site = site_with(b"ok", Content_Type="text/html; q=1; charset=zlib")
    async with over(site) as client:
        response = await client.get(URL)
    assert response.headers["Content-Type"] == "text/html"


@pytest.mark.parametrize("charset", ["windows-1251", "utf-16"])
async def test_a436_real_charset_stays(dns: FakeDns, charset: str) -> None:
    """A436: `charset=windows-1251` и `charset=utf-16` с телом в них — заголовок прежний, текст
    раскодирован: пробное чтение одного байта в utf-16 — не отказ кодека."""
    site = site_with("привет".encode(charset), Content_Type=f"text/html; charset={charset}")
    async with over(site) as client:
        response = await client.get(URL)
    assert response.headers["Content-Type"] == f"text/html; charset={charset}"
    assert response.text == "привет"


#: Карта двумя членами gzip подряд (A573, по вопросу 19 Ч4.3а).
MAP = b"<urlset><url><loc>https://site.example/a</loc></url><url><loc>https://site.example/b</loc></url></urlset>"


@pytest.mark.parametrize("piece", [0, 1, 7], ids=["целиком", "по байту", "по 7 байт"])
async def test_a573_gzip_members_in_a_row_arrive_whole(dns: FakeDns, piece: int) -> None:
    """A573: карта двумя членами gzip с `Content-Encoding: gzip` — тело целиком и при кусках сети
    по байту и по 7 байт: сигнатура второго члена, разрезанная кусками, дожидается второго байта."""
    half = len(MAP) // 2
    site = site_with(
        gzip.compress(MAP[:half], mtime=0) + gzip.compress(MAP[half:], mtime=0),
        Content_Encoding="gzip",
    )
    site.piece = piece
    async with over(site) as client:
        assert (await client.get(URL)).content == MAP


async def test_a573_junk_after_the_member_is_not_kept(dns: FakeDns) -> None:
    """A573: член gzip и 50 МиБ мусора кусками сети по 64 КиБ с `Content-Encoding: gzip` — тело —
    член, остаток не читается: пик памяти (`tracemalloc`) меньше 5 МБ (до правки — 52 МБ,
    проба 7)."""
    site = site_with(gzip.compress(MAP, mtime=0) + b"j" * (50 * 2**20), Content_Encoding="gzip")
    site.piece = 64 * 1024
    tracemalloc.start()
    try:
        async with over(site) as client:
            content = (await client.get(URL)).content
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert (content, peak < 5 * 1024 * 1024) == (MAP, True)


async def test_a573_gzip_members_share_the_cap(dns: FakeDns) -> None:
    """A573: два члена gzip по 40 КиБ с `Content-Encoding: gzip` при потолке 65 536 — 65 536 байт
    и отметка: потолок — на сумму членов, а не на член."""
    member = gzip.compress(b"x" * 40 * 1024, mtime=0)
    async with over(site_with(member * 2, Content_Encoding="gzip"), 65536) as client:
        response = await client.get(URL)
    assert (len(response.content), response.extensions["guard_truncated"]) == (65536, 65536)


class Paced(httpx.AsyncByteStream):
    """Тело кусками `chunks`, перед каждым после первого — пауза `pause` с; `sent` — сколько кусков
    отдано, `done` — поток дочитан до конца."""

    def __init__(self, chunks: list[bytes], pause: float = 0.0) -> None:
        self.chunks, self.pause, self.sent, self.done = chunks, pause, 0, False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for chunk in self.chunks:
            if self.sent:
                await asyncio.sleep(self.pause)
            self.sent += 1
            yield chunk
        self.done = True


def paced(
    stream: Paced, *, deadline: float, limit: int | None = None, coding: str = "gzip"
) -> httpx.AsyncClient:
    """Клиент с транспортом защиты над ответом `Content-Encoding: coding` с телом `stream`."""
    inner = httpx.MockTransport(
        lambda sent: httpx.Response(
            200, headers={"Content-Encoding": coding}, stream=stream, request=sent
        )
    )
    guard = GuardedTransport(inner, deadline=deadline, max_response_bytes=limit)
    return httpx.AsyncClient(transport=guard)


async def test_a573_junk_after_the_member_ends_the_read(dns: FakeDns) -> None:
    """A573: член gzip, через 0,1 с два байта мусора, дальше мусор кусками по 64 КиБ каждые 0,1 с,
    всего 5 с, с `Content-Encoding: gzip` при сроке 1 с — тело — член, без отказа по сроку и
    быстрее 0,5 с: чтение кончил первый остаток длиннее байта, второй кусок."""
    stream = Paced([gzip.compress(MAP, mtime=0), b"jj", *[b"j" * 65536] * 48], pause=0.1)
    started = time.monotonic()
    async with paced(stream, deadline=1) as client:
        content = (await client.get(URL)).content
    assert (content, time.monotonic() - started < 0.5, stream.sent) == (MAP, True, 2)


#: Мусор за сигнатурой `1f 8b` после члена: байты подряд, случайные (повторимо — из sha512), знак.
JUNK = {
    "байты подряд": bytes(range(40)),
    "случайные": hashlib.sha512(b"junk").digest()[:40],
    "один знак": b"x" * 40,
}


@pytest.mark.parametrize("piece", [1, 7, 64, 65536], ids=["1", "7", "64", "64 КиБ"])
@pytest.mark.parametrize("junk", list(JUNK.values()), ids=list(JUNK))
async def test_a573_broken_next_member_ends_the_read(dns: FakeDns, junk: bytes, piece: int) -> None:
    """A573: член gzip карты, затем `1f 8b` и 40 байт мусора, с `Content-Encoding: gzip` кусками
    сети по 1, 7, 64 байта и 64 КиБ — тело — член, без отказа и без отметки «обрезан»: битый член
    не первым кончает чтение, как остаток не-член, и куска за ним транспорт не просит (до правки —
    отказ «сжатый ответ (gzip) не распаковывается: …», тело терялось)."""
    body = gzip.compress(MAP, mtime=0) + b"\x1f\x8b" + junk
    stream = Paced([body[at : at + piece] for at in range(0, len(body), piece)] + [b"tail"])
    async with paced(stream, deadline=5) as client:
        response = await client.get(URL)
    marked = "guard_truncated" in response.extensions
    assert (response.content, marked, stream.done) == (MAP, False, False)


@pytest.mark.parametrize(("coding", "pack"), list(PACKED.values()), ids=list(PACKED))
async def test_whole_compressed_response_is_read_to_the_end(
    dns: FakeDns, coding: str, pack: Callable[[bytes], bytes]
) -> None:
    """Сверх примеров: годный ответ — gzip, deflate с обёрткой zlib и без — дочитан до конца сети:
    остаток за концом потока пуст, и соединение уходит в пул (проба 10)."""
    stream = Paced([pack(MAP)])
    async with paced(stream, deadline=5, coding=coding) as client:
        assert (await client.get(URL)).content == MAP
    assert stream.done


async def test_deflate_then_gzip_member_is_deflate_only(dns: FakeDns) -> None:
    """Сверх примеров: поток deflate и за ним член gzip с `Content-Encoding: deflate` — тело —
    только поток deflate: у deflate членов нет."""
    body = zlib.compress(MAP) + gzip.compress(b"tail", mtime=0)
    async with over(site_with(body, Content_Encoding="deflate")) as client:
        assert (await client.get(URL)).content == MAP


#: Пустой член gzip — 20 байт: заголовок, пустой блок и хвост.
EMPTY = gzip.compress(b"", mtime=0)


async def test_a573_empty_members_are_cut_by_raw_bytes(dns: FakeDns) -> None:
    """A573: поток пустых членов gzip кусками по 4000 байт, всего 200 МБ, с `Content-Encoding: gzip`
    при потолке 65 536 и сроке 1 с — «обрезан» по сырым байтам (больше потолка и запаса 64 КиБ):
    тело пустое, отметка 0, быстрее 0,5 с, а не отказ по сроку."""
    stream = Paced([EMPTY * 200] * 50_000)
    started = time.monotonic()
    async with paced(stream, deadline=1, limit=65536) as client:
        response = await client.get(URL)
    elapsed = time.monotonic() - started
    assert (response.content, response.extensions["guard_truncated"], elapsed < 0.5) == (
        b"",
        0,
        True,
    )


async def test_a573_incompressible_body_at_the_cap_is_whole(dns: FakeDns) -> None:
    """A573: несжимаемое тело ровно в потолок 65 536, сжатое gzip, с `Content-Encoding: gzip` —
    65 536 байт без отметки: сжатое длиннее распакованного на служебные байты, их покрывает
    запас."""
    body = b"".join(hashlib.sha256(n.to_bytes(4, "big")).digest() for n in range(2048))
    packed = gzip.compress(body, mtime=0)
    assert len(packed) > len(body) == 65536
    async with over(site_with(packed, Content_Encoding="gzip"), 65536) as client:
        response = await client.get(URL)
    assert (response.content, "guard_truncated" in response.extensions) == (body, False)


@pytest.mark.parametrize(("members", "cut"), [(6554, False), (6555, True)])
async def test_raw_cap_edge(dns: FakeDns, members: int, cut: bool) -> None:
    """Сверх примеров — край сырого потолка: пустые члены одним куском ровно на потолок 65 544 и
    запас 65 536 (131 080 байт) — не «обрезан»; на член больше — «обрезан»."""
    async with over(site_with(EMPTY * members, Content_Encoding="gzip"), 65544) as client:
        response = await client.get(URL)
    assert ("guard_truncated" in response.extensions) is cut


#: Член gzip с телом в байт — 21 байт.
ONE = gzip.compress(b"x", mtime=0)
ONES = {
    "под потолком": (None, ONE * 50_000, b"x" * 50_000, None),
    "и член нулей": (
        None,
        ONE * 3000 + gzip.compress(bytes(200_000), mtime=0),
        b"x" * 3000 + bytes(200_000),
        None,
    ),
    "сырой потолок": (65536, ONE * 50_000, b"x" * 6241, 6241),
}


@pytest.mark.parametrize(("limit", "body", "page", "mark"), list(ONES.values()), ids=list(ONES))
@body_watched
async def test_one_byte_members_are_glued_up_to_the_step(
    dns: FakeDns, limit: int | None, body: bytes, page: bytes, mark: int | None
) -> None:
    """Сверх примеров: 50 000 членов gzip по байту, 3000 таких и член 200 000 нулей, те же 50 000
    при потолке 65 536 — кусками сети по 64 КиБ: выдач не больше кусков сети и тела на шаг, а не по
    выдаче на член (до правки), кусок — не длиннее шага и после склейки, пик памяти (`tracemalloc`)
    меньше 1 МиБ (до правки у 50 000 — 2,3 МБ); тело и отметка — прежние, у сырого потолка —
    сколько отдано."""
    site = site_with(body, Content_Encoding="gzip")
    site.piece = 64 * 1024
    tracemalloc.start()
    try:
        async with over(site, limit) as client, client.stream("GET", URL) as response:
            pieces = [chunk async for chunk in response.aiter_raw()]
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert (b"".join(pieces), response.extensions.get("guard_truncated")) == (page, mark)
    assert (max(map(len, pieces)) <= 65_536, peak < 2**20) == (True, True)
    assert len(pieces) <= len(body) // site.piece + 1 + len(page) // 65_536 + 1
