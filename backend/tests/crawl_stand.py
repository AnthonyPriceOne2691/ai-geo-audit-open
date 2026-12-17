"""Стенд обхода Ч4.5: подставной сайт вместо внутреннего транспорта клиента защиты, часы обхода без
сна, задача аудита с этапом «обход» — в процессе теста или в своём процессе, который убивает
SIGKILL в заданный миг. Ответы считаются по запросам сайта, поэтому убитый процесс отдаёт их список
родителю, и продолжение отвечает дальше с того же места. Проба памяти — тоже своим процессом, с
форком задачи, как у копии worker, и сайтом, чьи тела собираются на лету."""

from __future__ import annotations

import asyncio
import base64
import importlib
import json
import os
import pickle
import random
import signal
import sys
import tempfile
import time
import traceback
import uuid
import zlib
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import asyncpg
import dbtools
import httpx
from net_fakes import install_dns
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.audits.claim import claim
from ai_geo_audit.audits.models import Audit, AuditStatus
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.crawl import pace
from ai_geo_audit.crawl.page_fetch import COPY_LEVEL
from ai_geo_audit.net import transport
from ai_geo_audit.storage.engine import build_engine
from ai_geo_audit.worker import crawl_time, stages, stop
from ai_geo_audit.worker.stages import Ended, Outcome, Stage, Work

#: Сайт аудита — зарезервированное имя.
HOST = "example.test"
#: Служебные пути сайта: robots.txt и типичные адреса карт — не страницы.
SERVICE = frozenset({"/robots.txt", "/sitemap.xml", "/sitemap_index.xml"})
#: Этап «обход» и заглушка следующего этапа стенда.
STAGE = "crawl"
NEXT = "next"
HTML = "text/html; charset=utf-8"
#: Открытые попытки старше на столько-то секунд — как если бы время прошло.
AGED = (
    "UPDATE audit_steps SET created_at = created_at - make_interval(secs => $1)"
    " WHERE status = 'running'"
)
CHILD = "import crawl_stand; crawl_stand.child()"
CHILD_SECONDS = 60
#: Имя базы теста — своему процессу: вычислить его там не из чего.
OWN_BASE = "CRAWL_STAND_BASE"
PEAK_CHILD = "import crawl_stand; crawl_stand.peak_child()"
PEAK_SECONDS = 600
#: Пик памяти группы контейнера; на машине без неё — `ru_maxrss` процесса задачи.
GROUP_PEAK = Path("/sys/fs/cgroup/memory.peak")
#: Подмена: `monkeypatch.setattr` в процессе теста, `setattr` — в своём процессе.
Patch = Callable[[Any, str, Any], None]
#: Что случается в миг запроса страницы: её номер по счёту задачи и путь.
OnPage = Callable[[int, str], Awaitable[None]]


@dataclass(frozen=True)
class Reply:
    """Ответ подставного сайта на запрос страницы: код, `Location` перенаправления, задержка до
    ответа по часам стенда, `Retry-After` как есть (пусто — без него) — или сбой вместо ответа:
    `timeout` (срок), `refused` (отказ соединения)."""

    status: int = 200
    location: str | None = None
    delay: float = 0.0
    error: str = ""
    retry_after: str = ""


@dataclass(frozen=True)
class Page:
    """Страница подставного сайта: ссылки тела (`href` как в разметке) и меню (`nav`) по порядку;
    ответы по порядку запросов, последний повторяется; `copy_bytes` — копия тела в gzip ровно
    такого размера, 0 — как выйдет из тела."""

    links: tuple[str, ...] = ()
    menu: tuple[str, ...] = ()
    replies: tuple[Reply, ...] = (Reply(),)
    copy_bytes: int = 0

    def body(self) -> bytes:
        """Разметка: меню, затем ссылки; размер копии добирается шумом в комментарии."""
        menu, links = (
            "".join(f'<a href="{href}">x</a>' for href in hrefs)
            for hrefs in (self.menu, self.links)
        )
        html = f"<html><body><nav>{menu}</nav>{links}</body></html>"
        return _sized(html, self.copy_bytes) if self.copy_bytes else html.encode()


