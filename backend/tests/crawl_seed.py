"""Засев и стенд обхода Ч4.5 (A1711–A1730): аудит в очереди, подставной сайт, задача аудита с
этапом «обход», обрыв и остановка, запись обхода, строки и шаги страниц.

Зависимости Ч4.5 приходят в main своими поставками (`spec.md`, «Зависит от»). Пока модуля
зависимости нет, засев падает с причиной словами «зависимость не в main: …» — тест красный по
ней, а не по опечатке. Сам стенд — `crawl_stand`: сайт — подмена внутреннего транспорта клиента
защиты Ч4.1а, без сети; часы обхода — стенда: задержка ответа и паузы обхода двигают их без сна,
паузы пишутся.
"""

from __future__ import annotations

import gzip
import importlib
import importlib.util
import json
import math
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import asyncpg
import crawl_stand
import dbtools
import params_sample
import pytest
import yaml
from crawl_stand import HOST, NEXT, SERVICE, STAGE, Net, Page, Reply, Site
from deploy_fakes import compose_file
from sqlalchemy.ext.asyncio import AsyncSession
from test_audits_models import AUDIT, BASE

from ai_geo_audit import config
from ai_geo_audit.audits import page_store
from ai_geo_audit.audits.address import page_path
from ai_geo_audit.audits.models import AuditMode
from ai_geo_audit.crawl import stored
from ai_geo_audit.crawl.links import PageLinks
from ai_geo_audit.crawl.page_fetch import Outcome, PageFetch
from ai_geo_audit.storage.engine import build_engine
from ai_geo_audit.worker import crawl_time, stop

#: Имена стенда, которые тесты берут у засева.
__all__ = ["NEXT", "SERVICE", "STAGE"]


@dataclass(frozen=True)
class Dependency:
    """Поставка, без которой засев не построить: модуль и, если нужно, имя в нём."""

    part: str
    module: str
    name: str = ""

    def missing(self) -> bool:
        """Модуля нет (или нет его пакета) или в нём нет имени — зависимость не в main."""
        try:
            if importlib.util.find_spec(self.module) is None:
                return True
        except ModuleNotFoundError:
            return True
        return bool(self.name) and not hasattr(importlib.import_module(self.module), self.name)


EXECUTOR = Dependency(
    "перенос ch3-03b-job — исполнитель этапов, `hold`, флаг остановки",
    "ai_geo_audit.worker.stages",
    "execute",
)
ATTEMPT = Dependency(
    "Ч3.5 — взятие и ответ попытки `take_in`, `answer_in`, предел открытой попытки",
    "ai_geo_audit.worker.stages",
    "take_in",
)
FORECAST = Dependency(
    "Ч3.7 — срок аудита `forecast.of_audit`", "ai_geo_audit.audits.forecast", "of_audit"
)
PAGES = Dependency(
    "Ч4.4 (а) — запрос страниц `page_client`, `fetch_page`",
    "ai_geo_audit.crawl.page_fetch",
    "fetch_page",
)
PAGE_STORE = Dependency(
    "Ч4.4 (б) — запись страниц `write_page`, `close_page`, `given_up`, `page_counts`",
    "ai_geo_audit.audits.page_store",
    "page_counts",
)
FRONTIER = Dependency(
    "перенос ch4-03c — очередь `Frontier`, `FrontierState.json_bytes()`",
    "ai_geo_audit.crawl.frontier",
    "Frontier",
)
LINKS = Dependency(
    "перенос ch4-03c — ссылки страницы `page_links`", "ai_geo_audit.crawl.links", "page_links"
)
#: Имя — от строки 13 (14.12): шаблон конца К7 в новом модуле её поставки Ч4.1б; в main модуля нет.
SITEMAP_MEMORY = Dependency(
    "«Память чтения карт» — границы записи чтения карт и текстов записи",
    "ai_geo_audit.crawl.sitemap_bounds",
    "PAGES_OVER",
)
WORKER_NET = Dependency(
    "Ч4.1б — сеть наружу у копии worker", "ai_geo_audit.ops.stack_hardening", "OUT_NET"
)
#: Код самой Ч4.5 — для тестов, что берут его имена.
RECORD = Dependency("Ч4.5 — запись обхода", "ai_geo_audit.audits.crawls", "AuditCrawl")
CRAWL = Dependency(
    "Ч4.5 — цикл обхода, запас на проверки", "ai_geo_audit.worker.crawl", "CHECKS_RESERVE_SECONDS"
)
#: Всё, без чего не идёт цикл обхода.
LOOP = (EXECUTOR, ATTEMPT, FORECAST, PAGES, PAGE_STORE, FRONTIER, LINKS)

