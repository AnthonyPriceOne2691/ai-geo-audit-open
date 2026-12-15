"""Сообщения узкого протокола службы браузера (Ч4.7а, К3): коды, ошибки и схема полей.

Каждое сообщение — свой класс: `wire()` даёт поля JSON, `parse()` судит поля ровно схемы — значения
своего вида, коды из закрытых списков, без полей сверх схемы. Кадры и разбор потока — `protocol`,
он же отдаёт эти имена наружу. Модуль едет в образ службы: только стандартная библиотека.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

#: Версия протокола: «вход» другой версии — обрыв с обеими версиями.
VERSION: Final = 1
#: Вызов «входа» — случайных байт.
CHALLENGE_BYTES: Final = 32
#: Ответ на вызов — HMAC-SHA256, байт.
MAC_BYTES: Final = hashlib.sha256().digest_size
#: Адрес документа — знаков не больше; сторона окна вида — CSS px не больше.
MAX_URL: Final = 16_384
MAX_SIDE: Final = 16_384
#: Версия и номер аудита — целые не больше.
_MAX_VERSION: Final = 2**31 - 1
_MAX_ID: Final = 2**63 - 1
#: Начало причины обрыва по схеме; слова worker к отказам службы.
OFF_SCHEMA: Final = "кадр не по схеме"
SPENT_WORDS: Final = "служба уже отработала сессию"
_VERSIONS: Final = "версии протокола у worker и службы разные: {} и {}"
_HEX: Final = re.compile(r"[0-9a-f]+")


class RefusalCode(StrEnum):
    """Отказ службы: сессия этой службы уже была; версии протокола разные."""

    SPENT = "spent"
    VERSION = "version"


class Outcome(StrEnum):
    """Исход отрисовки у службы: «отрисована», «срок», «сбой отрисовки»."""

    RENDERED = "rendered"
    TIMEOUT = "timeout"
    FAILED = "failed"


class Reason(StrEnum):
    """Причина исхода: ошибка браузера; снимок больше предела кадра."""

    BROWSER = "browser"
    SCREEN = "screen"


class Mark(StrEnum):
    """Отметка итога: DOM обрезан по пределу кадра."""

    DOM_CUT = "dom_cut"


class ProtocolError(Exception):
    """Обрыв сессии: причина словами, без чужих данных; разборщик после него окончателен."""


class VersionError(ProtocolError):
    """Версии протокола у worker и службы разные: служба отвечает отказом со своей версией."""


def off_schema(why: str) -> ProtocolError:
    """Обрыв по схеме: начало причины — `OFF_SCHEMA`, дальше — что не так."""
    return ProtocolError(f"{OFF_SCHEMA}: {why}")


def _exact(fields: Mapping[str, object], kind: str, *names: str) -> None:
    """Поля сообщения — ровно схемы: ни лишнего, ни недостающего."""
    if set(fields) != {"type", *names}:
        raise off_schema(f"поля сообщения «{kind}» не те")


def _whole(value: object, low: int, high: int, name: str) -> int:
    """Целое JSON от `low` до `high`; логическое — не целое."""
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise off_schema(f"«{name}» — не целое от {low} до {high}")
    return value


def _hex(value: object, size: int, name: str) -> bytes:
    """Ровно `size` байт строкой hex в нижнем регистре."""
    if not isinstance(value, str) or len(value) != size * 2 or not _HEX.fullmatch(value):
        raise off_schema(f"«{name}» — не {size} байт hex")
    return bytes.fromhex(value)


def _member[E: StrEnum](kind: type[E], value: object, name: str) -> E:
    """Код из закрытого списка `kind`."""
    if isinstance(value, str):
        try:
            return kind(value)
        except ValueError:
            pass
    raise off_schema(f"«{name}» — не из закрытого списка")


def _url(value: object) -> str:
    """Адрес документа: строка `http://` или `https://` без пробелов и управляющих знаков."""
    if not isinstance(value, str) or not 0 < len(value) <= MAX_URL:
        raise off_schema("«url» — не строка адреса")
    if not value.isprintable() or " " in value or not value.startswith(("http://", "https://")):
        raise off_schema("«url» — не адрес http или https")
    return value


@dataclass(frozen=True, slots=True)
class Hello:
    """«Вход» worker: версия протокола и вызов."""

    version: int
    challenge: bytes

    def wire(self) -> dict[str, object]:
        return {"type": "hello", "version": self.version, "challenge": self.challenge.hex()}

    @staticmethod
    def parse(fields: Mapping[str, object]) -> Hello:
        """Версия судится раньше вызова: другая — обрыв с обеими версиями."""
        _exact(fields, "hello", "version", "challenge")
        version = _whole(fields["version"], 0, _MAX_VERSION, "version")
        if version != VERSION:
            raise VersionError(_VERSIONS.format(version, VERSION))
        return Hello(
            version=version, challenge=_hex(fields["challenge"], CHALLENGE_BYTES, "challenge")
        )


@dataclass(frozen=True, slots=True)
class Session:
    """«Сессия»: номер аудита — для журнала службы."""

    audit_id: int

    def wire(self) -> dict[str, object]:
        return {"type": "session", "audit_id": self.audit_id}

    @staticmethod
    def parse(fields: Mapping[str, object]) -> Session:
        _exact(fields, "session", "audit_id")
        return Session(audit_id=_whole(fields["audit_id"], 1, _MAX_ID, "audit_id"))


@dataclass(frozen=True, slots=True)
class View:
    """Вид отрисовки: окно в CSS px."""

    width: int
    height: int

    def wire(self) -> dict[str, object]:
        return {"width": self.width, "height": self.height}

    @staticmethod
    def parse(value: object) -> View:
        if not isinstance(value, dict) or set(value) != {"width", "height"}:
            raise off_schema("«view» — не окно вида")
        width = _whole(value["width"], 1, MAX_SIDE, "view.width")
        return View(width=width, height=_whole(value["height"], 1, MAX_SIDE, "view.height"))


@dataclass(frozen=True, slots=True)
class Render:
    """«Отрисуй»: адрес документа, разметка документа (её служба отдаёт браузеру) и вид."""

    url: str
    markup: str | None
    view: View

    def wire(self) -> dict[str, object]:
        view = self.view.wire()
        return {"type": "render", "url": self.url, "markup": self.markup, "view": view}

    @staticmethod
    def parse(fields: Mapping[str, object]) -> Render:
        _exact(fields, "render", "url", "markup", "view")
        markup = fields["markup"]
        if markup is not None and not isinstance(markup, str):
            raise off_schema("«markup» — не строка")
        return Render(url=_url(fields["url"]), markup=markup, view=View.parse(fields["view"]))


@dataclass(frozen=True, slots=True)
class End:
    """«Конец сессии»."""

    def wire(self) -> dict[str, object]:
        return {"type": "end"}

    @staticmethod
    def parse(fields: Mapping[str, object]) -> End:
        _exact(fields, "end")
        return End()


@dataclass(frozen=True, slots=True)
class Proof:
    """Ответ службы на вызов: HMAC-SHA256 вызова на ключе поколения."""

    mac: bytes

    def wire(self) -> dict[str, object]:
        return {"type": "proof", "mac": self.mac.hex()}

    @staticmethod
    def parse(fields: Mapping[str, object]) -> Proof:
        _exact(fields, "proof", "mac")
        return Proof(mac=_hex(fields["mac"], MAC_BYTES, "mac"))


@dataclass(frozen=True, slots=True)
class Refusal:
    """Отказ службы: код; при разных версиях — версия службы."""

    code: RefusalCode
    version: int | None = None

    def wire(self) -> dict[str, object]:
        return {"type": "refusal", "code": self.code.value, "version": self.version}

    @staticmethod
    def parse(fields: Mapping[str, object]) -> Refusal:
        _exact(fields, "refusal", "code", "version")
        code, version = _member(RefusalCode, fields["code"], "code"), fields["version"]
        if code is RefusalCode.VERSION:
            return Refusal(code=code, version=_whole(version, 0, _MAX_VERSION, "version"))
        if version is not None:
            raise off_schema("«version» — только у отказа по версии")
        return Refusal(code=code)

    def broken(self) -> ProtocolError:
        """Обрыв у worker — его словами: версия worker первой."""
        if self.code is RefusalCode.SPENT:
            return ProtocolError(SPENT_WORDS)
        return VersionError(_VERSIONS.format(VERSION, self.version))


@dataclass(frozen=True, slots=True)
class Result:
    """Итог отрисовки: исход, причина и отметки — коды; DOM и снимок — своими кадрами."""

    outcome: Outcome
    reason: Reason | None
    marks: tuple[Mark, ...]
    dom: bytes
    screen: bytes

    def wire(self) -> dict[str, object]:
        reason = None if self.reason is None else self.reason.value
        marks = [mark.value for mark in self.marks]
        return {"type": "result", "outcome": self.outcome.value, "reason": reason, "marks": marks}

    @staticmethod
    def parse(fields: Mapping[str, object]) -> Result:
        """Заголовок итога: байты DOM и снимка — следующими кадрами."""
        _exact(fields, "result", "outcome", "reason", "marks")
        outcome = _member(Outcome, fields["outcome"], "outcome")
        raw_reason, raw_marks = fields["reason"], fields["marks"]
        reason = None if raw_reason is None else _member(Reason, raw_reason, "reason")
        if not isinstance(raw_marks, list):
            raise off_schema("«marks» — не список")
        marks = tuple(_member(Mark, mark, "marks") for mark in raw_marks)
        if len(set(marks)) != len(marks):
            raise off_schema("«marks» повторяются")
        return Result(outcome=outcome, reason=reason, marks=marks, dom=b"", screen=b"")


Message = Hello | Session | Render | End | Proof | Refusal | Result
