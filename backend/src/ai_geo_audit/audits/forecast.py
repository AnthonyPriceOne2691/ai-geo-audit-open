"""Прогноз срока (Ч3.7): длительность аудита по режиму и пределу страниц, дата готовности по модели
слотов очереди, дата для ещё не созданного аудита; снимок очереди из базы.

Функции без базы, кроме `current_parallel`, `snapshot` и `dates`. Длительность — пара режима из
окружения (`config.audit`, четыре ключа без умолчаний, Р7): постоянная часть, с, плюс доля на
страницу, мс, × предел страниц; целые секунды вверх. Прогноз, записанный при создании
(`audits.forecast_seconds`), сильнее нынешних ключей (Р4): новые значения действуют только на
новые аудиты.

Модель слотов (Р5): N — настройка `audits_parallel` в момент чтения, как у захвата; вызывающий
читает её один раз (`current_parallel`) и отдаёт снимку. Негодна в базе — N нет (`None`): дат у
ждущих и до запуска нет, у идущих — есть: от N они не зависят. Идущий кончается в момент чтения
плюс прогноз минус факт; опоздавший освобождает слот в момент чтения. Ждущие — в порядке захвата
(`QUEUE_ORDER`), слот, что освобождается раньше всех, берёт первый из них, чей сайт свободен (Ч3.4:
один сайт — один аудит в работе); сайты заняты у всех — слот ждёт ближайшего. Сайт держит каждый
идущий, и сверх N. Остаток ждущего — прогноз минус факт, не меньше нуля. Пауза и законченные
слота не держат, даты у них нет.

Момент чтения — `timeline.READ_AT`, `now()` транзакции, — тот же, до которого журнал считает факт;
оба — без округления, вниз до секунды — только готовая дата. Иначе дата идущего прыгала бы на
секунду между чтениями: начало работы с долей секунды округлялось бы в двух местах.
"""

from __future__ import annotations

import heapq
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit import config
from ai_geo_audit.audits import timeline
from ai_geo_audit.audits.claim import QUEUE_ORDER
from ai_geo_audit.audits.models import Audit, AuditMode, AuditStatus
from ai_geo_audit.settings import values
from ai_geo_audit.settings.values import SettingInvalid

#: Статусы, у которых есть дата готовности: из них снимок очереди.
DATED: Final = (AuditStatus.RUNNING, AuditStatus.QUEUED)
#: Номер аудита до запуска в модели: номера аудитов — с 1, ноль ни с кем не совпадёт.
_NEW: Final = 0
_NOTHING: Final = timedelta(0)


