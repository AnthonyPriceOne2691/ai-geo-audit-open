"""Прокси хоста для скрипта выката — свои файлы на машине, шаблон и пароль сайта: сборка файла
прокси из шаблона, проверка файла паролей (права, владельцы, вид каждой записи, пустой пароль),
`proxy password` и `proxy forget-password`. Только стандартная библиотека.

Скрипт `deploy.py` берёт модуль из своей папки, как `worker_copies.py`; вид отказа — общий, из
`worker_copies`. Внешние команды — через исполнитель скрипта: значения только stdin, в
аргументах пароля нет. Свои файлы прокси лежат вне корней скрипта — в каталогах nginx, общих с
другими сервисами машины; модуль пишет только свои пути из `Places`, временным файлом и
переименованием, не по ссылке.
"""

from __future__ import annotations

import contextlib
import os
import pwd
import re
import secrets
import stat
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from worker_copies import RefusedError

#: Запись файла паролей — одна общая на сайт.
USER = "ai-geo-audit"
#: Подстановки шаблона прокси: имя сайта и адрес web на петле.
SITE_MARK, WEB_MARK = "@SITE@", "@WEB@"
MARK_RE = re.compile(r"@[A-Z_]+@")
#: Подстановки шаблона: имя сайта — метки домена через точку, адрес web — петля и порт.
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
SITE_RE = re.compile(rf"(?:{LABEL}\.)+{LABEL}")
WEB_RE = re.compile(r"127\.0\.0\.1:([1-9][0-9]{0,4})")
#: Годные виды хеша: bcrypt и apr1. DES — 13 знаков без «$».
BCRYPT_RE = re.compile(r"\$2[aby]\$([0-9]{2})\$[./A-Za-z0-9]{53}")
#: Предел цены bcrypt: Basic nginx сверяет хеш на каждом запросе в рабочем процессе, общем с
#: чужими сайтами машины; длину перебору держит пароль от 24 знаков.
MAX_COST = 7
APR1_RE = re.compile(r"\$apr1\$[./A-Za-z0-9]{1,8}\$[./A-Za-z0-9]{22}")
DES_RE = re.compile(r"[./A-Za-z0-9]{13}")
#: Пароль сайта: 24 байта случайности — 32 знака base64url.
PASSWORD_BYTES = 24
#: Цена bcrypt — умолчание `htpasswd -B`: проверка на каждом запросе через прокси.
BCRYPT_COST = "5"
HTPASSWD_TIMEOUT = 30.0
NO_FILE = "файла паролей нет — сначала `proxy password`"
NOT_FILE = "файл паролей — не обычный файл"


def user_cli() -> Path:
    """Общий файл certbot пользователя процесса: дом — из учётной записи, как у исполнителя
    команд, а не из окружения оператора (под sudo там его дом)."""
    home = Path(pwd.getpwuid(os.geteuid()).pw_dir)
    return home / ".config" / "letsencrypt" / "cli.ini"


@dataclass(frozen=True)
class Places:
    """Свои файлы прокси на машине; тесты подставляют временный каталог."""

    site: Path = Path("/etc/nginx/sites-available/ai-geo-audit")
    enabled: Path = Path("/etc/nginx/sites-enabled/ai-geo-audit")
    snippet: Path = Path("/etc/nginx/snippets/ai-geo-audit-headers.conf")
    passwords: Path = Path("/etc/nginx/ai-geo-audit.htpasswd")
    acme: Path = Path("/var/www/ai-geo-audit-acme")
    plain: Path = Path("/etc/ai-geo-audit/site-password")
    certbot: Path = Path("/etc/ai-geo-audit/certbot.ini")
    letsencrypt: Path = Path("/etc/letsencrypt")
    user_cli: Path = field(default_factory=user_cli)


class Ran(Protocol):
    """Итог внешней команды — как `Result` скрипта выката."""

    @property
    def code(self) -> int: ...

    @property
    def out(self) -> str: ...

    @property
    def err(self) -> str: ...


class Runner(Protocol):
    """Исполнитель скрипта выката: список без оболочки, предел, данные — stdin."""

    def run(
        self, argv: Sequence[str], *, timeout: float = ..., stdin: bytes | None = None
    ) -> Ran: ...


def build(template: str, site: str, web: str) -> str:
    """Файл прокси из шаблона: имя сайта — только имя домена, адрес web — только петля и порт:
    `;`, `}`, пробел и перевод строки в файл nginx не попадут. Оставшаяся подстановка — отказ с
    именем."""
    if not SITE_RE.fullmatch(site) or len(site) > 253:
        raise RefusedError("файл прокси: имя сайта — не имя домена")
    port = WEB_RE.fullmatch(web)
    if not port or int(port[1]) > 65535:
        raise RefusedError("файл прокси: адрес web — не 127.0.0.1:<порт>")
    text = template.replace(SITE_MARK, site).replace(WEB_MARK, web)
    if left := sorted(set(MARK_RE.findall(text))):
        raise RefusedError(f"файл прокси: осталась подстановка {', '.join(left)}")
    return text


