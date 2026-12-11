"""Разбор одного файла карты сайта (Ч4.3а): сжатие по сигнатуре, XML разборщиком expat с отказом на
объявлении сущностей, адреса после ошибки разбора, текстовая карта; ответ — значением.

Сжатие — по сигнатуре gzip `1f 8b`, а не по имени файла и `Content-Type`: тело, распакованное
транспортом Ч4.1а по `Content-Encoding`, приходит без неё (проба 3); распаковка — шагами до 64 КиБ,
предел — на сумму членов (проба 4: бомба 1 ГиБ нулей — 10 МиБ выдачи за 0,009 с).

XML — `xml.parsers.expat`: отказ на первом же объявлении сущности в DTD (проба 2: 0,3 мс; своя
защита expat — после 2,6 млн знаков), параметрические и внешние сущности не читаются. После ошибки
адреса ищутся `split` пачками, `partition` и срезами — линейно по построению (решение 2026-12-07):
выражение с `\\s*` вокруг необязательного CDATA на `<loc>` без закрытия растёт ×4 на удвоение."""

from __future__ import annotations

import codecs
import io
import zlib
from collections import Counter
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import chain
from typing import Final, NoReturn
from xml.parsers import expat

from ai_geo_audit.net.addresses import WEB_SCHEMES
from ai_geo_audit.net.body import GZIP_MAGIC, INFLATE_STEP
from ai_geo_audit.net.url_parts import clean_url, split_url

#: Записей в файле — не больше (протокол sitemaps.org, пределы файла карты).
MAX_ENTRIES: Final = 50_000
#: Вложенность — не глубже (корень — 1): `<a>` × 400 000 (1,14 МиБ) — 52,9 МиБ стопки тегов expat.
MAX_DEPTH: Final = 32
#: Без `<` в стольких первых знаках — текстовая карта.
TEXT_PROBE: Final = 512
#: Вход распаковки — кусками (zlib копирует хвост в `unused_data`): 10 МиБ пустых членов — 0,29 с.
INPUT_WINDOW: Final = 4 * 1024
#: Признак предела записей — по нему чтение карт судит, полна ли запись.
TOO_MANY: Final = "больше 50 000 адресов — взяты первые 50 000"
_ENTITIES_REFUSED: Final = "объявление сущностей в DTD — не читается"
#: Начало признака ошибки разбора: по нему чтение карт гасит полноту.
_UNPARSED: Final = "XML не разобран"
_TOO_DEEP: Final = f"{_UNPARSED}: вложенность глубже {MAX_DEPTH}"
_JUNK_AFTER: Final = "после сжатых данных — не gzip: остаток не читается"
_TORN: Final = "сжатый файл (gzip) оборван"
#: Разделитель пространства имён, имени и приставки в именах элементов expat.
_SEP: Final = " "
#: Пробелы XML: только их срезаем с краёв адреса, `lastmod` и строки — адрес как дан, NBSP остаётся.
_SPACES: Final = " \t\r\n"
#: Знаки пяти встроенных сущностей XML.
_BUILTIN: Final = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
#: Char XML 1.0 — знаки, которые даёт числовая ссылка; иной знак — не знак адреса.
_CHARS: Final = ((0x9, 0xA), (0xD, 0xD), (0x20, 0xD7FF), (0xE000, 0xFFFD), (0x10000, 0x10FFFF))
#: Цифры числовой ссылки: десятичной и шестнадцатеричной (`#x`, ключ `True`).
_DIGITS: Final = {False: frozenset("0123456789"), True: frozenset("0123456789abcdefABCDEF")}
#: Знаки имени XML сверх букв и цифр — на букву: так имя проверяет `isalnum`.
_NAME_MARKS: Final = str.maketrans("_-.:", "aaaa")
#: Имя тега корня после ошибки смотрится не дальше стольких байт.
_NAME_MAX: Final = 128
#: Окно корня после ошибки — от начала тела или места отказа: все куски по `<` — 68 МиБ на 11 МиБ.
_ROOT_SPAN: Final = 64 * 1024
#: Запись поиска длиннее — отсев «длиннее 64 КиБ»: 2 млн `&amp;` в одной записи держали 155 МиБ.
_FOUND_MAX: Final = 64 * 1024
#: Пачка кусков — кусок на столько байт остатка: все куски 10 МиБ `<loc></loc>` списком — 54,5 МиБ.
_SPLIT_SHARE: Final = 256
_CDATA: Final = ("<![CDATA[", "]]>")
#: Разметка за `<!`, в которой теги — не теги: начало → конец (комментарий, CDATA).
_MARKUP: Final = ((b"--", b"-->"), (b"[CDATA[", b"]]>"))


