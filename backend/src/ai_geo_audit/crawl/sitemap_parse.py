"""Разбор одного файла карты сайта (Ч4.3а): сжатие по сигнатуре (`sitemap_inflate`), XML разборщиком
expat с отказом на объявлении сущностей, адреса после ошибки разбора, текстовая карта; ответ —
значением.

XML — `xml.parsers.expat`: отказ на первом же объявлении сущности в DTD (проба 2: 0,3 мс; своя
защита expat — после 2,6 млн знаков), параметрические и внешние сущности не читаются. После ошибки
адреса ищутся `split` пачками, `partition` и срезами — линейно по построению (решение 2026-12-07):
выражение с `\\s*` вокруг необязательного CDATA на `<loc>` без закрытия растёт ×4 на удвоение."""

from __future__ import annotations

import codecs
import re
import sys
from collections import Counter
from contextlib import suppress
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final, NoReturn
from xml.parsers import expat

from ai_geo_audit.crawl.sitemap_bounds import ADDRESS_MAX, encoded_long, web_url
from ai_geo_audit.crawl.sitemap_bounds import LONG as ADDRESS_LONG
from ai_geo_audit.crawl.sitemap_bounds import cut as text_cut
from ai_geo_audit.crawl.sitemap_feed import TOKEN_MAX, LongTokenError, feed
from ai_geo_audit.crawl.sitemap_inflate import inflate
from ai_geo_audit.crawl.sitemap_names import Names
from ai_geo_audit.crawl.sitemap_queue import FAMILY_BYTES
from ai_geo_audit.crawl.sitemap_search import markup, pieces, root, unescape

#: Записей в файле — не больше (протокол sitemaps.org, пределы файла карты).
MAX_ENTRIES: Final = 50_000
#: Вложенность — не глубже (корень — 1): `<a>` × 400 000 (1,14 МиБ) — 52,9 МиБ стопки тегов expat.
MAX_DEPTH: Final = 32
#: Без `<` в стольких первых знаках — текстовая карта.
TEXT_PROBE: Final = 512
#: Признак предела записей — по нему чтение карт судит, полна ли запись.
TOO_MANY: Final = "больше 50 000 адресов — взяты первые 50 000"
_ENTITIES_REFUSED: Final = "объявление сущностей в DTD — не читается"
#: Значения по умолчанию из DTD expat ставит в каждый тег: 33 тысячи объявлений и 800 записей —
#: 2,7 с на теле в 0,5 МиБ, и время растёт с произведением.
_ATTRIBUTES_REFUSED: Final = "объявление атрибутов в DTD — не читается"
#: Начало признака ошибки разбора: по нему чтение карт гасит полноту.
_UNPARSED: Final = "XML не разобран"
_PLACE: Final = f"{_UNPARSED}: строка {{}}, столбец {{}} — {{}}"
_TOO_DEEP: Final = f"{_UNPARSED}: вложенность глубже {MAX_DEPTH}"
_LONG_NAME: Final = f"{_UNPARSED}: имя элемента длиннее {ADDRESS_MAX} знаков"
_LONG_TOKEN: Final = f"{_UNPARSED}: разметка длиннее {TOKEN_MAX // 1024} КиБ"
#: Пробелы XML: только их срезаем с краёв адреса, `lastmod` и строки — адрес как дан, NBSP остаётся.
_SPACES: Final = " \t\r\n"
#: Запись поиска длиннее — отсев «длиннее 64 КиБ»: 2 млн `&amp;` в одной записи держали 155 МиБ.
_FOUND_MAX: Final = 64 * 1024
_CDATA: Final = ("<![CDATA[", "]]>")
#: Бюджет записей разбора не ниже (Ч4.1б): у малых потолков 50 000 коротких записей по ≈132 Б —
#: ≈6,3 МиБ, четыре потолка в 64 КиБ резали бы карту, чья память и так мала.
BUDGET_MIN: Final = 8 * 1024 * 1024
#: Запас четырёх потолков на то, что бюджет не считает: кортеж записей, рост списка, буфер expat,
#: кусок поиска с раскладкой.
_RESERVE: Final = 1024 * 1024
#: Знак склеенного текста поля — до 4 байт: один знак вне BMP расширяет всю строку.
_JOINED: Final = 4
#: Место записи в списке записей, байт.
_SLOT: Final = 8
#: Строка текстовой карты длиннее стольких байт без пробелов с краёв — больше 2048 знаков: знак
#: UTF-8 — не больше 4 байт; такую строку не копируем и не раскладываем.
_LINE_BYTES: Final = 4 * ADDRESS_MAX
#: Пробелы XML с края строки текстовой карты — байтами.
_BLANK: Final = re.compile(rb"[ \t\r\n]*")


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
    #: Адрес записи и строка текстовой карты — по протоколу короче 2048 знаков (Ч4.1б).
    TOO_LONG = ADDRESS_LONG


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


