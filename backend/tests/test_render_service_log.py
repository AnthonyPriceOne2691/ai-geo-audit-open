"""Журнал и отказы службы браузера (К4): строки журнала судятся целиком — уровень, слова и поля;
нарушение входа сессию не тратит, нарушение сессии её кончает, служба выходит сама. Сверх критериев
— без номеров; браузер — подставной, служба — в процессе теста, подставки — из
`test_render_service`."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import secrets
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
from hang_guard import WATCH, no_hang
from test_render_service import (
    ANSWER,
    AUDIT,
    FOREIGN,
    LIMITS,
    MARKUP,
    ROOT,
    SPENT,
    UID,
    VIEW,
    FakeBrowser,
    connect,
    exchange,
    first_answer,
    hello,
    kind_of,
    opened,
    replies,
    rundir,
    running,
    sock,
)

from ai_geo_audit.render import protocol, service

__all__ = ["rundir", "sock"]  # приспособления pytest — отсюда их видят тесты модуля


@pytest.fixture(autouse=True)
def watched() -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: зависшая служба падает своей причиной."""
    with no_hang(WATCH):
        yield


#: Строка журнала службы: уровень, сообщение и поля `extra` по имени.
Line = tuple[int, str, dict[str, object]]


def journal_of(caplog: pytest.LogCaptureFixture) -> list[Line]:
    """Строки журнала службы по порядку: уровень, сообщение, поля `extra`."""
    standard = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}
    return [
        (
            record.levelno,
            record.getMessage(),
            {name: value for name, value in vars(record).items() if name not in standard},
        )
        for record in caplog.records
        if record.name == service.log.name
    ]


OPENED: Line = (logging.INFO, "сессия открыта", {"audit_id": AUDIT})
OVER: Line = (logging.INFO, "сессия кончена, служба выходит", {})


def mode_of(path: Path) -> int:
    """Права файла по пути."""
    return path.stat().st_mode & 0o777


