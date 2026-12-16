"""Прокси хоста для скрипта выката — клиент проб `verify --proxy` и код чужого сайта для сверки
`proxy install`. Только стандартная библиотека.

Запрос идёт на адрес машины, имя сайта — в SNI и `Host`: так прокси выбирает наш блок, как для
браузера, а проба не зависит от DNS. Рукопожатие — одной версией TLS; молчащий клиент меряет,
через сколько прокси закрывает соединение. Тесты зовут те же функции без TLS (`secure=False`).
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import socket
import ssl
import time
import warnings
from dataclasses import dataclass
from datetime import UTC, datetime

TIMEOUT = 20.0
VERSIONS = {
    "1.1": ssl.TLSVersion.TLSv1_1,
    "1.2": ssl.TLSVersion.TLSv1_2,
    "1.3": ssl.TLSVersion.TLSv1_3,
}
#: Отказ версии — только оповещение сервера «не та версия». Обрыв, чужой сертификат, порт без
#: TLS (WRONG_VERSION_NUMBER) — не отказ.
VERSION_REFUSED = ("TLSV1_ALERT_PROTOCOL_VERSION",)
#: Сервер выбрал версию ниже предложенной — не отказ, а старая версия у сервера.
SERVER_BELOW = "UNSUPPORTED_PROTOCOL"
#: Клиент сам не собрал приветствие этой версии — не отказ прокси.
CLIENT_CANNOT = (
    "NO_PROTOCOLS_AVAILABLE",
    "NO_SUITABLE_SIGNATURE_ALGORITHM",
    "NO_CIPHERS_AVAILABLE",
)
CANNOT = "клиент не умеет"
#: Имя, которого на машине нет (RFC 6761): на него отвечает сервер по умолчанию.
UNKNOWN = "unknown.invalid"
DATE_FORMAT = "%b %d %H:%M:%S %Y %Z"


@dataclass(frozen=True)
class Target:
    """Куда идут пробы: адрес машины, имя сайта, порты; `cafile` — сертификат стенда, без него —
    общие корни системы; `secure=False` — тесты без TLS."""

    site: str
    address: str = "127.0.0.1"
    tls_port: int = 443
    plain_port: int = 80
    cafile: str | None = None
    secure: bool = True


@dataclass(frozen=True)
class Answer:
    status: int
    headers: tuple[tuple[str, str], ...]
    body: bytes

    def all(self, name: str) -> list[str]:
        return [value for key, value in self.headers if key.lower() == name.lower()]

    def one(self, name: str) -> str | None:
        """Значение заголовка, если он ровно один; нет или повторён — None."""
        found = self.all(name)
        return found[0] if len(found) == 1 else None


@dataclass(frozen=True)
class Shake:
    """Итог рукопожатия: `done` — прошло; False — сервер ответил отказом версии или выбрал версию
    ниже предложенной (`below`); None — до ответа о версии не дошло. `why` — причина сбоя."""

    done: bool | None
    cipher: str = ""
    names: tuple[str, ...] = ()
    until: datetime | None = None
    why: str = ""
    below: bool = False


def context(target: Target, version: ssl.TLSVersion | None = None) -> ssl.SSLContext:
    ctx = ssl.create_default_context(cafile=target.cafile)
    if version is not None:
        with warnings.catch_warnings():
            # 1.1 устарела и в Python: проба нарочно её предлагает — отказ должен дать прокси.
            warnings.simplefilter("ignore", DeprecationWarning)
            ctx.minimum_version = ctx.maximum_version = version
    if version == ssl.TLSVersion.TLSv1_1:
        # Клиент OpenSSL 3 сам не предлагает 1.1 на уровне защиты по умолчанию: отказ должен
        # прийти от прокси, а не от клиента.
        ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
    return ctx


def connect(
    target: Target, *, tls: bool = True, ctx: ssl.SSLContext | None = None
) -> socket.socket:
    port = target.tls_port if tls else target.plain_port
    raw = socket.create_connection((target.address, port), timeout=TIMEOUT)
    if not (tls and target.secure):
        return raw
    try:
        return (ctx or context(target)).wrap_socket(raw, server_hostname=target.site)
    except BaseException:
        raw.close()
        raise


def request_bytes(
    target: Target, method: str, path: str, headers: tuple[tuple[str, str], ...], body: bytes
) -> bytes:
    lines = [f"{method} {path} HTTP/1.1", f"Host: {target.site}", "Connection: close"]
    lines += [f"{name}: {value}" for name, value in headers]
    if body:
        lines.append(f"Content-Length: {len(body)}")
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body


def ask(
    target: Target,
    method: str,
    path: str,
    *,
    headers: tuple[tuple[str, str], ...] = (),
    body: bytes = b"",
    tls: bool = True,
) -> Answer:
    """Один запрос HTTP/1.1 с `Connection: close`: код, заголовки с повторами, тело."""
    with connect(target, tls=tls) as sock:
        sock.sendall(request_bytes(target, method, path, headers, body))
        reply = http.client.HTTPResponse(sock, method=method)
        try:
            reply.begin()
            return Answer(reply.status, tuple(reply.getheaders()), reply.read())
        finally:
            reply.close()


def unchecked() -> ssl.SSLContext:
    """Клиент без проверки сертификата: он чужой, сверяется только ответ до и после."""
    found = ssl.create_default_context()
    found.check_hostname = False
    found.verify_mode = ssl.CERT_NONE
    return found


def site_code(name: str, *, address: str = "127.0.0.1", port: int = 443) -> int:
    """Код ответа чужого сайта машины по имени — на порту TLS, без пароля; нет ответа — 0.
    Сертификат не проверяется: он чужой, сверяются только коды до и после нашей перезагрузки."""
    target = Target(name, address, port)
    try:
        with connect(target, ctx=unchecked()) as sock:
            sock.sendall(request_bytes(target, "GET", "/", (), b""))
            reply = http.client.HTTPResponse(sock, method="GET")
            try:
                reply.begin()
                return reply.status
            finally:
                reply.close()
    except (OSError, ValueError, http.client.HTTPException):
        return 0


def stranger(
    *, address: str = "127.0.0.1", tls_port: int = 443, plain_port: int = 80
) -> tuple[str, int, int]:
    """Ответ машины на имя, которого на ней нет: отпечаток сертификата порта TLS и коды обоих
    портов; нет ответа — пусто и 0. Сверяется с самим собой до и после нашей перезагрузки."""
    mark, target = "", Target(UNKNOWN, address, tls_port, plain_port)
    with contextlib.suppress(OSError, ValueError), connect(target, ctx=unchecked()) as sock:
        seen = sock.getpeercert(binary_form=True) if isinstance(sock, ssl.SSLSocket) else None
        mark = hashlib.sha256(seen or b"").hexdigest()
    try:
        plain = ask(target, "GET", "/", tls=False).status
    except (OSError, ValueError, http.client.HTTPException):
        plain = 0
    return mark, site_code(UNKNOWN, address=address, port=tls_port), plain


def handshake(target: Target, version: str) -> Shake:
    """Рукопожатие одной версией с именем сайта: шифр, имена и срок сертификата прокси.
    Отказ — только ответ сервера о версии; клиент не собрал версию, обрыв, чужой сертификат —
    None с причиной: это не отказ прокси."""
    try:
        ctx = context(target, VERSIONS[version])
    except (ValueError, ssl.SSLError):
        return Shake(None, why=CANNOT)
    try:
        sock = connect(target, ctx=ctx)
    except (ValueError, OSError) as error:
        return failure(error)
    with sock:
        if not isinstance(sock, ssl.SSLSocket):
            return Shake(None, why="без TLS")
        cipher = sock.cipher()
        cert = sock.getpeercert() or {}
    alt = cert.get("subjectAltName", ())
    pairs = alt if isinstance(alt, tuple) else ()
    names = tuple(str(pair[1]) for pair in pairs if len(pair) == 2 and pair[0] == "DNS")
    try:
        after = " ".join(str(cert.get("notAfter", "")).split())
        until: datetime | None = datetime.strptime(after, DATE_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        until = None
    return Shake(True, cipher[0] if cipher else "", names, until)


def failure(error: ValueError | OSError) -> Shake:
    """Сбой рукопожатия: False — только ответ сервера о версии, прочее — None с причиной."""
    if not isinstance(error, ssl.SSLError):
        return Shake(None, why=f"связь: {type(error).__name__}")
    reason = error.reason or type(error).__name__
    if reason in CLIENT_CANNOT:
        return Shake(None, why=CANNOT)
    why = f"ошибка TLS {reason}"
    if reason == SERVER_BELOW:
        return Shake(False, why=why, below=True)
    return Shake(False if reason in VERSION_REFUSED else None, why=why)


def silence(target: Target, prefix: bytes, limit: float) -> tuple[float, bytes]:
    """Шлёт начало запроса и молчит: через сколько секунд прокси закрыл соединение и что успел
    ответить. Не закрыл до `limit` — `limit` и то, что пришло."""
    with connect(target) as sock:
        sock.settimeout(limit)
        began = time.monotonic()
        sock.sendall(prefix)
        data = b""
        try:
            while chunk := sock.recv(4096):
                data += chunk
        except TimeoutError:
            return limit, data
        return time.monotonic() - began, data


def idle(target: Target, path: str, auth: tuple[str, str], limit: float) -> float:
    """Запрос с keep-alive, ответ прочитан — через сколько секунд молчащее соединение закрыто;
    не закрыто до `limit` — `limit`."""
    with connect(target) as sock:
        head = request_bytes(target, "GET", path, (auth,), b"").replace(
            b"Connection: close", b"Connection: keep-alive"
        )
        sock.sendall(head)
        reply = http.client.HTTPResponse(sock, method="GET")
        reply.begin()
        reply.read()
        sock.settimeout(limit)
        began = time.monotonic()
        try:
            while sock.recv(4096):
                pass
        except TimeoutError:
            return limit
        return time.monotonic() - began
