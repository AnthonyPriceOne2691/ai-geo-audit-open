"""Окно попыток входа и смены пароля, всплеск неудач (Ч1.8б, Ч1.9б): счётчики в Redis.

Вход — два окна: по почте и по адресу клиента. Смена пароля — окно учётки по её номеру и то же окно
адреса, что у входа (Ч1.9б). Место в обоих берётся до сверки хеша одной `MULTI`:
`INCR`, `EXPIRE … NX` окном и `PTTL` по каждому ключу; окно идёт от первой попытки сроком ключа.
Счёт выше предела — `TooManyAttempts` с паузой по самому долгому из переполненных окон, вверх до
целых секунд. Любой сбой Redis — `LoginUnavailable`: без Redis вход закрыт, а не открыт без
предела.

Ключ почты — псевдоним, не тайна: sha256 почты по правилу ядра, а текста не по правилу — в нижнем
регистре без пробелов по краям; набранного текста в ключе нет. Ключ адреса — `::ffff:a.b.c.d` как
IPv4, IPv6 — по сети /64; не адрес — один общий ключ и строка лога.

Всплеск — счёт неудач со сверкой хеша за окно: `INCR` с `EXPIRE … NX`; вернул порог + 1 — переход,
тогда `SET` метки тишины на два окна с `GET`: прежней метки нет — тревогу ставит вызывающий, есть —
тишина продлена.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import math

import redis.asyncio as aredis
from redis import exceptions

from ai_geo_audit.access.refusals import LoginUnavailable, TooManyAttempts

#: Префикс ключей входа; окно почты, окно адреса, окно учётки у смены пароля, общий ключ
#: неразобранного адреса, всплеск и метка его тишины.
PREFIX = "ai-geo-audit:login:"
EMAIL, ADDRESS, CHANGE = f"{PREFIX}email:", f"{PREFIX}address:", f"{PREFIX}password:"
UNPARSED = f"{ADDRESS}unparsed"
BURST, QUIET = f"{PREFIX}burst", f"{PREFIX}burst:quiet"
#: Срок сокета и соединения клиента входа, секунд: молчащий Redis — отказ входа, а не ожидание.
SOCKET_SECONDS = 1.0
#: Миллисекунд в секунде: `PTTL` отдаёт остаток окна в миллисекундах.
MS = 10**3

_log = logging.getLogger(__name__)


def email_key(email: str) -> str:
    """Ключ окна почты: sha256 набранного текста без пробелов по краям и в нижнем регистре — у
    почты по правилу ядра (`normalize_email`) это она сама, у прочего текста окно своё; текста в
    ключе нет."""
    text = email.strip().lower()
    return EMAIL + hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def change_key(user_id: int) -> str:
    """Ключ окна учётки у смены пароля: номер учётки — не тайна, почты в ключе нет."""
    return f"{CHANGE}{user_id}"


def address_key(address: str) -> str:
    """Ключ окна адреса: IPv4 и `::ffff:a.b.c.d` — адрес IPv4, IPv6 — сеть /64; не адрес — общий
    ключ и строка лога."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        _log.warning("вход: адрес клиента не разобран — общее окно адреса")
        return UNPARSED
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return f"{ADDRESS}{ip.ipv4_mapped}"
        return f"{ADDRESS}{ipaddress.IPv6Network((int(ip) >> 64 << 64, 64))}"
    return f"{ADDRESS}{ip}"


def redis_client(url: str) -> aredis.Redis:
    """Клиент входа: срок сокета и соединения — `SOCKET_SECONDS`; повторов нет — у соединения
    клиента из `from_url` без `retry` — `Retry(NoBackoff(), 0)` (redis-py 8.1)."""
    return aredis.Redis.from_url(
        url, socket_timeout=SOCKET_SECONDS, socket_connect_timeout=SOCKET_SECONDS
    )


async def take_place(
    client: aredis.Redis, email: str, address: str, *, limit: int, window: int
) -> None:
    """Место в окнах почты и адреса одной `MULTI`. Выше предела — `TooManyAttempts(pause)`, сбой
    Redis — `LoginUnavailable`."""
    try:
        async with client.pipeline(transaction=True) as pipe:
            for key in (email, address):
                pipe.incr(key)
                pipe.expire(key, window, nx=True)
                pipe.pttl(key)
            replies = await pipe.execute()
    except exceptions.RedisError as failure:
        raise LoginUnavailable from failure
    over = [ttl for count, _, ttl in (replies[:3], replies[3:]) if count > limit]
    if over:
        raise TooManyAttempts(max(1, math.ceil(max(over) / MS)))


async def forget_email(client: aredis.Redis, email: str) -> None:
    """Снять окно по ключу: почты — удачный вход и `user-reset`, учётки — удачная смена пароля.
    Сбой Redis — `LoginUnavailable`."""
    try:
        await client.delete(email)
    except exceptions.RedisError as failure:
        raise LoginUnavailable from failure


async def count_failure(client: aredis.Redis, *, threshold: int, window: int) -> bool:
    """Неудача со сверкой хеша — в счёт всплеска. `True` — переход порога без метки тишины:
    вызывающий ставит тревогу «отказы входа»; метка тишины — на два окна. Сбой Redis —
    `LoginUnavailable`."""
    try:
        async with client.pipeline(transaction=True) as pipe:
            pipe.incr(BURST)
            pipe.expire(BURST, window, nx=True)
            count, _ = await pipe.execute()
        if count != threshold + 1:
            return False
        before = await client.set(QUIET, "1", ex=2 * window, get=True)
    except exceptions.RedisError as failure:
        raise LoginUnavailable from failure
    return before is None