class _StopError(Exception):
    """Дальше файл не читается: записей на предел или корень — не карты."""


class _HaltError(Exception):
    """Разбор прерван нами: признак, место и место поиска корня — после отказа на DTD и на длинном
    теге, иначе 0."""


class _Taken:
    """Записи файла с пределом 50 000 и бюджетом памяти `budget` (байт по `getsizeof`), отсев по
    причинам, признаки и отметка «обрезан» — сверх бюджета."""

    def __init__(self, budget: int) -> None:
        self.kind = Kind.NONE
        self.entries: list[Entry] = []
        self.dropped: Counter[Drop] = Counter()
        self.signs: list[str] = []
        self.budget, self.spent, self.truncated = budget, 0, False

    def check(self, held: int) -> None:
        """Записи и `held` — то, что разбор держит сверх них, — сверх бюджета: «обрезан», дальше
        файл не читается."""
        if self.spent + held > self.budget:
            self.truncated = True
            raise _StopError

    def full(self) -> NoReturn:
        """Предел записей: признак и конец чтения — у XML и у текстовой карты в одном месте."""
        self.signs.append(TOO_MANY)
        raise _StopError

    def add(self, entry: Entry) -> None:
        """Адрес из 2048 знаков и длиннее — в отсев, мимо предела; запись сверх предела — `full`."""
        if len(entry.url) >= ADDRESS_MAX:
            self.dropped[Drop.TOO_LONG] += 1
            return
        if len(self.entries) >= MAX_ENTRIES:
            self.full()
        self.keep(entry)

    def keep(self, entry: Entry) -> None:
        """Запись — в записи и в счёт бюджета, у индекса — с местом семей К8; сверх бюджета —
        «обрезан», запись не берётся."""
        self.spent += _cost(entry) + (FAMILY_BYTES if self.kind is Kind.INDEX else 0)
        self.check(0)
        self.entries.append(entry)

    def add_line(self, line: str | Drop) -> None:
        """Непустая строка текстовой карты — в счёт предела, и адрес, и отсеянная (`_line_drop`);
        длинная без раскладки (`_line`) — уже отсев."""
        taken = len(self.entries) + self.dropped[Drop.NOT_URL] + self.dropped[Drop.TOO_LONG]
        if taken >= MAX_ENTRIES:
            self.full()
        drop = line if isinstance(line, Drop) else _line_drop(line)
        if drop is None:
            self.keep(Entry(line))
        else:
            self.dropped[drop] += 1

    def add_found(self, data: bytes, at: int, end: int) -> None:
        """Запись поиска после ошибки `data[at:end]`, без `lastmod`: CDATA — как есть, текст вокруг
        них — с пятью встроенными сущностями и числовыми ссылками; CDATA без конца и текст с `<` —
        не адрес и не отсев; запись длиннее `_FOUND_MAX` (без копии) и иная сущность — в отсев своей
        причиной."""
        if end - at > _FOUND_MAX:
            self.dropped[Drop.LONG] += 1
            return
        head, *sections = data[at:end].decode(errors="replace").split(_CDATA[0])
        parts = [head]
        for section in sections:
            cdata, closed, text = section.partition(_CDATA[1])
            if not closed:
                return
            parts += (cdata, text)
        texts = parts[::2]
        if "<" in "".join(texts):
            return
        plain = [found for found in map(unescape, texts) if found is not None]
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

    def __init__(self, budget: int) -> None:
        super().__init__(budget)
        # Словаря имён (`intern`) нет: в нём оставались бы имена пропущенных сущностей мимо счёта.
        self.parser = expat.ParserCreate(intern=None)
        self.held = 0
        self.names = Names()
        self.space, self.prefix, self.skipped = "", b"", False
        self.depth = self.record = 0
        self.fields: dict[str, str] = {}
        self.collecting: tuple[str, list[str]] | None = None
        self.open_at: int | None = None

    def charge(self, extra: int = 0) -> None:
        """Бюджет: записи, поля открытой записи, имена и память expat, сверх них — `extra`."""
        self.check(self.held + self.names.charged() + extra)

    def start(self, name: str, attrs: list[str]) -> None:
        """Открытый элемент: глубже `MAX_DEPTH` (корень — 1), имя длиннее 2048 знаков, с лишним
        двоеточием или с приставкой без объявления — разбор прерван; корень — вид и пространство
        имён (иной корень — конец), запись и её поля — в пространстве имён корня. Новые имена — в
        счёт бюджета сразу."""
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise self._halt(_TOO_DEEP)
        if len(name) > ADDRESS_MAX:
            raise self._halt(_LONG_NAME)
        found = self.names.open(name, attrs)
        if isinstance(found, str):
            at = self.parser.CurrentLineNumber, self.parser.CurrentColumnNumber + 1
            raise self._halt(_PLACE.format(*at, found))
        self.charge()
        space, local, prefix = found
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
        self.names.close()
        self.depth -= 1

    def _halt(self, sign: str) -> _HaltError:
        """Стоп на нынешнем теге: поиск — с него, корень — от начала тела."""
        return _HaltError(sign, self.parser.CurrentByteIndex, 0)

    def chars(self, data: str) -> None:
        """Текст поля записи; CDATA, встроенные сущности и числовые ссылки раскрыл разборщик. Куски
        с местом в списке и их склейка (до 4 байт на знак) — в счёт бюджета до конца записи. Судим
        на каждом: знак и перевод строки — своей строкой, 48 байт памяти на байт тела."""
        if self.collecting is not None:
            self.collecting[1].append(data)
            self.held += sys.getsizeof(data) + 2 * _SLOT + _JOINED * len(data)
            self.charge()

    def skipped_entity(self, _name: str, _is_param: bool) -> None:
        """Пропущенная сущность — запись в отсев, а не адрес без куска: внешний DTD не читается."""
        self.skipped = True

    def entity_declared(self, *_args: object) -> None:
        """Объявление сущности в DTD — отказ на первом же: «миллиард смешков» не растёт."""
        at = self.parser.CurrentByteIndex
        raise _HaltError(_ENTITIES_REFUSED, at, at)

    def attribute_declared(self, *_args: object) -> None:
        """Объявление атрибута в DTD — отказ на первом же: умолчания не множатся на теги."""
        at = self.parser.CurrentByteIndex
        raise _HaltError(_ATTRIBUTES_REFUSED, at, at)

    def release(self) -> None:
        """Конец разбора: разборщик, имена и поля отпущены до поиска после ошибки — у него бюджет
        тот же. Разборщик держит обработчики, они — записи и разборщик: круг рвём сами, иначе он
        ждёт сборщика циклов."""
        parser = self.parser
        parser.StartElementHandler = parser.EndElementHandler = None
        parser.CharacterDataHandler = parser.SkippedEntityHandler = None
        parser.EntityDeclHandler = parser.AttlistDeclHandler = None
        parser.StartDoctypeDeclHandler = parser.EndDoctypeDeclHandler = None
        del self.parser
        self.names, self.collecting = Names(), None

    def take_pending(self) -> None:
        """Конец записи или ошибка разбора внутри неё: `loc`, прочитанный разборщиком, — в записи,
        с пропущенной сущностью — в отсев, и пустой — тоже; вне записи — ничего."""
        if not self.record:
            return
        self.record = self.held = 0
        fields, self.fields = self.fields, {}
        url = fields.get("loc")
        if url is not None and self.skipped:
            self.dropped[Drop.ENTITY] += 1
        elif url:
            self.add(Entry(url, fields.get("lastmod")))


