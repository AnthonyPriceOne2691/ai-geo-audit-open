"""Адрес клиента за прокси на живом сервере (Ч1.9б): строки A674, A675.

Сервер — подпроцесс `python -m ai_geo_audit.api` по `server_settings()` с окружением
`live_server.live_env` и своим `API_TRUSTED_PROXIES`; соединение теста — с петли `127.0.0.1`.
Почты — разные и без учёток: окно почты не держит, держит только окно адреса. Готовность и
остановка — как у живого теста A55.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import authtools
import dbtools
import httpx
import live_server
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_live import SRC, ready, stop
from test_api_session import entries

LOGIN = "/api/auth/login"
WRONG = "wrong-guess-7f3a9c"
AD1, AD2 = authtools.AD1, authtools.AD2
LOOP = "127.0.0.1"


@asynccontextmanager
async def live(trusted: str, tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    """Живой сервер с `API_TRUSTED_PROXIES=trusted` и клиент к нему; сервер не переживает тест."""
    port = live_server.free_port()
    env = live_server.live_env(port, dbtools.own_url(), SRC) | {"API_TRUSTED_PROXIES": trusted}
    log = tmp_path / f"live-{port}.log"
    with log.open("wb") as out:
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "ai_geo_audit.api", env=env, stdout=out, stderr=out
        )
    try:
        assert await ready(port, process), log.read_text("utf-8")[-1500:]
        async with httpx.AsyncClient(base_url=f"http://{LOOP}:{port}") as http:
            yield http
    finally:
        await stop(process)


async def attempt(http: httpx.AsyncClient, n: int, forwarded: str) -> int:
    """Неверный вход почтой `p<n>` с `X-Forwarded-For: forwarded` — код ответа."""
    body = {"email": f"p{n}@example.test", "password": WRONG}
    return (await http.post(LOGIN, json=body, headers={"X-Forwarded-For": forwarded})).status_code


async def failed_addresses() -> list[str]:
    """Адреса записей «неудачный вход» по порядку."""
    return [e[3]["address"] for e in await entries() if e[0] == "login_failed"]


async def test_a674_the_window_counts_the_first_untrusted_address_from_the_right(
    committed: AsyncEngine, redis_url: str, tmp_path: Path
) -> None:
    """A674: `API_TRUSTED_PROXIES=127.0.0.1`; 10 неверных входов по разным почтам с
    `X-Forwarded-For: 203.0.113.7`; 11-й, с новой почтой, — с `X-Forwarded-For: 198.51.100.9,
    203.0.113.7` — 429: адрес — первый недоверенный справа, `Ад1`, левая часть заголовка адресом
    не стала; вход с ещё одной почтой и `X-Forwarded-For: 198.51.100.9` — сверка идёт, 400; адрес
    в записях неудач — `Ад1`."""
    async with asyncio.timeout(120), live(LOOP, tmp_path) as http:
        tries = [await attempt(http, n, AD1) for n in range(10)]
        eleventh = await attempt(http, 10, f"{AD2}, {AD1}")
        other = await attempt(http, 11, AD2)
    assert (tries, eleventh, other) == ([400] * 10, 429, 400)
    assert await failed_addresses() == [AD1] * 10 + [AD2]


async def test_a675_an_untrusted_connection_header_is_not_read(
    committed: AsyncEngine, redis_url: str, tmp_path: Path
) -> None:
    """A675: `API_TRUSTED_PROXIES=192.0.2.1` — соединению теста не доверяют; 10 неверных входов по
    разным почтам, у каждого свой `X-Forwarded-For`; 11-й — с новой почтой и новым
    `X-Forwarded-For` — 429: заголовок недоверенного соединения не читается, все попытки — с
    `127.0.0.1`, окно одно; адрес в записях — `127.0.0.1`."""
    async with asyncio.timeout(120), live("192.0.2.1", tmp_path) as http:
        tries = [await attempt(http, n, f"198.51.100.{n + 1}") for n in range(10)]
        eleventh = await attempt(http, 10, "198.51.100.77")
    assert (tries, eleventh) == ([400] * 10, 429)
    assert await failed_addresses() == [LOOP] * 10