async def test_a_session_leaves_two_lines_and_no_socket(
    sock: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Сессия от входа до конца — две строки журнала: открыта, с номером аудита, и кончена; сокет
    после службы снят. Пока служба слушает, режим сокета — 0660, маска процесса — прежняя."""
    caplog.set_level(logging.INFO, logger=service.log.name)
    key = secrets.token_bytes(16)
    mask = os.umask(0o022)
    try:
        async with running(sock, key=key, browser=FakeBrowser()) as served:
            mode = mode_of(sock)
            async with opened(sock, key) as session:
                await session.render(url=ROOT, markup=MARKUP, view=VIEW)
            async with asyncio.timeout(ANSWER):
                await served
        kept = os.umask(0o022)
    finally:
        os.umask(mask)
    assert (mode, kept) == (0o660, 0o022)
    assert journal_of(caplog) == [OPENED, OVER]
    assert kind_of(sock) == "нет"


SOUND = (hello(), protocol.Session(audit_id=AUDIT))
PAGE = protocol.Render(url=ROOT, markup=MARKUP, view=VIEW)
VERSIONS = "версии протокола у worker и службы разные"
OTHER_VERSION = protocol.Hello(version=protocol.VERSION + 1, challenge=SOUND[0].challenge)


@pytest.mark.parametrize(
    ("sent", "said", "at_worker", "reason"),
    [
        pytest.param(
            (SOUND[0], PAGE),
            [protocol.Proof],
            None,
            "кадр не по схеме: после входа ждали «сессию»",
            id="render-before-session",
        ),
        pytest.param(
            (SOUND[1],),
            [],
            "ответа на вызов нет: служба закрыла соединение",
            "кадр не по схеме: первым кадром ждали «вход»",
            id="session-before-hello",
        ),
        pytest.param(
            (OTHER_VERSION,),
            [],
            f"{VERSIONS}: {protocol.VERSION} и {protocol.VERSION}",
            f"{VERSIONS}: {protocol.VERSION + 1} и {protocol.VERSION}",
            id="other-version",
        ),
    ],
)
async def test_a_broken_entry_is_logged_and_does_not_spend_the_session(
    sock: Path,
    caplog: pytest.LogCaptureFixture,
    sent: tuple[protocol.Message, ...],
    said: list[type[protocol.Message]],
    at_worker: str | None,
    reason: str,
) -> None:
    """Нарушение до сессии — строка журнала с причиной, соединение закрыто, сессия не потрачена:
    следующий worker рисует. Чужая версия — ещё и отказ с версией службы. `at_worker` — чем ответ
    службы кончается у worker."""
    caplog.set_level(logging.INFO, logger=service.log.name)
    key = secrets.token_bytes(16)
    browser = FakeBrowser()
    async with running(sock, key=key, browser=browser) as served:
        data = await exchange(sock, *sent)
        async with opened(sock, key) as session:
            await session.render(url=ROOT, markup=MARKUP, view=VIEW)
        async with asyncio.timeout(ANSWER):
            await served
    got, refusal = replies(data)
    assert [type(message) for message in got] == said
    assert refusal == at_worker
    broken: Line = (logging.WARNING, "вход оборван", {"reason": reason})
    assert journal_of(caplog) == [broken, OPENED, OVER]


async def test_two_entries_before_a_session_give_one_session(sock: Path) -> None:
    """Два worker вошли до «сессии» обоих: сессию берёт первый, приславший «сессию», второму —
    отказ «служба уже отработала сессию», его «отрисуй» не исполнено."""
    key = secrets.token_bytes(16)
    browser = FakeBrowser()
    async with running(sock, key=key, browser=browser):
        pairs = [await connect(sock) for _ in range(2)]
        for reader, writer in pairs:
            writer.write(protocol.encode(hello()))
            await writer.drain()
            assert isinstance(await first_answer(reader), protocol.Proof)
        (first, first_out), (second, second_out) = pairs
        opening = protocol.encode(SOUND[1])
        first_out.write(opening + protocol.encode(PAGE))
        head = await first.readexactly(protocol.HEADER.size)
        second_out.write(opening + protocol.encode(PAGE))
        async with asyncio.timeout(ANSWER):
            with contextlib.suppress(ConnectionResetError):
                refusal = await second.read()
        for writer in (first_out, second_out):
            writer.close()
    assert head != b""
    decoder = protocol.Decoder(protocol.Side.WORKER, LIMITS)
    decoder.feed(protocol.encode(protocol.prove(key, SOUND[0].challenge)) + refusal)
    assert isinstance(decoder.take(), protocol.Proof)
    with pytest.raises(protocol.ProtocolError, match=f"^{SPENT}$"):
        decoder.take()
    assert len(browser.drawn) == 1


class FailingBrowser(FakeBrowser):
    """Подставной Chromium, чья отрисовка бросает `error`."""

    def __init__(self, error: Exception) -> None:
        super().__init__()
        self.error = error

    async def render(self, request: protocol.Render) -> protocol.Result:
        raise self.error


async def after_session(sock: Path, browser: FakeBrowser, *messages: protocol.Message) -> bytes:
    """Служба с браузером `browser`, сессия и `messages` разом; служба кончилась сама."""
    key = secrets.token_bytes(16)
    async with running(sock, key=key, browser=browser) as served:
        data = await exchange(sock, *SOUND, *messages)
        async with asyncio.timeout(ANSWER):
            await served
    assert (browser.launches, browser.closes) == (1, 1)
    return data


async def test_a_broken_session_is_logged_with_its_reason(
    sock: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Вторая «сессия» внутри сессии — обрыв: строка журнала с причиной, браузер закрыт, служба
    кончилась."""
    caplog.set_level(logging.INFO, logger=service.log.name)
    await after_session(sock, FakeBrowser(), SOUND[1], PAGE)
    reason = "кадр не по схеме: в сессии ждали «отрисуй»"
    broken: Line = (logging.WARNING, "сессия оборвана", {"reason": reason})
    assert journal_of(caplog) == [OPENED, broken, OVER]


async def test_a_socket_error_in_a_session_is_a_broken_session(
    sock: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Сбой ввода-вывода в сессии — та же строка «сессия оборвана» со словами ОС."""
    caplog.set_level(logging.INFO, logger=service.log.name)
    await after_session(sock, FailingBrowser(OSError("труба")), PAGE)
    broken: Line = (logging.WARNING, "сессия оборвана", {"reason": "труба"})
    assert journal_of(caplog) == [OPENED, broken, OVER]


async def test_a_foreign_error_in_a_session_is_logged_with_its_traceback(
    sock: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Чужая ошибка отрисовки — строка «сессия кончилась ошибкой» с трассировкой; служба кончилась
    без исключения наружу."""
    caplog.set_level(logging.INFO, logger=service.log.name)
    await after_session(sock, FailingBrowser(RuntimeError("свой")), PAGE)
    failed: Line = (logging.ERROR, "сессия кончилась ошибкой", {})
    assert journal_of(caplog) == [OPENED, failed, OVER]
    [record] = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert record.exc_info is not None
    assert str(record.exc_info[1]) == "свой"


@pytest.mark.parametrize("case", ["another-uid", "uid-unknown"])
async def test_a_foreign_peer_is_logged_with_what_is_known(
    sock: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Соединение не от worker — строка журнала с UID пира; UID не прочитан — со словами ОС; на
    «вход» — ни байта."""
    caplog.set_level(logging.INFO, logger=service.log.name)
    fields: dict[str, object] = {"peer_uid": FOREIGN}

    def uid(raw: socket.socket) -> int:
        if case == "uid-unknown":
            raise OSError("UID пира не читается")
        return FOREIGN

    if case == "uid-unknown":
        fields = {"reason": "UID пира не читается"}
    monkeypatch.setattr(service, "peer_uid", uid)
    async with running(sock, key=secrets.token_bytes(16), browser=FakeBrowser()):
        assert await exchange(sock, hello()) == b""
    words = "соединение не от worker: UID пира не тот, обрыв до первого кадра"
    assert journal_of(caplog) == [(logging.WARNING, words, fields)]


def test_a_socket_that_does_not_bind_is_closed_and_the_mask_is_back(
    sock: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`bind` не вышел — ошибка наружу, сокет закрыт, маска процесса прежняя; вышел — очередь
    `BACKLOG`, сокет неблокирующий."""
    made: list[Spied] = []

    class Spied(socket.socket):
        queue: int | None = None

        def __init__(self, *args: object, **kwargs: object) -> None:
            super().__init__(*args, **kwargs)  # type: ignore[arg-type]
            made.append(self)

        def listen(self, backlog: int = 0, /) -> None:
            self.queue = backlog
            super().listen(backlog)

    monkeypatch.setattr(socket, "socket", Spied)
    mask = os.umask(0o022)
    try:
        with pytest.raises(OSError):
            service._listening(str(sock.parent / ("s" * 200)))
        kept = os.umask(0o022)
    finally:
        os.umask(mask)
    assert kept == 0o022
    assert [one.fileno() for one in made] == [-1]
    with service._listening(str(sock)) as listener:
        assert listener is made[1]
        assert (made[1].queue, listener.getblocking()) == (service.BACKLOG, False)
    assert service.BACKLOG == 16


class ShutGroup:
    """Группа задач, что уже кончается: новая задача в ней — падение теста."""

    def create_task(self, work: object) -> None:
        pytest.fail("соединение после конца сессии взято в работу")


async def test_a_connection_accepted_after_the_session_is_closed(sock: Path) -> None:
    """Соединение, принятое между концом сессии и снятием приёма, закрыто сразу, а не брошено
    открытым: worker видит конец потока, приём кончается."""
    key = secrets.token_bytes(16)
    uids = (UID, UID)  # worker и сама служба
    state = service._Service(key=key, uids=uids, limits=LIMITS, launch=FakeBrowser().launch)
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    ours.setblocking(False)
    with theirs:
        theirs.sendall(b"".join(map(protocol.encode, (*SOUND, protocol.End()))))
        with pytest.raises(service._SessionOverError):
            await state._visit(ours)
    with (
        service._listening(str(sock)) as listener,
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as late,
    ):
        late.connect(str(sock))
        async with asyncio.timeout(ANSWER):
            await state.accept(listener, ShutGroup())  # type: ignore[arg-type]
        late.settimeout(ANSWER)
        assert late.recv(1) == b""


class GoneLink:
    """Соединение, чей пир ушёл: отправка — сбой сокета."""

    async def send(self, message: protocol.Message) -> None:
        raise BrokenPipeError("труба")


async def test_a_refusal_to_a_gone_worker_is_not_an_error() -> None:
    """Worker ушёл, не дождавшись отказа, — служба молчит: отказ слать некому."""
    refusal = protocol.Refusal(code=protocol.RefusalCode.SPENT)
    await service._refuse(GoneLink(), refusal)  # type: ignore[arg-type]


class Volume:
    """Том, чьё содержимое читается в заданном порядке: у каталога ОС порядок свой."""

    def __init__(self, *entries: Path) -> None:
        self.entries = entries

    def iterdir(self) -> Iterator[Path]:
        yield from self.entries


def test_the_sweep_goes_on_past_a_folder_and_a_vanished_file(rundir: Path) -> None:
    """Каталог в томе и файл, исчезнувший сам между чтением и снятием, чистку не обрывают: файл
    после них снят."""
    kept, stale = rundir / "kept", rundir / "stale"
    kept.mkdir()
    stale.write_bytes(b"old")
    service._swept(Volume(kept, rundir / "gone", stale))  # type: ignore[arg-type]
    assert (kept.is_dir(), stale.exists()) == (True, False)


@pytest.mark.parametrize("target", ["closed-folder", "name-too-long"])
def test_a_link_to_an_unreadable_target_is_swept_and_the_service_listens(
    sock: Path, rundir: Path, target: str
) -> None:
    """Ссылка, чью цель процесс не прочитает, — в закрытый каталог или с именем длиннее предела —
    снята, не глядя на цель, и служба слушает: иначе том не дал бы ей стартовать до ручной
    чистки."""
    closed = rundir / "closed"
    (closed / "inside").mkdir(parents=True)
    link = sock.parent / "link"
    link.symlink_to(closed / "inside" if target == "closed-folder" else "n" * 300)
    closed.chmod(0)
    try:
        with service._listening(str(sock)):
            assert [entry.name for entry in sock.parent.iterdir()] == [sock.name]
    finally:
        closed.chmod(0o700)
    assert (closed / "inside").is_dir()


def test_the_sweep_never_takes_the_current_folder(
    rundir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Каталога тома не дали — отказ, а не чистка текущего каталога: файл в нём цел."""
    (rundir / "mine").write_bytes(b"keep")
    monkeypatch.chdir(rundir)
    with pytest.raises(AttributeError):
        service._swept(None)  # type: ignore[arg-type]
    assert (rundir / "mine").read_bytes() == b"keep"


async def test_a_socket_removed_by_someone_else_does_not_fail_the_exit(
    sock: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Файл сокета сняли раньше службы — она выходит так же, без ошибки."""
    caplog.set_level(logging.INFO, logger=service.log.name)
    key = secrets.token_bytes(16)
    async with running(sock, key=key, browser=FakeBrowser()) as served:
        async with opened(sock, key):
            await asyncio.to_thread(sock.unlink)
        async with asyncio.timeout(ANSWER):
            await served
    assert journal_of(caplog) == [OPENED, OVER]