@dataclass
class Site:
    """Подставной сайт после установки. `requests` — пути запросов по порядку, служебные тоже;
    `paces` — (режим, `Crawl-delay`, ступень замедления) каждой паузы обхода между запросами
    страниц; `slept` — сами паузы, с; `waited` — ожидания предела открытой попытки прежней задачи,
    с: без сна, на столько же состарены открытые попытки; `clients` — сколько клиентов страниц
    создал обход; `net` — что отвечает сайт, часы и событие запроса страницы."""

    net: Net
    requests: list[str] = field(default_factory=list)
    paces: list[tuple[str, float | None, int]] = field(default_factory=list)
    slept: list[float] = field(default_factory=list)
    waited: list[float] = field(default_factory=list)
    clients: int = 0

    def asked(self, path: str) -> int:
        """Сколько раз запрошен путь."""
        return self.requests.count(path)

    def pages(self) -> list[str]:
        """Запросы страниц по порядку — без robots.txt и типичных адресов карт."""
        return [path for path in self.requests if path not in SERVICE]


@dataclass(frozen=True)
class Net:
    """Что отвечает сайт: страницы, robots.txt по порядку чтений, пути карты."""

    pages: dict[str, Page]
    robots: tuple[str | Reply, ...]
    sitemap: tuple[str, ...]


class _Transport(httpx.AsyncBaseTransport):
    """Сайт внутренним транспортом клиента защиты: ответы `Net`, счёт запросов — в `Site`."""

    def __init__(self, site: Site) -> None:
        self.site = site

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        site, path = self.site, request.url.raw_path.decode("ascii")
        assert request.url.host == HOST, "запрос чужого сайта"
        seen = site.asked(path)
        site.requests.append(path)
        if path in SERVICE:
            return self._service(request, path, seen)
        CLOCK.pages += 1
        if CLOCK.on_page is not None:
            await CLOCK.on_page(CLOCK.pages, path)
        page = site.net.pages.get(path, Page(replies=(Reply(404),)))
        reply = page.replies[min(seen, len(page.replies) - 1)]
        return _answer(request, reply, page.body() if reply.status == 200 else b"", HTML)

    def _service(self, request: httpx.Request, path: str, seen: int) -> httpx.Response:
        net = self.site.net
        if path == "/robots.txt":
            told = net.robots[min(seen, len(net.robots) - 1)]
            if isinstance(told, Reply):
                return _answer(request, told, b"", "text/plain")
            line = f"Sitemap: https://{HOST}/sitemap.xml\n" if net.sitemap else ""
            return _answer(request, Reply(), (told + line).encode(), "text/plain")
        if path != "/sitemap.xml" or not net.sitemap:
            return _answer(request, Reply(404), b"", "text/plain")
        urls = "".join(f"<url><loc>https://{HOST}{page}</loc></url>" for page in net.sitemap)
        space = "http://www.sitemaps.org/schemas/sitemap/0.9"
        xml = f'<?xml version="1.0"?><urlset xmlns="{space}">{urls}</urlset>'
        return _answer(request, Reply(), xml.encode(), "application/xml")


def _answer(request: httpx.Request, reply: Reply, body: bytes, kind: str) -> httpx.Response:
    """Ответ или сбой; задержка — на часах стенда."""
    CLOCK.now += reply.delay
    if reply.error == "timeout":
        raise httpx.ReadTimeout("срок стенда", request=request)
    if reply.error == "refused":
        raise httpx.ConnectError("отказ стенда", request=request)
    headers = {"Content-Type": kind, "Content-Length": str(len(body))}
    if reply.location is not None:
        headers["Location"] = reply.location
    if reply.retry_after:
        headers["Retry-After"] = reply.retry_after
    stream = httpx.ByteStream(body)
    return httpx.Response(reply.status, headers=headers, stream=stream, request=request)


@dataclass
class _Clock:
    """Часы стенда, счёт страниц задачи и событие запроса страницы."""

    now: float = 1000.0
    pages: int = 0
    on_page: OnPage | None = None


