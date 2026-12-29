"""Разбор путей очереди (Ч4.3в): «не страницы» по расширению, раздел пути и отпечатки — чистые
функции очереди `crawl/frontier.py`."""

from __future__ import annotations

import hashlib
from typing import Final
from urllib.parse import unquote

#: «Не страницы» — расширения последнего сегмента пути до `?`, без регистра; строками — картинки,
#: стили и скрипты, шрифты, архивы, звук, видео, документы, данные.
NOT_PAGES: Final = frozenset(
    extension
    for kind in (
        ("jpg", "jpeg", "png", "gif", "webp", "avif", "svg", "ico", "bmp", "tif", "tiff"),
        ("css", "js", "mjs"),
        ("woff", "woff2", "ttf", "otf", "eot"),
        ("zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz"),
        ("mp3", "m4a", "ogg", "wav", "flac"),
        ("mp4", "m4v", "avi", "mov", "wmv", "webm", "ogv", "mkv"),
        ("pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "odp", "rtf"),
        ("xml", "json", "csv", "txt", "rss", "atom"),
    )
    for extension in kind
)


ACTION: Final = "действие на сайте"
_ACTION_PARAMS: Final = frozenset({"add-to-cart", "remove_item", "add_to_wishlist", "replytocom"})
_ACTION_PATHS: Final = frozenset({"logout", "log-out", "signout", "wp-login.php"})


def is_action(path: str) -> bool:
    """Действие определяется последним сегментом пути или именем параметра запроса."""
    route, _, query = path.partition("?")
    segment = route.rstrip("/").rpartition("/")[2]
    if unquote(segment).lower() in _ACTION_PATHS:
        return True
    return any(
        unquote(param.partition("=")[0]).lower() in _ACTION_PARAMS for param in query.split("&")
    )


def not_page(path: str) -> bool:
    """«Не страница» — расширение последнего сегмента пути до `?` из списка, без регистра; сегмент
    без точки расширения не имеет."""
    name = path.partition("?")[0].rpartition("/")[2]
    _stem, dot, extension = name.rpartition(".")
    return bool(dot) and extension.lower() in NOT_PAGES


def section_name(path: str) -> str:
    """Раздел пути — отпечаток первого сегмента до `?`: `/blog/a` — `blog`, `/` и `/?p=1` —
    корень."""
    return digest(path.partition("?")[0].split("/", 2)[1], 8)


def digest(text: str, size: int) -> str:
    """Отпечаток blake2b в `size` байт: путь, закрытый robots.txt, — 16, имя раздела — 8."""
    return hashlib.blake2b(text.encode(), digest_size=size).hexdigest()
