"""Прокси хоста для скрипта выката — `verify --proxy`: пробы прокси с именем сайта и их суд.
Только стандартная библиотека.

Каждая проба — строка «ок», «красное» или «не проверено» без значений пароля и без имён чужих
сайтов. Дошёл ли запрос до web и api, проба судит по журналам с начала пробы: строка прокси
несёт адрес и номер запроса, строка api — номер и адрес клиента, строка web — путь и адрес из
`X-Forwarded-For`. Пароля на сервере нет — пробы с паролем не идут, и это не «ок».
"""

from __future__ import annotations

import base64
import json
import re
import secrets
import time
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from proxy_http import Answer, Shake, Target, ask, handshake, idle, silence
from proxy_site import USER, Places, Runner, password_problems

OK, RED, SKIP, WARN = "ок", "красное", "не проверено", "предупреждение"
#: Без пароля — 401 везде, проверка здоровья тоже.
NO_PASSWORD = (("GET", "/"), ("GET", "/x/y"), ("GET", "/api/health"), ("GET", "/api/nope"))
SPOOF = "198.51.100.7"
CIPHERS = frozenset(
    {
        "ECDHE-ECDSA-AES128-GCM-SHA256",
        "ECDHE-RSA-AES128-GCM-SHA256",
        "ECDHE-ECDSA-AES256-GCM-SHA384",
        "ECDHE-RSA-AES256-GCM-SHA384",
        "ECDHE-ECDSA-CHACHA20-POLY1305",
        "ECDHE-RSA-CHACHA20-POLY1305",
    }
)
#: certbot продлевает за 30 дней до конца срока, по таймеру: меньше 14 — продление не идёт.
CERT_DAYS = 14
#: Заголовки прокси у каждого ответа — ровно по одному.
OWN = {
    "strict-transport-security": "max-age=31536000",
    "x-robots-tag": "noindex, nofollow",
    "x-content-type-options": "nosniff",
}
#: Заголовки, что прокси вправе менять у ответа web: соединение, дата, свои три.
HOP = frozenset({"connection", "keep-alive", "transfer-encoding", "date", "server", *OWN})
REQUEST_ID_RE = re.compile(r"[0-9a-f]{32}")
ASSET_RE = re.compile(rb'(?:src|href)="(/assets/[^"?#]+)"')
PAGE_MARKS = (b'lang="ru"', b"<title>AI GEO Audit</title>")
NO_PLAIN = "пробы с паролем пропущены: пароля на сервере нет"
#: Чем api отвечает без пропуска: ворота входа закрывают и путь, которого нет, раньше маршрута.
GATE = ("x-access-refusal", "signed-out")
#: Путь запроса с незаконченными заголовками: другие пробы его не спрашивают.
UNFINISHED = "/api/unfinished"
#: Незаконченные заголовки держат соединение дольше окна: срок — чужого сервера по умолчанию.
HELD = (
    "незаконченные заголовки держат соединение {:.0f} с и дольше, ждали до {:.0f}; до web и api "
    "запрос не дошёл — срок задаёт сервер по умолчанию на порту TLS"
)
#: Сколько ждём закрытия сверх окна, с.
GRACE = 3.0
#: Шесть видов ответов прокси и их коды.
KINDS = {
    "без пароля": 401,
    "страница": 200,
    "файл сборки": 200,
    "здоровье": 200,
    "api без пропуска": 403,
    "отказ 429": 429,
}


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Row:
    state: str
    text: str


@dataclass(frozen=True)
class Pace:
    """Сроки проб: окно закрытия медленного тела, окно незаконченных заголовков, предел молчания
    после ответа, пачка частоты и пауза после неё. Тесты сжимают время.

    Срок первых заголовков соединения — не наш: nginx заводит его до имени сайта, от сервера по
    умолчанию на порту, а он на общей машине чужой. Своего срока у того нет — 60 с nginx."""

    closed: tuple[float, float] = (10.0, 13.0)
    headers: tuple[float, float] = (1.0, 63.0)
    idle: float = 16.0
    burst: int = 120
    threads: int = 20
    refused: int = 60
    after: float = 5.0


class Journals(Protocol):
    """Строки журналов с начала пробы: доступа прокси, web и api."""

    def proxy(self) -> list[str]: ...

    def web(self) -> list[str]: ...

    def api(self) -> list[str]: ...


