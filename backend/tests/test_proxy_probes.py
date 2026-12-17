"""Пробы прокси хоста `verify --proxy` (6б; вторые строки A199–A206 и A210) без Docker и без сети:
модули `deploy/proxy_probes.py` и `deploy/proxy_http.py` против подставного прокси на петле без
TLS. Подставной прокси пишет строки журналов прокси, web и api, как настоящие; каждая поломка —
флагом, и строка пробы с ней — красная. Рукопожатие судится подставным итогом и одним настоящим —
против TLS-сервера на петле с сертификатом, который тест делает сам."""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import importlib
import json
import shutil
import socket
import ssl
import subprocess
import threading
import time
import uuid
import warnings
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import api_probes
import deploy_fakes  # noqa: F401 — папка скрипта выката в путях импорта
import pytest

SITE = "ai-geo-audit.example.test"
OTHER = "other.example.test"
PASSWORD = "probe-password-of-the-test-site"  # pragma: allowlist secret
GOOD = "Basic " + base64.b64encode(f"ai-geo-audit:{PASSWORD}".encode()).decode()
PAGE = (
    b'<!doctype html><html lang="ru"><head><title>AI GEO Audit</title>'
    b'<script src="/assets/app.js"></script></head></html>'
)
OWN = [
    ("Strict-Transport-Security", "max-age=31536000"),
    ("X-Robots-Tag", "noindex, nofollow"),
    ("X-Content-Type-Options", "nosniff"),
]
WEB_PAGE = [("Content-Type", "text/html"), ("Cache-Control", "no-cache")]
WEB_HEALTH = [("Content-Type", "application/json"), ("Cache-Control", "no-store")]
GATEWAY = "203.0.113.9"
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
#: Сжатые сроки: прокси закрывает молчащее соединение через 0,3 с.
QUIET = 0.3
#: Окно незаконченных заголовков — своё: их срок у настоящего nginx чужой.
HEADERS = (0.1, 2.0)


def probes() -> ModuleType:
    return importlib.import_module("proxy_probes")


def http() -> ModuleType:
    return importlib.import_module("proxy_http")


def sample() -> dict[str, Any]:
    found: dict[str, Any] = api_probes.sample("proxy-rate-limited")
    return found