def hash_kind(hashed: str) -> str:
    """Изъян вида хеша записи словами; годный bcrypt не дороже `MAX_COST` или apr1 — пусто."""
    if bcrypt := BCRYPT_RE.fullmatch(hashed):
        dear = int(bcrypt[1]) > MAX_COST
        return f"bcrypt дороже {MAX_COST} — дорого для общего nginx" if dear else ""
    if APR1_RE.fullmatch(hashed):
        return ""
    if hashed.startswith("{PLAIN}"):
        return "открытый текст {PLAIN}"
    if hashed.startswith(("{SHA}", "{SSHA}")):
        return "{SHA} или {SSHA}"
    if DES_RE.fullmatch(hashed):
        return "хеш DES"
    return "вид хеша — не bcrypt и не apr1"


def file_problems(path: Path, *, uid: int, gid: int) -> list[str]:
    """Файл паролей: обычный файл, не ссылка; права 640; владелец root, группа nginx."""
    try:
        found = os.stat(path, follow_symlinks=False)
    except FileNotFoundError:
        return [NO_FILE]
    if not stat.S_ISREG(found.st_mode):
        return [NOT_FILE]
    mode = stat.S_IMODE(found.st_mode)
    return [
        *[f"права файла паролей {mode:o} — нужны 640"] * (mode != 0o640),
        *["владелец файла паролей — не root"] * (found.st_uid != uid),
        *["группа файла паролей — не группа nginx"] * (found.st_gid != gid),
    ]


def password_problems(places: Places, runner: Runner, *, uid: int, gid: int) -> list[str]:
    """Изъяны файла паролей словами, без значений записей: файл, права и владельцы, вид каждой
    записи; пустой пароль не должен проходить `htpasswd -vb`. Пусто — файл годен."""
    problems = file_problems(places.passwords, uid=uid, gid=gid)
    if problems and problems[0] in (NO_FILE, NOT_FILE):
        return problems
    rows = [row for row in places.passwords.read_text(encoding="utf-8").splitlines() if row]
    if not rows:
        return [*problems, "файл паролей пуст"]
    for number, row in enumerate(rows, 1):
        name, colon, hashed = row.partition(":")
        if not colon:
            problems.append(f"запись {number}: нет «:»")
            continue
        if kind := hash_kind(hashed):
            problems.append(f"запись {number}: {kind}")
        argv = ("htpasswd", "-vb", str(places.passwords), name, "")
        if runner.run(argv, timeout=HTPASSWD_TIMEOUT).code == 0:
            problems.append(f"запись {number}: пустой пароль подходит")
    return problems


def put(path: Path, data: bytes, *, mode: int, uid: int, gid: int) -> None:
    """Свой файл — временным рядом, права и владельцы до переименования; не по ссылке: ни файл,
    ни каталог над ним. `gid` -1 — группа процесса, как у нового файла."""
    if path.is_symlink() or path.parent.is_symlink():
        raise RefusedError(f"{path} — ссылка: скрипт по ссылкам не ходит")
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            os.fchown(out.fileno(), uid, gid)
            os.fchmod(out.fileno(), mode)
            os.fsync(out.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        raise


def need_folder(path: Path) -> None:
    """Каталог своих файлов вне nginx заводит `env-init`: нет его — отказ словами до записи."""
    if not path.parent.is_dir():
        raise RefusedError(f"каталога {path.parent} нет — сначала env-init")


def make_password(
    places: Places, runner: Runner, *, uid: int, gid: int, replace: bool = False
) -> str:
    """`proxy password`: пароль не короче 24 знаков; хеш bcrypt — `htpasswd -niB` с паролем
    через stdin; открытый текст — файлом 600 root, затем файл паролей 640 root и группы nginx.
    Пароль уже есть — отказ, ничего не перезаписано; `replace` — смена поверх прежних."""
    if not replace and (places.passwords.exists() or places.plain.exists()):
        raise RefusedError("пароль сайта уже есть — ничего не перезаписано")
    need_folder(places.plain)
    password = secrets.token_urlsafe(PASSWORD_BYTES)
    argv = ("htpasswd", "-niB", "-C", BCRYPT_COST, USER)
    done = runner.run(argv, timeout=HTPASSWD_TIMEOUT, stdin=password.encode())
    if done.code:
        raise RefusedError(f"htpasswd: код {done.code} — пароль сайта не создан")
    row = done.out.strip()
    name, _, hashed = row.partition(":")
    if name != USER or "\n" in row or hash_kind(hashed):
        raise RefusedError("htpasswd дал не bcrypt и не apr1 своей записи — пароль не создан")
    put(places.plain, f"{password}\n".encode(), mode=0o600, uid=uid, gid=-1)
    put(places.passwords, f"{row}\n".encode(), mode=0o640, uid=uid, gid=gid)
    return "пароль сайта создан — перенести владельцу"


def forget_password(places: Places) -> str:
    """`proxy forget-password`: открытый текст пароля снят после переноса владельцу; файл паролей
    остаётся."""
    if places.plain.is_symlink():
        raise RefusedError(f"{places.plain} — ссылка: скрипт по ссылкам не ходит")
    try:
        places.plain.unlink()
    except FileNotFoundError:
        return "открытого текста пароля сайта нет"
    return "открытый текст пароля сайта снят"
