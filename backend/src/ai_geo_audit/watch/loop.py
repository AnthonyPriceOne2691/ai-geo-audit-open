"""Цикл сторожа (Ч3.4): проход раз в `PASS_EVERY_SECONDS`, предел прохода, счёт сорванных подряд.

Сторож не замолкает молча: сорванный проход — строка журнала с классом сбоя, `FAILED_IN_ROW`
подряд — тревога, одна до первого удачного. Предел прохода обрывает ожидание, но не поток, который
держит Redis: пока этот хвост не кончился, новый проход не начинается и тоже считается сорванным.
Клиент Redis — свой, со сроком ответа: без срока хвост не кончился бы никогда.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from concurrent.futures import Future
from datetime import UTC, datetime
from typing import Any, Final

from redis import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_geo_audit.config.watch_limits import PASS_EVERY_SECONDS
from ai_geo_audit.watch import notices
from ai_geo_audit.watch.passage import Memory, in_daemon, passage

log = logging.getLogger("ai_geo_audit.watch")

#: Предел одного прохода, с.
PASS_LIMIT_SECONDS: Final = 30
#: Срок соединения и ответа Redis у клиента сторожа, с.
REDIS_SECONDS: Final = 5
#: Столько сорванных подряд — тревога.
FAILED_IN_ROW: Final = 5
TAIL: Final = "прошлый проход ещё держит Redis"


class Watcher:
    """Сторож процесса `api`; `engine` — движок процесса, берётся внутри цикла событий."""

    def __init__(
        self,
        engine: Callable[[], AsyncEngine],
        redis_url: str,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._engine = engine
        self._client = Redis.from_url(
            redis_url, socket_timeout=REDIS_SECONDS, socket_connect_timeout=REDIS_SECONDS
        )
        self._clock = clock
        self._memory = Memory()
        self._tail: Future[Any] | None = None
        self._failed = 0
        self._first_failed: datetime | None = None
        self._told = False
        #: Живых копий по последнему удачному проходу; `None` — сторож не знает.
        self.copies: int | None = None

    async def run(self) -> None:
        """Проходы до отмены; первый — сразу. Кончился — клиент Redis закрыт."""
        try:
            while True:
                try:
                    await self.turn()
                except Exception as error:  # цикл не кончается ни на каком сбое
                    log.warning("сторож: сбой вне прохода: %s", type(error).__name__)
                await asyncio.sleep(PASS_EVERY_SECONDS)
        finally:
            self._close()

    def _close(self) -> None:
        """Хвост ещё держит Redis — клиента закроет его поток, когда кончит: остановка не ждёт, а
        закрытый раньше клиент открыл бы хвосту новое соединение."""
        if self._tail is None:
            self._client.close()
        else:
            self._tail.add_done_callback(lambda _: self._client.close())

    async def turn(self) -> None:
        """Один проход под пределом; сбой остаётся здесь: счёт, журнал, тревога."""
        if self._tail is not None and not self._tail.done():
            await self._failure(TAIL)
            return
        try:
            async with asyncio.timeout(PASS_LIMIT_SECONDS):
                self.copies = await passage(
                    self._engine(), self._on_redis, self._memory, self._clock
                )
        except Exception as error:  # silent-ok: строка журнала и счёт — в `_failure`
            await self._failure(type(error).__name__)
            return
        self._failed, self._first_failed, self._told = 0, None, False

    async def _on_redis[T](self, work: Callable[[Redis], T]) -> T:
        """Работа с Redis в потоке; поток — хвост прохода, пока не кончится."""
        outcome = in_daemon(lambda: work(self._client))
        self._tail = outcome
        return await asyncio.wrap_future(outcome)

    async def _failure(self, kind: str) -> None:
        """Сорванный проход: строка журнала без текста сбоя (в нём бывает адрес); `FAILED_IN_ROW`
        подряд — сколько копий, неизвестно, и одна тревога, повтор — пока её не приняли."""
        self._failed += 1
        self._first_failed = first = self._first_failed or datetime.now(UTC)
        log.warning("сторож: проход сорван, подряд %d: %s", self._failed, kind)
        if self._failed < FAILED_IN_ROW:
            return
        self.copies = None
        if not self._told:
            self._told = await asyncio.wrap_future(in_daemon(lambda: notices.watch_broken(first)))