class Fake:
    """Подставной прокси перед web и api: пароль, квота частоты, свои заголовки, журналы.
    `spoils` — поломки по именам."""

    def __init__(self, spoils: set[str], quota: int = 20) -> None:
        self.spoils = spoils
        self.full = quota
        self.quota = quota
        self.proxy: list[str] = []
        self.web: list[str] = []
        self.api: list[str] = []
        self.auths: list[str | None] = []
        self.lock = threading.Lock()

    def take(self) -> bool:
        with self.lock:
            if "no-limit" in self.spoils:
                return True
            self.quota -= 1
            return self.quota >= 0

    def refill(self, _seconds: float) -> None:
        if "no-refill" not in self.spoils:
            self.quota = self.full

    def log_proxy(self, line: str) -> None:
        if "no-proxy-log" not in self.spoils:
            self.proxy.append(line)

    def log_web(self, line: str) -> None:
        if "no-web-log" not in self.spoils:
            self.web.append(line)

    def log_api(self, rid: str, client: str, path: str) -> None:
        if "no-api-log" not in self.spoils:
            self.api.append(json.dumps({"request_id": rid, "client": client, "path": path}))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Any
    #: Срок тела и молчания после ответа; срок первых заголовков — `timeout`.
    quiet = QUIET

    def log_message(self, *_args: object) -> None:
        pass

    def do_GET(self) -> None:
        self.answer("GET")

    def do_HEAD(self) -> None:
        self.answer("HEAD")

    def do_POST(self) -> None:
        self.answer("POST")

    def allowed(self, fake: Fake, path: str, auth: str | None) -> bool:
        empty = "Basic " + base64.b64encode(b"ai-geo-audit:").decode()
        return (
            auth == GOOD
            or ("open-health" in fake.spoils and path == "/api/health")
            or ("empty-ok" in fake.spoils and auth == empty)
        )

    def route(self, fake: Fake, path: str) -> tuple[int, list[tuple[str, str]], bytes]:
        if path == "/api/health":
            status = 502 if "health-down" in fake.spoils else 200
            return status, list(WEB_HEALTH), b'{"status": "ok"}' * (status == 200)
        if path.startswith("/api/"):
            gate = api_probes.sample("signed-out")
            body = json.dumps(gate["body"], ensure_ascii=False).encode()
            if "no-gate" in fake.spoils:
                return 404, [("Content-Type", "application/json")], b'{"detail": "nope"}'
            mine = "other-403" not in fake.spoils
            return gate["status"], [*gate["headers"].items()] if mine else [], body
        if path == "/assets/app.js":
            status = 404 if "no-asset" in fake.spoils else 200
            return status, [("Content-Type", "text/javascript")], b"app"
        page = PAGE + b"<!-- other -->" * ("other-page" in fake.spoils)
        head = [("Content-Type", "text/html"), ("Cache-Control", "no-cache")]
        if "web-header" in fake.spoils:
            head[1] = ("Cache-Control", "no-store")
        return 200, head, page

    def refused(self, fake: Fake, rid: str, addr: str) -> tuple[int, list[tuple[str, str]], bytes]:
        refusal = sample()
        body = json.dumps(refusal["body"], ensure_ascii=False).encode()
        if "refusal-body" in fake.spoils:
            body = b'{"detail": "busy"}'
        kind = "text/html" if "refusal-type" in fake.spoils else refusal["headers"]["content-type"]
        cache = "no-cache" if "refusal-cache" in fake.spoils else "no-store"
        head = [("Content-Type", kind), ("Cache-Control", cache)]
        head += [("Retry-After", "2")] * ("no-retry" not in fake.spoils)
        if "refusal-reaches-api" in fake.spoils:
            fake.log_api(rid, addr, "/api/health")
        return 429, head, body

    def unauthorized(
        self, fake: Fake, method: str, path: str, addr: str
    ) -> tuple[int, list[tuple[str, str]], bytes]:
        status = 403 if "basic-403" in fake.spoils else 401
        head = [("Content-Type", "text/html")]
        basic = [("WWW-Authenticate", 'Basic realm="AI GEO Audit"')]
        head += basic * ("no-basic" not in fake.spoils)
        if "leak-401" in fake.spoils:
            fake.web.append(f"2026-12-14T09:00:00+00:00 {method} {path} 200 0.001 {addr}")
        return status, head, b"<html>401</html>"

    def slow_body(
        self, fake: Fake, rid: str, addr: str, path: str
    ) -> tuple[int, list[tuple[str, str]], bytes]:
        if "slow-reaches" in fake.spoils:
            fake.log_api(rid, addr, path)
        return (200 if "slow-200" in fake.spoils else 408), [], b""

    def client(self, fake: Fake, addr: str) -> str:
        spoofed = self.headers.get("X-Forwarded-For")
        if "spoof" in fake.spoils and spoofed:
            return str(spoofed)
        return GATEWAY if "gateway" in fake.spoils else addr

    def answer(self, method: str) -> None:
        fake: Fake = self.server.fake
        self.connection.settimeout(self.quiet)
        path = self.path.split("?")[0]
        addr = self.client_address[0]
        auth = self.headers.get("Authorization")
        fake.auths.append(auth)
        sent = self.headers.get("X-Request-ID")
        rid = sent if "sent-id" in fake.spoils and sent else uuid.uuid4().hex
        head: list[tuple[str, str]] = []
        if self.headers.get("Host") != SITE:
            status, body = 421, b""
        elif path == "/api/health" and not fake.take():
            status, head, body = self.refused(fake, rid, addr)
        elif not self.allowed(fake, path, auth):
            status, head, body = self.unauthorized(fake, method, path, addr)
        elif method == "POST" and not self.body_arrived():
            status, head, body = self.slow_body(fake, rid, addr, path)
            self.close_connection = True
        else:
            status, head, body = self.route(fake, path)
            fake.log_web(f"2026-12-14T09:00:00+00:00 {method} {path} {status} 0.001 {addr}")
            if path.startswith("/api/"):
                fake.log_api(rid, self.client(fake, addr), path)
                head.append(("X-Request-ID", rid))
        fake.log_proxy(f"1.0 {addr} {method} {path} {status} {len(body)} 0.001 {rid}")
        self.reply(fake, status, head, body, method)

    def body_arrived(self) -> bool:
        try:
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
        except TimeoutError:
            return False
        return True

    def reply(
        self, fake: Fake, status: int, head: list[tuple[str, str]], body: bytes, method: str
    ) -> None:
        self.send_response_only(status)
        server = "nginx/1.99.0" if "server-version" in fake.spoils else "nginx"
        self.send_header("Server", server)
        for name, value in OWN:
            self.send_header(name, value)
            if name == "Strict-Transport-Security" and "double-hsts" in fake.spoils:
                self.send_header(name, value)
        for name, value in head:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if method != "HEAD":
            self.wfile.write(body)