class Kind(StrEnum):
    """Вид файла: по корню XML или текстовая карта."""

    MAP = "карта"
    INDEX = "индекс"
    TEXT = "текстовая карта"
    NONE = "не карта"


class Drop(StrEnum):
    """Причины отсева записи файла."""

    ENTITY = "сущность вне встроенных"
    NOT_URL = "не адрес"
    LONG = "длиннее 64 КиБ"


#: Корни карты по имени; запись — `loc` и `lastmod` внутри `url` или `sitemap`.
_ROOTS: Final = {"urlset": Kind.MAP, "sitemapindex": Kind.INDEX}
_ROOT_TAGS: Final = {b"urlset": Kind.MAP, b"sitemapindex": Kind.INDEX}
_ITEMS: Final = frozenset({"url", "sitemap"})
_FIELDS: Final = frozenset({"loc", "lastmod"})


@dataclass(frozen=True, slots=True)
class Entry:
    """Запись файла: адрес как дан и `lastmod` строкой — без разбора даты."""

    url: str
    lastmod: str | None = None


@dataclass(frozen=True, slots=True)
class SitemapFile:
    """Разобранный файл: вид, записи, признаки словами, отсев по причинам, отметка «обрезан»."""

    kind: Kind
    entries: tuple[Entry, ...] = ()
    signs: tuple[str, ...] = ()
    dropped: dict[Drop, int] = field(default_factory=dict)
    truncated: bool = False


@dataclass(frozen=True, slots=True)
class _Inflated:
    """Тело после распаковки: данные (`None` — сжатие битое), «обрезан», признак."""

    data: bytes | None
    cut: bool = False
    sign: str | None = None


class _StopError(Exception):
    """Дальше файл не читается: записей на предел или корень — не карты."""


class _HaltError(Exception):
    """Разбор прерван обработчиком: признак и место — отказ на DTD или вложенность глубже 32."""


def _inflate(body: bytes, limit: int) -> _Inflated:
    """Тело без сигнатуры gzip — как есть; с ней — члены подряд, выдача — до `limit` на их сумму
    (больше — «обрезан»); поток без конца — «обрезан» и признак; после членов не gzip и не нули или
    битый член не первый — признак, целые члены остаются; битый первый член — сжатие битое."""
    if not body.startswith(GZIP_MAGIC):
        return _Inflated(body)
    out, at, view = bytearray(), 0, memoryview(body)
    while body.startswith(GZIP_MAGIC, at):
        whole = len(out)
        try:
            after = _member(view, at, out, limit)
        except zlib.error as exc:
            if not at:
                return _Inflated(None, sign=f"сжатый файл (gzip) не распаковывается: {exc}")
            del out[whole:]
            return _Inflated(bytes(out), sign=_JUNK_AFTER)
        if len(out) > limit:
            return _Inflated(bytes(out[:limit]), cut=True)
        if after is None:
            return _Inflated(bytes(out), cut=True, sign=_TORN)
        at = after
    return _Inflated(bytes(out), sign=_JUNK_AFTER if body[at:].strip(b"\0") else None)


def _member(body: memoryview, at: int, out: bytearray, limit: int) -> int | None:
    """Член gzip с места `at` — в `out`: вход кусками `INPUT_WINDOW`, выдача шагами — до конца
    члена, входа или байта за пределом (превышен, а не достигнут); пустая выдача на пустом входе —
    вход исчерпан (проба 15 Ч4.1а). → место за членом; член не кончился — `None`."""
    unpacker = zlib.decompressobj(zlib.MAX_WBITS | 16)
    tail = b""
    while not unpacker.eof and len(out) <= limit:
        data = tail or body[at : at + INPUT_WINDOW]
        at += 0 if tail else len(data)
        piece = unpacker.decompress(data, min(INFLATE_STEP, limit + 1 - len(out)))
        if not piece and not data:
            break
        out += piece
        tail = unpacker.unconsumed_tail
    return at - len(unpacker.unused_data) if unpacker.eof else None


