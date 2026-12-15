"""Тело ответа исходящего запроса (Ч4.1а): потолок по распакованным байтам — лишнее не читается и не
распаковывается, обрезанный ответ отмечен; gzip и deflate распаковывает транспорт шагами не длиннее
64 КБ и потолка; непрошеное сжатие с непустым телом — отказ; `Accept-Encoding` — только из того, что
распаковываем с пределом; charset, которым текст не читается, из `Content-Type` убран.

Бомба gzip — малое сжатое тело, которое разворачивается в огромное, а распаковку httpx делает
выше транспорта, и потолок её не видел бы. Поэтому распаковка — здесь, и httpx получает ответ без
`Content-Encoding`. Срок ответа держит и каждый кусок тела: капля по байту укладывается в предел
каждой операции httpx, но не в один срок по часам цикла (L83).
"""

from __future__ import annotations

import asyncio
import codecs
import zlib
from collections.abc import AsyncGenerator, AsyncIterator, Iterator
from contextlib import aclosing
from typing import Final, override

import httpx

#: Больше этого распаковка за шаг не выдаёт (и не больше потолка): 64 КБ deflate разворачиваются
#: до ~64 МБ за один вызов, если вызов не ограничен.
INFLATE_STEP: Final = 64 * 1024
#: Тело ответа-перенаправления — не больше: его никто не читает, а httpx дочитывает и держит тела
#: всех шагов до конца цепочки (десять по 10 МиБ — рост памяти копии на 113 МиБ).
REDIRECT_BODY_MAX: Final = 64 * 1024
#: Сжатия, которые распаковываем сами с пределом на шаг.
_CODINGS: Final = frozenset({"gzip", "x-gzip", "deflate"})
#: Что просим у сайта, если вызывающий не оставил своего из того, что распаковываем.
ACCEPT_ENCODING: Final = "gzip, deflate"
#: Сигнатура члена gzip (RFC 1952, §2.3.1).
GZIP_MAGIC: Final = b"\x1f\x8b"
#: Вход распаковки — окнами не длиннее: за концом члена zlib копирует остаток входа в
#: `unused_data`, и кусок сети в 64 КиБ из членов по 21 байт копировался бы на каждый член.
INPUT_WINDOW: Final = 4 * 1024
#: Запас сырых байт сжатого ответа сверх потолка: сжатое длиннее распакованного на служебные байты
#: — 18 на член gzip и до 5 на блок без сжатия, а длину блока zlib берёт из `memLevel`. При
#: умолчании 8 блок — 16 383 байта: несжимаемые 10 МиБ одним членом — 3218 байт сверх тела,
#: 16 МиБ (высший потолок) — 5138, годный ответ под потолком — в запасе. Меньше `memLevel` —
#: короче блок: при 1 — 127 байт и 412 633 байта сверх 10 МиБ, годное тело у потолка режет сырой
#: потолок с отметкой «обрезан» (10 МиБ кусками сети по 64 КиБ — на 10 151 811 байтах); так же —
#: ответ из тысяч членов (10 МиБ в 3000 членах — 69 000 байт сверх тела).
RAW_SLACK: Final = 64 * 1024


class UnboundedEncodingError(httpx.DecodingError):
    """Сайт сжал ответ тем, что распаковать с пределом нечем."""


class ResponseDeadlineError(httpx.TimeoutException):
    """Ответ дольше предела целиком — оборван, соединение закрыто."""


def deadline_error(seconds: float, request: httpx.Request) -> ResponseDeadlineError:
    """Отказ по сроку ответа; дробь — с запятой, как в тексте спеки (A435)."""
    shown = f"{seconds:g}".replace(".", ",")
    return ResponseDeadlineError(f"ответ дольше {shown} с — оборван", request=request)


def _zlib_wrapped(head: bytes) -> bool:
    """Первые два байта deflate — заголовок zlib (RFC 1950): метод 8 и проверка по модулю 31.
    Иначе — deflate без обёртки: так шлют многие серверы."""
    return head[0] & 0x0F == 8 and (head[0] * 256 + head[1]) % 31 == 0