@dataclass(frozen=True)
class ProxyLine:
    addr: str
    method: str
    path: str
    status: str
    rid: str


@dataclass
class Probe:
    """С чем идёт `verify --proxy`: цель, журналы, страница выкаченного образа web, образец 429
    файла договора, ответ web мимо прокси по пути, пароль сайта или None."""

    target: Target
    journals: Journals
    page: bytes
    sample: Mapping[str, Any]
    direct: Callable[[str], Answer]
    password: str | None
    pace: Pace = field(default_factory=Pace)
    shake: Callable[[Target, str], Shake] = handshake
    sleep: Callable[[float], None] = time.sleep
    now: Callable[[], datetime] = utc_now

    def auth(self, password: str | None = None) -> tuple[str, str]:
        secret = self.password if password is None else password
        token = base64.b64encode(f"{USER}:{secret}".encode()).decode()
        return ("Authorization", f"Basic {token}")

    def ask(self, method: str, path: str, *extra: tuple[str, str], tls: bool = True) -> Answer:
        return ask(self.target, method, path, headers=extra, tls=tls)


def row(problems: list[str], good: str) -> Row:
    return Row(RED, "; ".join(problems)) if problems else Row(OK, good)


def proxy_lines(journals: Journals) -> list[ProxyLine]:
    """Строка прокси: время, адрес, метод, путь, код, размер, время ответа, номер запроса."""
    found = []
    for line in journals.proxy():
        parts = line.split()
        if len(parts) == 8:
            found.append(ProxyLine(parts[1], parts[2], parts[3], parts[4], parts[7]))
    return found


def api_entries(journals: Journals) -> list[dict[str, Any]]:
    """Строки журнала api, что разобрались объектом."""
    found = []
    for line in journals.api():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            found.append(entry)
    return found


def api_lines(journals: Journals) -> dict[str, str]:
    """Номер запроса → адрес клиента по строкам доступа api."""
    return {
        str(entry["request_id"]): str(entry["client"])
        for entry in api_entries(journals)
        if entry.get("request_id") and "client" in entry
    }


def reached_api(journals: Journals, path: str, statuses: Iterable[str]) -> int:
    """Сколько отказов прокси по пути дошло до api — по номерам запросов."""
    wanted = set(statuses)
    refused = {
        line.rid for line in proxy_lines(journals) if line.path == path and line.status in wanted
    }
    return len(refused & set(api_lines(journals)))


def reached_web(journals: Journals, paths: Iterable[str], addrs: set[str]) -> int:
    """Сколько строк журнала web — с этими путями и адресами клиента, что видит прокси."""
    wanted = set(paths)
    rows = (line.split() for line in journals.web())
    return sum(len(row) == 6 and row[2] in wanted and row[5] in addrs for row in rows)


def reached_at_all(journals: Journals, path: str) -> int:
    """Сколько строк web и api — с этим путём, от кого бы ни пришли."""
    web = [row[2] for row in map(str.split, journals.web()) if len(row) == 6]
    api = [entry.get("path") for entry in api_entries(journals)]
    return web.count(path) + api.count(path)


def site_password(places: Places) -> str | None:
    """Открытый пароль сайта из своего файла 600 root; нет файла или пуст — None."""
    try:
        text = places.plain.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    return text or None


def password_row(places: Places, runner: Runner, *, uid: int, gid: int) -> Row:
    """Файл паролей в `verify --proxy`: изъян — красное с названием, без значений."""
    problems = password_problems(places, runner, uid=uid, gid=gid)
    return row(["файл паролей: " + "; ".join(problems)] * bool(problems), "файл паролей годен")