class _Taken:
    """Записи файла с пределом 50 000, отсев по причинам и признаки."""

    def __init__(self) -> None:
        self.kind = Kind.NONE
        self.entries: list[Entry] = []
        self.dropped: Counter[Drop] = Counter()
        self.signs: list[str] = []

    def full(self) -> NoReturn:
        """Предел записей: признак и конец чтения — у XML и у текстовой карты в одном месте."""
        self.signs.append(TOO_MANY)
        raise _StopError

    def add(self, entry: Entry) -> None:
        """Запись сверх предела — `full`."""
        if len(self.entries) >= MAX_ENTRIES:
            self.full()
        self.entries.append(entry)

    def add_line(self, line: str) -> None:
        """Непустая строка текстовой карты — в счёт предела, и адрес, и отсеянная «не адрес»."""
        if len(self.entries) + self.dropped[Drop.NOT_URL] >= MAX_ENTRIES:
            self.full()
        if _web_url(line):
            self.entries.append(Entry(line))
        else:
            self.dropped[Drop.NOT_URL] += 1

    def add_found(self, raw: bytes) -> None:
        """Запись поиска после ошибки, без `lastmod`: CDATA — как есть, текст вокруг них — с пятью
        встроенными сущностями и числовыми ссылками; CDATA без конца и текст с `<` — не адрес и не
        отсев; запись длиннее `_FOUND_MAX` и иная сущность — в отсев своей причиной."""
        if len(raw) > _FOUND_MAX:
            self.dropped[Drop.LONG] += 1
            return
        head, *sections = raw.decode(errors="replace").split(_CDATA[0])
        parts = [head]
        for section in sections:
            cdata, closed, text = section.partition(_CDATA[1])
            if not closed:
                return
            parts += (cdata, text)
        texts = parts[::2]
        if "<" in "".join(texts):
            return
        plain = [found for found in map(_unescape, texts) if found is not None]
        if len(plain) < len(texts):
            self.dropped[Drop.ENTITY] += 1
            return
        parts[::2] = plain
        url = "".join(parts).strip(_SPACES)
        if url:
            self.add(Entry(url))


class _Reader(_Taken):
    """Обработчики expat одного файла: вид и пространство имён — по корню, записи — в нём; место
    открытого `<loc>` — для поиска после ошибки; `record` — глубина открытой записи, 0 — нет её."""

    def __init__(self, parser: expat.XMLParserType) -> None:
        super().__init__()
        self.parser = parser
        self.space, self.prefix, self.skipped = "", b"", False
        self.depth = self.record = 0
        self.fields: dict[str, str] = {}
        self.collecting: tuple[str, list[str]] | None = None
        self.open_at: int | None = None

    def start(self, name: str, _attrs: object) -> None:
        """Открытый элемент: глубже `MAX_DEPTH` (корень — 1) — разбор прерван; корень — вид и
        пространство имён (иной корень — конец), запись и её поля — в пространстве имён корня."""
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise _HaltError(_TOO_DEEP, self.parser.CurrentByteIndex)
        space, local, prefix = _split(name)
        if self.depth == 1:
            self.kind = _ROOTS.get(local, Kind.NONE)
            self.space, self.prefix = space, prefix.encode()
            if self.kind is Kind.NONE:
                raise _StopError
        elif space == self.space:
            self._open(local)

    def _open(self, local: str) -> None:
        """Запись — `url` или `sitemap` на любой глубине вне открытой записи, её поля — прямо в ней:
        без записи `record + 1` — глубина корня, а он сюда не доходит."""
        if not self.record and local in _ITEMS:
            self.record, self.skipped, self.fields = self.depth, False, {}
        elif self.depth == self.record + 1 and local in _FIELDS:
            self.collecting = local, []
            if local == "loc":
                self.open_at = self.parser.CurrentByteIndex

    def end(self, _name: str) -> None:
        """Закрытый элемент: поле — текстом без краевых пробелов XML, запись — в записи."""
        if self.collecting is not None and self.depth == self.record + 1:
            name, parts = self.collecting
            self.fields[name] = "".join(parts).strip(_SPACES)
            self.collecting = self.open_at = None
        elif self.depth == self.record:
            self.take_pending()
        self.depth -= 1

    def chars(self, data: str) -> None:
        """Текст поля записи; CDATA, встроенные сущности и числовые ссылки раскрыл разборщик."""
        if self.collecting is not None:
            self.collecting[1].append(data)

    def skipped_entity(self, _name: str, _is_param: bool) -> None:
        """Пропущенная сущность — запись в отсев, а не адрес без куска: внешний DTD не читается."""
        self.skipped = True

    def entity_declared(self, *_args: object) -> None:
        """Объявление сущности в DTD — отказ на первом же: «миллиард смешков» не растёт."""
        raise _HaltError(_ENTITIES_REFUSED, self.parser.CurrentByteIndex)

    def take_pending(self) -> None:
        """Конец записи или ошибка разбора внутри неё: `loc`, прочитанный разборщиком, — в записи,
        с пропущенной сущностью — в отсев, и пустой — тоже; вне записи — ничего."""
        if not self.record:
            return
        self.record = 0
        url = self.fields.get("loc")
        if url is not None and self.skipped:
            self.dropped[Drop.ENTITY] += 1
        elif url:
            self.add(Entry(url, self.fields.get("lastmod")))


