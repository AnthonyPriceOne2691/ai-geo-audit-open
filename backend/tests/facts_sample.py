"""Общее тестов фактов страницы (Ч5.2а1): адрес страницы, заголовки по умолчанию, `own` и разбор.

Страница — `https://site.example/p` с `Content-Type: text/html; charset=utf-8`, если не сказано
иное; `own` — путь `page_path(адрес, "site.example")`, если это строка, иначе `None`.
"""

from __future__ import annotations

from typing import Any

from ai_geo_audit.audits.address import page_path
from ai_geo_audit.facts.page import page_facts

URL = "https://site.example/p"
UTF8 = [("Content-Type", "text/html; charset=utf-8")]


def own(address: str) -> str | None:
    """Путь страницы домена аудита или `None`: `PageRefusal` — отказ, не путь."""
    path = page_path(address, "site.example")
    return path if isinstance(path, str) else None


def facts(page: str | bytes, headers: list[tuple[str, str]] | None = None) -> dict[str, Any]:
    """Разбор страницы: строка — в UTF-8; заголовки — по умолчанию UTF-8."""
    body = page.encode() if isinstance(page, str) else page
    return page_facts(body, URL, UTF8 if headers is None else headers, own=own)
