"""UID пира у сокета `AF_UNIX`: Linux — `SO_PEERCRED`, macOS — `LOCAL_PEERCRED` (машина
разработки: тесты входа идут и там); прочие ОС — отказ словами. UID ядро записало при соединении:
подделать его пир не может. Только стандартная библиотека — модуль едет в образ службы."""

from __future__ import annotations

import socket
import struct
import sys
from collections.abc import Callable, Mapping
from typing import Final

#: Linux: `struct ucred` — pid, uid, gid.
_UCRED: Final = struct.Struct("=iII")
#: Номер `SO_PEERCRED` у Linux x86_64 и aarch64 — если модуль `socket` его не назвал.
_SO_PEERCRED: Final = 17
#: macOS: уровень `SOL_LOCAL` и опция `LOCAL_PEERCRED` (`sys/un.h`); `struct xucred` — версия и
#: UID (`u_int`), число групп и до 16 групп: 76 байт; версия структуры — 0.
_SOL_LOCAL: Final = 0
_LOCAL_PEERCRED: Final = 0x001
_XUCRED: Final = struct.Struct("=II")
_XUCRED_BYTES: Final = 76
_XUCRED_VERSION: Final = 0


def peer_uid(sock: socket.socket) -> int:
    """UID процесса на том конце соединения `AF_UNIX`; ОС без своего способа — `OSError`."""
    read = _READERS.get(sys.platform)
    if read is None:
        raise OSError(f"UID пира на «{sys.platform}» не читается: только Linux и macOS")
    return read(sock)


def _linux(sock: socket.socket) -> int:
    option = getattr(socket, "SO_PEERCRED", _SO_PEERCRED)
    _pid, uid, _gid = _UCRED.unpack(sock.getsockopt(socket.SOL_SOCKET, option, _UCRED.size))
    return int(uid)


def _darwin(sock: socket.socket) -> int:
    raw = sock.getsockopt(_SOL_LOCAL, _LOCAL_PEERCRED, _XUCRED_BYTES)
    version, uid = _XUCRED.unpack_from(raw)
    if version != _XUCRED_VERSION:
        raise OSError(f"xucred версии {version}, а ждали {_XUCRED_VERSION}")
    return int(uid)


_READERS: Final[Mapping[str, Callable[[socket.socket], int]]] = {
    "linux": _linux,
    "darwin": _darwin,
}