def _line_drop(line: str) -> Drop | None:
    """Отсев строки текстовой карты или `None` — годный адрес: из 2048 знаков и длиннее — до
    проверки адреса; «не адрес»; за границей после очистки и процент-кодирования."""
    if len(line) >= ADDRESS_MAX:
        return Drop.TOO_LONG
    url = web_url(line)
    if url is None:
        return Drop.NOT_URL
    return Drop.TOO_LONG if encoded_long(url) else None


def _line(data: bytes, at: int, stop: int) -> str | Drop:
    """Строка текстовой карты `data[at:stop]` без пробелов XML с краёв; непробельный байт дальше
    `_LINE_BYTES` от начала — отсев «2048 знаков и длиннее» без копии и раскладки строки."""
    start = _space_end(data, at, stop)
    cap = start + _LINE_BYTES
    if cap < stop and _space_end(data, cap, stop) < stop:
        return Drop.TOO_LONG
    return data[start : min(cap, stop)].decode(errors="replace").strip(_SPACES)


def _space_end(data: bytes, at: int, stop: int) -> int:
    """Конец пробелов XML с места `at` в границах `stop`."""
    found = _BLANK.match(data, at, stop)
    assert found is not None  # `*` совпадает и с пустым
    return found.end()


def _cost(entry: Entry) -> int:
    """Память записи по `getsizeof`: запись, адрес, `lastmod`, место в списке."""
    lastmod = sys.getsizeof(entry.lastmod) if entry.lastmod is not None else 0
    return sys.getsizeof(entry) + sys.getsizeof(entry.url) + lastmod + _SLOT