#: Главная сайта аудита.
START = f"https://{HOST}/"
#: Чужой сайт, куда уводит главная (К14), — зарезервированное имя.
AWAY = "elsewhere.test"
#: Чужой сайт с меткой `xn--`: в детали конца — канон, как у домена аудита; `httpx.URL.host` его
#: раскрыл бы (чтение r4 v0.5.4).
AWAY_XN = "xn--strae-oqa.test"
#: robots.txt без запретов.
OPEN = "User-agent: *\nAllow: /\n"
#: Метка в теле испорченного снимка: строка журнала её не несёт (A1721).
MARK = "snapshot-mark-5c1e"
#: Таблица записи обхода — по образцу `audit_steps`, `audit_pages`.
TABLE = "audit_crawls"
#: Концы обхода и причины «собрано частично» (К3, К4, К11, К14).
WHOLE = "сайт целиком"
BOUNDS = "пределы очереди"
MODE_TIME = "срок режима"
DOWN = "сайт недоступен"
ELSEWHERE = "главная ведёт на другой сайт"
ROBOTS_CLOSED = "robots.txt закрывает сайт"
NO_LINKS = "ссылки записанной страницы не получены"
#: Причина строки страницы без копии сверх бюджета (К20).
NO_COPY = "копия не сохранена: предел аудита"


def limit_end(limit: int) -> str:
    """Конец обхода по лимиту — словами очереди."""
    return f"лимит {limit}"


def partial(reason: str) -> str:
    """Конец «собрано частично» с причиной словами."""
    return f"собрано частично: {reason}"


OK = Reply()
TOO_MANY = Reply(429)
BROKEN = Reply(503)
LATE = Reply(error="timeout")
REFUSED = Reply(error="refused")


def moved(path: str) -> Reply:
    """Перенаправление 301 на путь сайта."""
    return Reply(301, location=path)


def away(host: str = AWAY) -> Reply:
    """Перенаправление 301 на главную чужого сайта `host` (К14)."""
    return Reply(301, location=f"https://{host}/")


def chain(count: int) -> dict[str, Page]:
    """Цепочка из `count` страниц: `/` → `/p1` → … → `/p{count-1}`, последняя ссылается на `/`."""
    paths = ["/", *(f"/p{n}" for n in range(1, count))]
    targets = [*paths[1:], "/"]
    return {path: Page(links=(target,)) for path, target in zip(paths, targets, strict=True)}


def flat(count: int, *, delay: float = 0.0) -> dict[str, Page]:
    """Главная ссылается на `/p1`…`/p{count}` по порядку, у них ссылок нет; каждая страница
    отвечает 200 через `delay` с по часам стенда."""
    replies = (Reply(delay=delay),)
    links = tuple(f"/p{n}" for n in range(1, count + 1))
    pages = {path: Page(replies=replies) for path in links}
    return {"/": Page(links=links, replies=replies), **pages}


@dataclass(frozen=True)
class Record:
    """Запись обхода аудита, как её видит новое соединение. `robots` — исход чтения robots.txt
    значением (`прочитан` …), `ignore_robots` — отметка «без robots.txt», `robots_at` — время
    чтения; `sitemap` — пути страниц записи чтения карт по порядку; `version` — версия снимка
    очереди (снимка нет — `None`), `limit` — лимит очереди, `issued_paths` — выданные пути снимка
    по порядку выдачи; отметка прогресса — `issued` (выдано), `written` (записано), `total` (всего
    по лимиту), `copies` (байт сохранённых копий); `slowdown` — ступень замедления; `in_work` и
    `falls` — страница в работе и падений на ней; `end` — причина конца, не кончен — `None`;
    `end_kind` — вид конца значением, как его читает граф ссылок; `end_detail` — деталь конца: у
    «главная ведёт на другой сайт» — хост цели, у других — `None`."""

    robots: str
    ignore_robots: bool
    robots_at: datetime
    sitemap: tuple[str, ...]
    version: int | None
    limit: int
    issued_paths: tuple[str, ...]
    issued: int
    written: int
    total: int
    copies: int
    slowdown: int
    in_work: str | None
    falls: int
    end: str | None
    end_kind: str | None
    end_detail: str | None