class Plain(BaseHTTPRequestHandler):
    """Обычный порт: перенаправление на https своего имени; выдача сертификата — 404."""

    protocol_version = "HTTP/1.1"
    server: Any

    def log_message(self, *_args: object) -> None:
        pass

    def do_GET(self) -> None:
        spoils = self.server.fake.spoils
        if self.path.startswith("/.well-known/acme-challenge/"):
            status, head, body = 404, [], b"<html>404 Not Found</html>"
            if "acme-page" in spoils:
                status, body = 200, PAGE
            if "acme-200" in spoils:
                status, body = 200, b"ok"
        else:
            host = "other.example.test" if "redirect-elsewhere" in spoils else SITE
            status, head, body = 301, [("Location", f"https://{host}{self.path}")], b""
        self.send_response_only(status)
        for name, value in head:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128
    fake: Fake


def serve(handler: type[BaseHTTPRequestHandler], fake: Fake) -> Server:
    server = Server(("127.0.0.1", 0), handler)
    server.fake = fake
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Journals:
    def __init__(self, fake: Fake) -> None:
        self.fake = fake

    def proxy(self) -> list[str]:
        return list(self.fake.proxy)

    def web(self) -> list[str]:
        return list(self.fake.web)

    def api(self) -> list[str]:
        return list(self.fake.api)


def good_shake(_target: Any, version: str) -> Any:
    shake = http().Shake
    if version == "1.1":
        return shake(False)
    return shake(True, "ECDHE-RSA-AES128-GCM-SHA256", (SITE,), NOW + timedelta(days=90))


def direct(path: str) -> Any:
    head = WEB_HEALTH if path == "/api/health" else WEB_PAGE
    return http().Answer(200, tuple(head), b"")


class Stand:
    """Подставной прокси, обычный порт и проба к ним; `quiet` — через сколько прокси закрывает
    молчащее соединение, `first` — через сколько незаконченные заголовки нового соединения."""

    def __init__(
        self,
        spoils: set[str],
        quiet: float = QUIET,
        password: str | None = PASSWORD,
        first: float = QUIET,
    ):
        self.fake = Fake(spoils)
        handler = type("Quiet", (Handler,), {"timeout": first, "quiet": quiet})
        self.servers = [serve(handler, self.fake), serve(Plain, self.fake)]
        target = http().Target(
            SITE,
            tls_port=self.servers[0].server_address[1],
            plain_port=self.servers[1].server_address[1],
            secure=False,
        )
        pace = probes().Pace(
            closed=(0.2, 0.8), headers=HEADERS, idle=0.8, burst=40, threads=10, refused=15
        )
        self.probe = probes().Probe(
            target=target,
            journals=Journals(self.fake),
            page=PAGE,
            sample=sample(),
            direct=direct,
            password=password,
            pace=pace,
            shake=good_shake,
            sleep=self.fake.refill,
            now=lambda: NOW,
        )

    def close(self) -> None:
        for server in self.servers:
            server.shutdown()
            server.server_close()


@pytest.fixture
def stand() -> Iterator[Any]:
    made: list[Stand] = []

    def make(*spoils: str, **kw: Any) -> Stand:
        made.append(Stand(set(spoils), **kw))
        return made[-1]

    yield make
    for each in made:
        each.close()


def states(rows: list[Any]) -> list[str]:
    return [item.state for item in rows]


def test_a199_to_a210_good_proxy_is_all_ok(stand: Any) -> None:
    """Вторые строки A199–A206, A210: исправный прокси — каждая строка `verify --proxy` «ок»."""
    rows = probes().verify(stand().probe)
    assert states(rows) == ["ок"] * len(rows), rows
    assert len(rows) == 10


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        ("open-health", "без пароля не 401 с Basic: GET /api/health: 200"),
        ("leak-401", "без пароля до web дошло: 5"),
        ("no-basic", "без пароля не 401 с Basic: GET /: 401"),
        ("basic-403", "без пароля не 401 с Basic: GET /: 403"),
    ],
)
def test_a199_probes_without_password_expect_401_everywhere(
    stand: Any, spoil: str, why: str
) -> None:
    """A199, вторая строка: без пароля пять запросов — 401 с `Basic`; открытый путь или отказ,
    дошедший до web, — красное."""
    rows, _first = probes().no_password(stand(spoil).probe)
    assert len(rows) == 1 and rows[0].state == "красное" and why in rows[0].text


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        ("other-page", "страница: 200, тело не равно странице образа"),
        ("empty-ok", "с пустым паролем: 200"),
        ("health-down", "проверка здоровья: 502"),
    ],
)
def test_a199_probes_with_password_expect_the_page_and_health(
    stand: Any, spoil: str, why: str
) -> None:
    """A199, третья и пятая строки: с паролем — страница побайтно страница образа и здоровье;
    с пустым паролем — 401."""
    rows, _page, _health = probes().with_password(stand(spoil).probe)
    assert rows[0].state == "красное" and why in rows[0].text


