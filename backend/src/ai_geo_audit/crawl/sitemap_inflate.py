"""Распаковка тела файла карты (Ч4.3а): сжатие — по сигнатуре gzip `1f 8b`, а не по имени файла и
`Content-Type`: тело, распакованное транспортом Ч4.1а по `Content-Encoding`, приходит без неё
(проба 3); распаковка — шагами до 64 КиБ, предел — на сумму членов (проба 4: бомба 1 ГиБ нулей —
10 МиБ выдачи за 0,009 с). Вынесена из `sitemap_parse` (Ч4.1б): файл разбора — у предела длины."""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from typing import Final

from ai_geo_audit.net.body import GZIP_MAGIC, INFLATE_STEP

#: Вход распаковки — кусками (zlib копирует хвост в `unused_data`): 10 МиБ пустых членов — 0,29 с.
INPUT_WINDOW: Final = 4 * 1024
_JUNK_AFTER: Final = "после сжатых данных — не gzip: остаток не читается"
_TORN: Final = "сжатый файл (gzip) оборван"


@dataclass(frozen=True, slots=True)
class Inflated:
    """Тело после распаковки: данные (`None` — сжатие битое), «обрезан», признак."""

    data: bytes | None
    cut: bool = False
    sign: str | None = None


def inflate(body: bytes, limit: int) -> Inflated:
    """Тело без сигнатуры gzip — как есть; с ней — члены подряд, выдача — до `limit` на их сумму
    (больше — «обрезан»); поток без конца — «обрезан» и признак; после членов не gzip и не нули или
    битый член не первый — признак, целые члены остаются; битый первый член — сжатие битое."""
    if not body.startswith(GZIP_MAGIC):
        return Inflated(body)
    out, at, view = bytearray(), 0, memoryview(body)
    while body.startswith(GZIP_MAGIC, at):
        whole = len(out)
        try:
            after = _member(view, at, out, limit)
        except zlib.error as exc:
            if not at:
                return Inflated(None, sign=f"сжатый файл (gzip) не распаковывается: {exc}")
            del out[whole:]
            return Inflated(bytes(out), sign=_JUNK_AFTER)
        if len(out) > limit:
            del out[limit:]
            return Inflated(bytes(out), cut=True)
        if after is None:
            return Inflated(bytes(out), cut=True, sign=_TORN)
        at = after
    return Inflated(bytes(out), sign=_JUNK_AFTER if body[at:].strip(b"\0") else None)


def _member(body: memoryview, at: int, out: bytearray, limit: int) -> int | None:
    """Член gzip с места `at` — в `out`: вход кусками `INPUT_WINDOW`, выдача шагами — до конца
    члена, входа или байта за пределом (превышен, а не достигнут); пустая выдача на пустом входе —
    вход исчерпан (проба 15 Ч4.1а). → место за членом; член не кончился — `None`."""
    unpacker = zlib.decompressobj(zlib.MAX_WBITS | 16)
    tail = b""
    while not unpacker.eof and len(out) <= limit:
        data = tail or body[at : at + INPUT_WINDOW]
        at += 0 if tail else len(data)
        piece = unpacker.decompress(data, min(INFLATE_STEP, limit + 1 - len(out)))
        if not piece and not data:
            break
        out += piece
        tail = unpacker.unconsumed_tail
    return at - len(unpacker.unused_data) if unpacker.eof else None