class Row(NamedTuple):
    """Строка страниц аудита: номер, путь, исход (`read`, `error` …), код, байт копии (0 — без
    копии), причина."""

    number: int
    path: str
    outcome: str
    status: int | None
    copy: int
    reason: str | None


class Step(NamedTuple):
    """Попытка шага страницы: путь, номер попытки, статус (`running`, `done`, `failed`), вид
    сбоя."""

    path: str
    attempt: int
    status: str
    failure: str | None


class Ran(NamedTuple):
    """Итог задачи аудита на стенде: исход исполнителя словами («готов», «в очереди», «потерян»
    …), этапы по порядку начала, статус и этап строки аудита после задачи, секунд от сигнала
    остановки до конца задачи (без остановки — 0)."""

    outcome: str
    stages: tuple[str, ...]
    status: str
    stage: str | None
    stop_seconds: float


class Peak(NamedTuple):
    """Проба памяти: пик процесса копии worker и лимит памяти копии, байт; выдано путей; лимит
    аудита."""

    peak_bytes: int
    limit_bytes: int
    issued: int
    page_limit: int


def need(*dependencies: Dependency) -> None:
    """Каждой зависимости нет в main — тест падает с их перечнем словами."""
    absent = [found.part for found in dependencies if found.missing()]
    if absent:
        pytest.fail("зависимость не в main: " + "; ".join(absent), pytrace=False)


async def queued_audit(
    *,
    limit: int = 10,
    mode: str = "economy",
    priority: tuple[str, ...] = ("/",),
    ignore_robots: bool = False,
    forecast: int | None = None,
) -> int:
    """Аудит «в очереди» сайта `START` фиксацией (набор и редакция — один раз на тест): лимит
    страниц, режим, приоритетные пути по порядку, отметка «без robots.txt», записанный прогноз
    срока, с (нет — по ключам набора); ответ — номер.
    Строка — по шаблону тестов аудитов (`test_audits_models.AUDIT`), набор и редакция — их же
    `BASE`: второй аудит теста их не повторяет."""
    need(EXECUTOR)
    row = AUDIT | {
        "domain": HOST,
        "mode": mode,
        "page_limit": limit,
        "priority_pages": list(priority),
        "ignore_robots": ignore_robots,
        "forecast_seconds": forecast,
    }
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            for table, base in BASE:
                marks = ", ".join(f"${n}" for n in range(1, len(base) + 1))
                await conn.execute(
                    f"INSERT INTO {table} ({', '.join(base)}) VALUES ({marks})"
                    " ON CONFLICT (id) DO NOTHING",
                    *base.values(),
                )
            marks = ", ".join(f"${n}" for n in range(1, len(row) + 1))
            insert = f"INSERT INTO audits ({', '.join(row)}) VALUES ({marks}) RETURNING id"
            return int(await conn.fetchval(insert, *row.values()))
    finally:
        await conn.close()


def site(
    monkeypatch: pytest.MonkeyPatch,
    pages: dict[str, Page],
    *,
    robots: tuple[str | Reply, ...] = (OPEN,),
    sitemap: tuple[str, ...] = (),
) -> Site:
    """Подставной сайт `START` вместо внутреннего транспорта клиента защиты и ложный DNS: страницы
    `pages`, путь вне них — 404; robots.txt — тела (200) или ответы `Reply` по порядку чтений,
    последнее повторяется;
    `sitemap` — пути карты `/sitemap.xml`, строка `Sitemap` в robots.txt — с ней; без карты
    типичные адреса карт — 404. Повторная установка — новый сайт с пустым счётом."""
    need(*LOOP)
    return crawl_stand.install(monkeypatch.setattr, Net(pages, robots, sitemap))


