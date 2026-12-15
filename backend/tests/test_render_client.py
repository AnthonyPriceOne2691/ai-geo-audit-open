"""Клиент службы браузера в worker (К4): путь сокета — `lstat`: сокет, а не ссылка, иначе отказ до
соединения; UID пира — UID службы, иначе отказ до первого кадра; ответ на вызов сверяется
`hmac.compare_digest` с ключом вызывающего, не сошёлся — «служба не того поколения»; сокета нет
или служба не отвечает — «повтор поможет».

Служба — подставка теста на настоящем сокете `AF_UNIX` в коротком временном каталоге теста: на
«вход» она отвечает по своему ключу, на прочее молчит и пишет всё, что прислал клиент. UID пира —
UID процесса теста; другой UID — шов `client.peer_uid`, который тест подменяет, или ожидаемый UID
службы, не равный UID теста.

Сверх критерия — без номера: путь — файл или каталог; вход — «вход», «сессия» с номером аудита и
«конец сессии», вызов каждый раз новый; служба закрыла соединение до ответа на вызов; версии
протокола разные — названы обе; настоящий `peer_uid` у пары сокетов процесса — UID теста."""

from __future__ import annotations

import asyncio
import contextlib
import errno
import hashlib
import hmac
import os
import secrets
import shutil
import socket
import tempfile
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from hang_guard import WATCH, no_hang

from ai_geo_audit.render import client, peer, protocol
from ai_geo_audit.render import link as connection

LIMITS = protocol.Limits(first=256, frame=64 * 1024, messages=8)
UID = os.getuid()
#: UID, которого у процессов теста нет.
FOREIGN = UID + 1
AUDIT = 7
WRONG_GENERATION = "служба не того поколения"
#: Ответ подставки на вызов «входа»: кадры в ответ или `None` — закрыть соединение молча.
Answer = Callable[[bytes], bytes | None]