CLOCK = _Clock()


def install(patch: Patch, net: Net) -> Site:
    """Сайт вместо внутреннего транспорта, ложный DNS, часы и паузы обхода без сна."""
    crawl = importlib.import_module("ai_geo_audit.worker.crawl")
    site = Site(net)
    install_dns(SimpleNamespace(setattr=patch))
    patch(transport, "_public_only_transport", lambda verify: _Transport(site))
    real_client = crawl.page_client

    def page_client() -> httpx.AsyncClient:
        site.clients += 1
        return real_client()

    def pause_for(mode: str, delay: float | None = None, *, slowdown: int | None = None) -> float:
        if slowdown is not None:
            site.paces.append((mode, delay, slowdown))
        return pace.pause_for(mode, delay, slowdown=slowdown or 0)

    async def pause(seconds: float) -> None:
        site.slept.append(seconds)
        CLOCK.now += seconds

    async def wait(seconds: float) -> None:
        site.waited.append(seconds)
        CLOCK.now += seconds
        await age_attempts(seconds)

    patch(crawl, "page_client", page_client)
    patch(crawl, "pause_for", pause_for)
    patch(crawl_time, "now", lambda: CLOCK.now)
    patch(crawl_time, "pause", pause)
    patch(crawl_time, "wait", wait)
    return site


async def age_attempts(seconds: float) -> None:
    """Открытые попытки шагов старше на `seconds` с."""
    await execute(AGED, seconds)


