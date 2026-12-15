"""Клиент службы браузера в worker (Ч4.7а, К4): вход и одна сессия аудита.

Вход по шагам, каждый — до следующего: `lstat` пути сокета — сокет, а не ссылка, файл или каталог,
иначе отказ до соединения; соединение; UID пира — UID службы, иначе отказ до первого кадра; «вход»
со свежим вызовом; ответ на вызов сверяется `hmac.compare_digest` с ответом на ключе вызывающего —
не сошёлся, «служба не того поколения». Затем «сессия» с номером аудита; по выходу из блока —
«конец сессии».

Отказ — `RenderError`: причина словами и «повтор поможет» (`retry`). Сокета нет, его не слушают,
служба не ответила или оборвала сессию — повтор поможет: службу пересоздаёт сервер. Не сокет на
месте сокета и чужой UID службы — подмена, а не сбой: повтор не поможет."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import os
import secrets
import socket
import stat
from collections.abc import AsyncIterator
from typing import Final

from ai_geo_audit.render import protocol
from ai_geo_audit.render.link import Link
from ai_geo_audit.render.peer import peer_uid

NOT_SOCKET: Final = "на месте сокета службы браузера не сокет"
FOREIGN_SERVICE: Final = "UID пира — не UID службы браузера: соединение оборвано до первого кадра"
UNREACHABLE: Final = "служба браузера недоступна: сокета нет или его не слушают"
SILENT: Final = "служба браузера не ответила на вход"
WRONG_GENERATION: Final = "служба не того поколения"
CLOSED: Final = "служба браузера закрыла соединение"
#: Вход — соединение, «вход» и ответ на вызов — не дольше, с: ответ служба даёт до запуска
#: браузера.
ENTRY_SECONDS: Final = 10


class RenderError(Exception):
    """Отказ службы браузера: причина словами; `retry` — повтор поможет."""

    def __init__(self, reason: str, *, retry: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.retry = retry


class RenderSession:
    """Сессия аудита у службы: отрисовки по одной. `received` — сообщений службы после входа."""

    def __init__(self, link: Link) -> None:
        self._link = link
        self.received = 0

    async def render(self, *, url: str, markup: str | None, view: protocol.View) -> protocol.Result:
        """«Отрисуй» и итог службы; обрыв — `RenderError`, повтор поможет."""
        await _send(self._link, protocol.Render(url=url, markup=markup, view=view))
        message = await _receive(self._link)
        self.received += 1
        if not isinstance(message, protocol.Result):
            raise RenderError(f"{protocol.OFF_SCHEMA}: ждали итог", retry=True)
        return message


@contextlib.asynccontextmanager
async def session(
    path: str | os.PathLike[str],
    *,
    key: bytes,
    service_uid: int,
    audit_id: int,
    limits: protocol.Limits,
) -> AsyncIterator[RenderSession]:
    """Вход в службу с сокетом `path` и сессия аудита `audit_id`; отказ — `RenderError`."""
    link = await _entered(os.fspath(path), key=key, service_uid=service_uid, limits=limits)
    with contextlib.closing(link):
        await _send(link, protocol.Session(audit_id=audit_id))
        yield RenderSession(link)
        await _send(link, protocol.End())


def _judge_path(path: str) -> None:
    """Путь сокета — сам сокет, без перехода по ссылке: иначе отказ до соединения."""
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        raise RenderError(UNREACHABLE, retry=True) from None
    except OSError as error:
        raise RenderError(f"{UNREACHABLE}: {error.strerror}", retry=True) from None
    if not stat.S_ISSOCK(mode):
        raise RenderError(NOT_SOCKET, retry=False)


async def _entered(path: str, *, key: bytes, service_uid: int, limits: protocol.Limits) -> Link:
    _judge_path(path)
    try:
        async with asyncio.timeout(ENTRY_SECONDS):
            return await _opened(path, key=key, service_uid=service_uid, limits=limits)
    except TimeoutError:
        raise RenderError(SILENT, retry=True) from None


async def _opened(path: str, *, key: bytes, service_uid: int, limits: protocol.Limits) -> Link:
    """Соединение, UID пира и ответ на вызов; отказ — сокет закрыт."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.setblocking(False)
        await _connect(sock, path)
        if _service_uid(sock) != service_uid:
            raise RenderError(FOREIGN_SERVICE, retry=False)
        link = Link(sock, protocol.Decoder(protocol.Side.WORKER, limits))
        await _prove(link, key)
    except BaseException:
        sock.close()
        raise
    return link


async def _connect(sock: socket.socket, path: str) -> None:
    try:
        await asyncio.get_running_loop().sock_connect(sock, path)
    except OSError:
        raise RenderError(UNREACHABLE, retry=True) from None


def _service_uid(sock: socket.socket) -> int:
    try:
        return peer_uid(sock)
    except OSError as error:
        raise RenderError(f"{UNREACHABLE}: {error}", retry=True) from None


async def _prove(link: Link, key: bytes) -> None:
    """«Вход» со свежим вызовом; ответ службы сверяется с ответом на своём ключе."""
    challenge = secrets.token_bytes(protocol.CHALLENGE_BYTES)
    await _send(link, protocol.Hello(version=protocol.VERSION, challenge=challenge))
    answer = await _receive(link)
    expected = protocol.prove(key, challenge).mac
    if not isinstance(answer, protocol.Proof) or not hmac.compare_digest(answer.mac, expected):
        raise RenderError(WRONG_GENERATION, retry=True)


async def _send(link: Link, message: protocol.Message) -> None:
    try:
        await link.send(message)
    except OSError:
        raise RenderError(CLOSED, retry=True) from None


async def _receive(link: Link) -> protocol.Message:
    """Сообщение службы; обрыв протокола — его словами, конец потока — «закрыла соединение»."""
    try:
        message = await link.receive()
    except protocol.ProtocolError as error:
        raise RenderError(str(error), retry=True) from None
    except OSError:
        raise RenderError(CLOSED, retry=True) from None
    if message is None:
        raise RenderError(CLOSED, retry=True)
    return message