@pytest.fixture(autouse=True)
def watched() -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: клиент, что ждёт молчащую службу, падает своей
    причиной."""
    with no_hang(WATCH):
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


@dataclass
class Link:
    """Соединение с подставкой: байты клиента по порядку и конец соединения."""

    received: bytearray = field(default_factory=bytearray)
    over: asyncio.Event = field(default_factory=asyncio.Event)

    def messages(self) -> list[protocol.Message]:
        """Сообщения клиента по порядку."""
        decoder = protocol.Decoder(protocol.Side.SERVICE, LIMITS)
        decoder.feed(bytes(self.received))
        got: list[protocol.Message] = []
        while (message := decoder.take()) is not None:
            got.append(message)
        return got


class Stub:
    """Служба-подставка: на «вход» — `answer(вызов)`, прочие сообщения — без ответа; каждое
    соединение — в `arrivals`, когда оно кончилось."""

    def __init__(self, answer: Answer) -> None:
        self.answer = answer
        self.links: list[Link] = []
        self.arrivals: asyncio.Queue[Link] = asyncio.Queue()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        link = Link()
        self.links.append(link)
        decoder = protocol.Decoder(protocol.Side.SERVICE, LIMITS)
        try:
            while chunk := await reader.read(65536):
                link.received += chunk
                decoder.feed(chunk)
                while (message := decoder.take()) is not None:
                    if not isinstance(message, protocol.Hello):
                        continue
                    reply = self.answer(message.challenge)
                    if reply is None:
                        return
                    writer.write(reply)
                    await writer.drain()
        finally:
            writer.close()
            link.over.set()
            self.arrivals.put_nowait(link)

    async def next(self) -> Link:
        """Следующее кончившееся соединение."""
        link = await self.arrivals.get()
        await link.over.wait()
        return link


def proving(key: bytes) -> Answer:
    """Служба с ключом `key`: на вызов — HMAC-SHA256 вызова."""
    return lambda challenge: protocol.encode(protocol.prove(key, challenge))


def silent(challenge: bytes) -> bytes | None:
    """Служба закрывает соединение, не ответив на вызов."""
    return None


def other_version(step: int) -> Answer:
    """Служба другой версии протокола: на «вход» — отказ со своей версией."""
    version = protocol.VERSION + step
    refusal = protocol.Refusal(code=protocol.RefusalCode.VERSION, version=version)
    return lambda challenge: protocol.encode(refusal)


@contextlib.asynccontextmanager
async def serving(path: Path, answer: Answer) -> AsyncIterator[Stub]:
    """Подставка слушает `path`, пока идёт блок."""
    stub = Stub(answer)
    server = await asyncio.start_unix_server(stub.handle, path=str(path))
    async with server:
        yield stub


async def enter(path: Path, key: bytes, *, uid: int = UID) -> None:
    """Вход клиента с ключом `key`, ждущего UID службы `uid`, и сразу «конец сессии»; отказ —
    `client.RenderError` наружу."""
    async with client.session(path, key=key, service_uid=uid, audit_id=AUDIT, limits=LIMITS):
        pass


def as_bytes(value: object) -> bytes:
    """Аргумент сверки байтами: строку — кодом ASCII, байтовое — как есть."""
    if isinstance(value, str):
        return value.encode()
    assert isinstance(value, bytes | bytearray | memoryview)
    return bytes(value)


@pytest.mark.parametrize("target", ["socket", "nothing"])
async def test_a_link_in_place_of_the_socket_is_refused_before_connect(
    rundir: Path, target: str
) -> None:
    """Ссылка на месте пути сокета — на живой сокет службы или в никуда — отказ по `lstat` до
    соединения: причина — путь не сокет, а не «сокета нет»; у службы соединений нет. Тот же
    клиент на сам сокет соединяется: счёт соединений подставки работает."""
    key = secrets.token_bytes(16)
    real, link = rundir / "real.sock", rundir / "render.sock"
    async with serving(real, silent) as stub:
        link.symlink_to(real if target == "socket" else rundir / "gone.sock")
        with pytest.raises(client.RenderError) as refused:
            await enter(link, key)
        assert refused.value.reason == client.NOT_SOCKET
        with pytest.raises(client.RenderError):
            await enter(real, key)
        await stub.next()
    assert len(stub.links) == 1


@pytest.mark.parametrize("kind", ["file", "folder"])
async def test_a_path_that_is_not_a_socket_is_refused_before_connect(
    rundir: Path, kind: str
) -> None:
    """На месте сокета — обычный файл или каталог: отказ до соединения той же причиной."""
    path = rundir / "render.sock"
    if kind == "file":
        path.write_bytes(b"")
    else:
        path.mkdir()
    with pytest.raises(client.RenderError) as refused:
        await enter(path, secrets.token_bytes(16))
    assert refused.value.reason == client.NOT_SOCKET


@pytest.mark.parametrize("case", ["peer-is-another-user", "another-user-expected"])
async def test_a_foreign_service_uid_is_refused_before_the_first_frame(
    rundir: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """UID пира — не UID службы: пир другой (шов `client.peer_uid`) или клиент ждёт другого —
    отказ до первого кадра с причиной словами: подставка не получила ни байта. С верным UID тот
    же клиент сначала шлёт «вход»: подставка байты видит."""
    key = secrets.token_bytes(16)
    path = rundir / "render.sock"
    async with serving(path, proving(key)) as stub:
        await enter(path, key)
        sound = await stub.next()
        expected = FOREIGN if case == "another-user-expected" else UID
        if case == "peer-is-another-user":
            monkeypatch.setattr(client, "peer_uid", lambda sock: FOREIGN)
        with pytest.raises(client.RenderError) as refused:
            await enter(path, key, uid=expected)
        cut = await stub.next()
    assert isinstance(sound.messages()[0], protocol.Hello)
    assert refused.value.reason == client.FOREIGN_SERVICE
    assert cut.received == b""


async def test_another_generation_is_refused_by_compare_digest(
    rundir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Служба отвечает на вызов другим ключом — «служба не того поколения», «повтор поможет»;
    ответ службы сверяется `hmac.compare_digest`; «сессия» не ушла: у подставки — только
    «вход»."""
    key, other = secrets.token_bytes(16), secrets.token_bytes(16)
    compared: list[tuple[bytes, bytes]] = []
    real = hmac.compare_digest

    def spy(a: bytes, b: bytes) -> bool:
        compared.append((as_bytes(a), as_bytes(b)))
        return real(a, b)

    monkeypatch.setattr(hmac, "compare_digest", spy)
    path = rundir / "render.sock"
    async with serving(path, proving(other)) as stub:
        with pytest.raises(client.RenderError) as refused:
            await enter(path, key)
        link = await stub.next()
    assert (refused.value.reason, refused.value.retry) == (WRONG_GENERATION, True)
    [hello] = link.messages()
    assert isinstance(hello, protocol.Hello)
    answer = hmac.new(other, hello.challenge, hashlib.sha256).digest()
    forms = {answer, answer.hex().encode()}
    assert [pair for pair in compared if forms & set(pair)] != []