async def run_stage(audit: int, *, stop_at: int = 0, outside: tuple[int, str] | None = None) -> Ran:
    """Задача аудита `audit`, как у воркера: захват, исполнитель этапов со списком «обход» и
    заглушка `NEXT`. `stop_at` — флаг остановки (SIGTERM) в миг запроса страницы с этим номером
    по счёту задачи, 0 — без остановки; `outside` — (номер запроса страницы, статус): другое
    соединение ставит аудиту статус с фиксацией в этот миг."""
    need(*LOOP)
    clock, flag = crawl_stand.CLOCK, stop._requested
    signalled: list[float] = []

    async def on_page(number: int, _path: str) -> None:
        if number == stop_at:
            flag.set()
            signalled.append(clock.now)
        if outside is not None and number == outside[0]:
            await crawl_stand.set_status(audit, outside[1])

    flag.clear()
    try:
        outcome, begun = await crawl_stand.task(audit, on_page)
    finally:
        flag.clear()
    waited = clock.now - signalled[0] if signalled else 0.0
    [(status, stage)] = await fetch("SELECT status, stage FROM audits WHERE id = $1", audit)
    return Ran(outcome.value, begun, status, stage, waited)


async def kill_at(audit: int, stand: Site, path: str, *, expired: bool = True) -> None:
    """Задача аудита в отдельном процессе копии воркера; SIGKILL в миг запроса пути `path`, до
    ответа: страница в работе, попытки пачки открыты, пачка не зафиксирована. Запросы убитой
    задачи дописаны в `stand.requests`, ответы сайта считаются с ними. `expired` — открытые попытки
    состарены за предел попытки Ч3.5 (часы базы): новая задача берёт их сразу; иначе — ждёт."""
    need(*LOOP)
    await crawl_stand.killed(audit, stand, path=path)
    if expired:
        await crawl_stand.age_attempts(attempt_limit() + 1)


async def kill_between(audit: int, stand: Site, batch: int) -> None:
    """Как `kill_at`, но SIGKILL — между двумя фиксациями пачки `batch` (с единицы): ответы и строки
    страниц в базе, снимок очереди и отметка — прежней пачки (К5)."""
    need(*LOOP)
    await crawl_stand.killed(audit, stand, batch=batch)


def attempt_limit() -> int:
    """Предел открытой попытки страницы, с: срок запроса `CRAWL_PAGE_SECONDS` целым вверх и запас
    Ч3.5 на запись ответа."""
    need(ATTEMPT)
    margin = importlib.import_module(ATTEMPT.module).ANSWER_MARGIN_SECONDS
    return math.ceil(config.crawl.page_seconds) + int(margin)


async def unpause(audit: int) -> None:
    """Пауза снята: аудит «на паузе» снова «в очереди» — тем же переходом, что у действия Ч3.5."""
    await crawl_stand.set_status(audit, "queued")


def answer_while_waiting(monkeypatch: pytest.MonkeyPatch, audit: int, path: str) -> None:
    """Ответ открытой попытки `path` ложится в первый миг ожидания её предела — записью прежней
    задачи: тело — `flat(2)` главной, копия и заголовки — как у запроса страницы."""
    real, landed = crawl_time.wait, False

    async def wait(seconds: float) -> None:
        nonlocal landed
        if not landed:
            landed = True
            await _land(audit, path, flat(2)[path].body())
        await real(seconds)

    monkeypatch.setattr(crawl_time, "wait", wait)


async def _land(audit: int, path: str, body: bytes) -> None:
    [(step,)] = await fetch(
        "SELECT id FROM audit_steps WHERE audit_id = $1 AND target = $2", audit, path
    )
    url = START.removesuffix("/") + path
    answered = PageFetch(
        url=url,
        path=path,
        final_url=url,
        final_path=path,
        status=200,
        outcome=Outcome.READ,
        headers=(("Content-Type", crawl_stand.HTML),),
        body_bytes=len(body),
        copy=gzip.compress(body, mtime=0),
    )
    engine = build_engine("test", url=dbtools.own_url())
    try:
        async with AsyncSession(engine) as session:
            closed = await page_store.close_page(session, step, audit, path, answered, last=True)
            assert closed.written, closed
            await session.commit()
    finally:
        await engine.dispose()