def _split(name: str) -> tuple[str, str, str]:
    """Имя expat → пространство имён, имя, приставка: `uri имя приставка`, `uri имя` или `имя`."""
    parts = name.split(_SEP)
    if len(parts) == 1:
        return "", name, ""
    return parts[0], parts[1], parts[2] if len(parts) > 2 else ""


def _unescape(text: str) -> str | None:
    """Пять встроенных сущностей и числовые ссылки — знаком; `&` без годного имени до `;` — знак как
    есть; иное имя — `None`. Куски `str.split` и `partition` — линейно, без счёта мест."""
    head, *tails = text.split("&")
    parts = [head]
    for tail in tails:
        name, semi, rest = tail.partition(";")
        if semi and _named(name):
            char = _BUILTIN.get(name) or _char_ref(name)
            if char is None:
                return None
            parts.append(char + rest)
        else:
            parts.append("&" + tail)
    return "".join(parts)


def _named(name: str) -> bool:
    """Годное имя ссылки по правилу Name XML: буквы, цифры, `_`, `-`, `.`, `:`, первый знак — не
    цифра, не `-` и не `.`; у числовой ссылки за `#` — те же знаки."""
    word = name.removeprefix("#")
    return word.translate(_NAME_MARKS).isalnum() and (
        word != name or (not word[0].isdigit() and word[0] not in "-.")
    )


def _char_ref(name: str) -> str | None:
    """Числовая ссылка `#38` или `#x26` — знак, если он Char XML 1.0 (`_CHARS`): суррогат, `#0` или
    `#xFFFE` в адресе — не знак; иное имя и иные цифры — `None`."""
    hexed = name.startswith("#x")
    digits = name[2:] if hexed else name[1:]
    if not name.startswith("#") or not _DIGITS[hexed].issuperset(digits):
        return None
    try:
        code = int(digits, 16 if hexed else 10)
    except ValueError:  # цифр нет или больше 4300
        return None
    return chr(code) if any(low <= code <= high for low, high in _CHARS) else None


def _markup(text: bytes, closer: bytes) -> bytes:
    """Чего ждёт конец `text`, когда начало ждёт `closer`: `-->` — в комментарии, `]]>` — в CDATA,
    пусто — вне их; разметка открывается лишь вне другой, `<!-->` не закрывает. `find` от места,
    без копий: куски по `<!` пачками держали 3,6 длины тела (решение ведущей 2026-12-08)."""
    at = 0
    while True:
        if closer:
            end = text.find(closer, at)
            if end < 0:
                return closer
            at, closer = end + len(closer), b""
        else:
            at = text.find(b"<!", at)
            if at < 0:
                return b""
            at += 2
            for opening, ending in _MARKUP:
                if text.startswith(opening, at):
                    at, closer = at + len(opening), ending
                    break


def _search(data: bytes, start: int, taken: _Reader, root_at: int) -> None:
    """Адреса после ошибки: тело с места ошибки — кусками по `<loc>` с приставкой корня, запись — до
    закрывающего в своём куске, `<loc>` в комментарии и CDATA (`_markup`) — не запись. Корня нет —
    `_root` с `root_at`: от начала тела — первый тег, после отказа на DTD — с именем корня."""
    if taken.kind is Kind.NONE:
        found = _root(data[root_at : root_at + _ROOT_SPAN], first=not root_at)
        if found is None:
            return
        taken.kind, taken.prefix = found
    tag = taken.prefix + b":loc" if taken.prefix else b"loc"
    closing = b"</" + tag + b">"
    before = _markup(data[:start], b"")
    chunks = _chunks(data, start, b"<" + tag + b">")
    closer = _markup(next(chunks), before)
    for chunk in chunks:
        if not closer:
            inner, closed = chunk.partition(closing)[:2]
            if closed:
                taken.add_found(inner)
        closer = _markup(chunk, closer)