@pytest.mark.parametrize("lost", [None, "HEAD"], ids=["журнал пуст", "одной строки нет"])
def test_a199_proxy_journal_without_the_probes_is_red_not_silence(
    stand: Any, monkeypatch: pytest.MonkeyPatch, lost: str | None
) -> None:
    """A199, вторая строка: до web не дошёл ни один. Строк проб в журнале прокси нет — адрес, по
    которому ищут дошедшее, взять неоткуда: красное, а не «ни один не дошёл»."""
    probe = stand("").probe
    read = probe.journals.proxy
    kept = (lambda: [x for x in read() if x.split()[2] != lost]) if lost else list
    monkeypatch.setattr(probe.journals, "proxy", kept)
    rows, _first = probes().no_password(probe)
    assert rows[0].state == "красное"
    assert rows[0].text == "журнал прокси не видит проб без пароля — «до web не дошло» судить нечем"


def test_a199_after_forget_password_probes_with_password_are_skipped(
    stand: Any, tmp_path: Path
) -> None:
    """A199, шестая строка: открытого пароля нет — пробы с паролем не идут, последняя строка —
    «пропущены», а не «ок»; ни один запрос не нёс пароля."""
    places = importlib.import_module("proxy_site").Places(plain=tmp_path / "site-password")
    assert probes().site_password(places) is None
    places.plain.write_text("\n", encoding="utf-8")
    assert probes().site_password(places) is None
    places.plain.write_text(f"{PASSWORD}\n", encoding="utf-8")
    assert probes().site_password(places) == PASSWORD
    made = stand(password=None)
    rows = probes().verify(made.probe)
    assert (rows[-1].state, rows[-1].text) == (
        "не проверено",
        "пробы с паролем пропущены: пароля на сервере нет",
    )
    assert GOOD not in made.fake.auths


class Refuser:
    """`htpasswd -vb`: пустой пароль не подходит."""

    def run(self, _argv: object, **_kw: object) -> SimpleNamespace:
        return SimpleNamespace(code=3, out="", err="")


def test_a199_password_file_is_red_in_verify(tmp_path: Path) -> None:
    """A199, пятая строка: изъян файла паролей в `verify --proxy` — красное с названием."""
    places = importlib.import_module("proxy_site").Places(passwords=tmp_path / "htpasswd")
    places.passwords.write_text("ai-geo-audit:{PLAIN}x\n", encoding="utf-8")
    places.passwords.chmod(0o640)
    found = probes().password_row(places, Refuser(), uid=-1, gid=-1)
    assert found.state == "красное" and "файл паролей: " in found.text
    assert "{PLAIN}x" not in found.text


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        ("", ""),
        ("sent-id", "номер ответа — не номер прокси из 32 знаков"),
        ("spoof", "api видит подставной адрес клиента"),
        ("gateway", "адрес клиента у api — не тот, что видит прокси"),
        ("no-proxy-log", "в журнале прокси нет строки с номером ответа"),
        ("no-api-log", "в журнале api нет строки с номером ответа"),
    ],
)
def test_a200_request_id_and_client_address_are_the_proxy_ones(
    stand: Any, spoil: str, why: str
) -> None:
    """A200, вторая строка: номер ответа — свой номер прокси, а не присланный; `client` в строке
    api — не подставной и равен адресу, каким прокси видит машину пробы; поломка «api видит всех
    одним адресом шлюза» — красная."""
    found = probes().request_id(stand(*filter(None, [spoil])).probe)
    if not spoil:
        assert found.state == "ок"
    else:
        assert (found.state, found.text) == ("красное", why)


def shake_with_why(value: Any) -> Any:
    """Подставной итог: `done` или (`done`, причина[, сервер выбрал версию ниже])."""
    done, why, *below = value if isinstance(value, tuple) else (value, "")
    return http().Shake(done, why=why, below=bool(below and below[0]))


def shake_of(**over: Any) -> Any:
    def fake(_target: Any, version: str) -> Any:
        if version in over:
            return over[version]
        return good_shake(_target, version)

    return fake


OK13, OK12 = ("ок", "TLS 1.3 — ок"), ("ок", "TLS 1.2 — ок")
REFUSED11 = ("ок", "TLS 1.1 — отказ рукопожатия")
SKIP, UNCHECKED11 = "не проверено", "TLS 1.1 не проверено: "
BAD_CERT, RESET = "ошибка TLS CERTIFICATE_VERIFY_FAILED", "связь: ConnectionResetError"
BELOW = "ошибка TLS UNSUPPORTED_PROTOCOL"


