"""Служба браузера (К4, К5): вход — по ключу поколения, ответом на вызов; одна сессия за жизнь
процесса, она считается после входа: проба здоровья и соединение не от worker её не тратят и
обрываются до первого кадра; на сессию — новый Chromium, по концу сессии процесс завершается,
файлов сессии во временных каталогах нет; разметка рисуется без единого запроса к worker.

Служба — `render/service.py` с сокетом в коротком временном каталоге теста. Тесты входа (A1433)
идут с подставным браузером — шов `launch` у `serve`: он считает запуски, отрисовки и закрытия и
не ждёт Chromium. Тесты с настоящим Chromium (A1434, A1435) помечены `chromium`: они идут в джобе
CI, где стоят группа `browser` замка и Chromium той же версии; без Playwright такой тест падает
словами, а не пропускается. UID worker и службы — UID процесса теста; другой UID — ожидаемый UID,
не равный UID теста, или шов `service.peer_uid`, который тест подменяет.

Сверх критерия — без номера: Chromium сессии — без окна и с песочницей; оборванная сессия кончает
службу; ключа нет ни в одном байте, что служба прислала за сессию; без ключа поколения в
окружении или с негодным служба не стартует."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import hmac
import importlib.util
import logging
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import zlib
from collections.abc import AsyncIterator, Awaitable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from hang_guard import WATCH, no_hang
from sandbox_flags import SANDBOX_OFF, turned_off

from ai_geo_audit.render import client, peer, protocol, service

LIMITS = protocol.Limits(first=512, frame=8 * 1024 * 1024, messages=64)
UID = os.getuid()
#: UID, которого у процессов теста нет.
FOREIGN = UID + 1
AUDIT = 7
ROOT = "https://site.example/"
MARKUP = "<h1>a</h1>"
PAGES = ("<h1>a</h1>", "<p>b</p>")
#: A1435: скрипт разметки дописывает `<h2>b</h2>`.
SCRIPTED = '<h1>a</h1><script>document.body.insertAdjacentHTML("beforeend", "<h2>b</h2>")</script>'
#: Вид подставного браузера: PNG окна строится в тесте.
VIEW = protocol.View(width=64, height=48)
#: Виды с настоящим Chromium: обычный A1435 — окно 800 × 600 CSS px; малый — для счёта процессов.
NORMAL = protocol.View(width=800, height=600)
SMALL = protocol.View(width=320, height=240)
WRONG_GENERATION = "служба не того поколения"
SPENT = "служба уже отработала сессию"
KEY_NAME = service.KEY_ENV
ENTRY = (sys.executable, "-m", "ai_geo_audit.render.service")
#: Каталог пакета `ai_geo_audit`, который импортировал тест, — и в копии, и в образе службы: модуль
#: лёгкий на импорт, тесты `chromium` идут в контейнере без базы и без conftest.
SRC = Path(service.__file__).resolve().parents[2]
#: Сроки, с: ответ службы; выход процесса службы; уход процессов Chromium; подъём сокета; опрос.
ANSWER, EXIT, GONE, START, POLL = 5, 30, 5, 30, 0.05
#: Сторож теста с настоящим Chromium, с: два процесса службы и два запуска браузера.
CHROMIUM_WATCH = 90
NO_PLAYWRIGHT = (
    "Playwright нет на машине теста: тесты `chromium` идут в джобе CI с группой `browser` замка "
    "и Chromium той же версии; на машине без них — `-m 'not chromium'`"
)
chromium = pytest.mark.chromium


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем: `WATCH` с, с настоящим Chromium — `CHROMIUM_WATCH` с. Тест с
    Chromium без Playwright на машине падает словами: пропуск спрятал бы, что служба не
    проверена."""
    real = request.node.get_closest_marker("chromium") is not None
    if real and importlib.util.find_spec("playwright") is None:
        pytest.fail(NO_PLAYWRIGHT)
    with no_hang(CHROMIUM_WATCH if real else WATCH):
        yield


@pytest.fixture
def rundir() -> Iterator[Path]:
    """Короткий временный каталог теста: путь сокета `AF_UNIX` — до 104 байт на macOS, а путь
    `tmp_path` там длиннее. После теста каталога нет."""
    folder = Path(tempfile.mkdtemp(prefix="render-"))
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture
def sock(rundir: Path) -> Path:
    """Путь сокета службы — в своём каталоге-томе: служба чистит том при старте."""
    volume = rundir / "volume"
    volume.mkdir()
    return volume / "render.sock"


