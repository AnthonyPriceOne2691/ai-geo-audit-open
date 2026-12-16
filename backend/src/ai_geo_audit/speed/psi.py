"""Запрос PageSpeed Insights: свой клиент поверх транспорта защиты, проверка входа, один GET.

Замер не бросает из-за поведения Google или сайта: всё, что пришло или не пришло, — значение
`SpeedRead`. Исключение — только негодный вход, до запроса. Повтора внутри замера нет: повторяет
этап проходами."""

from __future__ import annotations

import time
from dataclasses import replace
from http.cookiejar import CookieJar, DefaultCookiePolicy
from urllib.parse import urlsplit

import httpx

from ai_geo_audit import config
from ai_geo_audit.config.speed import STRATEGIES
from ai_geo_audit.logs.setup import register_secret
from ai_geo_audit.net.transport import GuardedTransport
from ai_geo_audit.speed.psi_parse import (
    Kind,
    SpeedRead,
    Verdict,
    failed,
    read_answer,
    read_refusal,
    said,
)

#: Адрес API — постоянная, не настройка: подмена адреса окружением увела бы ключ.
API_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
#: Самый длинный адрес замера в байтах.
MAX_URL_BYTES = 2048


def psi_client() -> httpx.AsyncClient:
    """Клиент PSI: транспорт защиты со сроком `PSI_SECONDS` на ответ целиком, без перехода по
    перенаправлениям, без окружения (прокси и сертификаты из переменных) и без кук: кука одного
    ответа в другой запрос не идёт."""
    seconds = config.psi.seconds
    return httpx.AsyncClient(
        transport=GuardedTransport(deadline=seconds),
        follow_redirects=False,
        timeout=seconds,
        trust_env=False,
        cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])),
    )


async def measure(client: httpx.AsyncClient, url: str, *, key: str, strategy: str) -> SpeedRead:
    """Один замер страницы одной стратегией. Негодный вход — `ValueError` словами до запроса;
    ключ — заголовком и в вычистку журнала, в адресе запроса его нет."""
    _check(url, key, strategy)
    register_secret(key)
    started = time.monotonic()
    read = await _asked(client, url, key, strategy)
    return replace(read, seconds=time.monotonic() - started)


async def _asked(client: httpx.AsyncClient, url: str, key: str, strategy: str) -> SpeedRead:
    params = {"url": url, "strategy": strategy, "category": "performance"}
    try:
        response = await client.get(API_URL, params=params, headers={"X-Goog-Api-Key": key})
    except httpx.DecodingError as error:
        return failed(url, strategy, Verdict(Kind.API, _text(error, key)))
    except httpx.HTTPError as error:
        return failed(url, strategy, Verdict(Kind.NETWORK, _text(error, key), retry=True))
    if "guard_truncated" in response.extensions:
        return failed(url, strategy, Verdict(Kind.TOO_BIG, _too_big()))
    if response.status_code == httpx.codes.OK:
        return read_answer(url, strategy, response.content, key)
    return read_refusal(url, strategy, response.status_code, response.content, key)


def _text(error: httpx.HTTPError, key: str) -> str:
    """Слова сбоя: текст исключения или, если он пуст, имя класса; ключ — меткой."""
    return said(str(error) or type(error).__name__, key)


def _too_big() -> str:
    """Отказ по потолку тела: потолок — обхода, им клиент PSI и создан."""
    mib = f"{config.crawl.max_response_bytes / 2**20:g}".replace(".", ",")
    return f"ответ PageSpeed больше {mib} МиБ"


def _check(url: str, key: str, strategy: str) -> None:
    """Вход замера: абсолютный `http` или `https` без имени и пароля, до `MAX_URL_BYTES` байт,
    без NUL; стратегия — из `STRATEGIES`; ключ — непустой, только видимые знаки ASCII, без
    пробелов: иное заголовок не примет (вывод по исходникам h11: его отказ несёт значение в записи,
    где маска ключа его не узнаёт). Знаков ключа в тексте отказа нет."""
    if why := url_problem(url):
        raise ValueError(why)
    if strategy not in STRATEGIES:
        raise ValueError("стратегия PageSpeed — mobile или desktop")
    if why := key_problem(key):
        raise ValueError(why)


def key_problem(key: str) -> str:
    """Чем ключ негоден для заголовка, или пусто; знаков ключа в тексте нет."""
    if not key:
        return "ключ PageSpeed пустой — без ключа замера нет"
    if not key.isascii():
        return "ключ PageSpeed со знаком вне ASCII — заголовок его не примет"
    if not all("!" <= sign <= "~" for sign in key):
        return "ключ PageSpeed с пробелом или управляющим знаком — заголовок его не примет"
    return ""


def url_problem(url: str) -> str:
    """Чем адрес замера негоден, или пусто."""
    try:
        parts = urlsplit(url)
        named = parts.username is not None or parts.password is not None
    except ValueError:
        return "адрес замера — только http или https с хостом"
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "адрес замера — только http или https с хостом"
    if named:
        return "адрес замера — без имени и пароля"
    if len(url.encode()) > MAX_URL_BYTES:
        return f"адрес замера длиннее {MAX_URL_BYTES} байт"
    if "\x00" in url:
        return "адрес замера с NUL"
    return ""