@pytest.mark.parametrize(
    ("over", "expected"),
    [
        ({}, [OK13, OK12, REFUSED11]),
        ({"1.1": (None, "клиент не умеет")}, [OK13, OK12, (SKIP, f"{UNCHECKED11}клиент не умеет")]),
        ({"1.1": (None, BAD_CERT)}, [OK13, OK12, (SKIP, f"{UNCHECKED11}{BAD_CERT}")]),
        ({"1.1": True}, [OK13, OK12, ("красное", "TLS 1.1 принят")]),
        (
            {"1.1": (False, BELOW, True)},
            [OK13, OK12, ("красное", "TLS 1.1: сервер выбрал TLS ниже 1.1")],
        ),
        ({"1.3": False}, [("красное", "TLS 1.3: рукопожатие не прошло"), OK12, REFUSED11]),
        (
            {"1.3": (None, RESET)},
            [("красное", f"TLS 1.3: рукопожатие не прошло — {RESET}"), OK12, REFUSED11],
        ),
    ],
)
def test_a202_client_without_tls_1_1_says_not_checked(
    stand: Any, over: dict[str, Any], expected: list[tuple[str, str]]
) -> None:
    """A202, вторая строка: 1.3 и 1.2 проходят; 1.1 — отказ рукопожатия; 1.1 не дошла до
    сигнала сервера о версии — «не проверено» с причиной, а не «ок»; прокси принял 1.1, выбрал
    версию ниже 1.1 или не прошло 1.3 — красное, и с причиной сбоя тоже."""
    shakes = {key: shake_with_why(value) for key, value in over.items()}
    probe = stand().probe
    probe.shake = shake_of(**shakes)
    rows = probes().tls(probe)
    assert [(item.state, item.text) for item in rows] == expected


@pytest.mark.parametrize(
    ("shake", "why"),
    [
        (("ECDHE-RSA-AES128-SHA", (SITE,), 90), "шифр TLS 1.2 не из списка"),
        (("ECDHE-RSA-AES128-GCM-SHA256", ("other.example.test",), 90), "сертификат не на имя"),
        (("ECDHE-RSA-AES128-GCM-SHA256", (SITE,), 13), "сертификат действует меньше 14 дней"),
    ],
)
def test_a202_cipher_name_and_term_of_the_certificate(
    stand: Any, shake: tuple[str, tuple[str, ...], int], why: str
) -> None:
    """A202, вторая строка: шифр 1.2 — из списка; сертификат — на имя сайта и не меньше 14 дней."""
    cipher, names, days = shake
    probe = stand().probe
    probe.shake = shake_of(**{"1.2": http().Shake(True, cipher, names, NOW + timedelta(days))})
    found = probes().tls(probe)[1]
    assert found.state == "красное" and why in found.text


@pytest.mark.parametrize("days", [14, 29])
def test_a202_certificate_waiting_for_its_renewal_is_not_red(stand: Any, days: int) -> None:
    """A202, вторая строка: certbot продлевает за 30 дней до конца срока, по таймеру; исправный
    сертификат, до которого таймер ещё не дошёл, — не красное."""
    probe = stand().probe
    good = http().Shake(True, "ECDHE-RSA-AES128-GCM-SHA256", (SITE,), NOW + timedelta(days))
    probe.shake = shake_of(**{"1.2": good})
    assert probes().tls(probe)[1] == probes().Row("ок", "TLS 1.2 — ок")


SERVER_VERSIONS = {
    "1.0": ssl.TLSVersion.TLSv1,
    "1.1": ssl.TLSVersion.TLSv1_1,
    "1.2": ssl.TLSVersion.TLSv1_2,
}


@pytest.fixture
def tls_server(tmp_path: Path) -> Iterator[Callable[[str], tuple[int, Path, list[str | None]]]]:
    """TLS-серверы на петле с сертификатом на имя сайта: от 1.2, от 1.1 или только 1.0 (две
    последние — на уровне защиты 0, как в пробе 14.12); запоминают SNI, отвечают 204."""
    openssl = shutil.which("openssl")
    assert openssl, "openssl нужен тесту рукопожатия"
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(
        [openssl, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
         "-nodes", "-keyout", str(key), "-out", str(cert), "-days", "90", "-subj", f"/CN={SITE}",
         "-addext", f"subjectAltName=DNS:{SITE}"],
        check=True, capture_output=True, timeout=30,
    )  # fmt: skip
    listeners: list[socket.socket] = []

    def serve(listener: socket.socket, ctx: ssl.SSLContext) -> None:
        while True:
            try:
                raw, _ = listener.accept()
            except OSError:
                return
            try:
                with ctx.wrap_socket(raw, server_side=True) as conn:
                    conn.settimeout(2)
                    data = b""
                    while b"\r\n\r\n" not in data and (chunk := conn.recv(4096)):
                        data += chunk
                    if data:
                        conn.sendall(b"HTTP/1.1 204 No Content\r\nServer: nginx\r\n\r\n")
            except (OSError, ssl.SSLError):
                raw.close()

    def start(minimum: str) -> tuple[int, Path, list[str | None]]:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            ctx.minimum_version = SERVER_VERSIONS[minimum]
            if minimum == "1.0":
                ctx.maximum_version = ssl.TLSVersion.TLSv1
        if minimum != "1.2":
            ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
        ctx.load_cert_chain(cert, key)
        seen: list[str | None] = []

        def remember(_sock: ssl.SSLObject, name: str | None, _ctx: ssl.SSLContext) -> None:
            seen.append(name)

        ctx.sni_callback = remember
        listener = socket.create_server(("127.0.0.1", 0))
        listeners.append(listener)
        threading.Thread(target=serve, args=(listener, ctx), daemon=True).start()
        return listener.getsockname()[1], cert, seen

    yield start
    for listener in listeners:
        listener.close()


