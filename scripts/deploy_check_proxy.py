"""Помощник root-части стенда прокси хоста (6б; вторые строки A199–A207, A210): nginx машины джобы
`stack` собран как на сервере — сервер по умолчанию на обоих портах IPv4, два чужих сайта и
сертификат на имя сайта, самоподписанный. Команды прокси скрипта выката идут на нём без подмен.

Зовёт шаг оракула `stack_oracle_proxy.py`: `sudo -n python3 -I <этот файл> <режим>`. Пароль сайта
наружу не выходит: запрос с ним и поиск его в выводе — здесь (A183). Не на машине CI, не от root или
nginx уже занят — отказ до любой записи. Снимается только заведённое: метка — свой каталог, файлы
сайтов раннера лежат в нём, пока стенд стоит.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import ssl
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy"))

import proxy_http
from proxy_site import USER, Places

PLACES = Places()
ENABLED = PLACES.enabled.parent
#: Свой каталог — он же метка: файлы сайтов раннера, сертификат машины стенда, прежний пароль.
ASIDE = Path("/etc/nginx/ai-geo-audit-oracle")
LOGS, DEPLOYED = Path("/var/log/nginx"), Path("/srv/ai-geo-audit/.deploy")
SITE_ENV, MACHINE = "PROXY_SITE", "machine.stand.test"
PROGRAMS = ("nginx", "htpasswd", "openssl", "curl")
#: Ответ 504 — через 30 с: предел ожидания клиента проб короче.
WAIT = 45.0
#: Строку журнала nginx пишет после ответа; запас — на занятую машину.
LAG = 1.0
#: Запросы пробы строки запроса: путь и с паролем ли.
QUERIES = (("/api/health", True), ("/", False))
#: Страница и api: без пароля закрыты обе.
LOCKED = ("/", "/api/health")
#: Файл чужих сайтов: читается раньше нашего — тогда о `listen` без `http2` nginx предупреждает с
#: именем нашего файла.
STAND, NEIGHBOUR = "00-stand", "one.stand.test"
#: Чужое на машине: сервер по умолчанию и два сайта, у каждого порта и имени — свой код; `http2` — у
#: всех, у нашего блока его нет. Срок заголовков у сервера по умолчанию — ни наши 10 с, ни обычные
#: 60 nginx: по секундам пробы видно, чей срок действует.
CONF = """\
server {
    listen 80 default_server;
    listen 443 ssl http2 default_server;
    server_name _;
    client_header_timeout 20s;
    ssl_certificate {aside}/fullchain.pem;
    ssl_certificate_key {aside}/privkey.pem;
    return 404;
}
server {
    listen 443 ssl http2;
    server_name one.stand.test;
    ssl_certificate {aside}/fullchain.pem;
    ssl_certificate_key {aside}/privkey.pem;
    return 200 "one";
}
server {
    listen 443 ssl http2;
    server_name two.stand.test;
    ssl_certificate {aside}/fullchain.pem;
    ssl_certificate_key {aside}/privkey.pem;
    return 403;
}
"""


def refuse(why: str) -> int:
    print(f"отказ: {why}", file=sys.stderr)
    return 2


def called(*argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 — команды стенда, без оболочки
        argv, capture_output=True, text=True, timeout=60, check=False
    )


def run(*argv: str) -> int:
    return called(*argv).returncode


def version() -> str:
    """Версия nginx машины — её печатает шаг: образ машины джобы меняется без нас."""
    found = re.search(r"nginx/\S.*", called("nginx", "-v").stderr)
    return found[0] if found else ""


def certificate(folder: Path, name: str) -> None:
    """Самоподписанный сертификат на имя — файлами, как их зовёт certbot."""
    folder.mkdir(parents=True, exist_ok=True)
    key, chain = folder / "privkey.pem", folder / "fullchain.pem"
    curve = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "90")
    names = ("-subj", f"/CN={name}", "-addext", f"subjectAltName=DNS:{name}")
    files = ("-keyout", str(key), "-out", str(chain))
    if run("openssl", "req", "-x509", *curve, *names, *files):
        raise OSError("openssl")


def files() -> list[Path]:
    """Файлы, что заводят стенд, `proxy password` и `proxy install`: были до стенда — он не
    собирается, уборка снимает все."""
    ours = [PLACES.enabled, PLACES.site, PLACES.snippet, PLACES.passwords, PLACES.plain]
    return [*ours, ENABLED / STAND, *LOGS.glob("ai-geo-audit.*")]


def folders() -> list[Path]:
    """Каталоги — по тому же правилу; свой — последним: он метка стенда."""
    return [PLACES.letsencrypt, PLACES.acme, ASIDE]


def stand() -> int:
    """nginx машины — как на сервере. Программы нет, nginx или свои пути уже заняты — отказ."""
    site = os.environ.get(SITE_ENV, "")
    if missing := [name for name in PROGRAMS if not shutil.which(name)]:
        return refuse(f"на машине нет: {', '.join(missing)}")
    if not site or any(os.path.lexists(path) for path in (*folders(), *files())):
        return refuse("нет имени сайта или стенд уже стоит — ничего не тронуто")
    if not run("systemctl", "is-active", "--quiet", "nginx"):
        return refuse("nginx машины уже работает — ничего не тронуто")
    if not (nginx := version()):
        return refuse("nginx -v: версии в ответе нет — ничего не тронуто")
    ASIDE.mkdir(mode=0o700)
    (ASIDE / "sites").mkdir()
    try:
        for path in sorted(ENABLED.iterdir()):
            path.rename(ASIDE / "sites" / path.name)
        certificate(ASIDE, MACHINE)
        certificate(PLACES.letsencrypt / "live" / site, site)
        (ENABLED / STAND).write_text(CONF.replace("{aside}", str(ASIDE)), encoding="utf-8")
        code = run("systemctl", "start", "nginx")
        why = f"systemctl start nginx: код {code}" if code else ""
    except (OSError, subprocess.SubprocessError) as failure:
        why = type(failure).__name__
    if why:
        clean()
        return refuse(f"стенд не собран: {why} — заведённое снято")
    print(nginx)
    return 0


def stranger() -> int:
    """Чужому имени отвечает сервер по умолчанию машины: её сертификат и её 404 на обоих портах."""
    chain = (ASIDE / "fullchain.pem").read_text(encoding="ascii")
    machine = hashlib.sha256(ssl.PEM_cert_to_DER_cert(chain)).hexdigest()
    mark, tls, plain = proxy_http.stranger()
    if (mark, tls, plain) != (machine, 404, 404):
        whose = "машины" if mark == machine else "не машины"
        return refuse(f"чужому имени — сертификат {whose}, коды {tls} и {plain}")
    return 0


def http2() -> int:
    """Чужой сайт по своему имени выбирает `h2`: наш `listen` без `http2` его не гасит."""
    ctx = proxy_http.unchecked()
    ctx.set_alpn_protocols(["h2", "http/1.1"])
    with proxy_http.connect(proxy_http.Target(NEIGHBOUR), ctx=ctx) as sock:
        chosen = sock.selected_alpn_protocol() if isinstance(sock, ssl.SSLSocket) else None
    return 0 if chosen == "h2" else refuse(f"чужой сайт: {chosen or 'без ALPN'}, а не h2")


def secret_file(whose: str) -> Path:
    return PLACES.plain if whose == "now" else ASIDE / "prior"


def password(whose: str) -> str:
    return secret_file(whose).read_text(encoding="utf-8").strip()


def basic(whose: str) -> str:
    return base64.b64encode(f"{USER}:{password(whose)}".encode()).decode()


def auth(whose: str) -> tuple[tuple[str, str], ...]:
    return (("Authorization", f"Basic {basic(whose)}"),)


def target() -> proxy_http.Target:
    """Сайт на этой машине; сертификат стенда — свой корень."""
    site = os.environ[SITE_ENV]
    return proxy_http.Target(site, cafile=str(PLACES.letsencrypt / "live" / site / "fullchain.pem"))


def ask(method: str, path: str, size: str, whose: str) -> int:
    """Запрос через прокси с паролем сайта — нынешним или прежним: код, заголовки, тело, время."""
    proxy_http.TIMEOUT = WAIT
    began = time.monotonic()
    answer = proxy_http.ask(target(), method, path, headers=auth(whose), body=b"0" * int(size))
    found = {"status": answer.status, "type": answer.one("content-type")}
    found |= {"cache": answer.one("cache-control"), "rid": answer.one("x-request-id")}
    found |= {"server": answer.one("server"), "body": answer.body.decode("utf-8", "replace")}
    print(json.dumps(found | {"took": time.monotonic() - began}, ensure_ascii=False))
    return 0


def query() -> int:
    """A201: метка в строке запроса, с паролем и без него, не уходит ни в журнал доступа, ни в
    журнал ошибок прокси; строки обоих запросов в журнале есть, и путь в них — без `?`."""
    mark = secrets.token_hex(16)
    access, errors = (LOGS / f"ai-geo-audit.{name}.log" for name in ("access", "error"))
    size = access.stat().st_size
    for path, known in QUERIES:
        head = auth("now") if known else ()
        proxy_http.ask(target(), "GET", f"{path}?token={mark}", headers=head)
    time.sleep(LAG)
    added = access.read_bytes()[size:].decode("utf-8", "replace")
    if mark in added + errors.read_text(encoding="utf-8", errors="replace"):
        return refuse("метка строки запроса — в журналах прокси")
    paths = [row.split()[3] for row in added.splitlines()]
    if any("?" in path for path in paths):
        return refuse("путь в журнале прокси — со строкой запроса")
    if (seen := sum(path in paths for path, _known in QUERIES)) != len(QUERIES):
        return refuse(f"запросов пробы в журнале прокси: {seen}, ждали {len(QUERIES)}")
    return 0


def locked() -> int:
    """A199 по http2: с ним у чужих сайтов nginx отдаёт его и нашему — порт общий, а клиент проб
    ходит по HTTP/1.1. Без пароля `/` и `/api/health` — 401; в аргументах пароля нет."""
    site, chain = os.environ[SITE_ENV], str(target().cafile)
    where = ("--resolve", f"{site}:443:127.0.0.1", "--cacert", chain, "--max-time", "20")
    shown = ("--silent", "--output", "/dev/null", "--write-out", "%{http_version} %{http_code}")
    for path in LOCKED:
        got = called("curl", "-q", "--http2", *where, *shown, f"https://{site}{path}").stdout
        if got != "2 401":
            return refuse(f"{path}: {got or 'ответа нет'}, а не 2 401")
    return 0


def keep() -> int:
    """Прежний пароль — в свой каталог, до его замены."""
    shutil.copy2(PLACES.plain, ASIDE / "prior")
    return 0


def leaks() -> int:
    """Пароли сайта, прежний и нынешний, и их вид в заголовке — в тексте со входа, в журналах хода
    и в журналах прокси: печатает имена найденных или «0»."""
    folders = [path for path in (DEPLOYED, LOGS) if path.is_dir()]
    files = [path for folder in folders for path in folder.iterdir() if path.is_file()]
    texts = [path.read_text(encoding="utf-8", errors="replace") for path in files]
    whole = "\n".join([sys.stdin.read(), *texts])
    names = {"now": "пароль сайта", "prior": "прежний пароль сайта"}
    found = [
        name
        for whose, name in names.items()
        if any(value in whole for value in (password(whose), basic(whose)))
    ]
    print(", ".join(found) or "0")
    return 0


def mask() -> int:
    """Текст со входа, пароли сайта и их вид в заголовке в нём — «<значение>»: так шаг печатает
    красное (A183). Пароля ещё нет — прятать нечего."""
    text = sys.stdin.read()
    for whose in ("now", "prior"):
        if secret_file(whose).is_file():
            for value in (password(whose), basic(whose)):
                text = text.replace(value, "<значение>")
    print(text, end="")
    return 0


def clean() -> int:
    """Стенд снят: nginx остановлен, свои файлы убраны, сайты раннера — на месте."""
    if not ASIDE.is_dir():
        return refuse("стенд не заведён — ничего не тронуто")
    code = run("systemctl", "stop", "nginx")
    for path in files():
        path.unlink(missing_ok=True)
    for path in sorted((ASIDE / "sites").iterdir()):
        path.rename(ENABLED / path.name)
    for folder in folders():
        if folder.exists():
            shutil.rmtree(folder)
    return code


MODES: dict[str, Callable[..., int]] = {
    "stand": stand,
    "stranger": stranger,
    "http2": http2,
    "ask": ask,
    "query": query,
    "locked": locked,
    "keep": keep,
    "leaks": leaks,
    "mask": mask,
    "clean": clean,
}


def main(argv: list[str]) -> int:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return refuse("только на машине джобы CI — помощник правит nginx машины")
    if os.geteuid() != 0:
        return refuse("нужен root — sudo -n из шага оракула")
    if not argv or argv[0] not in MODES or len(argv) != (5 if argv[0] == "ask" else 1):
        return refuse(f"режим — {', '.join(MODES)}; у ask — метод, путь, размер тела и чей пароль")
    try:
        return MODES[argv[0]](*argv[1:])
    except (OSError, ValueError, subprocess.SubprocessError) as failure:
        return refuse(f"{argv[0]}: {type(failure).__name__}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
