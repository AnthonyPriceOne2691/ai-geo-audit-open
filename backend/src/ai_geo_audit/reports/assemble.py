"""Сборка версии файла отчёта (Ч5.6в): одни шаги у этапа «файл» и у команды пересборки.

Порядок: данные, пересчёт по строкам базы, стоп-лист из настройки и книга — в одной сессии, страницы
идут в книгу пачками; затем, уже без сессии, проверка собранного и сверка чисел. Книга и проверки
считаются в потоке исполнения, цикл событий свободен: срок задачи его прерывает. Книга живёт только
в памяти процесса. Здесь ничего не пишется: запись версии — у вызывающего, своей транзакцией.

Исход — «готов» с телом или «не выпущен» с причиной. Не выпускают файл: негодный стоп-лист, отказ
размеру, место с записью или разошедшимся числом, исключение нашего кода — «сбой сборки файла»:
класс и кадры — только в журнале. Наружу выходят сбой среды, ошибка базы, срок задачи и отказ
данным, где у проверки набора нет итога: что с ними делать, решает вызывающий.

Остановка — `Halt`: поток книги спрашивает его перед каждой пачкой страниц, а при проверке — перед
каждым куском архива: у большой книги она дольше срока, что даётся процессу на остановку. Ожидание
книги прервали — признак ставится раньше, чем закроется сессия, и сборка ждёт конца потока: пачку у
закрытой сессии он не попросит.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Final

from rq.timeouts import BaseTimeoutException
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.models import Audit
from ai_geo_audit.reports import setting
from ai_geo_audit.reports.data import ReportData
from ai_geo_audit.reports.hide import hide
from ai_geo_audit.reports.models import LANGUAGE, FileKind, Outcome, ReportFile
from ai_geo_audit.reports.name import file_day, file_name
from ai_geo_audit.reports.numbers import Recount, verify
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.recount import recount
from ai_geo_audit.reports.source import SourceRefusedError, next_version, report_data
from ai_geo_audit.reports.stoplist import NOT_SET, StopList, StopListError
from ai_geo_audit.reports.xls import TooLargeError, build

log = logging.getLogger("ai_geo_audit.reports")

BROKEN: Final = "сбой сборки файла"
NOT_OUT: Final = "файл отчёта не выпущен: аудит № %s, версия %s — %s"


class HaltedError(Exception):
    """Сборку остановили: просили процесс или прервали ожидание книги."""


@dataclass(frozen=True, slots=True)
class Halt:
    """Признак остановки: просьба процесса — `asked` — или уход того, кто ждёт книгу."""

    asked: Callable[[], bool]
    _left: threading.Event = field(default_factory=threading.Event)

    def leave(self) -> None:
        self._left.set()

    def check(self) -> None:
        if self._left.is_set() or self.asked():
            raise HaltedError


@dataclass(frozen=True, slots=True)
class Assembled:
    """Исход сборки версии: тело — «готов», причина — «не выпущен»; `detail` — причина инженеру."""

    version: int
    name: str
    body: bytes | None = field(default=None, repr=False)
    reason: str | None = None
    detail: str | None = None

    def row(self, audit_id: int) -> ReportFile:
        """Строка версии в `report_files`."""
        body = self.body
        return ReportFile(
            audit_id=audit_id,
            kind=FileKind.XLS,
            language=LANGUAGE,
            version=self.version,
            state=Outcome.WITHHELD if body is None else Outcome.READY,
            name=self.name,
            body=body,
            size=None if body is None else len(body),
            sha256=None if body is None else hashlib.sha256(body).hexdigest(),
            reason=self.reason,
        )


@dataclass(frozen=True, slots=True)
class Order:
    """Что собирается: аудит, номер версии и её имя."""

    audit: int
    version: int
    name: str

    def ready(self, body: bytes) -> Assembled:
        return Assembled(self.version, self.name, body=body)

    def withheld(self, reason: str, detail: str | None = None) -> Assembled:
        return Assembled(self.version, self.name, reason=reason, detail=detail or reason)


async def order(engine: AsyncEngine, audit_id: int) -> Order:
    """Имя следующей версии включает домен, день последней проверки по UTC и номер аудита.
    При отсутствии закрытых шагов проверок используется день сборки по часам базы в UTC."""
    async with AsyncSession(engine) as session:
        found = select(Audit.domain, func.timezone("UTC", func.now())).where(Audit.id == audit_id)
        domain, now = (await session.execute(found)).one()
        version = await next_version(session, audit_id)
        day = await file_day(session, audit_id) or now.date()
    return Order(audit_id, version, file_name(domain, day, version, audit_id=audit_id))


async def assemble(engine: AsyncEngine, what: Order, halt: Halt) -> Assembled:
    """Исход сборки версии `what`; остановка — `HaltedError`."""
    try:
        book = await _book(engine, what.audit, halt)
        reason = await _in_thread(halt, partial(_off, book, halt))
    except StopListError as refusal:
        return what.withheld(NOT_SET, str(refusal))
    except TooLargeError as refusal:
        return what.withheld(str(refusal))
    except (HaltedError, SourceRefusedError, BaseTimeoutException):
        raise
    except (SQLAlchemyError, OSError, MemoryError):
        raise
    except Exception as failure:
        log.warning("%s: %s; кадры: %s", BROKEN, type(failure).__name__, _frames(failure))
        return what.withheld(BROKEN)
    return what.ready(book.body) if reason is None else what.withheld(reason)


@dataclass(frozen=True, slots=True)
class _Book:
    """Собранная книга и то, против чего её судят."""

    body: bytes = field(repr=False)
    data: ReportData
    counted: Recount
    listed: StopList


async def _book(engine: AsyncEngine, audit_id: int, halt: Halt) -> _Book:
    """Книга аудита — одной сессией; записей стоп-листа в данных сайта уже нет. Данные читаются
    раньше стоп-листа: аудит без итога проверки — отказ, каким бы список ни был."""
    async with AsyncSession(engine) as session:
        data = await report_data(session, audit_id, before_batch=halt.check)
        counted = await recount(session, audit_id)
        listed = setting.stoplist()
        data = hide(data, listed)
        return _Book(await _in_thread(halt, partial(build, data)), data, counted, listed)


def _off(book: _Book, halt: Halt) -> str | None:
    """Причина, по которой собранное не выпускается; годно — None."""
    verdict = inspect(book.body, book.listed, before_read=halt.check)
    if verdict.ok:
        verdict = verify(book.body, book.data, recount=book.counted, before_read=halt.check)
    return verdict.reason


async def _in_thread[T](halt: Halt, work: Callable[[], T]) -> T:
    """Работа в потоке исполнения. Ожидание прервали — признак потоку и ожидание его конца.

    Ждётся будущий результат исполнителя, а не `asyncio.to_thread`: корутину при закрытии цикла
    отменили бы вместе со сборкой, и конца потока ждать было бы нечем."""
    thread = asyncio.get_running_loop().run_in_executor(None, work)
    try:
        return await asyncio.shield(thread)
    except BaseException:
        halt.leave()
        await asyncio.wait([thread])
        # Исход потока прочитан: о непрочитанном asyncio пишет ERROR с трассировкой.
        thread.exception()
        raise


def _frames(error: BaseException) -> str:
    """Кадры трассировки — файл, строка, функция; без строк исходника и текста исключения."""
    frames = traceback.extract_tb(error.__traceback__)
    return "; ".join(f"{frame.filename}:{frame.lineno} {frame.name}" for frame in frames)