def test_a202_real_handshake_reads_cipher_names_and_term(tls_server: Any) -> None:
    """A202, вторая строка, клиент пробы: рукопожатие одной версией с именем сайта в SNI — шифр,
    имена и срок сертификата; запрос по TLS идёт с именем сайта; сертификат не на это имя — не
    «прошло», а сбой с причиной."""
    port, cert, seen = tls_server("1.2")
    target = http().Target(SITE, tls_port=port, cafile=str(cert))
    for version in ("1.2", "1.3"):
        found = http().handshake(target, version)
        assert found.done is True and found.cipher and SITE in found.names, version
        assert found.until is not None and found.until > datetime.now(UTC) + timedelta(days=80)
    assert http().ask(target, "GET", "/").status == 204
    assert set(seen) == {SITE}
    other = http().Target(OTHER, tls_port=port, cafile=str(cert))
    found = http().handshake(other, "1.3")
    assert (found.done, found.why) == (None, BAD_CERT)


def test_a208_code_of_a_foreign_site_by_name(tls_server: Any) -> None:
    """A208, четвёртая строка, проба чужого сайта: код ответа порта TLS по имени в SNI; чужой
    сертификат — любой, сверяются только коды; порта нет — 0, а не сбой установки."""
    port, _cert, seen = tls_server("1.2")
    assert http().site_code(OTHER, port=port) == 204
    assert set(seen) == {OTHER}
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        closed = free.getsockname()[1]
    assert http().site_code(OTHER, port=closed) == 0


def test_a205_answer_of_the_machine_to_an_unknown_name(tls_server: Any) -> None:
    """A205, вторая строка, проба: чужое имя — в SNI и в `Host` обоих портов; ответ — отпечаток
    сертификата и коды; другой сертификат — другой ответ; портов нет — пусто и нули."""
    port, cert, seen = tls_server("1.2")
    own = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text(encoding="utf-8"))).hexdigest()
    fake = Fake(set())
    plain = serve(Plain, fake)
    try:
        ports = {"tls_port": port, "plain_port": plain.server_address[1]}
        found = http().stranger(**ports)
        assert found == http().stranger(**ports)
        assert found == (own, 204, 301)
        assert set(seen) == {"unknown.invalid"}
    finally:
        plain.shutdown()
        plain.server_close()
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        closed = free.getsockname()[1]
    assert http().stranger(tls_port=closed, plain_port=closed) == ("", 0, 0)


def test_a202_tls_1_1_refusal_is_only_the_server_version_signal(tls_server: Any) -> None:
    """A202, вторая строка, клиент пробы: «отказ» 1.1 — только ответ сервера о версии. Сервер,
    что принимает 1.1, отказа не даёт; сервер от 1.2 — отказ; сервер только 1.0 выбрал версию
    ниже — отдельный признак; сервер 1.1 с сертификатом не на это имя — «не проверено», а не
    отказ. Клиент сам не умеет 1.1 — у всех «не проверено»."""
    started = {version: tls_server(version) for version in ("1.1", "1.2", "1.0")}
    cafile = str(started["1.2"][1])
    accepted, refused, lower, foreign = (
        http().handshake(http().Target(name, tls_port=started[version][0], cafile=cafile), "1.1")
        for name, version in ((SITE, "1.1"), (SITE, "1.2"), (SITE, "1.0"), (OTHER, "1.1"))
    )
    if accepted.done is None:
        assert {(item.done, item.why) for item in (accepted, refused, lower, foreign)} == {
            (None, "клиент не умеет")
        }
        return
    assert accepted.done is True
    assert (refused.done, refused.why, refused.below) == (
        False,
        "ошибка TLS TLSV1_ALERT_PROTOCOL_VERSION",
        False,
    )
    assert (lower.done, lower.why, lower.below) == (False, BELOW, True)
    assert (foreign.done, foreign.why) == (None, BAD_CERT)


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("TLSV1_ALERT_PROTOCOL_VERSION", (False, "ошибка TLS TLSV1_ALERT_PROTOCOL_VERSION", False)),
        ("UNSUPPORTED_PROTOCOL", (False, BELOW, True)),
        ("WRONG_VERSION_NUMBER", (None, "ошибка TLS WRONG_VERSION_NUMBER", False)),
        ("NO_PROTOCOLS_AVAILABLE", (None, "клиент не умеет", False)),
        ("NO_SUITABLE_SIGNATURE_ALGORITHM", (None, "клиент не умеет", False)),
        ("NO_CIPHERS_AVAILABLE", (None, "клиент не умеет", False)),
        (None, (None, "ошибка TLS SSLError", False)),
    ],
)
def test_a202_only_the_server_version_answer_is_a_refusal(
    reason: str | None, expected: tuple[bool | None, str, bool]
) -> None:
    """A202, вторая строка, клиент пробы: отказ — только оповещение сервера о версии; сервер
    выбрал версию ниже предложенной — отдельный признак; клиент сам не собрал версию — «клиент
    не умеет» (причины — по пробе 14.12); прочие ошибки TLS — «не проверено» с причиной."""
    error = ssl.SSLError(1, "проба")
    error.reason = reason  # type: ignore[assignment]
    found = http().failure(error)
    assert (found.done, found.why, found.below) == expected


