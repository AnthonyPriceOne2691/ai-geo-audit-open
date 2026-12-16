"""Служба браузера (Ч4.7а, К4): `python -m ai_geo_audit.render.service`.

Слушает Unix-сокет в своём томе: том чистится при старте, режим сокета 0660 — общая группа с
worker. После `accept` UID пира — UID worker, иначе обрыв до первого кадра и строка журнала: так
обрывается и проверка здоровья compose, и любое соединение не от worker.

Вход — «вход» worker и ответ на вызов ключом поколения. Одна сессия за жизнь процесса, и она
считается с «сессии» после ответа: соединение без неё — проба, worker с другим ключом — сессию не
тратит и службу не кончает. На сессию — новый Chromium (`launch`); «отрисуй» — итог под пределом
кадра. По «концу сессии», обрыву соединения или нарушению протокола сессия кончена: браузер закрыт,
`serve` возвращается, процесс выходит. Вторая сессия — отказ «служба уже отработала сессию». Больше
отрисовок разом — больше служб со своими томами, а не больше сессий в одной.

Код службы берёт только стандартную библиотеку и пакет `render`: образ `browser` везёт лишь его;
Playwright — лениво, в `chromium`."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import replace
from pathlib import Path
from typing import Final, Protocol

from ai_geo_audit.render import journal, protocol
from ai_geo_audit.render.chromium import chromium
from ai_geo_audit.render.config import KEY_ENV, SettingsError, read
from ai_geo_audit.render.link import Link
from ai_geo_audit.render.peer import peer_uid

__all__ = [
    "FOREIGN_PEER",
    "HEALTH_PROBE",
    "KEY_ENV",
    "Browser",
    "fitted",
    "main",
    "peer_uid",
    "serve",
]

log = logging.getLogger("ai_geo_audit.render.service")

#: Строки журнала службы: соединение не от worker; вход и сессия.
FOREIGN_PEER: Final = "соединение не от worker: UID пира не тот, обрыв до первого кадра"
#: Проба здоровья compose — из контейнера службы, её же UID: обрыв до первого кадра строкой отладки,
#: не предупреждением — иначе предупреждение шло бы каждые пять секунд (мелочь 2 r4).
HEALTH_PROBE: Final = "проба здоровья: соединение от UID службы, обрыв до первого кадра"
ENTRY_BROKEN: Final = "вход оборван"
SESSION_OPENED: Final = "сессия открыта"
SESSION_BROKEN: Final = "сессия оборвана"
SESSION_FAILED: Final = "сессия кончилась ошибкой"
SESSION_OVER: Final = "сессия кончена, служба выходит"
VOLUME_FOLDER: Final = "в томе сокета каталог — оставлен"
#: Очередь соединений сокета.
BACKLOG: Final = 16
#: Маска при `bind`: режим сокета 0660 — владелец и общая группа с worker.
_SOCKET_UMASK: Final = 0o117


class Browser(Protocol):
    """Браузер сессии: отрисовка «отрисуй» в итог."""

    async def render(self, request: protocol.Render) -> protocol.Result: ...


#: Запуск браузера на сессию — асинхронный менеджер контекста.
Launch = Callable[[], AbstractAsyncContextManager[Browser]]


class _SessionOverError(Exception):
    """Сессия кончена: группа задач службы снимает приём и прочие соединения."""


def fitted(result: protocol.Result, frame: int) -> protocol.Result:
    """Итог под предел кадра: снимок длиннее — «сбой отрисовки» без байтов; DOM длиннее — обрезан
    по границе знака UTF-8 с отметкой."""
    if len(result.screen) > frame:
        failed, reason = protocol.Outcome.FAILED, protocol.Reason.SCREEN
        return protocol.Result(outcome=failed, reason=reason, marks=(), dom=b"", screen=b"")
    if len(result.dom) <= frame:
        return result
    dom = result.dom[:frame].decode("utf-8", "ignore").encode("utf-8")
    marks = tuple(dict.fromkeys((*result.marks, protocol.Mark.DOM_CUT)))
    return replace(result, dom=dom, marks=marks)


class _Service:
    """Состояние процесса службы: ключ, UID worker и свой, пределы, запуск браузера; сессия —
    одна."""

    def __init__(
        self,
        *,
        key: bytes,
        uids: tuple[int, int],
        limits: protocol.Limits,
        launch: Launch,
    ) -> None:
        self._key = key
        self._worker_uid, self._own_uid = uids
        self._limits = limits
        self._launch = launch
        self._spent = False
        self._over = False

    async def accept(self, listener: socket.socket, group: asyncio.TaskGroup) -> None:
        """Приём соединений, каждое — своей задачей, пока сессия не кончена."""
        loop = asyncio.get_running_loop()
        while True:
            conn, _ = await loop.sock_accept(listener)
            if self._over:
                conn.close()
                return
            group.create_task(self._visit(conn))

    async def _visit(self, conn: socket.socket) -> None:
        with conn:
            if not self._from_worker(conn):
                return
            link = Link(conn, protocol.Decoder(protocol.Side.SERVICE, self._limits))
            if not await self._entered(link):
                return
            await self._run(link)
            self._over = True
            raise _SessionOverError

    def _from_worker(self, conn: socket.socket) -> bool:
        """UID пира — UID worker; UID самой службы — проба здоровья: строка отладки; иной —
        предупреждение. Не worker — обрыв до первого кадра."""
        try:
            uid = peer_uid(conn)
        except OSError as error:
            log.warning(FOREIGN_PEER, extra={"reason": str(error)})
            return False
        if uid == self._worker_uid:
            return True
        if uid == self._own_uid:
            log.debug(HEALTH_PROBE)
        else:
            log.warning(FOREIGN_PEER, extra={"peer_uid": uid})
        return False

    async def _entered(self, link: Link) -> bool:
        """Вход и «сессия»; нарушение до сессии — строка журнала, сессия не потрачена."""
        try:
            return await self._enter(link)
        except protocol.VersionError as error:
            log.warning(ENTRY_BROKEN, extra={"reason": str(error)})
            await _refuse(link, protocol.Refusal(protocol.RefusalCode.VERSION, protocol.VERSION))
        except (protocol.ProtocolError, OSError) as error:
            log.warning(ENTRY_BROKEN, extra={"reason": str(error)})
        return False

    async def _enter(self, link: Link) -> bool:
        hello = await link.receive()
        if not isinstance(hello, protocol.Hello):
            return False  # соединение без кадров; иное первым разборщик не пропустит
        if self._spent:
            await _refuse(link, protocol.Refusal(protocol.RefusalCode.SPENT))
            return False
        await link.send(protocol.prove(self._key, hello.challenge))
        opened = await link.receive()
        if opened is None:
            return False  # worker ушёл после ответа: ответ не того поколения
        if not isinstance(opened, protocol.Session):
            raise protocol.ProtocolError(f"{protocol.OFF_SCHEMA}: после входа ждали «сессию»")
        if not self._claimed():
            await _refuse(link, protocol.Refusal(protocol.RefusalCode.SPENT))
            return False
        log.info(SESSION_OPENED, extra={"audit_id": opened.audit_id})
        return True

    def _claimed(self) -> bool:
        """Сессию берёт первое соединение с «сессией»: между входами разных соединений — ожидания,
        поэтому отметка ставится здесь, без уступки циклу."""
        if self._spent:
            return False
        self._spent = True
        return True

    async def _run(self, link: Link) -> None:
        """Сессия до конца: обрыв и ошибка — строка журнала; браузер закрыт в любом исходе."""
        try:
            async with self._launch() as browser:
                await self._session(link, browser)
        except (protocol.ProtocolError, OSError) as error:
            log.warning(SESSION_BROKEN, extra={"reason": str(error)})
        except Exception:
            log.exception(SESSION_FAILED)

    async def _session(self, link: Link, browser: Browser) -> None:
        while (message := await link.receive()) is not None:
            if isinstance(message, protocol.End):
                return
            if not isinstance(message, protocol.Render):
                raise protocol.ProtocolError(f"{protocol.OFF_SCHEMA}: в сессии ждали «отрисуй»")
            result = await browser.render(message)
            await link.send(fitted(result, self._limits.frame))


async def _refuse(link: Link, refusal: protocol.Refusal) -> None:
    with contextlib.suppress(OSError):
        await link.send(refusal)


def _swept(folder: Path) -> None:
    """Том сокета — чистым: прежний сокет, файлы и ссылки сняты; каталог остаётся, его имя — в
    журнале."""
    for entry in folder.iterdir():  # не `os.scandir`: без каталога тот читает текущий
        if not entry.is_symlink() and entry.is_dir():  # цель ссылки не читается
            log.warning(VOLUME_FOLDER, extra={"folder": entry.name})
            continue
        entry.unlink(missing_ok=True)


def _listening(path: str) -> socket.socket:
    """Сокет службы: том чист, режим 0660 с первого мига, `bind` и `listen` — подряд."""
    _swept(Path(path).parent)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        previous = os.umask(_SOCKET_UMASK)
        try:
            listener.bind(path)
        finally:
            os.umask(previous)
        listener.listen(BACKLOG)
        listener.setblocking(False)
    except BaseException:
        listener.close()
        raise
    return listener


async def serve(
    path: str | os.PathLike[str],
    *,
    key: bytes,
    worker_uid: int,
    limits: protocol.Limits,
    launch: Launch = chromium,
    own_uid: int | None = None,
) -> None:
    """Служба на сокете `path` до конца единственной сессии или обрыва; затем сокет снят.
    `own_uid` — UID пробы здоровья, `None` — UID процесса службы."""
    where = os.fspath(path)
    listener = _listening(where)
    uids = (worker_uid, os.getuid() if own_uid is None else own_uid)
    service = _Service(key=key, uids=uids, limits=limits, launch=launch)
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(service.accept(listener, group))
    except* _SessionOverError:
        log.info(SESSION_OVER)
    finally:
        listener.close()
        with contextlib.suppress(FileNotFoundError):
            os.unlink(where)


def main() -> None:
    """Вход процесса: журнал, настройки из окружения, служба; по концу сессии — выход с кодом 0.
    Негодные настройки — выход с причиной словами, без значений и без сокета."""
    journal.setup()
    try:
        settings = read()
    except SettingsError as refusal:
        raise SystemExit(str(refusal)) from None
    asyncio.run(
        serve(
            settings.socket,
            key=settings.key,
            worker_uid=settings.worker_uid,
            limits=settings.limits,
        )
    )


if __name__ == "__main__":
    main()
