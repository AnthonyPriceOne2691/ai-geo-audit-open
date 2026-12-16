"""Свои файлы скрипта выката: запись, чтение, обход и замок одного запуска — только под своими
корнями и не по ссылке. Только стандартная библиотека.

Скрипт `deploy.py` берёт модуль из своей папки, как `worker_copies.py`; вид отказа — общий, из
`worker_copies`. Вынесен из скрипта целым классом: тесты подменяют `deploy.Files` — тот же класс.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import os
import stat
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

from worker_copies import RefusedError


class Files:
    """Единственный путь к своим файлам — запись, чтение и обход только под своими корнями и не
    по ссылке. Запись — временным файлом, сразу 600, и переименованием: обрыв прежний файл не
    портит. Операции видны тесту (`ops`)."""

    def __init__(self, roots: Sequence[Path]) -> None:
        self.roots = tuple(Path(os.path.abspath(root)) for root in roots)
        self.ops: list[tuple[str, ...]] = []

    def own(self, path: Path, *, root_itself: bool = False) -> Path:
        """Путь под своим корнем и по написанию, и по настоящему каталогу; ни корень, ни сам путь
        — не ссылка. Иначе отказ: за ссылкой может быть чужое."""
        full = Path(os.path.abspath(path))
        for root in self.roots:
            if full.is_relative_to(root) and (full != root or root_itself):
                if root.is_symlink() or full.is_symlink():
                    link = root if root.is_symlink() else full
                    raise RefusedError(f"{link} — ссылка: скрипт по ссылкам не ходит")
                parent = os.path.realpath(full if full == root else full.parent)
                if Path(parent).is_relative_to(os.path.realpath(root)):
                    return full
        raise RefusedError("путь вне своих корней: " + ", ".join(map(str, self.roots)))

    def write(self, path: Path, data: bytes, *, mode: int = 0o600) -> None:
        target = self.own(path)
        tmp = target.with_name(f".{target.name.lstrip('.')}.{os.getpid()}.tmp")  # `.env.*` (A183)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(data)
                os.fsync(out.fileno())
            os.chmod(tmp, mode)
            os.replace(tmp, target)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)
            raise
        self.ops.append(("write", str(target)))

    def _open(self, target: Path, flags: int) -> int:
        """Свой обычный файл, без ссылки и без ожидания: канал не ждёт второго конца, каталог и
        устройство не открываются — не обычный файл: отказ сразу."""
        try:
            fd = os.open(target, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        except OSError as exc:
            if exc.errno not in (errno.ENXIO, errno.EISDIR, errno.ELOOP):
                raise
            raise RefusedError(f"{target.name} — не обычный файл") from None
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise RefusedError(f"{target.name} — не обычный файл")
        os.set_blocking(fd, True)
        return fd

    @contextlib.contextmanager
    def stream(self, path: Path) -> Iterator[int]:
        """Новый свой файл, сразу 600, — дескриптор для вывода команды потоком; файл уже есть —
        отказ ОС; после — fsync и закрытие."""
        target = self.own(path)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        self.ops.append(("stream", str(target)))
        try:
            yield fd
            os.fsync(fd)
        finally:
            os.close(fd)

    @contextlib.contextmanager
    def reader(self, path: Path) -> Iterator[int]:
        """Свой обычный файл на чтение, не по ссылке, — дескриптор для входа команды."""
        fd = self._open(self.own(path), os.O_RDONLY)
        try:
            yield fd
        finally:
            os.close(fd)

    def read_bytes(self, path: Path) -> bytes:
        """Свой обычный файл целиком байтами, не по ссылке, — вход команды байт в байт."""
        chunks: list[bytes] = []
        with self.reader(path) as fd:
            while chunk := os.read(fd, 1 << 16):
                chunks.append(chunk)
        return b"".join(chunks)

    def head(self, path: Path, size: int) -> bytes:
        """Начало своего файла байтами, не по ссылке."""
        fd = self._open(self.own(path), os.O_RDONLY)
        try:
            return os.read(fd, size)
        finally:
            os.close(fd)

    def remove_dir(self, path: Path) -> None:
        """Свой каталог целиком — файлы в нём и он сам, не по ссылке; вложенный каталог — отказ
        до снятия чего-либо: у своих каталогов копий его нет."""
        target = self.own(path)
        names = self.names(target)
        for name in names:
            if stat.S_ISDIR(os.lstat(target / name).st_mode):
                raise RefusedError(f"{target.name}: внутри каталог {name} — разобрать руками")
        for name in names:
            os.unlink(target / name)
        os.rmdir(target)
        self.ops.append(("remove_dir", str(target)))

    def append(self, path: Path, text: str) -> None:
        target = self.own(path)
        fd = self._open(target, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
        with os.fdopen(fd, "a", encoding="utf-8") as out:
            out.write(text)
        self.ops.append(("append", str(target)))

    def mkdir(self, path: Path, *, mode: int = 0o700) -> None:
        """Свой каталог; права — через дескриптор самого каталога, не по ссылке."""
        target = self.own(path, root_itself=True)
        if not os.path.lexists(target):
            os.mkdir(target, mode)
            self.ops.append(("mkdir", str(target)))
        try:
            fd = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except NotADirectoryError:
            raise RefusedError(f"{target} — не каталог") from None
        try:
            os.fchmod(fd, mode)
        finally:
            os.close(fd)

    def read(self, path: Path) -> tuple[str, os.stat_result]:
        """Свой файл целиком, не по ссылке, — с правами и владельцем того же открытого файла. UTF-8
        строго и без перевода строк: байты не UTF-8 — `UnicodeDecodeError`, а не замена, `\r\n`
        остаётся — запись строк файла сервера держит прочие строки побайтно."""
        fd = self._open(self.own(path), os.O_RDONLY)
        info = os.fstat(fd)
        with os.fdopen(fd, encoding="utf-8", newline="") as source:
            return source.read(), info

    def names(self, path: Path) -> list[str]:
        """Имена в своём каталоге, не по ссылке; каталога нет — пусто, не каталог — отказ."""
        try:
            return sorted(os.listdir(self.own(path, root_itself=True)))
        except FileNotFoundError:
            return []
        except NotADirectoryError:
            raise RefusedError(f"{path.name} — не каталог") from None

    def remove(self, path: Path) -> None:
        target = self.own(path)
        os.unlink(target)
        self.ops.append(("remove", str(target)))

    def exists(self, path: Path) -> bool:
        """Есть ли свой путь — и ссылка считается."""
        return os.path.lexists(self.own(path))

    def chown(self, path: Path, uid: int) -> None:
        """Владелец своего файла — не по ссылке."""
        target = self.own(path)
        os.chown(target, uid, -1, follow_symlinks=False)
        self.ops.append(("chown", str(target)))

    def rename(self, source: Path, target: Path) -> None:
        src, dst = self.own(source), self.own(target)
        os.replace(src, dst)
        self.ops.append(("rename", str(src), str(dst)))

    def lock(self, path: Path) -> tuple[int, str]:
        """Замок одного запуска: flock на время команды и метка «процесс и время». Занят — отказ
        сразу; метка без замка — от мёртвого процесса, она возвращается как устаревшая."""
        target = self.own(path)
        fd = self._open(target, os.O_RDWR | os.O_CREAT)
        mark = os.pread(fd, 200, 0).decode(errors="replace").strip()
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            raise RefusedError(
                f"идёт выкат: {describe(mark)} — дождаться конца; ход — last"
            ) from None
        os.ftruncate(fd, 0)
        os.pwrite(fd, f"{os.getpid()} {datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}\n".encode(), 0)
        self.ops.append(("lock", str(target)))
        return fd, mark

    def unlock(self, fd: int) -> None:
        os.ftruncate(fd, 0)
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

    def lock_state(self, path: Path) -> str:
        """Идёт ли выкат — по своему замку, не трогая метку."""
        try:
            fd = self._open(self.own(path), os.O_RDONLY)
        except FileNotFoundError:
            return "выката нет"
        try:
            mark = os.pread(fd, 200, 0).decode(errors="replace").strip()
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return f"идёт выкат: {describe(mark)}"
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
        return f"устаревшая метка: {describe(mark)} — процесс не живёт" if mark else "выката нет"


def describe(mark: str) -> str:
    pid, _, since = mark.partition(" ")
    return f"процесс {pid} с {since}" if pid.isdigit() and since else "метка без процесса"
