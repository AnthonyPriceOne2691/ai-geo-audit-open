"""Записи обхода байтами JSON — для базы (Ч4.5): запись чтения robots.txt, запись чтения карт и
снимок очереди, и обратно значением.

Байты, а не JSONB: строка `Sitemap` и текст robots.txt — как дал сайт, а знака NUL jsonb не
хранит. Байты пишутся кусками сразу в буфер: текста JSON целиком в памяти нет, запись карт бывает
в мегабайты. Прочитать нечем — чужой формат после выката, битые байты — `None`: robots.txt и карты
обход читает заново, очередь строит заново (К11); отказа нет, содержимого в журнале нет.
"""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from dataclasses import fields, is_dataclass
from typing import Any, Final

from ai_geo_audit.crawl import robots
from ai_geo_audit.crawl.frontier import Allows, Frontier, Own
from ai_geo_audit.crawl.robots_read import Outcome as RobotsOutcome
from ai_geo_audit.crawl.robots_read import RobotsRecord
from ai_geo_audit.crawl.sitemap_parse import Kind
from ai_geo_audit.crawl.sitemap_read import FileRecord, Outcome, Page, SitemapRecord, Source

#: Версия снимка очереди: сменился состав `FrontierState` или смысл поля — номер следующий.
SNAPSHOT_VERSION: Final = 1
#: Чем кончается чтение чужих или битых байтов; `JSONDecodeError` и `UnicodeDecodeError` —
#: `ValueError`, `KeyError` и `IndexError` — `LookupError`.
_BROKEN: Final = (ValueError, TypeError, LookupError, AttributeError)


def robots_bytes(record: RobotsRecord) -> bytes:
    """Запись чтения robots.txt: вместо групп и ответа — текст, из него они и строятся."""
    read = record.robots
    return _packed(
        {
            "outcome": record.outcome,
            "reason": record.reason,
            "ignore_robots": record.ignore_robots,
            "status": record.status,
            "final_url": record.final_url,
            "cause": record.cause,
            "file": None
            if read is None
            else {
                "text": read.text,
                "crawler": read.crawler,
                "ceiling": read.ceiling,
                "truncated": read.truncated,
            },
        }
    )


def robots_from(data: bytes) -> RobotsRecord | None:
    """Запись чтения robots.txt из байтов — равная записанной; не прочитать — `None`."""
    return _loaded(data, _robots)


def sitemap_bytes(record: SitemapRecord) -> bytes:
    """Запись чтения карт как есть."""
    return _packed(record)


def sitemap_from(data: bytes) -> SitemapRecord | None:
    """Запись чтения карт из байтов — равная записанной; не прочитать — `None`."""
    return _loaded(data, _sitemap)


def text_of(data: bytes) -> str | None:
    """Текст снимка `FrontierState.json_bytes()`; битые байты — `None`."""
    try:
        return data.decode("ascii")
    except UnicodeDecodeError:
        return None


def queue_from(
    data: str, version: int, start: str, limit: int, own: Own, allows: Allows
) -> Frontier | None:
    """Очередь из текста снимка. Чужая версия, битый текст, снимок другого начала или лимита —
    `None`: очередь строится заново."""
    if version != SNAPSHOT_VERSION:
        return None
    queue = _loaded(data, lambda saved: Frontier.restore(saved, own, allows))
    return queue if queue is not None and (queue.start, queue.limit) == (start, limit) else None


def _loaded[T](data: bytes | str, build: Callable[[Any], T]) -> T | None:
    """Значение из JSON; чужой формат — `None`, без содержимого в журнале."""
    try:
        return build(json.loads(data))
    except _BROKEN:
        return None


def _packed(value: object) -> bytes:
    """JSON кусками в буфер; запись-значение — словарём своих полей без копии."""
    buffer = io.BytesIO()
    for chunk in json.JSONEncoder(default=_fields).iterencode(value):
        buffer.write(chunk.encode())
    return buffer.getvalue()


def _fields(value: object) -> dict[str, object]:
    if not is_dataclass(value):
        raise TypeError(f"в записи обхода — {type(value).__name__}")
    return {item.name: getattr(value, item.name) for item in fields(value)}


def _robots(saved: Any) -> RobotsRecord:
    file = saved["file"]
    read = None if file is None else robots.parse_text(**file)
    return RobotsRecord(
        RobotsOutcome(saved["outcome"]),
        saved["reason"],
        ignore_robots=saved["ignore_robots"],
        status=saved["status"],
        final_url=saved["final_url"],
        robots=read,
        answer=None if read is None else read.for_crawler(),
        cause=saved["cause"],
    )


def _sitemap(saved: Any) -> SitemapRecord:
    return SitemapRecord(
        lines=tuple(saved["lines"]),
        files=tuple(_file(file) for file in saved["files"]),
        pages=tuple(Page(**page) for page in saved["pages"]),
        dropped=dict(saved["dropped"]),
        end=saved["end"],
        interrupted=saved["interrupted"],
    )


def _file(saved: dict[str, Any]) -> FileRecord:
    kind = saved["kind"]
    return FileRecord(
        **saved
        | {
            "source": Source(saved["source"]),
            "outcome": Outcome(saved["outcome"]),
            "kind": None if kind is None else Kind(kind),
            "signs": tuple(saved["signs"]),
        }
    )