def test_a202_client_that_cannot_build_the_version_is_not_a_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A202, вторая строка, клиент пробы: клиент не собрал контекст версии — «клиент не умеет»,
    до сети дело не доходит."""

    def cannot(*_args: object) -> ssl.SSLContext:
        raise ValueError("версия не поддержана")

    monkeypatch.setattr(http(), "context", cannot)
    found = http().handshake(http().Target(SITE, tls_port=1), "1.1")
    assert (found.done, found.why) == (None, "клиент не умеет")


def test_a202_broken_connection_and_plain_port_are_not_a_refusal() -> None:
    """A202, вторая строка, клиент пробы: обрыв посреди рукопожатия, закрытый порт и порт без
    TLS (ответ по HTTP — WRONG_VERSION_NUMBER, проба 14.12) — не отказ рукопожатия, а «не
    проверено» с причиной; соединение тестов без TLS — тоже."""
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]

    def answer(reply: bytes) -> None:
        raw, _ = listener.accept()
        with raw:
            if reply:
                raw.recv(4096)
                raw.sendall(reply)

    found = []
    target = http().Target(SITE, tls_port=port)
    for reply in (b"", b"HTTP/1.1 400 Bad Request\r\nServer: nginx\r\nContent-Length: 0\r\n\r\n"):
        thread = threading.Thread(target=answer, args=(reply,), daemon=True)
        thread.start()
        found.append(http().handshake(target, "1.3"))
        thread.join(5)
    bare = http().handshake(http().Target(SITE, tls_port=port, secure=False), "1.3")
    listener.close()
    broken, plain = found
    closed = http().handshake(target, "1.3")
    assert broken.done is None, broken
    assert broken.why.startswith(("связь: ", "ошибка TLS ")), broken
    assert (plain.done, plain.why) == (None, "ошибка TLS WRONG_VERSION_NUMBER")
    assert (closed.done, closed.why) == (None, "связь: ConnectionRefusedError")
    assert (bare.done, bare.why) == (None, "без TLS")


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        ("double-hsts", "страница: strict-transport-security не один или не тот"),
        ("server-version", "отказ 429: Server не nginx без версии"),
        ("web-header", "страница: заголовки web изменены: cache-control"),
        ("no-asset", "файл сборки: 404 вместо 200"),
        ("no-gate", "api без пропуска: 404 вместо 403"),
        ("other-403", "api без пропуска: 403, но не «signed-out» сервиса"),
    ],
)
def test_a203_each_answer_has_the_three_headers_once(stand: Any, spoil: str, why: str) -> None:
    """A203, вторая строка: шесть видов ответов — по одному своему заголовку, `Server` без
    версии; заголовки web проходят без изменений. Без пропуска api отвечает воротами входа —
    образцом `signed-out` договора, а не 404: незнакомый путь закрыт раньше маршрута."""
    rows = probes().verify(stand(spoil).probe)
    assert [item.state for item in rows if why in item.text] == ["красное"], rows


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        ("redirect-elsewhere", "обычный порт: 301 без перенаправления на своё имя"),
        ("acme-page", "выдача сертификата: 200 вместо 404 nginx"),
        ("acme-200", "выдача сертификата: 200 вместо 404 nginx"),
    ],
)
def test_a204_plain_port_redirects_and_unknown_challenge_is_404(
    stand: Any, spoil: str, why: str
) -> None:
    """A204, вторая строка: обычный порт — 301 на https своего имени со строкой запроса;
    неизвестный вызов выдачи — 404 без перенаправления."""
    found = probes().plain(stand(spoil).probe)
    assert (found.state, found.text) == ("красное", why)


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        ("no-limit", "ответов 429: 0 — меньше 15"),
        ("refusal-body", "тело 429 — не образец договора"),
        ("no-retry", "429 без Retry-After образца"),
        ("refusal-reaches-api", "отказы прокси дошли до api"),
        ("no-refill", "после паузы: 429"),
        ("refusal-type", "тело 429 — не образец договора"),
        ("refusal-cache", "429 без no-store"),
    ],
)
def test_a206_burst_gets_429_by_the_contract_and_then_200(stand: Any, spoil: str, why: str) -> None:
    """A206, вторая строка: пачка с паролем — 429 не меньше порога, каждый по образцу договора,
    до api дошли только пропущенные; пачка без пароля до api не доходит; после паузы — 200."""
    made = stand()
    good, refused = probes().burst(made.probe)
    assert good.state == "ок" and refused is not None and refused.status == 429
    found, _ = probes().burst(stand(spoil).probe)
    assert found.state == "красное" and why in found.text


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        ("slow-200", "тело не дошло: ответ не 408"),
        ("slow-reaches", "медленный запрос дошёл до api: 1"),
    ],
)
def test_a210_slow_answer_is_408_and_does_not_reach_api(stand: Any, spoil: str, why: str) -> None:
    """A210, вторая строка: на медленное тело — только 408, до api запрос не дошёл."""
    found = probes().slow(stand(spoil).probe)
    assert found.state == "красное" and why in found.text


def test_a210_slow_client_is_closed_in_time(stand: Any) -> None:
    """A210, вторая строка: тело не дошло — соединение закрыто в окне своего срока, ответ только
    408, до api не дошло; молчащее соединение после ответа закрыто в срок. Прокси, что держит
    молчащего дольше окна, — красное."""
    assert probes().slow(stand().probe).state == "ок"
    began = time.monotonic()
    found = probes().slow(stand(quiet=1.5).probe)
    assert found.state == "красное" and "тело не дошло: закрыто через" in found.text
    assert "заголовки не закончены" not in found.text
    assert time.monotonic() - began < 15


def test_a210_unfinished_headers_are_judged_by_their_own_window(
    stand: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A210, вторая строка: срок незаконченных заголовков — у сервера по умолчанию на порту, а не у
    нашего блока: дольше окна тела — ещё «ок», и строка называет секунды; раньше своего окна —
    красное; позже — «предупреждение» с секундами, и закрыто ли к концу пробы, не важно."""
    found = probes().slow(stand(first=1.2).probe)
    assert (found.state, found.text) == (
        "ок",
        "медленный клиент закрыт в срок, до api не дошёл; заголовки — через 1 с",
    )
    late = probes().slow(stand(first=2.6).probe)
    assert late.state == "предупреждение"
    assert "заголовки держат соединение 3 с и дольше, ждали до 2;" in late.text
    quick = stand().probe
    quick.pace = dataclasses.replace(quick.pace, headers=(0.6, 2.0))
    soon = probes().slow(quick)
    assert soon.state == "красное" and "заголовки не закончены: закрыто через 0 с" in soon.text
    monkeypatch.setattr(probes(), "GRACE", 0.2)
    never = probes().slow(stand(first=5).probe)
    assert never.state == "предупреждение" and "держат соединение 2 с" in never.text


