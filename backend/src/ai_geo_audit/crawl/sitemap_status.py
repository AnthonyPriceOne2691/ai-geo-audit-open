"""Код полноты чтения карты сайта для сохранения в результате обхода."""

from __future__ import annotations

from typing import Final

from ai_geo_audit.crawl.sitemap_parse import TOO_MANY, Drop
from ai_geo_audit.crawl.sitemap_record import (
    DTD_REFUSALS,
    FileRecord,
    Outcome,
    SitemapRecord,
    Source,
)

_LIMITS: Final = {"файлов": "files", "адресов": "urls", "дольше": "time"}
_BROKEN_SIGNS: Final = ("XML не разобран", "сжатый файл", "после сжатых", *DTD_REFUSALS)
_TORN_GZIP: Final = "сжатый файл (gzip) оборван"


def _limit_status(end: str) -> str:
    """Причина остановки всего чтения, включая предел перед следующим запросом."""
    for word, code in _LIMITS.items():
        if end.startswith(f"не дочитан: {word} "):
            return code
    return "size"


def _body_status(file: FileRecord) -> str | None:
    """Обрезанное тело проверяем раньше остальных признаков разбора."""
    if file.truncated:
        # У оборванного gzip тоже выставлен флаг неполного тела.
        return "broken" if _TORN_GZIP in file.signs else "size"
    if any(sign.startswith(TOO_MANY) for sign in file.signs):
        return "urls"
    if any(sign.startswith(_BROKEN_SIGNS) for sign in file.signs):
        return "broken"
    return None


def _file_status(file: FileRecord, *, found: bool) -> str | None:
    """При найденной карте пропускаем закрытый или неподходящий типичный адрес."""
    body = _body_status(file)
    if body is not None:
        return body
    if file.outcome is Outcome.NOT_READ:
        return "unavailable"
    if file.source is Source.GUESS and found:
        return None
    if file.outcome is Outcome.CLOSED:
        return "closed"
    if file.outcome is Outcome.NOT_MAP:
        return "broken"
    return None


def reading_status(record: SitemapRecord) -> str:
    """После проверки полноты и общего предела берём первую причину в порядке файлов."""
    if record.complete:
        return "complete"
    if record.end:
        return _limit_status(record.end)
    found = record.found
    for file in record.files:
        code = _file_status(file, found=found)
        if code is not None:
            return code
    # Суммарный отсев без признака файла не меняет порядок известных причин.
    return "broken" if record.dropped.get(Drop.ENTITY.value, 0) else "absent"
