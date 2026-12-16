"""Стоп-лист (Ч5.6а): разбор списка и поиск записей в тексте.

Записи трёх видов: основа — подстрока; слово с границей — `\\b` с краю, знак рядом не буква и не
цифра; домен — точка в начале, за ним конец имени хоста. Запись и текст приводятся к NFKC и
casefold, знаки формата из текста убираются. Из строки списка они убираются до разбора: с меткой
порядка байтов или нулевой шириной впереди домен прочёлся бы подстрокой, без вида `xn--`. Поиск —
`str.find`, без регулярных выражений из записей. Текст записи не печатается нигде: ни в отказе, ни в
`repr`.

Текст судится и как его прочтёт человек в адресе: процентная форма раскрывается до трёх раз — сайт
ссылается и дважды кодированным адресом, — `+` читается и как пробел. У домена при разборе берутся
оба вида — буквами и `xn--`, кодеком `idna` над самой записью: она короткая и своя. Вид `xn--` в
тексте не раскрывается: разбор длинного ввода в этом виде квадратичен.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Final
from urllib.parse import unquote

NOT_SET: Final = "стоп-лист не задан"
_EDGE: Final = "\\b"
_MARKUP: Final = frozenset("\\[](){}*+?|^$")
_UNQUOTED: Final = 3


class StopListError(ValueError):
    """Списка нет или он негоден; текста записи в сообщении нет."""


def _seen(text: str) -> str:
    """Текст без знаков формата: мягкий перенос, нулевая ширина, метка порядка байтов."""
    return "".join(char for char in text if unicodedata.category(char) != "Cf")


def normalize(text: str) -> str:
    """NFKC, casefold и без знаков формата."""
    return _seen(unicodedata.normalize("NFKC", text).casefold())


def _apart(text: str, index: int) -> bool:
    """Граница слова: край текста или знак не буква и не цифра."""
    return not 0 <= index < len(text) or not text[index].isalnum()


def _host_ends(text: str, index: int) -> bool:
    """Имя хоста кончилось: конец текста или знак не буква, не цифра, не дефис и не точка с
    буквой за ней."""
    if index == len(text):
        return True
    char = text[index]
    if char == ".":
        return index + 1 == len(text) or not text[index + 1].isalpha()
    return not char.isalnum() and char != "-"


@dataclass(frozen=True, slots=True)
class _Entry:
    body: str = field(repr=False)
    left: bool
    right: bool
    domain: bool

    def found(self, text: str) -> bool:
        start = text.find(self.body)
        while start >= 0:
            end = start + len(self.body)
            if self.domain:
                if _host_ends(text, end):
                    return True
            elif (not self.left or _apart(text, start - 1)) and (
                not self.right or _apart(text, end)
            ):
                return True
            start = text.find(self.body, start + 1)
        return False


@dataclass(frozen=True, slots=True)
class StopList:
    entries: tuple[_Entry, ...] = field(repr=False)

    def found(self, text: str) -> bool:
        """Запись в тексте как записан или в одной из форм адреса."""
        return any(self._found(form) for form in _forms(text))

    def _found(self, text: str) -> bool:
        plain = normalize(text)
        return any(entry.found(plain) for entry in self.entries)


def _forms(text: str) -> set[str]:
    """Текст и его формы в адресе: проценты раскрыты до `_UNQUOTED` раз, `+` — пробел."""
    forms: set[str] = set()
    for start in (text, text.replace("+", " ")):
        form = start
        forms.add(form)
        for _ in range(_UNQUOTED):
            form = unquote(form)
            forms.add(form)
    return forms


def parse(text: str) -> StopList:
    """Список из текста: пустые строки и `#` в начале пропускаются; пусто — отказ."""
    entries: list[_Entry] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = _seen(raw).strip()
        if line and not line.startswith("#"):
            entries.extend(_entries(line, number))
    if not entries:
        raise StopListError(NOT_SET)
    return StopList(tuple(entries))


def _entries(line: str, number: int) -> tuple[_Entry, ...]:
    """Запись строки; у домена с другим видом — и он."""
    left, right = line.startswith(_EDGE), line.endswith(_EDGE)
    body = line[2 * left : len(line) - 2 * right]
    domain = body.startswith(".")
    if body in ("", ".") or _MARKUP & set(body) or (domain and (left or right)):
        raise StopListError(f"{NOT_SET}: строка {number} — неизвестная разметка")
    plain = normalize(body)
    other = _other_form(plain) if domain else None
    forms = (plain,) if other is None else (plain, other)
    return tuple(_Entry(form, left, right, domain) for form in forms)


def _other_form(domain: str) -> str | None:
    """Домен в другом виде: буквами — `xn--`, `xn--` — буквами; нет другого вида — `None`."""
    host = domain[1:]
    try:
        if host.isascii():
            other = host.encode("ascii").decode("idna")
        else:
            other = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return None if other == host else "." + normalize(other)
