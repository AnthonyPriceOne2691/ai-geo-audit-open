"""Ссылки страницы (Ч4.3в): `page_links(html, url)` — без сети, разборщиком `html.parser`
стандартной библиотеки; битая разметка — как её разберёт он.

Основа — первый `<base href>` документа, сведённый с адресом страницы, как у браузера; без него,
негодная, со схемой `data:` или `javascript:` и длиннее 2048 знаков — адрес страницы. Ссылки —
`href` у `<a>` и `<area>` по порядку документа: края — управляющие знаки C0 и пробел, «\\» до «?» и
«#» — «/», затем `join_url(основа, href)` и `clean_url`, без якоря; повтор адреса на странице — один
раз; текст `href` без якоря разбирается раз — повтор берёт разбор из памяти страницы. Не ссылки — в
отсев по причине. Меню — ссылки внутри `<nav>`, `<header>` и элемента с `role="navigation"`;
ссылка, встреченная и в меню, — в меню. Содержимое `<template>` — не документ. Атрибуты — по HTML5:
без значения — пустая строка, повтор — первый; ссылки на знаки в `href` — по правилу атрибутов
(`&param=2` остаётся текстом). Пределы — разных текстов `href` без якоря — ключ
`CRAWL_PAGE_HREFS_MAX`, ссылок — его половина, текста — первые 2 МиБ; дальше — признаки.

Вложенность чужой разметки — без рекурсии и без дерева: открытые элементы — стопка имён и глубины
по имени, меню — стопка глубин по возрастанию. Конец элемента закрывает последний открытый с этим
именем и всё, что открыто внутри него, меню тоже: `</header>` закрывает оставленный открытым
`<nav>`, `</div>` — `<nav>`, открытый внутри. Конец без открытого — мимо, и конец элемента,
закрытого с предком, тоже.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from html import unescape
from html.entities import html5
from html.parser import HTMLParser
from typing import Final
from urllib.parse import urlsplit

from ai_geo_audit import config
from ai_geo_audit.net.addresses import WEB_SCHEMES
from ai_geo_audit.net.url_parts import clean_url, join_url, split_url

#: Предел текста страницы — 2 МиБ знаков (2 097 152).
TEXT_MAX: Final = 2 * 1024 * 1024
#: Основа длиннее — адрес страницы: цена разбора адреса растёт с длиной основы.
BASE_MAX: Final = 2048
#: Основа с такой схемой — адрес страницы, как у браузера.
BASE_SCHEMES: Final = frozenset({"data", "javascript"})
#: Края `href` и основы — управляющие знаки C0 и пробел, как у браузера.
EDGES: Final = "".join(map(chr, range(0x21)))
#: Знаки имени хоста, запрещённые WHATWG, кроме «:» IPv6, без раскрытия «%»: основа с ними негодна.
HOST_FORBIDDEN: Final = frozenset(EDGES + "\x7f#%/<>?@[\\]^|")
#: Меню по имени; ещё — любой элемент с `role="navigation"`.
MENU_TAGS: Final = frozenset({"nav", "header"})
#: Элементы без конца — в открытые не встают: `<img role="navigation">` меню не открывает.
VOID_TAGS: Final = frozenset(
    {
        *("area", "base", "br", "col", "embed", "hr", "img"),
        *("input", "link", "meta", "source", "track", "wbr"),
    }
)
#: Начало тега и атрибут в сыром тексте тега — как их режет `html.parser`.
_TAG: Final = re.compile(r"<[a-zA-Z][^\t\n\r\f />]*(?:[\t\n\r\f ]|/(?!>))*")
_ATTR: Final = re.compile(
    r"""((?<=['"\t\n\r\f /])[^\t\n\r\f />][^\t\n\r\f /=>]*)"""
    r"""([\t\n\r\f ]*=[\t\n\r\f ]*('[^']*'|"[^"]*"|(?!['"])[^>\t\n\r\f ]*))?"""
    r"""(?:[\t\n\r\f ]|/(?!>))*"""
)
#: Ссылка на знак в значении атрибута: числовая или именная; «;» или «=» за именем — в ней.
_CHARREF: Final = re.compile(r"&(#[0-9]+|#[xX][0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]*)[;=]?")


class Drop(StrEnum):
    """Причина отсева ссылки."""

    SCHEME = "схема"
    SELF = "ссылка на саму страницу"
    BAD = "негодная"


class Flag(StrEnum):
    """Признак предела: дальше него страница не видна."""

    LINKS = "ссылок сверх предела"
    HREFS = "разных href сверх предела"
    TEXT = "страница длиннее 2 МиБ"


@dataclass(frozen=True, slots=True)
class PageLinks:
    """Ссылки страницы: адреса по порядку документа; меню — их подмножество по порядку; отсев —
    число ссылок по причине; признаки пределов."""

    links: tuple[str, ...]
    menu: tuple[str, ...]
    dropped: dict[str, int]
    flags: tuple[str, ...]


class _Hrefs(HTMLParser):
    """`href` у `<a>` и `<area>` с пометкой «в меню» и первый `<base href>`; внутри `<template>` —
    ничего."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.base: str | None = None
        self.hrefs: list[tuple[str, bool]] = []
        self.stack: list[str] = []
        self.open: dict[str, list[int]] = {}
        self.menus: list[int] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found: dict[str, str] = {}
        for name, value in attrs:
            found.setdefault(name, value or "")
        inert = bool(self.open.get("template"))
        if tag not in VOID_TAGS:
            depth = len(self.stack)
            self.stack.append(tag)
            self.open.setdefault(tag, []).append(depth)
            role = found.get("role", "").strip().lower()
            if not inert and (tag in MENU_TAGS or role == "navigation"):
                self.menus.append(depth)
        href = found.get("href")
        if inert or href is None or tag not in ("a", "area", "base"):
            return
        raw = self.get_starttag_text() or ""
        if "&" in raw:
            href = _raw_href(raw, href)
        if tag != "base":
            self.hrefs.append((href, bool(self.menus)))
        elif self.base is None:
            self.base = href

    def handle_endtag(self, tag: str) -> None:
        depths = self.open.get(tag)
        if not depths:
            return
        depth = depths[-1]
        for name in self.stack[depth:]:
            self.open[name].pop()
        del self.stack[depth:]
        del self.menus[bisect_left(self.menus, depth) :]


def page_links(html: str, url: str) -> PageLinks:
    """Ссылки страницы с адресом `url`: адреса, меню, отсев по причинам и признаки пределов.
    Предел разных `href` без якоря читает в момент вызова: не задан — отказ с именем ключа."""
    hrefs_max = config.need(config.crawl, "page_hrefs_max")
    flags: list[str] = []
    if len(html) > TEXT_MAX:
        html = html[:TEXT_MAX]
        flags.append(Flag.TEXT)
    parser = _Hrefs()
    parser.feed(html)
    parser.close()
    base = _base(url, parser.base)
    links: dict[str, bool] = {}
    dropped: Counter[str] = Counter()
    seen: dict[str, str | Drop] = {}
    for href, in_menu in parser.hrefs:
        text = href.partition("#")[0]
        address = seen.get(text)
        if address is None:
            if len(seen) == hrefs_max:
                flags.append(Flag.HREFS)
                break
            address = seen[text] = _address(base, text)
        if isinstance(address, Drop):
            dropped[address] += 1
        elif address in links:
            links[address] = links[address] or in_menu
        elif len(links) == hrefs_max // 2:
            flags.append(Flag.LINKS)
            break
        else:
            links[address] = in_menu
    menu = tuple(address for address, in_menu in links.items() if in_menu)
    return PageLinks(tuple(links), menu, dict(dropped), tuple(flags))


def _base(url: str, href: str | None) -> str:
    """Основа ссылок: первый `<base href>`, сведённый с адресом страницы; без него, негодная, со
    схемой `data:` или `javascript:` и длиннее 2048 знаков — адрес страницы, как у браузера."""
    if href is None:
        return url
    joined = join_url(url, _slashes(href.strip(EDGES)))
    base = clean_url(joined) if joined is not None else None
    if base is None or len(base) > BASE_MAX or base.partition(":")[0].lower() in BASE_SCHEMES:
        return url
    host = urlsplit(base).hostname or ""
    return base if HOST_FORBIDDEN.isdisjoint(host) else url


def _address(base: str, href: str) -> str | Drop:
    """Адрес ссылки или причина отсева; `href` — текст без якоря."""
    text = _slashes(href.strip(EDGES))
    if not text:
        return Drop.SELF
    joined = join_url(base, text)
    cleaned = clean_url(joined) if joined is not None else None
    parts = split_url(cleaned) if cleaned is not None else None
    if parts is None:
        return Drop.BAD
    if parts.scheme not in WEB_SCHEMES:
        return Drop.SCHEME
    return parts.geturl()


def _slashes(text: str) -> str:
    """«\\» до «?» и «#» — «/», как у браузера."""
    if "\\" not in text:
        return text
    cut = len(text.split("?", 1)[0].split("#", 1)[0])
    return text[:cut].replace("\\", "/") + text[cut:]


def _raw_href(tag: str, parsed: str) -> str:
    """Первый `href` сырого текста тега; ссылки на знаки — по правилу атрибутов HTML5. Не нашёлся —
    `href` разборщика."""
    start = _TAG.match(tag)
    position = start.end() if start else len(tag)
    while (found := _ATTR.match(tag, position)) is not None:
        name, rest, value = found.group(1, 2, 3)
        if name.lower() == "href":
            if not rest:
                return ""
            if value[:1] in ("'", '"'):
                value = value[1:-1]
            return _CHARREF.sub(_charref, value)
        position = found.end()
    return parsed


def _charref(found: re.Match[str]) -> str:
    """Ссылка на знак в атрибуте: числовая — знак; именная — знак, если она целиком из таблицы
    HTML5: с «;» или старое имя без него; за именем «=», буква или цифра — текст как есть
    (`&param=2`, `&copy2`): они входят в ссылку, и её в таблице нет."""
    ref = found.group()
    if ref.startswith("&#") or ref[1:] in html5:
        return unescape(ref)
    return ref