@pytest.mark.parametrize("first", [0.3, 2.6])
@pytest.mark.parametrize("journal", ["web", "api"])
def test_a210_an_unfinished_request_in_a_journal_is_red(
    stand: Any, journal: str, first: float
) -> None:
    """A210, вторая строка: незаконченный запрос в журнале web или api — красное, сколько бы ни
    держалось соединение; «предупреждение» остаётся только за тем, что до сервиса не дошёл."""
    made = stand(first=first)
    path = probes().UNFINISHED
    if journal == "web":
        made.fake.web.append(f"2026-12-14T09:00:00+00:00 GET {path} 408 0.001 127.0.0.1")
    else:
        made.fake.log_api(uuid.uuid4().hex, "127.0.0.1", path)
    found = probes().slow(made.probe)
    assert found.state == "красное"
    assert "незаконченный запрос дошёл до web или api: 1" in found.text


def test_a210_the_header_window_covers_the_default_of_nginx() -> None:
    """A210: у сервера по умолчанию своего срока заголовков может не быть — тогда у него обычные
    60 с nginx: окно их вмещает, а срок тела — прежний, наш."""
    pace = probes().Pace()
    assert pace.headers[0] < 10 and 60 < pace.headers[1] < 65
    assert pace.closed == (10.0, 13.0)