class _Inflater:
    """Распаковка gzip и deflate выдачами не длиннее шага: бомба не разворачивается за один вызов;
    перестали просить выдачи (потолок) — остаток не распаковывается вовсе. Вид deflate — по
    заголовку zlib первых двух байт, а не попыткой с откатом, как у httpx: первый кусок сети в байт
    попытка не отвергает, и откат опаздывает (проба 15)."""

    def __init__(self, coding: str, step: int) -> None:
        self._coding = coding
        self._step = step
        self._head = b""
        self._zlib = None if coding == "deflate" else zlib.decompressobj(zlib.MAX_WBITS | 16)
        self._out = bytearray()
        self._later = False
        self.ended = False

    def feed(self, data: bytes) -> Iterator[bytes]:
        """Кусок тела с сети → распакованные выдачи: вход — окнами `INPUT_WINDOW`, выдачи склеены
        до шага, остаток — выдачей в конце куска (Ч4.3а: члены по байту давали выдачу на член).
        Кончился член gzip — дальше следующий, если остаток начинается сигнатурой (проба 3: второй
        член терялся молча); потолок считает выдачи всех членов вместе (`CappedStream`). Поток
        кончился, а остаток — не член, или битый член не первый: `ended`, и чтение ответа кончено
        (проба 7: 50 МиБ мусора копились в памяти); отданное остаётся. Битый первый — отказ."""
        if self._zlib is None:
            self._head += data
            if len(self._head) < 2:
                return
            data = self._head
            wbits = zlib.MAX_WBITS if _zlib_wrapped(data) else -zlib.MAX_WBITS
            self._zlib = zlib.decompressobj(wbits)
        rest = memoryview(data)
        try:
            while rest:
                window, rest = rest[:INPUT_WINDOW], rest[INPUT_WINDOW:]
                yield from self._window(window)
        except zlib.error as exc:
            if not self._later:
                raise httpx.DecodingError(
                    f"сжатый ответ ({self._coding}) не распаковывается: {exc}"
                ) from exc
            self.ended = True
        if self._out:
            yield bytes(self._out)
            self._out.clear()

    def _window(self, data: bytes | memoryview) -> Iterator[bytes]:
        """Окно входа → выдачи в `_out`, набралось на шаг — отдаётся: бомба не собирается в большой
        кусок. Вызовы распаковщика — пока выдача непуста: пустая — вход исчерпан и в распаковщике
        ничего не осталось (проба 15)."""
        assert self._zlib is not None
        while data:
            piece = self._inflate(data)
            while piece:
                self._out += piece
                if len(self._out) == self._step:
                    yield bytes(self._out)
                    self._out.clear()
                piece = self._inflate(self._zlib.unconsumed_tail)
            data = self._next_member()

    def _next_member(self) -> bytes:
        """Остаток после конца члена gzip, если с него начинается следующий член, — с новым
        распаковщиком; иначе пусто: у deflate членов нет. Поток кончился, а остаток длиннее байта —
        не член: `ended`. Пустой остаток — читаем до конца сети, и соединение годного ответа уходит
        в пул; байт ждёт второго: сигнатура, разрезанная кусками сети, копится в `unused_data`."""
        assert self._zlib is not None
        rest = self._zlib.unused_data
        if self._coding != "deflate" and rest.startswith(GZIP_MAGIC):
            self._zlib = zlib.decompressobj(zlib.MAX_WBITS | 16)
            self._later = True
            return rest
        self.ended = self._zlib.eof and len(rest) > 1
        return b""

    def _inflate(self, data: bytes | memoryview) -> bytes:
        """Выдача распаковщика — не длиннее места до шага в `_out`."""
        assert self._zlib is not None
        return self._zlib.decompress(data, self._step - len(self._out))


class _Refused:
    """Сжатие, которое не распаковать с пределом: пустое тело (перенаправление, HEAD) пропускаем,
    непустое — отказ словами."""

    def __init__(self, message: str) -> None:
        self._message = message
        self.ended = False

    def feed(self, data: bytes) -> Iterator[bytes]:
        if data:
            raise UnboundedEncodingError(self._message)
        return iter(())


def body_limit(response: httpx.Response, ceiling: int) -> int:
    """Сколько байт тела читать: `ceiling`, у ответа-перенаправления — не больше
    `REDIRECT_BODY_MAX`; перенаправление — код и `Location`, как его видит httpx."""
    return min(ceiling, REDIRECT_BODY_MAX) if response.has_redirect_location else ceiling


def decoder_for(response: httpx.Response, url: httpx.URL, step: int) -> _Inflater | _Refused | None:
    """Чем распаковывать тело: `None` — тело не сжато."""
    codings = [
        coding.strip().lower()
        for coding in response.headers.get_list("content-encoding", split_commas=True)
    ]
    codings = [coding for coding in codings if coding not in ("", "identity")]
    if len(codings) == 1 and codings[0] in _CODINGS:
        return _Inflater(codings[0], step)
    if not codings:
        return None
    return _Refused(
        f"сайт сжал ответ {url} в «{', '.join(codings)}»: такое сжатие не просили и распаковать "
        "с пределом не можем"
    )