async def test_an_entry_is_hello_session_and_end_with_a_new_challenge(rundir: Path) -> None:
    """Ответ на вызов сошёлся — клиент входит: «вход» с версией протокола и вызовом в 32 байта,
    «сессия» с номером аудита, по выходу из блока — «конец сессии»; второй вход — новый вызов."""
    key = secrets.token_bytes(16)
    path = rundir / "render.sock"
    async with serving(path, proving(key)) as stub:
        await enter(path, key)
        first = await stub.next()
        await enter(path, key)
        second = await stub.next()
    hello, session, end = first.messages()
    assert isinstance(hello, protocol.Hello)
    assert (hello.version, len(hello.challenge)) == (protocol.VERSION, protocol.CHALLENGE_BYTES)
    assert (session, end) == (protocol.Session(audit_id=AUDIT), protocol.End())
    again = second.messages()[0]
    assert isinstance(again, protocol.Hello)
    assert again.challenge != hello.challenge


@pytest.mark.parametrize("case", ["no-socket", "nobody-listens"])
async def test_no_service_asks_for_a_retry(rundir: Path, case: str) -> None:
    """Сокета нет или сокет есть, но его никто не слушает, — «повтор поможет» с причиной словами:
    служба пересоздаётся сервером."""
    path = rundir / "render.sock"
    if case == "nobody-listens":
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as orphan:
            orphan.bind(str(path))
    with pytest.raises(client.RenderError) as refused:
        await enter(path, secrets.token_bytes(16))
    assert (refused.value.reason, refused.value.retry) == (client.UNREACHABLE, True)


async def test_a_service_closing_before_the_proof_asks_for_a_retry(rundir: Path) -> None:
    """Служба закрыла соединение, не ответив на вызов, — «повтор поможет», причина — ответа на
    вызов нет."""
    path = rundir / "render.sock"
    async with serving(path, silent):
        with pytest.raises(client.RenderError) as refused:
            await enter(path, secrets.token_bytes(16))
    assert refused.value.retry is True
    assert refused.value.reason.startswith(protocol.NO_PROOF)


async def test_the_client_names_both_protocol_versions(rundir: Path) -> None:
    """Служба другой версии отказывает со своей версией — у клиента «версии протокола у worker и
    службы разные: X и Y», X — его версия."""
    path = rundir / "render.sock"
    async with serving(path, other_version(3)):
        with pytest.raises(client.RenderError) as refused:
            await enter(path, secrets.token_bytes(16))
    worker, service = protocol.VERSION, protocol.VERSION + 3
    named = f"версии протокола у worker и службы разные: {worker} и {service}"
    assert refused.value.reason == named


