"""Границы чтения карт сайта (Ч4.3а, Ч4.3б, Ч4.1б): годный адрес карты — `http` или `https` с
хостом, как его прочтёт браузер; граница адреса — 2048 знаков после очистки и процент-кодирования;
тексты записи чтения — до 512 знаков. Общее разбору файла и чтению; вынесено из `sitemap_parse` и
`sitemap_read` (Ч4.1б): оба файла — у предела длины."""

from __future__ import annotations

from typing import Final

import httpx

from ai_geo_audit.net.addresses import WEB_SCHEMES
from ai_geo_audit.net.url_parts import clean_url, split_url

#: Граница адреса: адрес по протоколу карт короче 2048 знаков.
ADDRESS_MAX: Final = 2048
#: Тексты записи чтения — не длиннее: длиннее — первые `TEXT_MAX - 1` знаков и «…».
TEXT_MAX: Final = 512
#: Отсев записи и строки текстовой карты по границе адреса.
LONG: Final = "2048 знаков и длиннее"
#: Признак файла, чей конечный адрес — за границей: сам адрес в запись не идёт.
FINAL_LONG: Final = "конечный адрес — 2048 знаков и длиннее"
#: Знак после процент-кодирования длиннее себя не больше чем в 12 раз: 4 байта UTF-8 по `%XX`.
_GROWTH: Final = 12
#: Бюджет страниц чтения карт, МиБ (К7): память своих страниц по `page_cost` — не больше.
PAGES_MIB: Final = 10
#: Конец чтения сверх бюджета страниц (К7): `PAGES_OVER.format(mib=PAGES_MIB)`; имя ждёт засев Ч4.5.
PAGES_OVER: Final = "не дочитан: страницы карты больше {mib} МиБ"


class RedirectTooLongError(httpx.RequestError):
    """Перенаправление на адрес за границей — до запроса по нему."""

    def __init__(self, request: httpx.Request) -> None:
        super().__init__(f"адрес перенаправления — {LONG}", request=request)


def web_url(line: str) -> str | None:
    """Адрес `http` или `https` с хостом, как его прочтёт браузер (`clean_url` Ч4.2), — или
    `None`."""
    url = clean_url(line)
    parts = split_url(url) if url is not None else None
    if parts is None or parts.scheme not in WEB_SCHEMES or not parts.netloc:
        return None
    return url


def encoded_long(url: str) -> bool:
    """Адрес после `clean_url` за границей так, как его шлёт httpx (`str(httpx.URL)`: путь и
    запрос — процент-кодированием, хост — IDNA); короткий — без разбора."""
    return len(url) * _GROWTH >= ADDRESS_MAX and len(str(httpx.URL(url))) >= ADDRESS_MAX


def long_address(url: str) -> bool:
    """Адрес записи за границей после очистки; не очищается — не здесь: его отсеет проверка
    адреса."""
    cleaned = clean_url(url)
    return cleaned is not None and encoded_long(cleaned)


def final_url(url: httpx.URL) -> tuple[str, tuple[str, ...]]:
    """Конечный адрес ответа в запись и признак: за границей — пусто и `FINAL_LONG`."""
    text = str(url)
    return ("", (FINAL_LONG,)) if len(text) >= ADDRESS_MAX else (text, ())


def cut(text: str) -> str:
    """Текст записи чтения: длиннее `TEXT_MAX` — первые `TEXT_MAX - 1` знаков и «…»."""
    return text if len(text) <= TEXT_MAX else text[: TEXT_MAX - 1] + "…"
