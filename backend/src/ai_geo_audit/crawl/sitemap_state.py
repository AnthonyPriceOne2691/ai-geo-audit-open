"""Продолжение чтения карт по зафиксированным результатам отдельных файлов.

Каждая запись добавляет только новые страницы и исходы файлов. Очередь и остатки
берутся из последней записи. Монотонные часы разных процессов не сравниваются.
Строки чужих файлов кодируются в JSON-текст, чтобы NUL не нарушал ограничения JSONB.
"""

from __future__ import annotations

import asyncio
import json
import math
from collections import Counter, deque
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict, fields

from ai_geo_audit import config
from ai_geo_audit.crawl.sitemap_bounds import PAGES_MIB, web_url
from ai_geo_audit.crawl.sitemap_parse import Kind
from ai_geo_audit.crawl.sitemap_record import FileRecord, Outcome, Page, Source, page_cost

Checkpoint = Callable[[int, dict[str, object]], Awaitable[None]]
History = Sequence[dict[str, object]]


class InvalidSitemapStateError(ValueError):
    """Неполная запись не разрешает начать чтение заново."""


def _number(value: object) -> int:
    if type(value) is not int or value < 0:
        raise InvalidSitemapStateError
    return value


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise InvalidSitemapStateError
    return value


def _flag(value: object) -> bool:
    if type(value) is not bool:
        raise InvalidSitemapStateError
    return value


def _optional_text(value: object) -> str | None:
    return None if value is None else _text(value)


def _array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise InvalidSitemapStateError
    return value


def _items(value: object) -> list[object]:
    decoded: object = json.loads(_text(value))
    return _array(decoded)


def _file(raw: object) -> FileRecord:
    if not isinstance(raw, dict) or raw.keys() != {field.name for field in fields(FileRecord)}:
        raise InvalidSitemapStateError
    data: dict[str, object] = raw
    status = data["status"]
    kind = data["kind"]
    signs = tuple(_text(sign) for sign in _array(data["signs"]))
    return FileRecord(
        url=_text(data["url"]),
        source=Source(_text(data["source"])),
        outcome=Outcome(_text(data["outcome"])),
        reason=_text(data["reason"]),
        status=None if status is None else _number(status),
        final_url=_optional_text(data["final_url"]),
        kind=None if kind is None else Kind(_text(kind)),
        entries=_number(data["entries"]),
        with_lastmod=_number(data["with_lastmod"]),
        signs=signs,
        truncated=_flag(data["truncated"]),
        cause=_optional_text(data["cause"]),
    )


def _page(raw: object) -> Page:
    values = _array(raw)
    if len(values) != 3:
        raise InvalidSitemapStateError
    url, path, lastmod = values
    return Page(_text(url), _text(path), _optional_text(lastmod))


def _address(value: object) -> str:
    url = _text(value)
    if web_url(url) != url:
        raise InvalidSitemapStateError
    return url


def _queued(raw: object) -> FileRecord | tuple[str, Source]:
    if isinstance(raw, dict):
        return _file(raw)
    values = _array(raw)
    if len(values) != 2:
        raise InvalidSitemapStateError
    url, source = values
    return _address(url), Source(_text(source))


def _stored_file(file: FileRecord) -> dict[str, object]:
    data: dict[str, object] = asdict(file)
    # Исключение транспорта может содержать заголовки и другие посторонние данные.
    if file.status is None and file.outcome is Outcome.NOT_READ and file.cause is None:
        data["reason"] = "не прочитан"
    return data


