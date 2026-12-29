"""Директивы индексации (Ч5.2а1): `<meta name="robots">`, `<meta name="googlebot">` и все
`X-Robots-Tag`.

Префикс бота ищется до первой запятой. Слово перед «:» проверяется без учёта регистра
по списку директив (`max-image-preview:large, noindex`). Общие и `googlebot` — во флаги, иные
боты — только в сырой список. `none` — `noindex` и `nofollow`; `max-snippet:0` — запрет сниппета.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

#: Источник пары заголовка в сыром списке.
HEADER: Final = "X-Robots-Tag"
#: Бот, чьи директивы — во флаги наравне с общими.
GOOGLEBOT: Final = "googlebot"
#: Директивы: слово до «:» из этого списка — директива, а не имя бота.
DIRECTIVES: Final = frozenset(
    {
        *("all", "none", "noindex", "nofollow", "nosnippet", "noimageindex", "notranslate"),
        *("indexifembedded", "max-snippet", "max-image-preview", "max-video-preview"),
        "unavailable_after",
    }
)
_SNIPPET: Final = re.compile(r"max-snippet\s*:\s*(-?\d{1,9})")


@dataclass(frozen=True, slots=True)
class Robots:
    """Флаги директив и сырые пары «источник — значение» по порядку."""

    noindex: bool
    nofollow: bool
    nosnippet: bool
    max_snippet: int | None
    raw: list[list[str]]


def directives(meta: list[tuple[str, str]], headers: list[tuple[str, str]]) -> Robots:
    """`meta` — пары «имя `<meta>` в нижнем регистре — `content`»; `headers` — пары ответа."""
    raw = [[name, value] for name, value in meta]
    raw += [[HEADER, value] for name, value in headers if name.lower() == HEADER.lower()]
    words = [word for source, value in raw for word in _words(source, value)]
    snippets = [int(found.group(1)) for word in words if (found := _SNIPPET.fullmatch(word))]
    snippet = min(snippets, default=None)
    return Robots(
        noindex="noindex" in words or "none" in words,
        nofollow="nofollow" in words or "none" in words,
        nosnippet="nosnippet" in words or snippet == 0,
        max_snippet=snippet,
        raw=raw,
    )


def _words(source: str, value: str) -> list[str]:
    """Директивы пары для флагов, в нижнем регистре; директивы иного бота — ни одной."""
    words = value.split(",")
    if source == HEADER:
        bot, colon, rest = words[0].partition(":")
        bot = bot.strip().lower()
        if colon and bot not in DIRECTIVES:
            if bot != GOOGLEBOT:
                return []
            words[0] = rest
    return [word.strip().lower() for word in words]