async def execute(query: str, *values: object) -> None:
    """Запрос записи своим соединением с фиксацией."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await conn.execute(query, *values)
    finally:
        await conn.close()


async def set_status(audit: int, status: str) -> None:
    """Статус аудита другим соединением с фиксацией — переходом `change_status`."""
    engine = build_engine("test", url=dbtools.own_url())
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            found = await session.get_one(Audit, audit)
            changed = await change_status(session, found, AuditStatus(status))
            assert changed.written, changed
            await session.commit()
    finally:
        await engine.dispose()


async def task(audit: int, on_page: OnPage | None = None) -> tuple[Outcome, tuple[str, ...]]:
    """Задача аудита, как у воркера: захват и исполнитель этапов со списком «обход» и заглушка;
    исход и этапы по порядку начала."""
    crawl = importlib.import_module("ai_geo_audit.worker.crawl")
    begun: list[str] = []

    def told(stage: Stage) -> Stage:
        async def run(work: Work) -> Ended:
            begun.append(stage.name)
            return await stage.run(work)

        return stage._replace(run=run)

    async def following(work: Work) -> Ended:
        return Ended.DONE

    listed = (told(crawl.STAGE), told(Stage(NEXT, "следующий", following)))
    engine = build_engine("test", url=dbtools.own_url())
    CLOCK.pages, CLOCK.on_page = 0, on_page
    try:
        return await _execute(engine, audit, listed), tuple(begun)
    finally:
        CLOCK.on_page = None
        await engine.dispose()


async def _execute(engine: AsyncEngine, audit: int, listed: tuple[Stage, ...]) -> Outcome:
    job = f"ring-{uuid.uuid4().hex}"
    async with AsyncSession(engine, expire_on_commit=False) as session:
        claimed = await claim(session, job, STAGE)
    assert claimed.number == audit, claimed
    return await stages.execute(Work(engine, audit, job), time.monotonic(), listed)


# Свой процесс задачи, который убивает SIGKILL


@dataclass(frozen=True)
class Order:
    """Задание своему процессу: аудит, сайт и его счёт, миг смерти — запрос пути `path` или
    отметка пачки `batch` (0 — не по пачке); файл, куда лечь списку запросов."""

    audit: int
    net: Net
    requests: tuple[str, ...]
    path: str
    batch: int
    log: str


async def killed(audit: int, site: Site, *, path: str = "", batch: int = 0) -> None:
    """Задача аудита в своём процессе до SIGKILL; запросы — в счёт сайта, аудит — снова в очереди,
    как его ставит туда разбор брошенных."""
    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder) / "requests.json"
        order = Order(audit, site.net, tuple(site.requests), path, batch, str(log))
        code, _out, said = await own_process(CHILD, order, CHILD_SECONDS)
        assert code == -signal.SIGKILL, f"задача не дошла до обрыва: {said}"
        site.requests[:] = json.loads(log.read_text("utf-8"))
    await set_status(audit, "queued")


async def own_process(code: str, order: object, seconds: float) -> tuple[int, str, str]:
    """Свой процесс с кодом `code` и заданием `order` на входе: код выхода, вывод, хвост ошибок."""
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        code,
        cwd=dbtools.BACKEND,
        env=_child_env(),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(process.communicate(pickle.dumps(order)), seconds)
    finally:
        with suppress(ProcessLookupError):
            process.kill()
    assert process.returncode is not None
    return process.returncode, out.decode(), err.decode(errors="replace")[-3000:]


def _child_env() -> dict[str, str]:
    """Окружение теста с настройками обхода и прогноза, своим `sys.path`, именем базы теста и без
    метки порчи: под mutmut свой процесс судил бы чужую порчу, а базу искал бы по рабочей копии —
    у сессии mutmut она своя."""
    env = {name: value for name, value in os.environ.items() if name != "MUTANT_UNDER_TEST"}
    paths = os.pathsep.join(path for path in sys.path if path)
    env |= {"PYTHONPATH": paths, "PYTHONDONTWRITEBYTECODE": "1", "ENV_FILE": os.devnull}
    return env | {OWN_BASE: dbtools.own_name()}


def child() -> None:
    """Свой процесс: сайт и счёт из задания, задача — до смерти в заданный миг."""
    dbtools.ACTIVE.insert(0, os.environ[OWN_BASE])
    order: Order = pickle.load(sys.stdin.buffer)
    site = install(setattr, order.net)
    site.requests.extend(order.requests)

    def die() -> None:
        Path(order.log).write_text(json.dumps(site.requests), "utf-8")
        os.kill(os.getpid(), signal.SIGKILL)

    async def on_page(_number: int, path: str) -> None:
        if path == order.path:
            die()

    if order.batch:
        _die_at_mark(order.batch, die)
    outcome = asyncio.run(task(order.audit, on_page))
    raise SystemExit(f"обход кончился раньше обрыва: {outcome}")


def _die_at_mark(batch: int, die: Callable[[], None]) -> None:
    """Смерть между двумя фиксациями пачки: ответы легли, отметка — ещё нет."""
    book = importlib.import_module("ai_geo_audit.worker.crawl_book")
    real, marks = book.mark, 0

    async def mark(work: Work, done: object) -> bool:
        nonlocal marks
        marks += 1
        if marks == batch:
            die()
        return bool(await real(work, done))

    book.mark = mark


# Проба памяти: сайт, чьи тела собираются на лету, и копия worker из двух процессов


@dataclass(frozen=True)
class Load:
    """Тяжёлый сайт и задача пробы памяти: аудит; знаков в пути каждой страницы; адресов в карте;
    новых ссылок на странице; номер страницы задачи → байт её несжимаемого тела; остановка в миг
    запроса страницы с номером `stop_at`, 0 — до конца обхода."""

    audit: int
    path: int
    urls: int
    links: int = 0
    heavy: dict[int, int] = field(default_factory=dict)
    stop_at: int = 0

    def path_of(self, name: str) -> str:
        """Путь в `path` знаков, у каждого — свой раздел."""
        return f"/{name}/".ljust(self.path, "q")

    def sitemap(self) -> Iterator[bytes]:
        """Карта сайта кусками."""
        yield b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        for number in range(self.urls):
            address = f"https://{HOST}{self.path_of(f'm{number}')}"
            yield f"<url><loc>{address}</loc></url>".encode()
        yield b"</urlset>"

    def page(self, number: int) -> Iterator[bytes]:
        """Страница номер `number` задачи: ссылки, затем шум до её размера — копия не меньше
        тела."""
        hrefs = (self.path_of(f"l{number}-{link}") for link in range(self.links))
        head = "".join(f'<a href="{href}">x</a>' for href in hrefs)
        yield f"<html><body>{head}".encode()
        noise, left = random.Random(number), self.heavy.get(number, 0)
        while left > 0:
            size = min(left, 64 * 1024)
            yield noise.randbytes(size)
            left -= size


class _Parts(httpx.AsyncByteStream):
    """Тело кусками: целиком его держит только обход."""

    def __init__(self, parts: Iterator[bytes]) -> None:
        self.parts = parts

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for part in self.parts:
            yield part


class _Heavy(httpx.AsyncBaseTransport):
    """Сайт задания `Load`; настоящий внутренний транспорт собран и лежит рядом — клиент TLS в
    замере."""

    def __init__(self, load: Load, real: httpx.AsyncBaseTransport) -> None:
        self.load, self.real = load, real

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode("ascii")
        if path == "/robots.txt":
            line = f"User-agent: *\nAllow: /\nSitemap: https://{HOST}/sitemap.xml\n"
            return _answer(request, Reply(), line.encode(), "text/plain")
        if path in SERVICE:
            kind, parts = "application/xml", self.load.sitemap()
        else:
            CLOCK.pages += 1
            if CLOCK.pages == self.load.stop_at:
                stop._requested.set()
            kind, parts = HTML, self.load.page(CLOCK.pages)
        headers = {"Content-Type": kind}
        return httpx.Response(200, headers=headers, stream=_Parts(parts), request=request)


async def peak(load: Load) -> int:
    """Пик памяти копии worker на задании, байт."""
    code, out, said = await own_process(PEAK_CHILD, load, PEAK_SECONDS)
    assert code == 0, f"проба памяти упала с кодом {code}: {said}"
    return int(out.split()[-1])


def peak_child() -> None:
    """Копия worker: главный процесс с его модулями и процесс задачи — форк, как у rq. Печать —
    пик группы контейнера, а без неё — процесса задачи, байт."""
    dbtools.ACTIVE.insert(0, os.environ[OWN_BASE])
    importlib.import_module("ai_geo_audit.worker.service")
    load: Load = pickle.load(sys.stdin.buffer)
    horse = os.fork()
    if not horse:
        os._exit(_peak_task(load))
    _pid, status, used = os.wait4(horse, 0)
    if status:
        raise SystemExit(f"процесс задачи: код {os.waitstatus_to_exitcode(status)}")
    own = used.ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    print(GROUP_PEAK.read_text("utf-8") if GROUP_PEAK.is_file() else own)


def _peak_task(load: Load) -> int:
    real = transport._public_only_transport
    install(setattr, Net({}, (), ()))
    transport._public_only_transport = lambda verify: _Heavy(load, real(verify))
    try:
        asyncio.run(task(load.audit))
    except BaseException:
        traceback.print_exc()
        return 1
    return 0


# Тело, чья копия ровно заданного размера


def _copy_size(body: bytes) -> int:
    packer = zlib.compressobj(COPY_LEVEL, zlib.DEFLATED, zlib.MAX_WBITS | 16)
    return len(packer.compress(body)) + len(packer.flush())


@lru_cache(maxsize=64)
def _sized(html: str, size: int) -> bytes:
    """Разметка с шумом в комментарии: длина шума — делением пополам, затем перебором рядом."""
    noise = base64.b64encode(random.Random(size).randbytes(size)).decode()

    def made(length: int) -> bytes:
        return f"{html}<!--{noise[:length]}-->".encode()

    low, high = 0, len(noise)
    while low < high:
        middle = (low + high) // 2
        low, high = (middle + 1, high) if _copy_size(made(middle)) < size else (low, middle)
    for length in sorted(range(max(low - 64, 0), low + 64), key=lambda near: abs(near - low)):
        if _copy_size(made(length)) == size:
            return made(length)
    raise AssertionError(f"тела с копией в {size} байт не нашлось")