class ReadingState:
    """Состояние очереди и накопленных результатов без клиента и открытой сессии БД."""

    def __init__(self, seconds: float, max_files: int) -> None:
        self.seconds = seconds
        self.max_files = max_files
        self.max_urls = config.crawl.sitemap_max_urls
        self.deadline = asyncio.get_running_loop().time() + seconds
        self.queue: deque[FileRecord | tuple[str, Source]] = deque()
        self.seen: set[str] = set()
        self._restored_requests: set[str] = set()
        self.files: list[FileRecord] = []
        self.pages: list[Page] = []
        self.paths: set[str] = set()
        self.held = 0
        self.dropped: Counter[str] = Counter()
        self.requests = 0
        self.enqueued = 0
        self.over = False
        self.found = False
        self.end = ""
        self.interrupted = False
        self.guesses = 0
        self.checkpoint: Checkpoint | None = None
        self._saved_files = 0
        self._saved_pages = 0

    def _left(self) -> float:
        return self.deadline - asyncio.get_running_loop().time()

    async def persist(self) -> None:
        """Зафиксировать ответ до проверки остановки перед следующим запросом."""
        if self.checkpoint is None:
            return
        files = [_stored_file(file) for file in self.files[self._saved_files :]]
        pages = [[p.url, p.path, p.lastmod] for p in self.pages[self._saved_pages :]]
        queue = [asdict(item) if isinstance(item, FileRecord) else item for item in self.queue]
        result: dict[str, object] = {
            "version": 1,
            "requests": self.requests,
            "files": json.dumps(files),
            "pages": json.dumps(pages),
            "queue": json.dumps(queue),
            "seen": json.dumps(sorted(self.seen)),
            "dropped": dict(self.dropped),
            "guesses": self.guesses,
            "over": self.over,
            "end": self.end,
            "files_left": self.max_files - self.requests,
            "urls_left": self.max_urls - len(self.pages),
            "seconds_left": max(0.0, self._left()),
            "seconds": self.seconds,
        }
        await self.checkpoint(self.requests, result)
        self._saved_files = len(self.files)
        self._saved_pages = len(self.pages)

    def restore(self, history: History) -> None:
        """Восстановить непрерывную последовательность, включая пустые и неудачные ответы."""
        if not history:
            return
        try:
            for number, result in enumerate(history, 1):
                self._append(number, result)
            self._resume(history[-1])
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise InvalidSitemapStateError from error
        self._saved_files = len(self.files)
        self._saved_pages = len(self.pages)

    def _append(self, number: int, result: dict[str, object]) -> None:
        if _number(result["version"]) != 1 or _number(result["requests"]) != number:
            raise InvalidSitemapStateError
        batch = [_file(raw) for raw in _items(result["files"])]
        if not batch:
            raise InvalidSitemapStateError
        # Последний файл каждой фиксации соответствует единственному новому запросу.
        requested = _address(batch[-1].url)
        if requested in self._restored_requests:
            raise InvalidSitemapStateError
        self._restored_requests.add(requested)
        self.files.extend(batch)
        for raw in _items(result["pages"]):
            page = _page(raw)
            if not page.path.startswith("/") or page.path in self.paths:
                raise InvalidSitemapStateError
            self.held += page_cost(page)
            if self.held > PAGES_MIB * 1024 * 1024:
                raise InvalidSitemapStateError
            self.paths.add(page.path)
            self.pages.append(page)
        self.requests = number

    def _restore_queue(self, result: dict[str, object]) -> None:
        self.queue.extend(_queued(item) for item in _items(result["queue"]))
        seen = _items(result["seen"])
        self.seen = {_address(url) for url in seen}
        pending = [item[0] for item in self.queue if isinstance(item, tuple)]
        self.enqueued = len(self.seen)
        if (
            self.enqueued != len(seen)
            or len(set(pending)) != len(pending)
            or self.seen != self._restored_requests.union(pending)
            or self.enqueued != self.requests + len(pending)
        ):
            raise InvalidSitemapStateError

    def _resume(self, result: dict[str, object]) -> None:
        self._restore_queue(result)
        dropped = result["dropped"]
        if not isinstance(dropped, dict):
            raise InvalidSitemapStateError
        self.dropped = Counter({_text(key): _number(value) for key, value in dropped.items()})
        self.guesses = _number(result["guesses"])
        self.over = _flag(result["over"])
        self.end = _text(result["end"])
        self.found = any(file.outcome is Outcome.READ for file in self.files)
        self.max_files = min(self.max_files, self.requests + _number(result["files_left"]))
        self.max_urls = min(self.max_urls, len(self.pages) + _number(result["urls_left"]))
        left = result["seconds_left"]
        total = result["seconds"]
        if (
            type(left) not in (int, float)
            or type(total) not in (int, float)
            or not isinstance(left, int | float)
            or not isinstance(total, int | float)
            or not math.isfinite(total)
            or not 0 <= left <= total
        ):
            raise InvalidSitemapStateError
        self.seconds = min(self.seconds, total)
        self.deadline = min(self.deadline, asyncio.get_running_loop().time() + left)