def bounded_accept(asked: str | None) -> str:
    """`Accept-Encoding` для сайта: из списка вызывающего — только то, что распаковываем с пределом;
    не осталось ничего — `ACCEPT_ENCODING`."""
    kept = [
        part.strip()
        for part in (asked or "").split(",")
        if part.split(";")[0].strip().lower() in {*_CODINGS, "identity"}
    ]
    return ", ".join(kept) or ACCEPT_ENCODING


def text_codec(name: str) -> str | None:
    """Имя кодека, которым читается текст, или `None`: `codecs.lookup` знает и нетекстовые кодеки
    (`base64`, `zlib`, `rot13`), на них `response.text` падает, — поэтому пробное чтение."""
    try:
        codec = codecs.lookup(name).name
        b"<".decode(codec, "replace")
    except (LookupError, ValueError):  # ValueError — у `undefined` и `idna`
        return None
    return codec


def answer_headers(response: httpx.Response, *, decoded: bool) -> httpx.Headers:
    """Заголовки ответа для httpx: распакованный — без сжатия и длины сжатого тела, иначе httpx
    распакует второй раз; charset, которым текст не читается, — `Content-Type` без параметров, и
    кодировку решает `default_encoding` клиента."""
    headers = httpx.Headers(
        [
            (name, value)
            for name, value in response.headers.raw
            if not decoded or name.lower() not in (b"content-encoding", b"content-length")
        ]
    )
    charset = response.charset_encoding
    if charset is not None and text_codec(charset) is None:
        headers["Content-Type"] = response.headers["Content-Type"].partition(";")[0].strip()
    return headers


class CappedStream(httpx.AsyncByteStream):
    """Поток тела: потолок по распакованным байтам, у сжатого — и по сырым с запасом, распаковка
    шагами, срок ответа на каждом куске; обрезанный — отметка `guard_truncated` в `marks`: сколько
    байт отдано. `marks` — `extensions` готового ответа: httpx копирует словарь при создании
    ответа, поэтому его отдают потоку после."""

    def __init__(
        self,
        stream: httpx.AsyncByteStream,
        *,
        limit: int,
        decoder: _Inflater | _Refused | None,
        deadline: tuple[float, float],
        request: httpx.Request,
    ) -> None:
        self._stream = stream
        self._limit = limit
        self._decoder = decoder
        self._seconds, self._deadline_at = deadline
        self._request = request
        self._raw_cut = False
        self.marks: dict[str, object] = {}

    @override
    def __aiter__(self) -> AsyncIterator[bytes]:
        return self._capped()

    async def _capped(self) -> AsyncGenerator[bytes]:
        """Тело под потолком — вне метода с `@override`: функцию с декоратором mutmut 3.8.1 не
        портит (проба 14)."""
        read = 0
        async with aclosing(self._pieces()) as pieces:
            async for piece in pieces:
                read += len(piece)
                if read > self._limit:
                    self.marks["guard_truncated"] = self._limit
                    yield piece[: self._limit - read]
                    return
                yield piece
        if self._raw_cut:
            self.marks["guard_truncated"] = read

    async def _pieces(self) -> AsyncGenerator[bytes]:
        """Тело кусками — распакованными, если ответ сжат. Хвоста после последнего куска нет:
        выжимка `feed` оставляет распаковщик пустым (проба 15). Сжатого больше потолка и запаса —
        обрезка по сырым байтам: поток пустых членов gzip выдачи не даёт и шёл бы до срока (Ч4.3а);
        поток кончился, а остаток — не член или битый член, — чтение кончено, как у потолка."""
        raw = 0
        async with aclosing(self._chunks()) as chunks:
            async for chunk in chunks:
                if self._decoder is None:
                    yield chunk
                    continue
                raw += len(chunk)
                if raw > self._limit + RAW_SLACK:
                    self._raw_cut = True
                    return
                for piece in self._decoder.feed(chunk):
                    yield piece
                if self._decoder.ended:
                    return

    async def _chunks(self) -> AsyncGenerator[bytes]:
        """Куски с сети, каждый — под сроком ответа."""
        source = aiter(self._stream)
        while True:
            try:
                async with asyncio.timeout_at(self._deadline_at) as limit:
                    chunk = await anext(source)
            except StopAsyncIteration:
                return
            except TimeoutError:
                if not limit.expired():
                    raise
                raise deadline_error(self._seconds, self._request) from None
            yield chunk

    @override
    async def aclose(self) -> None:
        await self._stream.aclose()