def no_password(probe: Probe) -> tuple[list[Row], Answer]:
    """Без пароля: 401 и `Basic` на пяти запросах; ни один не дошёл до web. Адрес проб — из строк
    журнала прокси: нет хоть одной — судить о web нечем."""
    asked = [*NO_PASSWORD, ("HEAD", "/")]
    answers = [(method, path, probe.ask(method, path)) for method, path in asked]
    bad = [
        f"{method} {path}: {answer.status}"
        for method, path, answer in answers
        if answer.status != 401 or not (answer.one("www-authenticate") or "").startswith("Basic")
    ]
    lines = proxy_lines(probe.journals)
    ours = {line.addr for line in lines if line.status == "401"}
    reached = reached_web(probe.journals, (path for _, path in asked), ours)
    problems = [f"без пароля не 401 с Basic: {', '.join(bad)}"] * bool(bad)
    problems += [f"без пароля до web дошло: {reached}"] * bool(reached)
    if set(asked) - {(line.method, line.path) for line in lines}:
        problems.append("журнал прокси не видит проб без пароля — «до web не дошло» судить нечем")
    return [row(problems, "без пароля — 401 с Basic на 5 запросах, до web не дошёл ни один")], (
        answers[0][2]
    )


def with_password(probe: Probe) -> tuple[list[Row], Answer, Answer]:
    """С паролем: страница — побайтно страница образа web, `/api/health` — `{"status": "ok"}`;
    с пустым паролем — 401. Журнал web видит эти запросы — иначе «до web не дошёл» судить нечем."""
    page = probe.ask("GET", "/", probe.auth())
    health = probe.ask("GET", "/api/health", probe.auth())
    empty = probe.ask("GET", "/", probe.auth(""))
    problems = [f"с пустым паролем: {empty.status}"] * (empty.status != 401)
    if page.status != 200 or page.body != probe.page:
        problems.append(f"страница: {page.status}, тело не равно странице образа")
    elif not all(mark in page.body for mark in PAGE_MARKS):
        problems.append("страница без lang=ru или заголовка AI GEO Audit")
    try:
        state = json.loads(health.body)
    except ValueError:
        state = None
    if health.status != 200 or state != {"status": "ok"}:
        problems.append(f"проверка здоровья: {health.status}")
    ours = {line.addr for line in proxy_lines(probe.journals) if line.status == "200"}
    if ours and not reached_web(probe.journals, ("/", "/api/health"), ours):
        problems.append("журнал web не видит запросов прокси — «до web не дошло» судить нечем")
    return [row(problems, "с паролем — страница образа и здоровье ок")], page, health


def request_id(probe: Probe) -> Row:
    """Номер и адрес клиента — прокси: присланные `X-Request-ID` и `X-Forwarded-For` не
    проходят; у api тот же номер и адрес машины пробы, каким его видит прокси."""
    sent = f"probe-{secrets.token_hex(6)}"
    answer = probe.ask(
        "GET", "/api/health", probe.auth(), ("X-Forwarded-For", SPOOF), ("X-Request-ID", sent)
    )
    rid = answer.one("x-request-id") or ""
    if not REQUEST_ID_RE.fullmatch(rid):
        return Row(RED, "номер ответа — не номер прокси из 32 знаков")
    seen = next((line for line in proxy_lines(probe.journals) if line.rid == rid), None)
    client = api_lines(probe.journals).get(rid)
    problems = ["в журнале прокси нет строки с номером ответа"] * (seen is None)
    if client is None:
        problems.append("в журнале api нет строки с номером ответа")
    elif client == SPOOF:
        problems.append("api видит подставной адрес клиента")
    elif seen is not None and client != seen.addr:
        problems.append("адрес клиента у api — не тот, что видит прокси")
    return row(problems, "номер запроса и адрес клиента — от прокси, у api те же")


def tls(probe: Probe) -> list[Row]:
    """TLS 1.3 и 1.2 проходят, шифр 1.2 из списка, сертификат на имя сайта, срок — от 14 дней;
    1.1 — отказ рукопожатия ответом сервера о версии, выбор версии ниже 1.1 — красное; до такого
    ответа не дошло — «не проверено» с причиной."""
    rows = []
    for version in ("1.3", "1.2"):
        shake = probe.shake(probe.target, version)
        problems = []
        if not shake.done:
            why = f" — {shake.why}" if shake.why else ""
            problems.append(f"TLS {version}: рукопожатие не прошло{why}")
        else:
            if version == "1.2" and shake.cipher not in CIPHERS:
                problems.append("шифр TLS 1.2 не из списка")
            if probe.target.site not in shake.names:
                problems.append("сертификат не на имя сайта")
            if shake.until is None or shake.until - probe.now() < timedelta(days=CERT_DAYS):
                problems.append(f"сертификат действует меньше {CERT_DAYS} дней")
        rows.append(row(problems, f"TLS {version} — ок"))
    old = probe.shake(probe.target, "1.1")
    if old.done is None:
        rows.append(Row(SKIP, f"TLS 1.1 не проверено: {old.why}"))
    else:
        problems = ["TLS 1.1 принят"] * bool(old.done)
        problems += ["TLS 1.1: сервер выбрал TLS ниже 1.1"] * old.below
        rows.append(row(problems, "TLS 1.1 — отказ рукопожатия"))
    return rows