def png(width: int, height: int) -> bytes:
    """Годный PNG: IHDR, IDAT с чёрными строками RGB, IEND."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = struct.pack(">I", zlib.crc32(kind + body))
        return struct.pack(">I", len(body)) + kind + body + crc

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = b"".join(b"\x00" + bytes(width * 3) for _ in range(height))
    image = chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + image


def png_size(data: bytes) -> tuple[int, int]:
    """Ширина и высота из IHDR; не PNG — тест падает."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def key_forms(key: bytes) -> list[bytes]:
    """Ключ в записях, которыми его можно положить в кадр: байты, hex, base64 обоих алфавитов."""
    forms = [key, key.hex().encode(), key.hex().upper().encode()]
    for coded in (base64.b64encode(key), base64.urlsafe_b64encode(key)):
        forms += [coded, coded.rstrip(b"=")]
    return forms


class FakeBrowser:
    """Подставной Chromium — шов `launch` у `serve`: счёт запусков и закрытий, отрисовки по
    порядку; итог — разметка как DOM и PNG окна вида. `hold` — событие, которого отрисовка ждёт;
    `drawing` — отрисовка началась."""

    def __init__(self) -> None:
        self.launches = 0
        self.closes = 0
        self.drawn: list[protocol.Render] = []
        self.hold: asyncio.Event | None = None
        self.drawing = asyncio.Event()

    @contextlib.asynccontextmanager
    async def launch(self) -> AsyncIterator[FakeBrowser]:
        self.launches += 1
        try:
            yield self
        finally:
            self.closes += 1

    async def render(self, request: protocol.Render) -> protocol.Result:
        self.drawn.append(request)
        self.drawing.set()
        if self.hold is not None:
            await self.hold.wait()
        dom = (request.markup or "").encode()
        screen = png(request.view.width, request.view.height)
        return protocol.Result(
            outcome=protocol.Outcome.RENDERED, reason=None, marks=(), dom=dom, screen=screen
        )


def kind_of(path: Path) -> str:
    """Что лежит по пути: «сокет», «другое» или «нет»."""
    if not path.exists():
        return "нет"
    return "сокет" if path.is_socket() else "другое"


async def bound(path: Path, served: asyncio.Task[None]) -> None:
    """Ждать сокета службы в процессе теста: `bind` и `listen` у `asyncio` идут подряд, без уступки
    циклу. Служба кончилась раньше — её ошибка наружу."""
    for _ in range(int(START / POLL)):
        if served.done():
            served.result()
            pytest.fail("служба кончилась, не открыв сокет")
        if kind_of(path) == "сокет":
            return
        await asyncio.sleep(POLL)
    pytest.fail(f"сокета службы нет за {START} с")


@contextlib.asynccontextmanager
async def running(
    path: Path,
    *,
    key: bytes,
    browser: FakeBrowser | None = None,
    worker_uid: int = UID,
    own_uid: int | None = None,
) -> AsyncIterator[asyncio.Task[None]]:
    """Служба в процессе теста, пока идёт блок: `serve` задачей; браузер — подставной или, без
    него, настоящий Chromium; `own_uid` — UID службы для пробы здоровья, `None` — UID процесса. В
    конце задача снята, если ещё идёт; её ошибка — наружу."""
    launch = {} if browser is None else {"launch": browser.launch}
    uids = {"worker_uid": worker_uid, "own_uid": own_uid}
    served = asyncio.create_task(service.serve(path, key=key, limits=LIMITS, **uids, **launch))
    try:
        await bound(path, served)
        yield served
    finally:
        if not served.done():
            served.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await served


def opened(
    path: Path, key: bytes, *, uid: int = UID
) -> contextlib.AbstractAsyncContextManager[client.RenderSession]:
    """Сессия клиента с ключом `key`, ждущего UID службы `uid`."""
    return client.session(path, key=key, service_uid=uid, audit_id=AUDIT, limits=LIMITS)


async def enter(path: Path, key: bytes, *, uid: int = UID) -> None:
    """Вход и сразу «конец сессии»; отказ — `client.RenderError` наружу."""
    async with opened(path, key, uid=uid):
        pass