def _chunks(data: bytes, start: int, sep: bytes) -> Iterator[bytes]:
    """Куски хвоста `data[start:]` по `sep` пачками — кусок на `_SPLIT_SHARE` байт остатка, память —
    до трёх длин; хвост режется здесь: обёртка генератора у mutmut держит аргументы весь обход."""
    rest = data[start:]
    while True:
        batch = max(1, len(rest) // _SPLIT_SHARE)
        chunks = rest.split(sep, batch)
        rest = chunks.pop()
        yield from chunks
        if len(chunks) < batch:
            break
        del chunks
    yield rest


def _root(head: bytes, *, first: bool) -> tuple[Kind, bytes] | None:
    """Корень, когда ошибка раньше него: тег-элемент вне комментария и CDATA (не `<?…`, не `<!…`) с
    именем без приставки `urlset` или `sitemapindex` → вид и приставка; `first` — решает первый."""
    closer = b""
    for chunk in head.split(b"<")[1:]:
        if not closer and not chunk.startswith((b"?", b"!")):
            name = chunk[:_NAME_MAX].partition(b">")[0].partition(b"/")[0].split(maxsplit=1)
            prefix, _, local = (name or [b""])[0].rpartition(b":")
            if local in _ROOT_TAGS:
                return _ROOT_TAGS[local], prefix
            if first:
                return None
        closer = _markup(b"<" + chunk, closer)
    return None


def _xml(data: bytes, cut: bool) -> _Reader:
    """XML разборщиком expat; обрезанное — без конца документа: разрезанная запись не берётся."""
    parser = expat.ParserCreate(namespace_separator=_SEP)
    parser.namespace_prefixes = True
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    reader = _Reader(parser)
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.chars
    parser.EntityDeclHandler = reader.entity_declared
    parser.SkippedEntityHandler = reader.skipped_entity
    with suppress(_StopError):
        _run(parser, reader, data, cut)
    return reader


def _run(parser: expat.XMLParserType, reader: _Reader, data: bytes, cut: bool) -> None:
    """Разбор; на ошибке и прерывании — признак и поиск с открытого `<loc>` или места ошибки.
    Нечитаемую expat кодировку (`ValueError`, `LookupError`) ловит до корня: поиск — с начала."""
    root_at = 0
    try:
        parser.Parse(data, not cut)
    except _HaltError as halt:
        sign, start = halt.args
        root_at = start
    except expat.ExpatError as error:
        message = expat.ErrorString(error.code)
        sign = f"{_UNPARSED}: строка {error.lineno}, столбец {error.offset + 1} — {message}"
        start = parser.ErrorByteIndex
    except (ValueError, LookupError) as error:
        if reader.kind is not Kind.NONE:
            raise
        sign, start = f"{_UNPARSED}: объявленная кодировка не читается — {error}", 0
    else:
        return
    reader.signs.append(sign)
    reader.take_pending()
    _search(data, start if reader.open_at is None else reader.open_at, reader, root_at)


def _text_map(data: bytes, cut: bool) -> _Taken:
    """Текстовая карта: адрес на строку, строки — по одной и только по `\\n` (L305), BOM — у первой,
    разрезанная пределом последняя — не читается; непустая строка — в счёт предела записей."""
    taken = _Taken()
    lines = io.BytesIO(data)
    first = lines.readline().removeprefix(codecs.BOM_UTF8)
    with suppress(_StopError):
        for raw in chain((first,), lines):
            line = raw.decode(errors="replace").strip(_SPACES)
            if line and (raw.endswith(b"\n") or not cut):
                taken.add_line(line)
    taken.kind = Kind.TEXT if taken.entries else Kind.NONE
    return taken


def _web_url(line: str) -> bool:
    """Строка — адрес `http` или `https` с хостом, как его прочтёт браузер (`clean_url` Ч4.2)."""
    cleaned = clean_url(line)
    parts = split_url(cleaned) if cleaned is not None else None
    return parts is not None and parts.scheme in WEB_SCHEMES and bool(parts.netloc)


def parse(body: bytes, *, limit: int, cut: bool = False) -> SitemapFile:
    """Разбор одного файла карты. `limit` — предел распаковки (`CRAWL_MAX_RESPONSE_BYTES`); `cut` —
    тело уже обрезал потолок ответа (`guard_truncated`): разрезанная запись не берётся."""
    inflated = _inflate(body, limit)
    signs = (inflated.sign,) if inflated.sign else ()
    if inflated.data is None:
        return SitemapFile(Kind.NONE, signs=signs, truncated=cut)
    cut = cut or inflated.cut
    head = inflated.data[: TEXT_PROBE * 4].decode(errors="replace")[:TEXT_PROBE]
    taken = _xml(inflated.data, cut) if "<" in head else _text_map(inflated.data, cut)
    return SitemapFile(
        taken.kind, tuple(taken.entries), (*signs, *taken.signs), dict(taken.dropped), cut
    )
