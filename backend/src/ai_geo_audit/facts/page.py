"""Словарь фактов страницы (Ч5.2а1): `page_facts(body, url, headers, *, own)`.

`decode` → `collect` → `page_links` Ч4.3в над тем же текстом; `own` делит ссылки на внутренние
пути и внешние хосты. Ключи — по таблице фактов; ключ без значения — ключа нет. Текст разбора —
первые 2 МиБ знаков; списки — пределами таблицы; каждая обрезка — признак в `cut` по порядку
таблицы: «ссылки» — свои ссылки неполны, «хосты» — неполон только список чужих хостов. Строки —
без NUL и одиночных суррогатов (U+FFFD). Словарь в JSON (байт UTF-8) сверх 1 МиБ — урезаются
ссылки, затем JSON-LD; не хватило — снимается самый тяжёлый ключ, признак — его имя.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterator
from dataclasses import asdict
from typing import Any, Final
from urllib.parse import urlsplit

from ai_geo_audit.crawl.links import TEXT_MAX, Drop, Flag, _address, _base, page_links
from ai_geo_audit.facts.collect import SEMANTIC, Raw, collect, squeezed
from ai_geo_audit.facts.decode import decode
from ai_geo_audit.facts.markup import json_ld, json_size, microdata
from ai_geo_audit.facts.robots import directives

#: Версия набора фактов.
FACTS_VERSION: Final = 1
#: Словарь в JSON — до стольких байт UTF-8.
DICT_MAX: Final = 1024 * 1024
#: Запас замера под признаки `cut`: они встают в словарь после.
SLACK: Final = 1024
#: Текст заголовка — до стольких знаков.
HEADING_TEXT: Final = 300
#: Пределы списков таблицы фактов и признак обрезки.
LIMITS: Final = {
    "titles": (5, "title"),
    "descriptions": (5, "description"),
    "raw": (20, "директивы"),
    "canonicals": (5, "canonical"),
    "hreflang": (300, "hreflang"),
    "headings": (200, "заголовки"),
    "no_alt_src": (100, "картинки"),
    "hosts": (100, "хосты"),
    "items": (100, "JSON-LD"),
    "microdata": (100, "Microdata"),
    "meta": (50, "meta"),
    "times": (50, "даты"),
    "authors": (20, "авторы"),
    "scripts": (200, "скрипты"),
    "styles": (200, "стили"),
}
#: Знаков видимого текста в куске дайджеста.
DIGEST_PIECE: Final = 64 * 1024
#: Что урезается с конца, когда словарь тяжелее предела: ключ, подключ, признак.
SHRINK: Final = (
    ("links", "internal", "ссылки"),
    ("links", "menu", "ссылки"),
    ("json_ld", "items", "JSON-LD"),
)
_EMPTY: Final[tuple[object, ...]] = (None, "", [], {})
_NUMBER: Final = re.compile(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?(?!\d)|\d+(?:[.,]\d+)?")
_WORD: Final = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")
_SURROGATE: Final = re.compile("[\ud800-\udfff]")
_LINK: Final = re.compile(r"<([^>]*)>([^<]*)")
_REL: Final = re.compile(r"""rel\s*=\s*["']?([^"';,]*)""", re.IGNORECASE)
_REFRESH: Final = re.compile(
    r"""\s*(\d{1,9})(?![\d])[\d.]*\s*(?:[;,]\s*(?:url\s*=\s*)?["']?([^"']*))?""", re.IGNORECASE
)


def page_facts(
    body: bytes,
    url: str,
    headers: list[tuple[str, str]],
    *,
    own: Callable[[str], str | None],
) -> dict[str, Any]:
    """Факты страницы из байт тела, адреса последнего запроса и пар заголовков ответа."""
    cut: list[str] = []
    text, charset, charset_from = _text(body, headers, cut)
    raw = collect(text)
    base = _base(url, raw.base)
    visible = squeezed(raw.text.getvalue())
    facts = {
        "charset": charset,
        "charset_from": charset_from,
        "lang": raw.lang,
        "titles": _cap("titles", raw.titles, cut),
        "descriptions": _cap("descriptions", [" ".join(d.split()) for d in raw.descriptions], cut),
        "robots": _robots(raw, headers, cut),
        "canonicals": _canonicals(raw, base, url, headers, own, cut),
        "hreflang": _cap("hreflang", _pairs(base, raw.hreflang), cut),
        "pagination": {rel: _resolve(base, href) for rel, href in raw.pagination.items()},
        "refresh": _refresh(raw.refresh, url),
        "headings": _headings(raw.headings, cut),
        "words": sum(1 for _ in _WORD.finditer(visible)),
        "numbers": sum(1 for _ in _NUMBER.finditer(visible)),
        "text_digest": _text_digest(visible),
        "images": {
            "count": raw.images,
            "no_alt": raw.no_alt,
            "no_alt_src": _addresses("no_alt_src", base, raw.no_alt_src, cut),
        },
        "links": _links(text, url, own, raw.nofollow, cut),
        "json_ld": _json_ld(raw.ld, cut),
        "microdata": microdata(_cap("microdata", raw.microdata, cut)),
        "meta": dict(_cap("meta", list(raw.meta.items()), cut)),
        "times": _cap("times", raw.times, cut),
        "authors": _addresses("authors", base, raw.authors, cut),
        "nosnippet_blocks": raw.nosnippet_blocks,
        "scripts": _addresses("scripts", base, raw.scripts, cut),
        "styles": _addresses("styles", base, raw.styles, cut),
        "inline_script_bytes": raw.inline_script_bytes,
        "semantic": {tag: raw.semantic[tag] for tag in SEMANTIC},
    }
    return _fit(_present(_strings(facts)), cut)


def _text(body: bytes, headers: list[tuple[str, str]], cut: list[str]) -> tuple[str, str, str]:
    """Текст разбора до `TEXT_MAX` знаков, кодировка и её источник."""
    decoded = decode(body, headers, TEXT_MAX)
    text = _SURROGATE.sub("\ufffd", decoded.text)
    if len(text) > TEXT_MAX:
        text = text[:TEXT_MAX]
        cut.append("текст")
    return text, decoded.charset, decoded.charset_from


def _text_digest(visible: str) -> str:
    """Дайджест видимого текста без регистра — кусками: `lower` занимает 12 байт на знак."""
    found = hashlib.sha256()
    for at in range(0, len(visible), DIGEST_PIECE):
        found.update(visible[at : at + DIGEST_PIECE].lower().encode())
    return found.hexdigest()[:16]


def _cap(name: str, values: list[Any], cut: list[str]) -> list[Any]:
    """Список в пределе таблицы; сверх — признак обрезки."""
    limit, flag = LIMITS[name]
    if len(values) > limit:
        _flag(cut, flag)
    return values[:limit]


def _flag(cut: list[str], flag: str) -> None:
    if flag not in cut:
        cut.append(flag)


def _resolve(base: str, href: str) -> str | None:
    """Адрес по основе, как у ссылок Ч4.3в, без якоря; не адрес — `None`."""
    address = _address(base, href.partition("#")[0])
    return None if isinstance(address, Drop) else address


def _addresses(name: str, base: str, hrefs: list[str], cut: list[str]) -> list[str]:
    """Адреса по порядку в пределе таблицы: сводятся, пока предел не превышен."""
    found: list[str] = []
    for href in hrefs:
        if (address := _resolve(base, href)) is not None:
            found.append(address)
        if len(found) > LIMITS[name][0]:
            break
    return _cap(name, found, cut)


def _pairs(base: str, pairs: list[tuple[str, str]]) -> list[list[str]]:
    """Пары «язык — адрес» `hreflang`."""
    return [[lang, address] for lang, href in pairs if (address := _resolve(base, href))]


def _robots(raw: Raw, headers: list[tuple[str, str]], cut: list[str]) -> dict[str, Any]:
    robots = directives(raw.robots, headers)
    return {**asdict(robots), "raw": _cap("raw", robots.raw, cut)}


def _canonicals(
    raw: Raw,
    base: str,
    url: str,
    headers: list[tuple[str, str]],
    own: Callable[[str], str | None],
    cut: list[str],
) -> list[dict[str, Any]]:
    """canonical страницы, затем заголовков `Link` (в голове); путь — `own`."""
    pairs = [(_resolve(base, href), in_head) for href, in_head in raw.canonicals]
    pairs += [(_resolve(url, href), True) for href in _link_canonicals(headers)]
    found = _cap("canonicals", [(a, in_head) for a, in_head in pairs if a is not None], cut)
    entries: list[dict[str, Any]] = []
    for address, in_head in found:
        entry: dict[str, Any] = {"address": address, "in_head": in_head}
        if (path := own(address)) is not None:
            entry["path"] = path
        entries.append(entry)
    return entries


def _link_canonicals(headers: list[tuple[str, str]]) -> Iterator[str]:
    """Цели `rel="canonical"` в заголовках `Link`."""
    for name, value in headers:
        if name.lower() != "link":
            continue
        for target, params in _LINK.findall(value):
            rel = _REL.search(params)
            if rel and "canonical" in rel.group(1).lower().split():
                yield target.strip()


def _refresh(content: str | None, url: str) -> dict[str, Any] | None:
    """`<meta http-equiv="refresh">`: секунды и адрес от адреса страницы."""
    found = _REFRESH.match(content or "")
    if found is None:
        return None
    seconds, target = found.groups()
    address = _resolve(url, target.strip()) if target and target.strip() else None
    return {"seconds": int(seconds), "address": address}


def _headings(headings: list[tuple[int, str]], cut: list[str]) -> list[list[Any]]:
    kept = _cap("headings", headings, cut)
    if any(len(text) > HEADING_TEXT for _, text in kept):
        _flag(cut, "текст заголовка")
    return [[level, text[:HEADING_TEXT]] for level, text in kept]


def _links(
    text: str, url: str, own: Callable[[str], str | None], nofollow: int, cut: list[str]
) -> dict[str, Any]:
    """Внутренние пути и меню по порядку `page_links`, внешние — число и хосты."""
    found = page_links(text, url)
    if Flag.LINKS in found.flags or Flag.HREFS in found.flags:
        _flag(cut, "ссылки")
    paths = {address: own(address) for address in found.links}
    external = [address for address, path in paths.items() if path is None]
    hosts = dict.fromkeys(urlsplit(address).hostname or "" for address in external)
    return {
        "internal": list(dict.fromkeys(path for path in paths.values() if path is not None)),
        "external": {"count": len(external), "hosts": _cap("hosts", list(hosts), cut)},
        "menu": list(dict.fromkeys(path for a in found.menu if (path := paths[a]) is not None)),
        "nofollow": nofollow,
    }


def _json_ld(texts: list[str], cut: list[str]) -> dict[str, Any]:
    ld = json_ld(texts, DICT_MAX)
    items = _cap("items", ld.items, cut)
    if ld.skipped:
        _flag(cut, "JSON-LD")
    return {"types": ld.types, "items": items, "broken": ld.broken}


def _strings(value: Any) -> Any:
    """Строки годны для базы: NUL снят, одиночный суррогат — U+FFFD; вглубь списков и словарей — на
    месте: вторая копия фактов вредной страницы заняла бы десятки мебибайт."""
    if isinstance(value, str):
        return _SURROGATE.sub("\ufffd", value.replace("\x00", ""))
    if isinstance(value, list):
        value[:] = map(_strings, value)
    elif isinstance(value, dict):
        pairs = [(_strings(key), _strings(item)) for key, item in value.items()]
        value.clear()
        value.update(pairs)
    return value


def _present(facts: dict[str, Any]) -> dict[str, Any]:
    """Ключ без значения — ключа нет: `None`, пустые строка, список и словарь; вглубь словарей."""
    kept: dict[str, Any] = {}
    for key, value in facts.items():
        item = _present(value) if isinstance(value, dict) else value
        if item not in _EMPTY:
            kept[key] = item
    return kept


def _fit(facts: dict[str, Any], cut: list[str]) -> dict[str, Any]:
    """Словарь в JSON до 1 МиБ: ссылки, затем JSON-LD — с конца; не хватило — самый тяжёлый ключ."""
    for key, name, flag in SHRINK:
        excess = json_size(facts) + SLACK - DICT_MAX
        if excess <= 0:
            break
        box = facts.get(key, {}).get(name)
        while box and excess > 0:
            excess -= json_size(box.pop()) + 2
            _flag(cut, flag)
    while facts and json_size(facts) + SLACK > DICT_MAX:
        heaviest = max(facts, key=lambda name: json_size(facts[name]))
        del facts[heaviest]
        _flag(cut, heaviest)
    if cut:
        facts["cut"] = cut
    return _present(facts)
