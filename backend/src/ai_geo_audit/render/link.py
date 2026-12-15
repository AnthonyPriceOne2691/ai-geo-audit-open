"""Соединение протокола поверх сокета `AF_UNIX`: сообщения — кадрами туда, разбор своей стороны —
обратно. Общее у клиента worker и у службы; только стандартная библиотека."""

from __future__ import annotations

import asyncio
import socket
from typing import Final

from ai_geo_audit.render import protocol

#: Чтение сокета — кусками до стольких байт.
READ_BYTES: Final = 65_536


class Link:
    """Сокет и разборщик своей стороны. Сокет — неблокирующий; закрывает его владелец."""

    def __init__(self, sock: socket.socket, decoder: protocol.Decoder) -> None:
        self._sock = sock
        self._decoder = decoder

    async def send(self, message: protocol.Message) -> None:
        """Кадры сообщения целиком; сбой сокета — `OSError` наружу."""
        await asyncio.get_running_loop().sock_sendall(self._sock, protocol.encode(message))

    async def receive(self) -> protocol.Message | None:
        """Следующее сообщение; поток кончился ровно — `None`. Обрыв протокола — `ProtocolError`,
        в том числе на конце потока посреди кадра или без ответа на вызов."""
        loop = asyncio.get_running_loop()
        while (message := self._decoder.take()) is None:
            chunk = await self._chunk(loop)
            if not chunk:
                self._decoder.eof()
                return None
            self._decoder.feed(chunk)
        return message

    def close(self) -> None:
        self._sock.close()

    async def _chunk(self, loop: asyncio.AbstractEventLoop) -> bytes:
        """Кусок потока; сброс соединения пиром — тоже конец: закрытие `AF_UNIX` с непрочитанным
        даёт пиру `ECONNRESET`."""
        try:
            return await loop.sock_recv(self._sock, READ_BYTES)
        except ConnectionResetError:
            return b""
