"""Поиск адресов после ошибки разбора карты (Ч4.3а): текст записи со встроенными сущностями и
числовыми ссылками, разметка, где `<loc>` — не запись (комментарий, CDATA), куски хвоста тела по
`<loc>`, корень, когда ошибка раньше него. Вынесено из `sitemap_parse` (Ч4.1б): файл разбора — у
предела длины."""

from __future__ import annotations

from collections.abc import Collection, Iterator
from typing import Final

#: Знаки пяти встроенных сущностей XML.
_BUILTIN: Final = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
#: Char XML 1.0 — знаки, которые даёт числовая ссылка; иной знак — не знак адреса.
_CHARS: Final = ((0x9, 0xA), (0xD, 0xD), (0x20, 0xD7FF), (0xE000, 0xFFFD), (0x10000, 0x10FFFF))
#: Цифры числовой ссылки: десятичной и шестнадцатеричной (`#x`, ключ `True`).
_DIGITS: Final = {False: frozenset("0123456789"), True: frozenset("0123456789abcdefABCDEF")}
#: Знаки имени XML сверх букв и цифр — на букву: так имя проверяет `isalnum`.
_NAME_MARKS: Final = str.maketrans("_-.:", "aaaa")
#: Имя тега корня после ошибки смотрится не дальше стольких байт.
_NAME_MAX: Final = 128
#: Окно корня после ошибки — от начала тела или места отказа: все куски по `<` — 68 МиБ на 11 МиБ.
_ROOT_SPAN: Final = 64 * 1024
#: Разметка за `<!`, в которой теги — не теги: начало → конец (комментарий, CDATA).
_MARKUP: Final = ((b"--", b"-->"), (b"[CDATA[", b"]]>"))


def unescape(text: str) -> str | None:
    """Пять встроенных сущностей и числовые ссылки — знаком; `&` без годного имени до `;` — знак как
    есть; иное имя — `None`. Куски `str.split` и `partition` — линейно, без счёта мест."""
    head, *tails = text.split("&")
    parts = [head]
    for tail in tails:
        name, semi, rest = tail.partition(";")
        if semi and _named(name):
            char = _BUILTIN.get(name) or _char_ref(name)
            if char is None:
                return None
            parts.append(char + rest)
        else:
            parts.append("&" + tail)
    return "".join(parts)


def _named(name: str) -> bool:
    """Годное имя ссылки по правилу Name XML: буквы, цифры, `_`, `-`, `.`, `:`, первый знак — не
    цифра, не `-` и не `.`; у числовой ссылки за `#` — те же знаки."""
    word = name.removeprefix("#")
    return word.translate(_NAME_MARKS).isalnum() and (
        word != name or (not word[0].isdigit() and word[0] not in "-.")
    )


def _char_ref(name: str) -> str | None:
    """Числовая ссылка `#38` или `#x26` — знак, если он Char XML 1.0 (`_CHARS`): суррогат, `#0` или
    `#xFFFE` в адресе — не знак; иное имя и иные цифры — `None`."""
    hexed = name.startswith("#x")
    digits = name[2:] if hexed else name[1:]
    if not name.startswith("#") or not _DIGITS[hexed].issuperset(digits):
        return None
    try:
        code = int(digits, 16 if hexed else 10)
    except ValueError:  # цифр нет или больше 4300
        return None
    return chr(code) if any(low <= code <= high for low, high in _CHARS) else None


def markup(data: bytes, at: int, stop: int, closer: bytes) -> bytes:
    """Чего ждёт конец куска `data[at:stop]`, когда начало ждёт `closer`: `-->` — в комментарии,
    `]]>` — в CDATA, пусто — вне их; разметка открывается лишь вне другой, `<!-->` не закрывает.
    `find` в границах куска, без копий: куски по `<!` пачками держали 3,6 длины тела (решение
    ведущей 2026-12-08), срез куска — длину тела (Ч4.1б). За концом куска — `<loc>` следующего
    или конец тела: начало разметки через границу не тянется."""
    while True:
        if closer:
            end = data.find(closer, at, stop)
            if end < 0:
                return closer
            at, closer = end + len(closer), b""
        else:
            at = data.find(b"<!", at, stop)
            if at < 0:
                return b""
            at += 2
            for opening, ending in _MARKUP:
                if data.startswith(opening, at):
                    at, closer = at + len(opening), ending
                    break


def pieces(data: bytes, start: int, sep: bytes) -> Iterator[tuple[int, int]]:
    """Куски хвоста `data[start:]` по `sep` — границами, без копий: от `start` до первого `sep`,
    дальше — от конца `sep` до следующего или до конца тела (Ч4.1б: срез хвоста и куски пачками
    держали длину тела сверх него)."""
    at = start
    while (found := data.find(sep, at)) >= 0:
        yield at, found
        at = found + len(sep)
    yield at, len(data)


def root(
    data: bytes, at: int, names: Collection[bytes], *, first: bool
) -> tuple[bytes, bytes] | None:
    """Корень, когда ошибка раньше него, — в окне `_ROOT_SPAN` с места `at`: тег-элемент вне
    комментария и CDATA (не `<?…`, не `<!…`) с именем без приставки из `names` → имя и приставка;
    `first` — решает первый."""
    closer = b""
    for chunk in data[at : at + _ROOT_SPAN].split(b"<")[1:]:
        if not closer and not chunk.startswith((b"?", b"!")):
            name = chunk[:_NAME_MAX].partition(b">")[0].partition(b"/")[0].split(maxsplit=1)
            prefix, _, local = (name or [b""])[0].rpartition(b":")
            if local in names:
                return local, prefix
            if first:
                return None
        tag = b"<" + chunk
        closer = markup(tag, 0, len(tag), closer)
    return None
