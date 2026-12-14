"""Узкий протокол службы браузера (Ч4.7а, К3): кадры, сообщения и их разбор — чистый код без сети.

Кадр — заголовок длины (`HEADER`) и тело. Тело сообщения — объект JSON с полем `type`; у итога
службы за JSON идут ещё два кадра — байты DOM и снимка первого экрана. Разборщик своей стороны
(`Decoder`) судит длину по заголовку, до тела: первый кадр — малым пределом, прочие — пределом
кадра; схему кадра — до разбора следующего: поля ровно схемы, значения своего вида, коды из
закрытых списков, полей сверх схемы и ссылок на другие адреса нет. Нарушение — `ProtocolError`
с причиной словами, обрыв окончателен. Сообщений на отрисовку — не больше предела.

Вход: worker первым кадром шлёт версию протокола и вызов — 32 случайных байта; служба отвечает
HMAC-SHA256 вызова на ключе поколения (`prove`), самого ключа в кадрах нет. Отказ службы — код из
закрытого списка, слова к нему даёт worker.

Модуль едет в образ службы: при импорте — только стандартная библиотека; настройки worker —
лениво, в `limits()`. Служба берёт те же ключи пределов из своего окружения (`render/config.py`).
Схема полей каждого сообщения — `render/messages.py`; её имена модуль отдаёт наружу.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import struct
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from typing import Final, NoReturn

from ai_geo_audit.render.messages import (
    CHALLENGE_BYTES,
    OFF_SCHEMA,
    VERSION,
    End,
    Hello,
    Mark,
    Message,
    Outcome,
    Proof,
    ProtocolError,
    Reason,
    Refusal,
    RefusalCode,
    Render,
    Result,
    Session,
    VersionError,
    View,
    off_schema,
)

__all__ = [
    "CHALLENGE_BYTES",
    "CUT_SHORT",
    "FIRST_TOO_LONG",
    "FRAME_TOO_LONG",
    "HEADER",
    "MIN_FIRST",
    "MIN_MESSAGES",
    "NO_PROOF",
    "OFF_SCHEMA",
    "TOO_MANY",
    "VERSION",
    "Decoder",
    "End",
    "Hello",
    "Limits",
    "Mark",
    "Message",
    "Outcome",
    "Proof",
    "ProtocolError",
    "Reason",
    "Refusal",
    "RefusalCode",
    "Render",
    "Result",
    "Session",
    "Side",
    "VersionError",
    "View",
    "encode",
    "limits",
    "prove",
]

#: Заголовок кадра — длина тела: 4 байта, порядок сетевой. Пределы — на тело.
HEADER: Final = struct.Struct(">I")
#: Малый предел первого кадра — не меньше: «вход», ответ на вызов и отказ умещаются с запасом.
MIN_FIRST: Final = 128
#: Сообщений на отрисовку — не меньше: у службы «сессия» и «отрисуй», у worker — итог.
MIN_MESSAGES: Final = 2

#: Начала причин обрыва — разные слова, ни одно не начало другого: начало называет порчу.
#: Обрыв по схеме — `OFF_SCHEMA` из `messages`.
FIRST_TOO_LONG: Final = "первый кадр длиннее малого предела"
FRAME_TOO_LONG: Final = "кадр длиннее предела"
NO_PROOF: Final = "ответа на вызов нет"
TOO_MANY: Final = "сообщений на отрисовку больше предела"
CUT_SHORT: Final = "поток кончился посреди кадра"
_REPEATED: Final = "поле объекта JSON повторяется"


class Side(Enum):
    """Сторона разбора: служба разбирает кадры worker, worker — кадры службы."""

    SERVICE = "service"
    WORKER = "worker"


_Parse = Callable[[Mapping[str, object]], Message]
#: Сообщения, которые разбирает сторона: служба — кадры worker, worker — кадры службы.
_PARSERS: Final[Mapping[Side, Mapping[str, _Parse]]] = {
    Side.SERVICE: {
        "hello": Hello.parse,
        "session": Session.parse,
        "render": Render.parse,
        "end": End.parse,
    },
    Side.WORKER: {"proof": Proof.parse, "refusal": Refusal.parse, "result": Result.parse},
}
#: Первое сообщение стороны: у службы — «вход», у worker — ответ на вызов или отказ.
_FIRST: Final[Mapping[Side, frozenset[str]]] = {
    Side.SERVICE: frozenset({"hello"}),
    Side.WORKER: frozenset({"proof", "refusal"}),
}
#: Сообщения входа — только первым кадром и вне счёта сообщений на отрисовку.
_ONLY_FIRST: Final = frozenset({"hello", "proof"})


@dataclass(frozen=True, slots=True)
class Limits:
    """Пределы протокола: тело первого кадра, тело прочих кадров, сообщений на отрисовку."""

    first: int
    frame: int
    messages: int

    def __post_init__(self) -> None:
        if not MIN_FIRST <= self.first <= self.frame:
            raise ValueError(
                f"предел первого кадра — от {MIN_FIRST} байт и не больше предела кадра, "
                f"а не {self.first} при {self.frame}"
            )
        if self.messages < MIN_MESSAGES:
            raise ValueError(f"сообщений на отрисовку — от {MIN_MESSAGES}, а не {self.messages}")


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError(_REPEATED)
    return fields


def _constant(_name: str) -> NoReturn:
    """NaN и бесконечность — не числа JSON: тело кадра — не JSON."""
    raise ValueError


def _object(body: bytes) -> dict[str, object]:
    """Тело кадра — объект JSON в UTF-8: без повторов полей, NaN и бесконечностей."""
    try:
        text = body.decode("utf-8")
        value = json.loads(text, object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, RecursionError):
        raise off_schema("не JSON в UTF-8") from None
    if not isinstance(value, dict):
        raise off_schema("не объект JSON")
    return value


class Decoder:
    """Разборщик кадров своей стороны: байты — `feed`, сообщения — `take`, конец потока — `eof`.

    Длина кадра судится по заголовку, до тела; схема — до следующего кадра. Обрыв — `ProtocolError`
    со словами; он окончателен: следующий `take` и `eof` — та же причина."""

    def __init__(self, side: Side, limits: Limits) -> None:
        self._side = side
        self._limits = limits
        self._buffer = bytearray()
        self._frames = 0
        self._opened = False
        self._count = 0
        self._head: Result | None = None
        self._blobs: list[bytes] = []
        self._error: ProtocolError | None = None

    def feed(self, data: bytes) -> None:
        """Байты потока по порядку; после обрыва не копятся."""
        if self._error is None:
            self._buffer += data

    def take(self) -> Message | None:
        """Следующее целое сообщение; целого ещё нет — `None`."""
        if self._error is not None:
            raise self._error
        try:
            return self._next()
        except ProtocolError as error:
            self._broken(error)
            raise

    def eof(self) -> None:
        """Поток кончился: у worker без ответа на вызов — обрыв; кадр не дочитан — обрыв."""
        if self._error is not None:
            raise self._error
        if not self._opened and self._side is Side.WORKER:
            self._broken(ProtocolError(f"{NO_PROOF}: служба закрыла соединение"))
        elif self._buffer or self._head is not None:
            self._broken(ProtocolError(f"{CUT_SHORT}: кадр не дочитан"))
        if self._error is not None:
            raise self._error

    def _broken(self, error: ProtocolError) -> None:
        self._error = error
        self._buffer.clear()
        self._blobs.clear()

    def _next(self) -> Message | None:
        while (body := self._frame()) is not None:
            message = self._message(body)
            if message is not None:
                return self._counted(message)
        return None

    def _frame(self) -> bytes | None:
        """Тело следующего кадра; заголовок длиннее предела — обрыв, не дожидаясь тела."""
        if len(self._buffer) < HEADER.size:
            return None
        (size,) = HEADER.unpack_from(self._buffer)
        self._judge(size)
        end = HEADER.size + size
        if len(self._buffer) < end:
            return None
        body = bytes(self._buffer[HEADER.size : end])
        del self._buffer[:end]
        self._frames += 1
        return body

    def _judge(self, size: int) -> None:
        if self._frames == 0 and size > self._limits.first:
            raise ProtocolError(f"{FIRST_TOO_LONG}: {size} байт при пределе {self._limits.first}")
        if size > self._limits.frame:
            raise ProtocolError(f"{FRAME_TOO_LONG}: {size} байт при пределе {self._limits.frame}")

    def _message(self, body: bytes) -> Message | None:
        """Сообщение из кадра; заголовок итога ждёт кадров DOM и снимка — `None`."""
        if self._head is not None:
            return self._blob(body)
        fields = _object(body)
        kind = fields.get("type")
        if not isinstance(kind, str):
            raise off_schema("нет строки «type»")
        self._check_order(kind)
        parse = _PARSERS[self._side].get(kind)
        if parse is None:
            raise off_schema("сообщение не той стороны или неизвестное")
        message = parse(fields)
        self._opened = True
        if isinstance(message, Refusal):
            raise message.broken()
        if isinstance(message, Result):
            self._head = message
            return None
        return message

    def _check_order(self, kind: str) -> None:
        if not self._opened and kind not in _FIRST[self._side]:
            if self._side is Side.WORKER:
                raise ProtocolError(f"{NO_PROOF}: первым пришёл не ответ на вызов")
            raise off_schema("первым кадром ждали «вход»")
        if self._opened and kind in _ONLY_FIRST:
            raise off_schema("вход — только первым кадром")

    def _blob(self, body: bytes) -> Message | None:
        self._blobs.append(body)
        if self._head is None or len(self._blobs) < 2:
            return None
        dom, screen = self._blobs
        head, self._head, self._blobs = self._head, None, []
        return replace(head, dom=dom, screen=screen)

    def _counted(self, message: Message) -> Message:
        """Счёт сообщений на отрисовку: окно кончается «отрисуй» у службы и итогом у worker."""
        if isinstance(message, Hello | Proof):
            return message
        self._count += 1
        if self._count > self._limits.messages:
            raise ProtocolError(f"{TOO_MANY}: предел {self._limits.messages}")
        if isinstance(message, Render | Result):
            self._count = 0
        return message


def _framed(body: bytes) -> bytes:
    return HEADER.pack(len(body)) + body


def encode(message: Message) -> bytes:
    """Кадры сообщения: JSON; у итога за ним — кадр DOM и кадр снимка."""
    text = json.dumps(message.wire(), ensure_ascii=False, separators=(",", ":"))
    data = _framed(text.encode("utf-8"))
    if isinstance(message, Result):
        return data + _framed(message.dom) + _framed(message.screen)
    return data


def prove(key: bytes, challenge: bytes) -> Proof:
    """Ответ на вызов: HMAC-SHA256 вызова на ключе поколения; ключа в ответе нет."""
    return Proof(mac=hmac.new(key, challenge, hashlib.sha256).digest())


def limits() -> Limits:
    """Пределы протокола у worker — ключи настроек в момент вызова; незаданный — `NotSetError` с
    именем ключа. Конфиг — лениво: в образе службы его нет."""
    from ai_geo_audit import config

    first, frame, messages = config.protocol_limits(config.render)
    return Limits(first=first, frame=frame, messages=messages)