def plain(probe: Probe) -> Row:
    """Обычный порт: перенаправление на https своего имени со строкой запроса; неизвестный
    вызов выдачи — 404 без перенаправления и не страница сервиса."""
    moved = probe.ask("GET", "/x?y=1", tls=False)
    token = secrets.token_urlsafe(16)
    missing = probe.ask("GET", f"/.well-known/acme-challenge/{token}", tls=False)
    problems = []
    if moved.status != 301 or moved.one("location") != f"https://{probe.target.site}/x?y=1":
        problems.append(f"обычный порт: {moved.status} без перенаправления на своё имя")
    if missing.status != 404 or missing.all("location") or PAGE_MARKS[0] in missing.body:
        problems.append(f"выдача сертификата: {missing.status} вместо 404 nginx")
    return row(problems, "обычный порт — 301 на своё имя, выдача — 404")


def refusal_problems(answer: Answer, sample: Mapping[str, Any]) -> list[str]:
    head = sample["headers"]
    problems = []
    try:
        body = json.loads(answer.body)
    except ValueError:
        body = None
    if body != sample["body"] or answer.one("content-type") != head["content-type"]:
        problems.append("тело 429 — не образец договора")
    if answer.one("retry-after") != head["retry-after"]:
        problems.append("429 без Retry-After образца")
    if "no-store" not in (answer.one("cache-control") or ""):
        problems.append("429 без no-store")
    return problems


def burst(probe: Probe) -> tuple[Row, Answer | None]:
    """Пачка с паролем разом: отказов 429 не меньше порога, каждый — образец договора, до api
    дошли только пропущенные; после паузы — 200. Пачка без пароля до api не доходит."""
    pace = probe.pace

    def hit(headers: tuple[tuple[str, str], ...]) -> list[Answer]:
        with ThreadPoolExecutor(pace.threads) as pool:
            return list(
                pool.map(lambda _: probe.ask("GET", "/api/health", *headers), range(pace.burst))
            )

    answers = hit((probe.auth(),))
    refused = [answer for answer in answers if answer.status == 429]
    problems = [f"ответов 429: {len(refused)} — меньше {pace.refused}"] * (
        len(refused) < pace.refused
    )
    problems += sorted(
        {problem for answer in refused for problem in refusal_problems(answer, probe.sample)}
    )
    hit(())
    if reached := reached_api(probe.journals, "/api/health", {"429", "401"}):
        problems.append(f"отказы прокси дошли до api: {reached}")
    probe.sleep(pace.after)
    after = probe.ask("GET", "/api/health", probe.auth())
    problems += [f"после паузы: {after.status}"] * (after.status != 200)
    return row(
        problems, f"частота — 429 по образцу: {len(refused)}, до api — только пропущенные"
    ), (refused[0] if refused else None)


def header_problems(name: str, answer: Answer) -> list[str]:
    problems = [
        f"{name}: {header} не один или не тот"
        for header, value in OWN.items()
        if answer.one(header) != value
    ]
    return problems + [f"{name}: Server не nginx без версии"] * (answer.one("server") != "nginx")


def passed(name: str, direct: Answer, answer: Answer) -> list[str]:
    """Заголовки web у ответа через прокси те же, что у web напрямую."""
    theirs = {key.lower() for key, _ in direct.headers} - HOP - {"x-request-id", "content-length"}
    changed = sorted(key for key in theirs if direct.all(key) != answer.all(key))
    return [f"{name}: заголовки web изменены: {', '.join(changed)}"] * bool(changed)