def hello() -> protocol.Hello:
    """«Вход» worker со свежим вызовом."""
    challenge = secrets.token_bytes(protocol.CHALLENGE_BYTES)
    return protocol.Hello(version=protocol.VERSION, challenge=challenge)


async def connect(
    path: Path, *, bound: Path | None = None
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Сырое соединение со службой; `bound` — свой адрес клиента: по нему шов UID узнаёт пробу."""
    raw = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        if bound is not None:
            raw.bind(str(bound))
        raw.setblocking(False)
        await asyncio.get_running_loop().sock_connect(raw, str(path))
    except BaseException:
        raw.close()
        raise
    return await asyncio.open_unix_connection(sock=raw)


async def exchange(path: Path, *messages: protocol.Message, bound: Path | None = None) -> bytes:
    """Сырое соединение: кадры `messages` разом, затем всё, что служба прислала до закрытия; сброс
    соединения после закрытия службой — тоже конец."""
    reader, writer = await connect(path, bound=bound)
    received = bytearray()
    try:
        with contextlib.suppress(ConnectionError):
            writer.write(b"".join(map(protocol.encode, messages)))
            await writer.drain()
        async with asyncio.timeout(ANSWER):
            with contextlib.suppress(ConnectionResetError):
                while chunk := await reader.read(65536):
                    received += chunk
    finally:
        writer.close()
        with contextlib.suppress(ConnectionError):
            await writer.wait_closed()
    return bytes(received)


async def first_answer(reader: asyncio.StreamReader) -> protocol.Message:
    """Первое сообщение службы на «вход»; закрыла соединение без него — тест падает."""
    decoder = protocol.Decoder(protocol.Side.WORKER, LIMITS)
    async with asyncio.timeout(ANSWER):
        while (message := decoder.take()) is None:
            chunk = await reader.read(65536)
            assert chunk, "служба закрыла соединение без ответа на «вход»"
            decoder.feed(chunk)
    return message


def replies(data: bytes) -> tuple[list[protocol.Message], str | None]:
    """Сообщения службы по порядку и причина обрыва словами; поток кончился ровно — `None`."""
    decoder = protocol.Decoder(protocol.Side.WORKER, LIMITS)
    decoder.feed(data)
    got: list[protocol.Message] = []
    try:
        while (message := decoder.take()) is not None:
            got.append(message)
        decoder.eof()
    except protocol.ProtocolError as error:
        return got, str(error)
    return got, None


def probing(raw: socket.socket) -> int:
    """Шов `service.peer_uid`: пир с адресом пробы — UID `FOREIGN` (тест пробы здоровья ставит его
    UID службы, `own_uid`); прочие — настоящий UID пира."""
    name = raw.getpeername()
    if isinstance(name, bytes):
        name = name.decode()
    return FOREIGN if Path(name or "/").name.startswith("probe") else peer.peer_uid(raw)


def service_env(path: Path, temp: Path, key: bytes | None) -> dict[str, str]:
    """Окружение службы-процесса целиком, а не «копия плюс добавки»: пакет — из `src`, `.env` не
    читается, временный каталог — `temp`, ключ — hex, `None` — ключа нет. `HOME`,
    `PLAYWRIGHT_BROWSERS_PATH`, `RENDER_CHROMIUM_PATH` и `COVERAGE_*` проходят: по ним служба и
    Playwright находят Chromium — в образе службы это chromium Debian."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(SRC),
        "ENV_FILE": os.devnull,
        "TMPDIR": str(temp),
        "RENDER_SOCKET_PATH": str(path),
        "RENDER_WORKER_UID": str(UID),
        "RENDER_FIRST_FRAME_MAX_BYTES": str(LIMITS.first),
        "RENDER_FRAME_MAX_BYTES": str(LIMITS.frame),
        "RENDER_MESSAGES_MAX": str(LIMITS.messages),
    }
    if key is not None:
        env[KEY_NAME] = key.hex()
    passing = ("PLAYWRIGHT_BROWSERS_PATH", "RENDER_CHROMIUM_PATH", "COVERAGE_")
    return env | {name: value for name, value in os.environ.items() if name.startswith(passing)}