def _search(data: bytes, start: int, taken: _Reader, root_at: int) -> None:
    """Адреса после ошибки: тело с места ошибки — кусками по `<loc>` с приставкой корня, запись — до
    закрывающего в своём куске, `<loc>` в комментарии и CDATA (`markup`) — не запись. Корня нет —
    `root` с `root_at`: от начала тела — первый тег, после отказа на DTD — с именем корня."""
    if taken.kind is Kind.NONE:
        found = root(data, root_at, _ROOT_TAGS, first=not root_at)
        if found is None:
            return
        local, taken.prefix = found
        taken.kind = _ROOT_TAGS[local]
    tag = taken.prefix + b":loc" if taken.prefix else b"loc"
    closing = b"</" + tag + b">"
    spans = pieces(data, start, b"<" + tag + b">")
    at, end = next(spans)
    closer = markup(data, 0, end, b"")
    for at, end in spans:
        if not closer:
            close = data.find(closing, at, end)
            if close >= 0:
                taken.add_found(data, at, close)
        closer = markup(data, at, end, closer)


def _xml(data: bytes, cut: bool, budget: int) -> _Reader:
    """XML разборщиком expat, после ошибки — поиском; обрезанное — без конца документа: разрезанная
    запись не берётся. Пространства имён — в `Names`, а не в expat."""
    reader = _Reader(budget)
    parser = reader.parser
    parser.ordered_attributes = True
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.chars
    parser.EntityDeclHandler = reader.entity_declared
    parser.AttlistDeclHandler = reader.attribute_declared
    parser.SkippedEntityHandler = reader.skipped_entity
    del parser
    stopped = None
    try:
        with suppress(_StopError):
            stopped = _run(reader, data, cut)
    finally:
        reader.release()
    if stopped is not None:
        with suppress(_StopError):
            _search(data, stopped[0], reader, stopped[1])
    return reader