@dataclass(frozen=True, slots=True)
class Line:
    """Аудит в снимке очереди: номер, статус, режим, предел страниц, факт — время «в работе» к
    моменту чтения без округления, продолженный ли (`started_at` есть), прогноз, записанный при
    создании, сайт; сайта нет — аудит ни с кем его не делит."""

    id: int
    status: AuditStatus
    mode: AuditMode
    page_limit: int
    fact: timedelta = _NOTHING
    continued: bool = False
    stored: int | None = None
    site: str | None = None


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Очередь одним чтением: момент чтения, N (`None` — настройка негодна), идущие и ждущие —
    ждущие в порядке захвата."""

    read_at: datetime
    parallel: int | None
    lines: tuple[Line, ...]


def seconds(mode: AuditMode, pages: int) -> int:
    """Длительность по паре режима и числу страниц в момент вызова — целые секунды вверх. Ключ
    пары не задан — `NotSetError` «не задан `<ключ>`»."""
    audit = config.audit
    if mode == AuditMode.URGENT:
        base = config.need(audit, "forecast_urgent_base_seconds")
        page = config.need(audit, "forecast_urgent_page_ms")
    else:
        base = config.need(audit, "forecast_economy_base_seconds")
        page = config.need(audit, "forecast_economy_page_ms")
    return (base * 1000 + page * pages + 999) // 1000


def of_audit(mode: AuditMode, pages: int, stored: int | None) -> int:
    """Прогноз аудита: записанный при создании; записи нет — по режиму и пределу по нынешним
    ключам. Срок обхода Ч4.5 берёт его же (Р6)."""
    return stored if stored is not None else seconds(mode, pages)


def forecast_of(line: Line) -> int:
    """Прогноз аудита строки снимка — `of_audit` её режима, предела и записи."""
    return of_audit(line.mode, line.page_limit, line.stored)


def ready(
    read_at: datetime, parallel: int | None, lines: Sequence[Line]
) -> dict[int, datetime | None]:
    """Дата готовности по номеру у каждой строки, целые секунды вниз: «в работе» и «в очереди» —
    по модели слотов, ждущие — в порядке строк; у прочих статусов — `None`, без N — и у ждущих."""
    dates: dict[int, datetime | None] = dict.fromkeys((line.id for line in lines), None)
    ends: list[datetime] = []
    sites: dict[str, datetime] = {}
    for line in lines:
        if line.status == AuditStatus.RUNNING:
            end = read_at + _left(line)
            dates[line.id] = end.replace(microsecond=0)
            ends.append(end)
            if line.site is not None:
                sites[line.site] = max(end, read_at)
    if parallel is None:
        return dates
    slots = _slots(read_at, parallel, ends)
    waiting = [line for line in lines if line.status == AuditStatus.QUEUED]
    while waiting:
        at = heapq.heappop(slots)
        first = next((line for line in waiting if _site_free(sites, line, at)), None)
        if first is None:
            heapq.heappush(slots, min(sites[line.site] for line in waiting if line.site))
            continue
        waiting.remove(first)
        end = at + max(_left(first), _NOTHING)
        dates[first.id] = end.replace(microsecond=0)
        heapq.heappush(slots, end)
        if first.site is not None:
            sites[first.site] = end
    return dates


def before_launch(
    read_at: datetime, parallel: int | None, lines: Sequence[Line], mode: AuditMode, pages: int
) -> datetime | None:
    """Дата для ещё не созданного аудита: он встаёт в модель, как новый аудит режима `mode`,
    созданный в момент чтения, — после ждущих своего места по `QUEUE_ORDER`; прогноз — по
    нынешним ключам. Без N даты нет. Строки снимка не меняются."""
    new = Line(id=_NEW, status=AuditStatus.QUEUED, mode=mode, page_limit=pages)
    place = next((n for n, line in enumerate(lines) if _goes_before(new, line)), len(lines))
    return ready(read_at, parallel, [*lines[:place], new, *lines[place:]])[_NEW]


async def current_parallel(session: AsyncSession) -> int | None:
    """N из настройки; негодное — `None`: строку журнала уже пишет `values.current`."""
    try:
        return cast(int, (await values.current(session, "audits_parallel")).value)
    except SettingInvalid:
        return None


async def snapshot(session: AsyncSession, parallel: int | None) -> Snapshot:
    """Снимок очереди: момент чтения — `now()` транзакции вызывающего; идущие, затем ждущие в
    порядке захвата, у каждого факт по журналу смен статуса к тому же моменту. Число запросов от
    числа аудитов не зависит. `parallel` — N, уже прочитанное вызывающим: второе чтение дало бы
    вторую строку ERROR о негодной настройке. Аудит создан до журнала или ни разу не взят — факта
    нет, в счёт — ноль.
    """
    read_at = (await session.execute(select(timeline.READ_AT))).scalar_one()
    query, worked = timeline.attach_worked(select(Audit.id).where(Audit.status.in_(DATED)))
    query = (
        query.add_columns(Audit.status, Audit.mode, Audit.page_limit, worked)
        .add_columns(Audit.started_at.is_not(None), Audit.forecast_seconds, Audit.domain)
        .order_by(Audit.status != AuditStatus.RUNNING, *QUEUE_ORDER)
    )
    rows = (await session.execute(query)).all()
    lines = tuple(
        Line(number, status, mode, limit, fact or _NOTHING, continued, stored, site)
        for number, status, mode, limit, fact, continued, stored, site in rows
    )
    return Snapshot(read_at, parallel, lines)


async def dates(session: AsyncSession, parallel: int | None) -> dict[int, datetime | None]:
    """Даты готовности всей очереди — снимок и модель разом: их берут список и карточка."""
    snap = await snapshot(session, parallel)
    return ready(snap.read_at, snap.parallel, snap.lines)


def _slots(read_at: datetime, parallel: int, ends: list[datetime]) -> list[datetime]:
    """Слоты к первому ждущему — куча моментов освобождения: идущий освобождает свой в свою дату,
    опоздавший и свободный — в момент чтения. Идущих не меньше N — первый ждущий встаёт, когда
    их станет меньше N: в счёт идут N самых поздних."""
    freed = sorted(max(end, read_at) for end in ends)
    return ([read_at] * max(parallel - len(freed), 0) + freed)[-parallel:]


def _left(line: Line) -> timedelta:
    """Остаток аудита — прогноз минус факт; у опоздавшего — меньше нуля."""
    return timedelta(seconds=forecast_of(line)) - line.fact


def _site_free(sites: Mapping[str, datetime], line: Line, at: datetime) -> bool:
    """Свободен ли к `at` сайт ждущего; сайта нет — свободен всегда."""
    return line.site is None or sites.get(line.site, at) <= at


def _goes_before(new: Line, line: Line) -> bool:
    """Новый аудит встаёт перед ждущим `line`, если порядок захвата ставит `line` после него:
    `line` — новый экономный, а новый — срочный. Продолженные и прочие ждущие созданы раньше."""
    return (
        line.status == AuditStatus.QUEUED
        and not line.continued
        and line.mode == AuditMode.ECONOMY
        and new.mode == AuditMode.URGENT
    )