async def fetch(query: str, *values: object) -> list[asyncpg.Record]:
    """Строки запроса новым соединением."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return list(await conn.fetch(query, *values))
    finally:
        await conn.close()


async def record(audit: int) -> Record:
    """Запись обхода аудита новым соединением."""
    need(RECORD, FRONTIER)
    query = (
        "SELECT c.*, c.falls::text AS fallen, a.page_limit FROM audit_crawls c"
        " JOIN audits a ON a.id = c.audit_id WHERE c.audit_id = $1"
    )
    [row] = await fetch(query, audit)
    robots = stored.robots_from(row["robots"])
    assert robots is not None, "запись robots.txt не читается"
    maps = None if row["sitemap"] is None else stored.sitemap_from(row["sitemap"])
    queue = _snapshot(row["snapshot"])
    return Record(
        robots=robots.outcome.value,
        ignore_robots=robots.ignore_robots,
        robots_at=row["robots_at"],
        sitemap=() if maps is None else tuple(urlsplit(page.url).path for page in maps.pages),
        version=row["snapshot_version"],
        limit=queue.get("limit", row["page_limit"]),
        issued_paths=tuple(queue.get("issued", ())),
        issued=row["issued"],
        written=row["written"],
        total=row["page_limit"],
        copies=row["copy_bytes"],
        slowdown=row["slowdown"],
        in_work=row["in_work"],
        falls=json.loads(row["fallen"]).get(row["in_work"], 0),
        end=row["end_words"],
        end_kind=row["end_kind"],
        end_detail=row["end_detail"],
    )


def _snapshot(body: bytes | None) -> dict[str, Any]:
    """Тело снимка очереди; снимка нет или он испорчен `break_snapshot` — пусто."""
    try:
        return dict(json.loads(body or b"{}"))
    except ValueError:
        return {}


async def rows(audit: int) -> list[Row]:
    """Строки страниц аудита по порядку записи — новым соединением."""
    need(PAGE_STORE)
    query = (
        "SELECT id, path, outcome, status, coalesce(octet_length(copy), 0), reason"
        " FROM audit_pages WHERE audit_id = $1 ORDER BY id"
    )
    return [Row(*found) for found in await fetch(query, audit)]


async def steps(audit: int) -> list[Step]:
    """Попытки шагов страниц аудита по номеру — новым соединением."""
    need(PAGE_STORE)
    query = (
        "SELECT target, attempt, status, failure FROM audit_steps"
        " WHERE audit_id = $1 AND kind = 'page' ORDER BY id"
    )
    return [Step(*found) for found in await fetch(query, audit)]


async def counts(audit: int) -> dict[str, int]:
    """Счёт строк страниц аудита по исходам — `page_counts`, исход значением."""
    need(PAGE_STORE)
    engine = build_engine("test", url=dbtools.own_url())
    try:
        async with AsyncSession(engine) as session:
            found = await page_store.page_counts(session, audit)
    finally:
        await engine.dispose()
    return {outcome.value: count for outcome, count in found.items()}


async def break_snapshot(audit: int, how: str) -> None:
    """Снимок очереди в записи обхода испорчен в обход кода: `version` — тело прежнее, версия на
    единицу больше своей; `bytes` — тело не JSON. В тело в обоих случаях вписана метка `MARK`."""
    [row] = await fetch("SELECT snapshot FROM audit_crawls WHERE audit_id = $1", audit)
    more = 1 if how == "version" else 0
    marked = json.dumps(json.loads(row["snapshot"]) | {"mark": MARK}).encode()
    body = marked if more else marked[:-1]
    query = (
        "UPDATE audit_crawls SET snapshot = $2, snapshot_version = snapshot_version + $3"
        " WHERE audit_id = $1"
    )
    await crawl_stand.execute(query, audit, body, more)


async def break_maps(audit: int) -> None:
    """Запись чтения карт испорчена в обход кода: тело не JSON."""
    await crawl_stand.execute("UPDATE audit_crawls SET sitemap = '{' WHERE audit_id = $1", audit)


def batch_marks(monkeypatch: pytest.MonkeyPatch, *, copy_bytes: int) -> list[int]:
    """Предел веса копий в пачке на время теста — `copy_bytes`; ответ — «записано» каждой отметки
    обхода по порядку, дополняется по ходу."""
    need(CRAWL)
    crawl = importlib.import_module(CRAWL.module)
    real, marks = crawl.book.mark, list[int]()

    async def mark(work: Any, done: Any) -> Any:
        marks.append(done.written)
        return await real(work, done)

    monkeypatch.setattr(crawl, "BATCH_COPY_BYTES", copy_bytes)
    monkeypatch.setattr(crawl.book, "mark", mark)
    return marks


def slow_rows(monkeypatch: pytest.MonkeyPatch, audit: int) -> list[tuple[float, int]]:
    """Чтение записанной строки по часам стенда длится всю пачку, а отметка жизни к его концу —
    часовой давности; ответ — (возраст отметки, выдано по снимку) перед каждым чтением."""
    crawl = importlib.import_module(CRAWL.module)
    real, seen = crawl.book.page, list[tuple[float, int]]()
    age = "SELECT extract(epoch FROM clock_timestamp() - beat_at)::float8 FROM audits WHERE id = $1"
    old = "UPDATE audits SET beat_at = clock_timestamp() - interval '1 hour' WHERE id = $1"

    async def page(work: Any, path: str) -> Any:
        [(beat,)] = await fetch(age, audit)
        seen.append((beat, len((await record(audit)).issued_paths)))
        await crawl_stand.execute(old, audit)
        crawl_stand.CLOCK.now += crawl.BATCH_SECONDS
        return await real(work, path)

    monkeypatch.setattr(crawl.book, "page", page)
    return seen


def stop_at_maps(monkeypatch: pytest.MonkeyPatch) -> None:
    """Флаг остановки (SIGTERM) в миг начала чтения карт: чтение прервано до первого файла."""
    crawl = importlib.import_module(CRAWL.module)
    real = crawl.read_sitemaps

    async def read_sitemaps(*args: Any, **how: Any) -> Any:
        stop._requested.set()
        return await real(*args, **how)

    monkeypatch.setattr(crawl, "read_sitemaps", read_sitemaps)


async def drop_copy(audit: int, path: str) -> None:
    """Копия строки страницы `path` убрана в базе в обход кода; строка — та же."""
    query = "UPDATE audit_pages SET copy = NULL WHERE audit_id = $1 AND path = $2"
    await crawl_stand.execute(query, audit, path)


async def age_robots(audit: int, *, hours: float) -> None:
    """Время чтения robots.txt в записи обхода сдвинуто на `hours` ч назад."""
    query = (
        "UPDATE audit_crawls SET robots_at = robots_at - make_interval(secs => $2)"
        " WHERE audit_id = $1"
    )
    await crawl_stand.execute(query, audit, hours * 3600)


async def age_start(audit: int, *, hours: float) -> None:
    """Время первого захвата аудита сдвинуто на `hours` ч назад: столько он стоял в очереди и на
    паузе."""
    need(EXECUTOR)
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        moved = await conn.fetchval(
            "UPDATE audits SET started_at = started_at - make_interval(secs => $2)"
            " WHERE id = $1 RETURNING started_at",
            audit,
            hours * 3600,
        )
    finally:
        await conn.close()
    assert moved is not None, "аудит ещё не захватывали — сдвигать нечего"


def mode_deadline(monkeypatch: pytest.MonkeyPatch, *, limit: int) -> int:
    """Ключи прогноза — набор `ONE`; ответ — срок экономного аудита с пределом `limit`, с
    (`forecast.of_audit`, Р15)."""
    need(FORECAST)
    params_sample.use(monkeypatch)
    forecast = importlib.import_module(FORECAST.module)
    return int(forecast.of_audit(AuditMode.ECONOMY, limit, None))


def checks_reserve(monkeypatch: pytest.MonkeyPatch, seconds: int) -> None:
    """Запас обхода на проверки `CHECKS_RESERVE_SECONDS` на время теста — `seconds` с."""
    need(CRAWL)
    monkeypatch.setattr(importlib.import_module(CRAWL.module), CRAWL.name, seconds)


def stop_grace() -> float:
    """Мягкий срок остановки копии worker — `stop_grace_period` сервиса worker файла compose, с.
    Срок вида «90s»; иной вид — отказ словами, а не догадка."""
    need(EXECUTOR)
    compose = yaml.safe_load((dbtools.ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    grace = str(compose["services"]["worker"]["stop_grace_period"])
    seconds = re.fullmatch(r"(\d+)s", grace)
    if seconds is None:
        pytest.fail(f"срок остановки worker «{grace}» — не вида «<число>s»", pytrace=False)
    return float(seconds.group(1))


def record_row(audit: int) -> dict[str, Any]:
    """Годная строка записи обхода аудита `audit` для сырой вставки — обязательные колонки."""
    read_at = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    return {"audit_id": audit, "robots": b"{}", "robots_at": read_at}


#: Наибольший лимит аудита для пробы памяти — только окружением запуска.
PEAK_PAGES = "TEST_CRAWL_PEAK_PAGES"
#: Знаков пути: ждущие трёх лимитов страниц — у предела текста очереди.
PEAK_PATH = 660
PEAK_LINKS = 1000
#: Страниц второй задачи пробы; до неё выдано и записано всё остальное.
PEAK_REST = 20
MIB = 1024 * 1024


async def crawl_peak() -> Peak:
    """Проба памяти отдельным запуском: две задачи worker на наибольшем лимите аудита. Первая —
    карта у границ чтения и очередь до её пределов, остановка; страницы между задачами записаны
    засевом. Вторая — продолжение по снимку до конца лимита: страница чуть легче предела пачки и за
    ней страница у потолка ответа, дважды. Пик — больший из двух."""
    need(*LOOP, SITEMAP_MEMORY, WORKER_NET)
    limit = _peak_pages()
    crawl = importlib.import_module(CRAWL.module)
    audit = await queued_audit(limit=limit, mode="urgent", forecast=10**6)
    begun = crawl_stand.Load(
        audit, PEAK_PATH, urls=2 * limit, links=PEAK_LINKS, stop_at=2 * limit // PEAK_LINKS + 2
    )
    first = await crawl_stand.peak(begun)
    await _write_rest(audit, limit - PEAK_REST)
    near, top = crawl.BATCH_COPY_BYTES - MIB // 4, config.crawl.max_response_bytes - 1024
    heavy = {1: near, 2: top, 3: near, 4: top}
    last = await crawl_stand.peak(crawl_stand.Load(audit, PEAK_PATH, urls=0, heavy=heavy))
    found = await record(audit)
    assert found.end == limit_end(limit), found.end
    raw = compose_file("docker-compose.prod.yml")["services"]["worker"]["mem_limit"]
    assert raw.endswith("m"), raw
    return Peak(max(first, last), int(raw[:-1]) * MIB, found.issued, limit)


def _peak_pages() -> int:
    """Наибольший лимит аудита из окружения запуска."""
    raw = os.environ.get(PEAK_PAGES, "")
    if not raw.isdecimal():
        pytest.fail(f"задайте {PEAK_PAGES} — наибольший лимит аудита", pytrace=False)
    return int(raw)


async def _write_rest(audit: int, issued: int) -> None:
    """Обход у конца лимита: из очереди снимка выдано `issued` путей, у каждого — строка страницы
    по образцу главной, без копии; снимок и отметка — по ним."""
    [(data, version)] = await fetch(
        "SELECT snapshot, snapshot_version FROM audit_crawls WHERE audit_id = $1", audit
    )
    limit = json.loads(data)["limit"]
    queue = stored.queue_from(
        data.decode(), version, START, limit, lambda url: page_path(url, HOST), lambda _url: True
    )
    assert queue is not None
    while len(queue.issued) < issued:
        item = queue.next()
        assert item is not None, "очередь кончилась раньше лимита"
        queue.opened(item.path, PageLinks((), (), {}, ()))
    columns = "status, outcome, reason, cause, chain, headers, elapsed, body_bytes, truncated"
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await conn.execute(
            f"INSERT INTO audit_pages (audit_id, path, source, url, final_url, {columns})"
            f" SELECT t.audit_id, p.path, source, $3 || p.path, $3 || p.path, {columns}"
            " FROM audit_pages t, unnest($2::text[]) AS p(path)"
            " WHERE t.audit_id = $1 AND t.path = '/' ON CONFLICT DO NOTHING",
            audit,
            list(queue.issued),
            START[:-1],
        )
        await conn.execute(
            "UPDATE audit_crawls SET snapshot = $2, issued = $3, written = $3 WHERE audit_id = $1",
            audit,
            queue.snapshot().json_bytes(),
            issued,
        )
    finally:
        await conn.close()
