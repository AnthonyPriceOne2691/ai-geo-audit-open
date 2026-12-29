"""Один проход по разметке (Ч5.2а1): `collect(text)` — сырьё фактов страницы.

Открытые элементы — `OpenElements` (`crawl/elements.py`), общие со ссылками страницы Ч4.3в: конец
элемента закрывает последний открытый с этим именем и всё внутри; непарный конец — пустой ход;
разбор линеен, без рекурсии и дерева. Содержимое `<template>` — не документ. Адреса — сырыми
`href` и `src`: сводит их `page.py` по основе страницы.

Голова открыта до `<body>`, `</head>`, первого тега не из головы и первого видимого текста:
canonical после них — не в голове. Видимый текст — вне `script`, `style`, `noscript`,
`template`, `svg` и `title`: title браузер не рисует. Картинки — вне `<noscript>` (и
`<template>`): своя проверка двух тегов, не текстовая — `<img>` в `<svg><foreignObject>` браузер
рисует.

Microdata — стопкой открытых `itemscope` по глубине элемента: имена `itemprop` — внутреннему
открытому, `itemprop` самого элемента с `itemscope` — внешнему. Имена — словарём: тысячи свойств
одного элемента не дают квадратичного счёта.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from io import StringIO
from typing import ClassVar, Final

from ai_geo_audit.crawl.elements import OpenElements
from ai_geo_audit.crawl.links import _raw_href

#: Видимый текст — вне этих элементов.
HIDDEN: Final = ("script", "style", "noscript", "template", "svg", "title")
#: Элементы головы: любой другой открывающий тег её кончает.
HEAD_TAGS: Final = frozenset(
    {"html", "head", "title", "meta", "link", "base", "script", "style", "noscript", "template"}
)
#: Семантические теги — счётом.
SEMANTIC: Final = ("header", "nav", "main", "article", "section", "aside", "footer")
#: `rel` ссылки без передачи веса.
NOFOLLOW: Final = frozenset({"nofollow", "ugc", "sponsored"})
#: `<meta name>` директив индексации.
ROBOTS_NAMES: Final = ("robots", "googlebot")
#: Вид текста: 0 — title, 1–6 — уровень заголовка.
TITLE: Final = 0
LEVELS: Final = {f"h{level}": level for level in range(1, 7)}
#: Обе границы вложенного блока разделяют слова открытого заголовка (№2468).
HEADING_BLOCKS: Final = frozenset({"p", "div", "li"})
#: Пробельные знаки `str.split` — в пробел.
SPACES: Final = dict.fromkeys(
    [
        *(*range(0x09, 0x0E), *range(0x1C, 0x21), 0x85, 0xA0, 0x1680, *range(0x2000, 0x200B)),
        *(0x2028, 0x2029, 0x202F, 0x205F, 0x3000),
    ],
    " ",
)
#: Тип встроенного скрипта JSON-LD.
LD_TYPE: Final = "application/ld+json"


@dataclass(slots=True)
class Raw:
    """Сырьё фактов: строки как в разметке, адреса — сырыми `href` и `src`; видимый текст — буфером,
    куски через пробел: строка на каждый узел весила бы больше страницы."""

    base: str | None = None
    lang: str | None = None
    titles: list[str] = field(default_factory=list)
    descriptions: list[str] = field(default_factory=list)
    robots: list[tuple[str, str]] = field(default_factory=list)
    canonicals: list[tuple[str, bool]] = field(default_factory=list)
    hreflang: list[tuple[str, str]] = field(default_factory=list)
    pagination: dict[str, str] = field(default_factory=dict)
    refresh: str | None = None
    headings: list[tuple[int, str]] = field(default_factory=list)
    text: StringIO = field(default_factory=StringIO)
    images: int = 0
    no_alt: int = 0
    no_alt_src: list[str] = field(default_factory=list)
    nofollow: int = 0
    ld: list[str] = field(default_factory=list)
    meta: dict[str, str] = field(default_factory=dict)
    times: list[str] = field(default_factory=list)
    authors: list[str] = field(default_factory=list)
    nosnippet_blocks: int = 0
    scripts: list[str] = field(default_factory=list)
    styles: list[str] = field(default_factory=list)
    inline_script_bytes: int = 0
    semantic: Counter[str] = field(default_factory=Counter)
    microdata: list[tuple[str, dict[str, None]]] = field(default_factory=list)


@dataclass(slots=True)
class _Text:
    """Текст открытого title или заголовка: глубина элемента в стопке, вид, куски — буфером."""

    depth: int
    kind: int
    text: StringIO = field(default_factory=StringIO)


@dataclass(slots=True)
class _Script:
    """Открытый `<script>`: глубина, JSON-LD ли он, встроенный ли, куски JSON-LD."""

    depth: int
    ld: bool
    inline: bool
    chunks: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _Scope:
    """Открытый `itemscope`: глубина элемента и номер элемента Microdata."""

    depth: int
    index: int


def squeezed(text: str) -> str:
    """Текст, сведённый по пробелам, — как `" ".join(text.split())`, но без строки на каждое слово:
    у страницы из коротких слов они весят в двадцать раз больше её самой."""
    text = text.translate(SPACES)
    while "  " in text:
        text = text.replace("  ", " ")
    return text.strip(" ")


def collect(text: str) -> Raw:
    """Сырьё фактов текста страницы за один проход."""
    parser = _Collector()
    parser.feed(text)
    parser.close()
    return parser.raw


class _Collector(HTMLParser):
    """Обработчик на тег — словарём «имя тега → метод»; текст — по открытым элементам."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.raw = Raw()
        self.elements = OpenElements()
        self.head = True
        self.text: _Text | None = None
        self.script: _Script | None = None
        self.scopes: list[_Scope] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found, inert, depth = self.elements.enter(tag, attrs)
        if inert:
            return
        if tag == "br" or tag in HEADING_BLOCKS:
            self._heading_space()
        if "itemprop" in found or "itemscope" in found:
            self._microdata(found, depth)
        if tag not in HEAD_TAGS:
            self.head = False
        if "data-nosnippet" in found:
            self.raw.nosnippet_blocks += 1
        if tag in SEMANTIC:
            self.raw.semantic[tag] += 1
        handler = self._HANDLERS.get(tag)
        if handler is not None:
            handler(self, tag, found)

    def handle_endtag(self, tag: str) -> None:
        if tag == "head":
            self.head = False
        depth = self.elements.close(tag)
        if depth is None:
            return
        if self.text is not None and self.text.depth >= depth:
            self._end_text()
        elif tag in HEADING_BLOCKS:
            self._heading_space()
        if self.script is not None and self.script.depth >= depth:
            self._end_script()
        while self.scopes and self.scopes[-1].depth >= depth:
            self.scopes.pop()

    def handle_data(self, data: str) -> None:
        if self.script is not None:
            if self.script.ld:
                self.script.chunks.append(data)
            elif self.script.inline:
                self.raw.inline_script_bytes += len(data.encode())
            return
        hidden = any(map(self.elements.inside, HIDDEN))
        if self.text is not None and (self.text.kind == TITLE or not hidden):
            self.text.text.write(data)
        if not hidden:
            self.raw.text.write(data)
            self.raw.text.write(" ")
            self.head = self.head and data.isspace()

    def close(self) -> None:
        super().close()
        self._end_text()
        self._end_script()

    def _microdata(self, found: dict[str, str], depth: int | None) -> None:
        """Имена `itemprop` — внутреннему открытому `itemscope`; `itemscope` — новый элемент."""
        if self.scopes:
            props = self.raw.microdata[self.scopes[-1].index][1]
            props.update(dict.fromkeys(found.get("itemprop", "").split()))
        if "itemscope" in found:
            self.raw.microdata.append((found.get("itemtype", ""), {}))
            if depth is not None:
                self.scopes.append(_Scope(depth, len(self.raw.microdata) - 1))

    def _html(self, tag: str, found: dict[str, str]) -> None:
        if self.raw.lang is None and "lang" in found:
            self.raw.lang = found["lang"].strip()

    def _href(self, found: dict[str, str]) -> str | None:
        """`href` как у ссылок Ч4.3в: ссылки на знаки — по правилу атрибутов HTML5."""
        href = found.get("href")
        raw = self.get_starttag_text() or ""
        return _raw_href(raw, href) if href is not None and "&" in raw else href

    def _base(self, tag: str, found: dict[str, str]) -> None:
        if self.raw.base is None:
            self.raw.base = self._href(found)

    def _title(self, tag: str, found: dict[str, str]) -> None:
        if not self.elements.inside("svg"):
            self._start_text(TITLE)

    def _heading(self, tag: str, found: dict[str, str]) -> None:
        if not any(map(self.elements.inside, ("noscript", "svg"))):
            self._start_text(LEVELS[tag])

    def _meta(self, tag: str, found: dict[str, str]) -> None:
        content = found.get("content", "")
        name = found.get("name", "").strip().lower()
        if name == "description":
            self.raw.descriptions.append(content)
        elif name in ROBOTS_NAMES:
            self.raw.robots.append((name, content))
        elif found.get("http-equiv", "").strip().lower() == "refresh":
            self.raw.refresh = content if self.raw.refresh is None else self.raw.refresh
        elif key := name or found.get("property", "").strip().lower():
            self.raw.meta.setdefault(key, content)

    def _link(self, tag: str, found: dict[str, str]) -> None:
        rels = found.get("rel", "").lower().split()
        href = self._href(found)
        if href is None:
            return
        if "canonical" in rels:
            self.raw.canonicals.append((href, self.head))
        if "alternate" in rels and "hreflang" in found:
            self.raw.hreflang.append((found["hreflang"].strip(), href))
        for rel in ("next", "prev"):
            if rel in rels:
                self.raw.pagination.setdefault(rel, href)
        if "stylesheet" in rels:
            self.raw.styles.append(href)
        if "author" in rels:
            self.raw.authors.append(href)

    def _a(self, tag: str, found: dict[str, str]) -> None:
        rels = set(found.get("rel", "").lower().split())
        if rels & NOFOLLOW:
            self.raw.nofollow += 1
        if "author" in rels and (href := self._href(found)) is not None:
            self.raw.authors.append(href)

    def _img(self, tag: str, found: dict[str, str]) -> None:
        if self.elements.inside("noscript"):
            return
        self.raw.images += 1
        if "alt" not in found:
            self.raw.no_alt += 1
            if "src" in found:
                self.raw.no_alt_src.append(found["src"])

    def _time(self, tag: str, found: dict[str, str]) -> None:
        if "datetime" in found:
            self.raw.times.append(found["datetime"].strip())

    def _script_tag(self, tag: str, found: dict[str, str]) -> None:
        if "src" in found:
            self.raw.scripts.append(found["src"])
        ld = found.get("type", "").strip().lower() == LD_TYPE
        self.script = _Script(
            len(self.elements.stack) - 1, ld, inline=not ld and "src" not in found
        )

    def _heading_space(self) -> None:
        """Разделитель видимых строк только в буфере h1–h6. Края убирает `squeezed`."""
        if self.text is None or self.text.kind == TITLE:
            return
        if not any(map(self.elements.inside, HIDDEN)):
            self.text.text.write(" ")

    def _start_text(self, kind: int) -> None:
        self._end_text()
        self.text = _Text(len(self.elements.stack) - 1, kind)

    def _end_text(self) -> None:
        text, self.text = self.text, None
        if text is None:
            return
        value = squeezed(text.text.getvalue())
        if text.kind == TITLE:
            self.raw.titles.append(value)
        else:
            self.raw.headings.append((text.kind, value))

    def _end_script(self) -> None:
        script, self.script = self.script, None
        if script is not None and script.ld:
            self.raw.ld.append("".join(script.chunks))

    _HANDLERS: ClassVar[dict[str, Callable[[_Collector, str, dict[str, str]], None]]] = {
        "html": _html,
        "base": _base,
        "title": _title,
        "meta": _meta,
        "link": _link,
        "a": _a,
        "img": _img,
        "time": _time,
        "script": _script_tag,
        **dict.fromkeys(LEVELS, _heading),
    }