def _run(reader: _Reader, data: bytes, cut: bool) -> tuple[int, int] | None:
    """Разбор; на ошибке и прерывании — признак и откуда искать: с открытого `<loc>` или места
    ошибки, корень — с какого места. Нечитаемую expat кодировку (`ValueError`, `LookupError`) ловит
    до корня: поиск — с начала."""
    root_at = 0
    try:
        feed(reader.parser, reader.names, data, cut=cut, charge=reader.charge)
    except _HaltError as halt:
        sign, start, root_at = halt.args
    except LongTokenError as token:
        sign, start = _LONG_TOKEN, token.args[0]
        root_at = start
    except expat.ExpatError as error:
        message = expat.ErrorString(error.code)
        sign = _PLACE.format(error.lineno, error.offset + 1, message)
        start = reader.parser.ErrorByteIndex
    except (ValueError, LookupError) as error:
        if reader.kind is not Kind.NONE:
            raise
        sign, start = text_cut(f"{_UNPARSED}: объявленная кодировка не читается — {error}"), 0
    else:
        return None
    reader.signs.append(sign)
    reader.take_pending()
    return (start if reader.open_at is None else reader.open_at), root_at


def _text_map(data: bytes, cut: bool, budget: int) -> _Taken:
    """Текстовая карта: адрес на строку, строки — по одной и только по `\\n` (L305), местами в теле
    без копий (`_line`), BOM — у первой, разрезанная пределом последняя — не читается; непустая
    строка — в счёт предела записей."""
    taken = _Taken(budget)
    at = len(codecs.BOM_UTF8) if data.startswith(codecs.BOM_UTF8) else 0
    with suppress(_StopError):
        while at < len(data):
            end = data.find(b"\n", at)
            stop = len(data) if end < 0 else end
            line = _line(data, at, stop) if end >= 0 or not cut else ""
            if line:
                taken.add_line(line)
            at = stop + 1
    taken.kind = Kind.TEXT if taken.entries else Kind.NONE
    return taken


def parse(body: bytes, *, limit: int, cut: bool = False) -> SitemapFile:
    """Разбор одного файла карты. `limit` — предел распаковки (`CRAWL_MAX_RESPONSE_BYTES`); `cut` —
    тело уже обрезал потолок ответа (`guard_truncated`): разрезанная запись не берётся."""
    inflated = inflate(body, limit)
    signs = (inflated.sign,) if inflated.sign else ()
    if inflated.data is None:
        return SitemapFile(Kind.NONE, signs=signs, truncated=cut)
    cut, data = cut or inflated.cut, inflated.data
    budget = _budget(limit, body, data)
    head = data[: TEXT_PROBE * 4].decode(errors="replace")[:TEXT_PROBE]
    taken = _xml(data, cut, budget) if "<" in head else _text_map(data, cut, budget)
    truncated = cut or taken.truncated
    entries = tuple(taken.entries)
    return SitemapFile(taken.kind, entries, (*signs, *taken.signs), dict(taken.dropped), truncated)


def _budget(limit: int, body: bytes, data: bytes) -> int:
    """Бюджет записей разбора (К12 Ч4.1б): четыре потолка `limit` без тела, распакованного (если оно
    не само тело) и запаса `_RESERVE`, не ниже `BUDGET_MIN`."""
    held = len(body) + (len(data) if data is not body else 0)
    return max(BUDGET_MIN, 4 * limit - held - _RESERVE)