async def accepting(
    path: Path, process: asyncio.subprocess.Process, log: asyncio.Task[bytes]
) -> None:
    """Ждать, пока сокет службы-процесса примет соединение, — как проверка здоровья compose:
    соединение без кадров сессию не тратит. Процесс вышел раньше — падение с его выводом."""
    for _ in range(int(START / POLL)):
        if process.returncode is not None:
            text = (await log).decode(errors="replace")
            pytest.fail(f"служба вышла с кодом {process.returncode}: {text}")
        try:
            _, writer = await asyncio.open_unix_connection(str(path))
        except (FileNotFoundError, ConnectionRefusedError):
            await asyncio.sleep(POLL)
            continue
        writer.close()
        await writer.wait_closed()
        return
    pytest.fail(f"сокет службы не принял соединение за {START} с")


@contextlib.asynccontextmanager
async def spawned(path: Path, temp: Path, key: bytes) -> AsyncIterator[asyncio.subprocess.Process]:
    """Служба отдельным процессом `python -m ai_geo_audit.render.service`, пока идёт блок; сокет
    принял соединение — служба поднялась. В конце процесс снят, если жив."""
    process = await asyncio.create_subprocess_exec(
        *ENTRY,
        env=service_env(path, temp, key),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    assert process.stderr is not None
    log = asyncio.create_task(process.stderr.read())
    try:
        await accepting(path, process, log)
        yield process
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
        await log


async def exited(process: asyncio.subprocess.Process) -> int:
    """Код выхода процесса службы; не вышел за `EXIT` с — `TimeoutError`."""
    async with asyncio.timeout(EXIT):
        return await process.wait()


def processes() -> dict[int, tuple[int, str, str]]:
    """Процессы машины: PID → родитель, состояние и строка запуска; сам `ps` — не в счёте."""
    columns = ["-o", "pid=", "-o", "ppid=", "-o", "stat=", "-o", "args="]
    listing = subprocess.run(
        ["ps", "-A", "-ww", *columns], capture_output=True, text=True, check=True
    ).stdout
    found: dict[int, tuple[int, str, str]] = {}
    for line in listing.splitlines():
        pid, ppid, stat, *args = line.split(None, 3)
        found[int(pid)] = (int(ppid), stat, args[0] if args else "")
    return {pid: row for pid, row in found.items() if not row[2].startswith("ps ")}


def descendants(root: int) -> dict[int, str]:
    """Живые потомки процесса `root` на любой глубине: PID → строка запуска; зомби — не живые."""
    table = processes()
    found: dict[int, str] = {}
    parents = {root}
    while parents:
        children = {
            pid
            for pid, (ppid, stat, _) in table.items()
            if ppid in parents and not stat.startswith("Z") and pid not in found
        }
        found |= {pid: table[pid][2] for pid in children}
        parents = children
    return found


async def seen_during(work: Awaitable[object], root: int, before: set[int]) -> dict[int, str]:
    """Потомки `root`, что жили хоть раз за время `work`, кроме `before`: рендерер страницы выходит
    с закрытием её контекста, и снимок после отрисовки его может не застать (проба 2026-12-14)."""
    seen: dict[int, str] = {}
    task = asyncio.ensure_future(work)
    while not task.done():
        seen |= await asyncio.to_thread(descendants, root)
        await asyncio.wait({task}, timeout=0.02)
    await task
    seen |= descendants(root)
    return {pid: args for pid, args in seen.items() if pid not in before}


def alive(pids: set[int]) -> set[int]:
    """Кто из `pids` ещё жив; зомби — не живые."""
    return {pid for pid, (_, stat, _) in processes().items() if pid in pids and stat[:1] != "Z"}


async def gone(pids: set[int]) -> set[int]:
    """Живые из `pids` после ожидания до `GONE` с: пусто — все кончились."""
    for _ in range(int(GONE / POLL)):
        if not alive(pids):
            break
        await asyncio.sleep(POLL)
    return alive(pids)


def leftovers(temp: Path) -> list[str]:
    """Имена во временном каталоге службы."""
    return sorted(entry.name for entry in temp.iterdir())


async def test_a1433_only_the_generation_key_opens_a_session(sock: Path) -> None:
    """A1433: служба с ключом K; клиент с K2 — отказ «служба не того поколения», «повтор поможет»,
    до «сессии»: служба её не потратила — клиент с K после него входит, «отрисуй» исполнено. По
    «концу сессии» служба кончилась сама, браузер сессии — один, закрыт."""
    key, other = secrets.token_bytes(16), secrets.token_bytes(16)
    browser = FakeBrowser()
    async with running(sock, key=key, browser=browser) as served:
        with pytest.raises(client.RenderError) as refused:
            await enter(sock, other)
        async with opened(sock, key) as session:
            drawn = await session.render(url=ROOT, markup=MARKUP, view=VIEW)
        async with asyncio.timeout(ANSWER):
            await served
    assert (refused.value.reason, refused.value.retry) == (WRONG_GENERATION, True)
    assert (drawn.outcome, drawn.dom) == (protocol.Outcome.RENDERED, MARKUP.encode())
    assert [request.markup for request in browser.drawn] == [MARKUP]
    assert (browser.launches, browser.closes) == (1, 1)


async def test_a1433_a_second_session_is_refused(sock: Path) -> None:
    """A1433: вторая сессия к той же службе после входа первой — отказ «служба уже отработала
    сессию», «отрисуй» не исполнено: и у клиента, и у сырого соединения, что шлёт «вход»,
    «сессию» и «отрисуй» разом. Первая сессия идёт дальше: её следующая отрисовка исполнена."""
    key = secrets.token_bytes(16)
    browser = FakeBrowser()
    page = protocol.Render(url=ROOT, markup="<p>2</p>", view=VIEW)
    async with running(sock, key=key, browser=browser), opened(sock, key) as first:
        await first.render(url=ROOT, markup=MARKUP, view=VIEW)
        raw = await exchange(sock, hello(), protocol.Session(audit_id=AUDIT + 1), page)
        with pytest.raises(client.RenderError) as refused:
            async with opened(sock, key) as second:
                await second.render(url=ROOT, markup=MARKUP, view=VIEW)
        drawn_before = len(browser.drawn)
        drawn = await first.render(url=ROOT, markup="<p>3</p>", view=VIEW)
    got, reason = replies(raw)
    assert reason == SPENT
    assert [message for message in got if isinstance(message, protocol.Result)] == []
    assert refused.value.reason == SPENT
    assert drawn_before == 1
    assert drawn.dom == b"<p>3</p>"
    assert [request.markup for request in browser.drawn] == [MARKUP, "<p>3</p>"]
    assert browser.launches == 1


@pytest.mark.parametrize("waits", ["service-for-another-worker", "client-for-another-service"])
async def test_a1433_a_foreign_peer_is_cut_before_the_first_frame(
    sock: Path, caplog: pytest.LogCaptureFixture, waits: str
) -> None:
    """A1433: служба ждёт UID worker, не равный UID теста, и UID теста — не её собственный, —
    соединение обрывается до первого кадра: на «вход» — ни байта, у клиента — «повтор поможет», в
    журнале службы — предупреждение с причиной словами, отрисовок нет. Клиент ждёт UID службы, не
    равный UID теста, — отказ клиента до первого кадра с причиной словами; служба сессию не
    потратила: клиент с верным UID рисует."""
    caplog.set_level(logging.INFO)
    key = secrets.token_bytes(16)
    browser = FakeBrowser()
    if waits == "service-for-another-worker":
        async with running(sock, key=key, browser=browser, worker_uid=FOREIGN, own_uid=FOREIGN + 1):
            silence = await exchange(sock, hello())
            with pytest.raises(client.RenderError) as refused:
                await enter(sock, key)
        assert silence == b""
        assert refused.value.retry is True
        named = [r for r in caplog.records if service.FOREIGN_PEER in r.getMessage()]
        assert named != [] and {r.levelno for r in named} == {logging.WARNING}
        assert browser.drawn == []
    else:
        async with running(sock, key=key, browser=browser):
            with pytest.raises(client.RenderError) as refused:
                await enter(sock, key, uid=FOREIGN)
            async with opened(sock, key) as session:
                await session.render(url=ROOT, markup=MARKUP, view=VIEW)
        assert refused.value.reason == client.FOREIGN_SERVICE
        assert len(browser.drawn) == 1


async def test_a1433_a_health_probe_does_not_spend_the_session(
    sock: Path, rundir: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1433: соединение с UID не worker — проба здоровья — до сессии и во время отрисовки:
    обрыв до первого кадра, на «вход» — ни байта; сессию не тратит: сессия с ключом после первой
    пробы идёт, отрисовка во время второй не прервана. UID пробы — шов `service.peer_uid`: пир,
    привязанный к адресу пробы, — UID самой службы, как у проверки здоровья из её контейнера;
    предупреждения о чужом пире нет — только строка отладки на каждую пробу (мелочь 2 r4)."""
    caplog.set_level(logging.DEBUG, logger="ai_geo_audit.render.service")
    monkeypatch.setattr(service, "peer_uid", probing)
    key = secrets.token_bytes(16)
    browser = FakeBrowser()
    browser.hold = asyncio.Event()
    async with running(sock, key=key, browser=browser, own_uid=FOREIGN) as served:
        before = await exchange(sock, hello(), bound=rundir / "probe-1")
        async with opened(sock, key) as session:
            drawing = asyncio.create_task(session.render(url=ROOT, markup=MARKUP, view=VIEW))
            await browser.drawing.wait()
            during = await exchange(sock, hello(), bound=rundir / "probe-2")
            browser.hold.set()
            drawn = await drawing
        async with asyncio.timeout(ANSWER):
            await served
    assert (before, during) == (b"", b"")
    assert drawn.outcome == protocol.Outcome.RENDERED
    assert (browser.launches, len(browser.drawn)) == (1, 1)
    said = [(r.levelno, r.getMessage()) for r in caplog.records]
    assert [m for m in said if service.FOREIGN_PEER in m[1]] == []
    probes = [level for level, message in said if message == service.HEALTH_PROBE]
    assert probes == [logging.DEBUG] * 2


@chromium
async def test_a1434_each_session_gets_a_new_process_and_browser(sock: Path, rundir: Path) -> None:
    """A1434: сессия аудита — отрисовка двух страниц и «конец сессии» — процесс службы завершился
    сам, кодом 0; процессов его Chromium нет, файлов сессии во временном каталоге нет. Новый
    процесс с новым ключом: ключ прежнего поколения — «служба не того поколения»; сессию с новым
    ключом ведёт новый процесс с новым Chromium — ни одного процесса первой сессии."""
    temp = rundir / "temp"
    temp.mkdir()
    first_key, second_key = secrets.token_bytes(16), secrets.token_bytes(16)
    async with spawned(sock, temp, first_key) as first:
        async with opened(sock, first_key) as session:
            outcomes = [
                (await session.render(url=ROOT, markup=markup, view=SMALL)).outcome
                for markup in PAGES
            ]
            first_browser = descendants(first.pid)
        assert await exited(first) == 0
    assert outcomes == [protocol.Outcome.RENDERED] * len(PAGES)
    assert first_browser != {}
    assert await gone(set(first_browser)) == set()
    assert leftovers(temp) == []
    async with spawned(sock, temp, second_key) as second:
        with pytest.raises(client.RenderError) as old:
            await enter(sock, first_key)
        async with opened(sock, second_key) as session:
            drawn = await session.render(url=ROOT, markup=PAGES[0], view=SMALL)
            second_browser = descendants(second.pid)
        assert await exited(second) == 0
    assert old.value.reason == WRONG_GENERATION
    assert drawn.outcome == protocol.Outcome.RENDERED
    assert second.pid != first.pid
    assert second_browser != {}
    assert set(second_browser) & set(first_browser) == set()
    assert await gone(set(second_browser)) == set()
    assert leftovers(temp) == []


@chromium
async def test_a1435_markup_is_rendered_without_a_single_request(sock: Path) -> None:
    """A1435: «отрисуй» разметки `<h1>a</h1>` со скриптом, который дописывает `<h2>b</h2>`, в
    обычном виде — служба отдаёт разметку браузеру как документ: исход «отрисована», DOM несёт
    `<h2>b</h2>`, снимок первого экрана — PNG размера окна вида; сообщений службы за сессию —
    одно, итог: «дай» — 0."""
    key = secrets.token_bytes(16)
    async with running(sock, key=key), opened(sock, key) as session:
        drawn = await session.render(url=ROOT, markup=SCRIPTED, view=NORMAL)
        received = session.received
    assert drawn.outcome == protocol.Outcome.RENDERED
    assert "<h2>b</h2>" in drawn.dom.decode("utf-8")
    assert png_size(drawn.screen) == (NORMAL.width, NORMAL.height)
    assert received == 1


@chromium
async def test_chromium_of_a_session_runs_headless_with_its_sandbox(sock: Path) -> None:
    """К5: Chromium сессии — без окна, песочница включена: среди процессов, что служба подняла на
    сессию, есть рендерер и `--headless`, и ни у одного нет флага, что выключает песочницу или её
    часть (`SANDBOX_OFF`); по концу сессии их нет."""
    key = secrets.token_bytes(16)
    before = set(descendants(os.getpid()))
    async with running(sock, key=key), opened(sock, key) as session:
        work = session.render(url=ROOT, markup=MARKUP, view=SMALL)
        raised = await seen_during(work, os.getpid(), before)
    assert [args for args in raised.values() if "--type=renderer" in args] != []
    assert [args for args in raised.values() if "--headless" in args] != []
    assert [args for args in raised.values() if turned_off(args)] == []
    assert await gone(set(raised)) == set()


def test_sandbox_flags_are_matched_as_whole_words() -> None:
    """Флаг песочницы — отдельным словом: `--no-zygote-sandbox` второго zygote Chromium — не
    `--no-zygote`; сам флаг, со значением и в кавычках исходника — найден."""
    zygote = "/usr/lib/chromium/chromium --type=zygote --no-zygote-sandbox --headless"
    assert turned_off(zygote) == []
    assert turned_off("chromium --no-zygote --headless") == ["--no-zygote"]
    assert turned_off('args = ["--no-sandbox=1"]') == ["--no-sandbox"]
    assert turned_off(" ".join(SANDBOX_OFF)) == list(SANDBOX_OFF)


def test_nothing_in_the_service_turns_the_sandbox_off() -> None:
    """Песочница — константа службы: ни ключа настроек, ни флага запуска, что её выключает или
    режет; Playwright получает `chromium_sandbox=True` литералом и только так. Раннер CI без
    пространств имён пользователя чинится настройкой раннера в джобе, а не переключателем в
    службе."""
    config = importlib.import_module("ai_geo_audit.config")
    package = Path(service.__file__).parent
    text = "\n".join(path.read_text(encoding="utf-8") for path in sorted(package.glob("*.py")))
    assert [name for name in config.env_names() if "SANDBOX" in name.upper()] == []
    assert turned_off(text) == []
    assert re.findall(r"chromium_sandbox\s*=\s*([^,)\s]+)", text) == ["True"]


def test_the_service_takes_the_key_from_one_name() -> None:
    """Ключ поколения служба берёт из одного имени окружения — `RENDER_GENERATION_KEY`; то же имя
    у правил стека и сброса сервера сверяет Ч4.7а2."""
    assert service.KEY_ENV == "RENDER_GENERATION_KEY"


def test_the_volume_is_swept_at_start_and_a_folder_stays(
    sock: Path, rundir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Том сокета на старте службы: прежний файл и ссылка на файл вне тома сняты, цель ссылки
    цела; каталог в томе остаётся, его имя — в журнале; служба слушает. Каталог в томе старт не
    роняет: иначе пересозданная служба падала бы так же до ручной чистки тома."""
    outside = rundir / "outside"
    outside.write_bytes(b"keep")
    volume = sock.parent
    (volume / "stale").write_bytes(b"old")
    (volume / "link").symlink_to(outside)
    (volume / "kept").mkdir()
    caplog.set_level(logging.WARNING, logger=service.log.name)
    listener = service._listening(str(sock))
    try:
        assert kind_of(sock) == "сокет"
    finally:
        listener.close()
    assert sorted(entry.name for entry in volume.iterdir()) == ["kept", sock.name]
    assert outside.read_bytes() == b"keep"
    said = [r for r in caplog.records if r.getMessage() == service.VOLUME_FOLDER]
    assert [getattr(record, "folder", None) for record in said] == ["kept"]


async def test_a_dropped_session_ends_the_service(sock: Path) -> None:
    """Worker вошёл, открыл сессию и оборвал соединение без «конца сессии» — служба кончается
    сама: сессия потрачена, браузер сессии закрыт."""
    key = secrets.token_bytes(16)
    browser = FakeBrowser()
    async with running(sock, key=key, browser=browser) as served:
        reader, writer = await connect(sock)
        writer.write(protocol.encode(hello()))
        await writer.drain()
        assert isinstance(await first_answer(reader), protocol.Proof)
        writer.write(protocol.encode(protocol.Session(audit_id=AUDIT)))
        await writer.drain()
        writer.close()
        await writer.wait_closed()
        async with asyncio.timeout(ANSWER):
            await served
    assert browser.closes == browser.launches


async def test_the_key_never_leaves_the_service(sock: Path) -> None:
    """Всё, что служба прислала за сессию, — ответ на вызов и итог — без ключа поколения ни
    байтами, ни hex, ни base64; ответ — HMAC-SHA256 вызова на ключе."""
    key = secrets.token_bytes(16)
    entry = hello()
    page = protocol.Render(url=ROOT, markup=MARKUP, view=VIEW)
    session = protocol.Session(audit_id=AUDIT)
    async with running(sock, key=key, browser=FakeBrowser()) as served:
        data = await exchange(sock, entry, session, page, protocol.End())
        async with asyncio.timeout(ANSWER):
            await served
    assert [form for form in key_forms(key) if form in data] == []
    got, reason = replies(data)
    assert reason is None
    proof, drawn = got
    assert isinstance(proof, protocol.Proof)
    assert isinstance(drawn, protocol.Result)
    assert hmac.compare_digest(proof.mac, hmac.new(key, entry.challenge, hashlib.sha256).digest())


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(None, id="missing"),
        pytest.param("", id="empty"),
        pytest.param("zz" * 16, id="not-hex"),
        pytest.param("ab" * 8, id="short"),
    ],
)
async def test_the_service_does_not_start_without_a_key(
    sock: Path, rundir: Path, value: str | None
) -> None:
    """Ключа поколения в окружении нет или он негоден — служба не стартует: код выхода не 0,
    причина словами с именем ключа, значения в выводе нет, сокета нет."""
    temp = rundir / "temp"
    temp.mkdir()
    env = service_env(sock, temp, None)
    if value is not None:
        env[KEY_NAME] = value
    process = await asyncio.create_subprocess_exec(
        *ENTRY,
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    async with asyncio.timeout(EXIT):
        out, err = await process.communicate()
    text = (out + err).decode(errors="replace")
    assert process.returncode != 0
    assert KEY_NAME in text
    assert not value or value not in text
    assert kind_of(sock) == "нет"


def drawn(dom: bytes = b"", screen: bytes = b"", **changes: object) -> protocol.Result:
    """Итог «отрисована» с байтами DOM и снимка; `changes` — прочие поля."""
    whole = protocol.Result(
        outcome=protocol.Outcome.RENDERED, reason=None, marks=(), dom=dom, screen=screen
    )
    return replace(whole, **changes)  # type: ignore[arg-type]


def test_a_result_within_the_frame_goes_as_it_is() -> None:
    """DOM и снимок ровно в предел кадра — итог тот же, без отметок."""
    whole = drawn(dom=b"d" * 10, screen=b"s" * 10)
    assert service.fitted(whole, 10) == whole


def test_a_screen_over_the_frame_is_a_failed_render_without_bytes() -> None:
    """Снимок длиннее предела кадра на байт — «сбой отрисовки» с причиной «снимок», без байтов и
    отметок: ни DOM, ни половины снимка worker не получает."""
    cut = service.fitted(drawn(dom=b"d", screen=b"s" * 11), 10)
    assert cut == protocol.Result(
        outcome=protocol.Outcome.FAILED,
        reason=protocol.Reason.SCREEN,
        marks=(),
        dom=b"",
        screen=b"",
    )


def test_a_dom_over_the_frame_is_cut_at_a_character_with_one_mark() -> None:
    """DOM длиннее предела — обрезан по границе знака UTF-8 с отметкой «DOM обрезан»; снимок,
    исход и причина — прежние; отметка одна, даже если уже стояла."""
    long = drawn(dom="абвгд".encode(), screen=b"s")  # 10 байт, знак — 2
    once = service.fitted(long, 9)
    assert once == drawn(dom="абвг".encode(), screen=b"s", marks=(protocol.Mark.DOM_CUT,))
    twice = service.fitted(replace(long, marks=(protocol.Mark.DOM_CUT,)), 9)
    assert twice == once