def headers(probe: Probe, answers: Mapping[str, Answer | None]) -> Row:
    """Шесть видов ответов — у каждого ровно по одному своему заголовку, `Server` без версии;
    заголовки web у страницы и здоровья проходят без изменений."""
    page = answers["страница"]
    asset = ASSET_RE.search(page.body) if page else None
    found = dict(answers)
    found["файл сборки"] = probe.ask("GET", asset[1].decode(), probe.auth()) if asset else None
    gate = found["api без пропуска"] = probe.ask("GET", "/api/nope", probe.auth())
    problems = [f"{name}: ответа нет" for name, answer in found.items() if answer is None]
    if gate.status == KINDS["api без пропуска"] and gate.one(GATE[0]) != GATE[1]:
        problems.append(f"api без пропуска: {gate.status}, но не «{GATE[1]}» сервиса")
    for name, answer in found.items():
        if answer is not None and answer.status != KINDS[name]:
            problems.append(f"{name}: {answer.status} вместо {KINDS[name]}")
        if answer is not None:
            problems += header_problems(name, answer)
    for name, path in (("страница", "/"), ("здоровье", "/api/health")):
        if (answer := found[name]) is not None:
            problems += passed(name, probe.direct(path), answer)
    return row(problems, "заголовки прокси — по одному у шести видов ответов, web — без изменений")


def slow(probe: Probe) -> Row:
    """Медленный клиент закрыт в окне срока — у заголовков оно своё, — ответ — только 408, до api
    не дошёл; молчащее соединение после ответа закрыто не позже предела. Заголовки держат дольше
    окна, а до web и api не дошли — «предупреждение»: этот срок — чужого сервера, не наш."""
    site = probe.target.site.encode()
    auth = ": ".join(probe.auth()).encode()
    starts = {
        "заголовки не закончены": (
            b"GET " + UNFINISHED.encode() + b" HTTP/1.1\r\nHost: " + site + b"\r\nX-A: 1\r\n",
            probe.pace.headers,
        ),
        "тело не дошло": (
            b"POST /api/x HTTP/1.1\r\nHost: "
            + site
            + b"\r\n"
            + auth
            + b"\r\nContent-Length: 100\r\n\r\n"
            + b"0" * 10,
            probe.pace.closed,
        ),
    }
    problems: list[str] = []
    spent: dict[str, float] = {}
    for name, (start, (low, high)) in starts.items():
        took, data = silence(probe.target, start, high + GRACE)
        spent[name] = took
        late = name == "заголовки не закончены" and took > high
        if not low <= took <= high and not late:
            problems.append(f"{name}: закрыто через {took:.0f} с")
        if data and not data.startswith(b"HTTP/1.1 408"):
            problems.append(f"{name}: ответ не 408")
    if reached := reached_api(probe.journals, "/api/x", {"408"}):
        problems.append(f"медленный запрос дошёл до api: {reached}")
    if reached := reached_at_all(probe.journals, UNFINISHED):
        problems.append(f"незаконченный запрос дошёл до web или api: {reached}")
    if (
        took := idle(probe.target, "/api/health", probe.auth(), probe.pace.idle + GRACE)
    ) > probe.pace.idle:
        problems.append(f"молчащее соединение открыто дольше {probe.pace.idle:.0f} с")
    held, limit = spent["заголовки не закончены"], probe.pace.headers[1]
    if held > limit and not problems:
        return Row(WARN, HELD.format(held, limit))
    return row(
        problems, f"медленный клиент закрыт в срок, до api не дошёл; заголовки — через {held:.0f} с"
    )


def verify(probe: Probe) -> list[Row]:
    """`verify --proxy`: без пароля, TLS, обычный порт; с паролем — страница, номер и адрес,
    частота, заголовки, медленный клиент. Пароля нет — строка «пропущены», а не «ок»."""
    rows, refused401 = no_password(probe)
    rows += tls(probe)
    rows.append(plain(probe))
    if probe.password is None:
        return [*rows, Row(SKIP, NO_PLAIN)]
    found, page, health = with_password(probe)
    rows += found
    rows.append(request_id(probe))
    limited, refused429 = burst(probe)
    rows.append(limited)
    answers = {
        "без пароля": refused401,
        "страница": page,
        "здоровье": health,
        "отказ 429": refused429,
    }
    rows.append(headers(probe, answers))
    rows.append(slow(probe))
    return rows