def test_the_peer_uid_of_a_socket_pair_is_this_process_uid() -> None:
    """Настоящий `peer_uid`: у пары сокетов `AF_UNIX` процесса теста UID пира — UID теста с обеих
    сторон."""
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    with left, right:
        assert (peer.peer_uid(left), peer.peer_uid(right)) == (UID, UID)


async def refused_by(path: Path, key: bytes = b"k" * 16) -> tuple[str, bool]:
    """Причина отказа клиента целиком и «повтор поможет»; вошёл — тест падает."""
    with pytest.raises(client.RenderError) as refused:
        await enter(path, key)
    assert str(refused.value) == refused.value.reason
    return refused.value.reason, refused.value.retry


async def test_a_swapped_socket_or_service_does_not_ask_for_a_retry(
    rundir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Не сокет на месте сокета и чужой UID службы — подмена, а не сбой: повтор не поможет."""
    path = rundir / "render.sock"
    path.write_bytes(b"")
    assert await refused_by(path) == ("на месте сокета службы браузера не сокет", False)
    path.unlink()
    monkeypatch.setattr(client, "peer_uid", lambda sock: FOREIGN)
    async with serving(path, silent):
        assert await refused_by(path) == (
            "UID пира — не UID службы браузера: соединение оборвано до первого кадра",
            False,
        )


async def test_an_unreadable_path_or_peer_asks_for_a_retry_with_the_os_words(
    rundir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Путь сокета не читается, UID пира не прочитан — «недоступна» со словами ОС, «повтор
    поможет»."""
    unreachable = "служба браузера недоступна: сокета нет или его не слушают"
    (rundir / "file").write_bytes(b"")
    words = os.strerror(errno.ENOTDIR)
    assert await refused_by(rundir / "file" / "render.sock") == (f"{unreachable}: {words}", True)

    def unread(sock: socket.socket) -> int:
        raise OSError("UID пира не читается")

    monkeypatch.setattr(client, "peer_uid", unread)
    path = rundir / "render.sock"
    async with serving(path, silent):
        assert await refused_by(path) == (f"{unreachable}: UID пира не читается", True)


async def test_a_silent_service_is_given_up_after_the_entry_term(
    rundir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Служба молчит на «вход» — через срок входа «не ответила на вход», «повтор поможет»; срок —
    10 с, сокет клиента закрыт: подставка видит конец соединения."""
    assert client.ENTRY_SECONDS == 10
    monkeypatch.setattr(client, "ENTRY_SECONDS", 0.05)
    path = rundir / "render.sock"
    async with serving(path, lambda challenge: b"") as stub:
        assert await refused_by(path) == ("служба браузера не ответила на вход", True)
        assert isinstance((await stub.next()).messages()[0], protocol.Hello)


async def test_another_message_in_place_of_the_proof_is_another_generation(rundir: Path) -> None:
    """Ответ не на тот вызов — HMAC другого вызова тем же ключом — «служба не того поколения»."""
    key = secrets.token_bytes(16)
    path = rundir / "render.sock"
    stale = protocol.encode(protocol.prove(key, b"c" * protocol.CHALLENGE_BYTES))
    async with serving(path, lambda challenge: stale):
        assert await refused_by(path, key) == (WRONG_GENERATION, True)


URL, VIEW = "https://site.example/", protocol.View(width=4, height=3)
DRAWN = protocol.Result(
    outcome=protocol.Outcome.RENDERED, reason=None, marks=(), dom=b"<p>", screen=b"PNG"
)


@contextlib.asynccontextmanager
async def drawing(
    rundir: Path, *answers: bytes | None
) -> AsyncIterator[tuple[client.RenderSession, list[protocol.Message]]]:
    """Сессия клиента у подставки, что на каждое «отрисуй» отвечает следующим из `answers`; `None` —
    закрывает соединение. Второе — сообщения клиента подставке."""
    key = secrets.token_bytes(16)
    path = rundir / "render.sock"
    said: list[protocol.Message] = []
    left = list(answers)

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        decoder = protocol.Decoder(protocol.Side.SERVICE, LIMITS)
        with contextlib.closing(writer):
            while chunk := await reader.read(65536):
                decoder.feed(chunk)
                while (message := decoder.take()) is not None:
                    said.append(message)
                    answer: bytes | None = b""
                    if isinstance(message, protocol.Hello):
                        answer = protocol.encode(protocol.prove(key, message.challenge))
                    elif isinstance(message, protocol.Render):
                        answer = left.pop(0)
                    if answer is None:
                        return
                    writer.write(answer)

    async with (
        await asyncio.start_unix_server(handle, path=str(path)),
        client.session(path, key=key, service_uid=UID, audit_id=AUDIT, limits=LIMITS) as session,
    ):
        yield session, said


async def test_renders_go_one_by_one_and_are_counted(rundir: Path) -> None:
    """«Отрисуй» уходит со своими адресом, разметкой и видом, итог службы — как прислан;
    `received` — по сообщению на отрисовку, вход — не в счёте."""
    answer = protocol.encode(DRAWN)
    async with drawing(rundir, answer, answer) as (session, said):
        assert session.received == 0
        for markup in (None, "<p>"):
            assert await session.render(url=URL, markup=markup, view=VIEW) == DRAWN
        assert session.received == 2
    pages = [protocol.Render(url=URL, markup=markup, view=VIEW) for markup in (None, "<p>")]
    assert said[2:4] == pages


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        pytest.param(None, "служба браузера закрыла соединение", id="closed"),
        pytest.param(
            protocol.HEADER.pack(LIMITS.frame + 1),
            "кадр длиннее предела: 65537 байт при пределе 65536",
            id="too-long",
        ),
    ],
)
async def test_a_break_in_a_render_asks_for_a_retry(
    rundir: Path, answer: bytes | None, reason: str
) -> None:
    """Служба закрыла соединение вместо итога или нарушила протокол — отказ своими словами,
    «повтор поможет»."""
    with pytest.raises(client.RenderError) as refused:
        async with drawing(rundir, answer) as (session, _):
            await session.render(url=URL, markup=None, view=VIEW)
    assert (refused.value.reason, refused.value.retry) == (reason, True)


async def test_a_dead_connection_asks_for_a_retry_on_send_and_receive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Сбой сокета на отправке и на чтении — «закрыла соединение», «повтор поможет»; не итог в
    ответ на «отрисуй» — обрыв по схеме."""

    class Dead:
        """Соединение: отправка и чтение — сбой или сообщение из `gives`."""

        def __init__(self, *, sends: bool, gives: protocol.Message | None = None) -> None:
            self.sends, self.gives = sends, gives

        async def send(self, message: protocol.Message) -> None:
            if not self.sends:
                raise OSError("труба")

        async def receive(self) -> protocol.Message | None:
            if self.gives is None:
                raise OSError("труба")
            return self.gives

    closed = "служба браузера закрыла соединение"
    proof = protocol.prove(b"k", b"c")
    for link, reason, received in (
        (Dead(sends=False), closed, 0),
        (Dead(sends=True), closed, 0),
        (Dead(sends=True, gives=proof), "кадр не по схеме: ждали итог", 1),
    ):
        session = client.RenderSession(link)  # type: ignore[arg-type]
        with pytest.raises(client.RenderError) as refused:
            await session.render(url=URL, markup=None, view=VIEW)
        assert (refused.value.reason, refused.value.retry) == (reason, True)
        assert session.received == received


async def test_a_reset_connection_is_the_end_of_the_stream() -> None:
    """Пир закрыл соединение с непрочитанным — ядро отвечает сбросом: для чтения это конец потока, а
    не байты и не ошибка."""

    class Reset:
        async def sock_recv(self, sock: socket.socket, size: int) -> bytes:
            raise ConnectionResetError

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        link = connection.Link(sock, protocol.Decoder(protocol.Side.WORKER, LIMITS))
        assert await link._chunk(Reset()) == b""  # type: ignore[arg-type]
