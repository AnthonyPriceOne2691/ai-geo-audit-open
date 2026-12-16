"""Разбор файла прокси хоста `deploy/proxy/ai-geo-audit.conf` и сниппета заголовков без Docker
(6б; первые строки A199–A207 и A210): пароль на весь блок TLS, заголовки к web, журнал без
строки запроса, версии и шифры TLS, заголовки ответа, блок обычного порта, своё имя без сервера по
умолчанию, зона частоты, предел тела и отказы по файлу договора, пределы ожидания. Разбор nginx —
помощник теста web; значения — литералами спеки, а не константами кода (L36).
"""

from __future__ import annotations

import importlib
import json
import re

import api_probes as probes
import envguard
import pytest
import test_web_conf as webconf
from deploy_fakes import Refused

from ai_geo_audit.api import limits

PROXY = envguard.ROOT / "deploy" / "proxy"
FILES = ("ai-geo-audit.conf", "ai-geo-audit-headers.conf")
#: Подстановки шаблона — имя сайта и адрес web на петле; значения теста выдуманы.
SITE, WEB = "ai-geo-audit.example.test", "127.0.0.1:18080"
PLACEHOLDERS = {"@SITE@": SITE, "@WEB@": WEB}
#: Свои файлы на машине: сниппет, файл паролей, каталог выдачи сертификата, журналы.
SNIPPET = "/etc/nginx/snippets/ai-geo-audit-headers.conf"
PASSWORDS = "/etc/nginx/ai-geo-audit.htpasswd"
ACME = "/var/www/ai-geo-audit-acme"
LOGS = "/var/log/nginx/ai-geo-audit."
#: Три заголовка сниппета (A203).
HEADERS = {
    "Strict-Transport-Security": "max-age=31536000",
    "X-Robots-Tag": "noindex, nofollow",
    "X-Content-Type-Options": "nosniff",
}
#: Заголовки к web на уровне server (A200): адрес клиента — перезаписью, номер запроса — свой,
#: пароль сайта дальше не идёт.
FORWARDED = {
    "Host": "$host",
    "X-Forwarded-For": "$remote_addr",
    "X-Forwarded-Proto": "$scheme",
    "X-Request-ID": "$request_id",
    "Authorization": "",
}
#: Поля журнала (A201) — без строки запроса и заголовков пропуска.
FIELDS = "msec remote_addr request_method uri status body_bytes_sent request_time request_id"
CIPHERS = (
    "ECDHE-ECDSA-AES128-GCM-SHA256 ECDHE-RSA-AES128-GCM-SHA256 ECDHE-ECDSA-AES256-GCM-SHA384 "
    "ECDHE-RSA-AES256-GCM-SHA384 ECDHE-ECDSA-CHACHA20-POLY1305 ECDHE-RSA-CHACHA20-POLY1305"
)
#: TLS (A202): ровно эти значения на уровне server блока TLS; сертификат — по имени сайта.
TLS = {
    "ssl_protocols": ["TLSv1.2", "TLSv1.3"],
    "ssl_ciphers": [":".join(CIPHERS.split())],
    "ssl_prefer_server_ciphers": ["off"],
    "ssl_session_tickets": ["off"],
    "ssl_session_cache": ["shared:ai_geo_audit_tls:10m"],
    "ssl_certificate": [f"/etc/letsencrypt/live/{SITE}/fullchain.pem"],
    "ssl_certificate_key": [f"/etc/letsencrypt/live/{SITE}/privkey.pem"],
}
ZONE = ["$binary_remote_addr", "zone=ai_geo_audit_site:10m", "rate=10r/s"]
LIMIT = ["zone=ai_geo_audit_site", "burst=40", "nodelay"]
#: Пределы ожидания (A210).
TIMEOUTS = {
    "client_header_timeout": "10s",
    "client_body_timeout": "10s",
    "send_timeout": "10s",
    "keepalive_timeout": "15s",
    "proxy_connect_timeout": "5s",
    "proxy_read_timeout": "35s",
    "proxy_send_timeout": "35s",
}
#: Отказы прокси на `/api/` (A207): код → `id` образца раздела «прокси» файла договора.
REFUSALS = {
    "413": "proxy-too-large",
    "429": "proxy-rate-limited",
    "502": "proxy-bad-gateway",
    "504": "proxy-gateway-timeout",
}
#: Новый образец раздела «прокси» (A207) — литералом спеки.
RATE_LIMITED = {
    "status": 429,
    "headers": {"content-type": "application/json", "retry-after": "2"},
    "body": {
        "detail": "Слишком много запросов — подождите немного",
        "kind": "rate-limited",
        "retry": True,
    },
}
Found = webconf.Found
Parts = dict[str, Found]
pick = webconf.pick


def build(text: str) -> str:
    """Шаблон с подставленными именем сайта и адресом web."""
    for mark, value in PLACEHOLDERS.items():
        text = text.replace(mark, value)
    return text


def split(found: Found) -> Parts:
    """Директивы уровня http и двух блоков server: блок с `listen` на 443 — `tls`, на 80 —
    `plain`; `all` — всё вместе."""
    parts: Parts = {"all": found, "http": []}
    servers: list[Found] = []
    for block, words in found:
        if block == "http" and words == ["server"]:
            servers.append([])
        elif block == "http":
            parts["http"].append((block, words))
        else:
            servers[-1].append((block, words))
    for server in servers:
        ports = {args[0].rsplit(":", 1)[-1] for _, args in pick(server, "listen")}
        parts[{"443": "tls", "80": "plain"}.get(" ".join(sorted(ports)), "other")] = server
    return parts


def shape_problems(text: str, parts: Parts) -> list[str]:
    """Подстановок — ровно две; блоков server — два: обычный порт и TLS."""
    marks = set(re.findall(r"@[A-Z_]+@", text))
    problems = [f"подстановки шаблона — {sorted(marks)}"] * (marks != set(PLACEHOLDERS))
    blocks = sorted(name for name in parts if name not in ("all", "http"))
    return problems + [f"блоки server — {blocks}"] * (blocks != ["plain", "tls"])


def password_problems(parts: Parts) -> list[str]:
    """A199: пароль и файл паролей — один раз, на уровне server блока TLS; `auth_basic off` нет
    нигде."""
    basic = pick(parts["all"], "auth_basic")
    problems = [f"auth_basic off: {block}" for block, args in basic if args == ["off"]]
    for name, want in (("auth_basic", None), ("auth_basic_user_file", [PASSWORDS])):
        found = [
            (part, block, args)
            for part in ("plain", "tls")
            for block, args in pick(parts.get(part, []), name)
            if args != ["off"]
        ]
        if [(part, block) for part, block, _ in found] != [("tls", "server")]:
            problems.append(f"{name} — {found}, а не один на уровне server блока TLS")
        elif want is not None and found[0][2] != want:
            problems.append(f"{name} — {found[0][2]}")
    return problems


def forwarded_problems(parts: Parts) -> list[str]:
    """A200: заголовки к web — ровно пять, на уровне server; ни один `location` не задаёт своих
    `proxy_set_header` и `proxy_hide_header`."""
    tls = parts.get("tls", [])
    found = sorted(args for block, args in pick(tls, "proxy_set_header") if block == "server")
    want = sorted([name, value] for name, value in FORWARDED.items())
    problems = [f"proxy_set_header на уровне server — {found}"] * (found != want)
    return problems + [
        f"{block}: свой {name}"
        for name in ("proxy_set_header", "proxy_hide_header")
        for block, _ in pick(tls, name)
        if block != "server"
    ]


def log_problems(parts: Parts) -> list[str]:
    """A201: формат — один, `ai_geo_audit_safe`, поля спеки, без строки запроса и заголовков
    пропуска; у обоих блоков — свои журналы, ошибки — с уровня crit."""
    formats = {args[0]: " ".join(args[1:]) for _, args in pick(parts["http"], "log_format")}
    fields = re.findall(r"\$\{?(\w+)", formats.get("ai_geo_audit_safe", ""))
    problems = [f"в формате ${name}" for name in webconf.FORBIDDEN.split() if name in fields]
    problems += [f"форматы — {sorted(formats)}, поля {fields}"] * (
        sorted(formats) != ["ai_geo_audit_safe"] or " ".join(fields) != FIELDS
    )
    for part in ("plain", "tls"):
        logs, errors = (
            pick(parts.get(part, []), "access_log"),
            pick(parts.get(part, []), "error_log"),
        )
        want = [("server", [f"{LOGS}access.log", "ai_geo_audit_safe"])]
        problems += [f"{part}: access_log — {logs}"] * (logs != want)
        problems += [f"{part}: error_log — {errors}"] * (
            errors != [("server", [f"{LOGS}error.log", "crit"])]
        )
    return problems


def tls_problems(parts: Parts) -> list[str]:
    """A202: версии, шифры, сеансы и сертификат — значения спеки на уровне server блока TLS;
    `ssl_stapling` нет."""
    tls = parts.get("tls", [])
    problems = [
        f"{name} — {pick(tls, name)}"
        for name, want in TLS.items()
        if pick(tls, name) != [("server", want)]
    ]
    return problems + [f"ssl_stapling — {pick(parts['all'], 'ssl_stapling')}"] * bool(
        pick(parts["all"], "ssl_stapling")
    )


def header_problems(parts: Parts, snippet: Found) -> list[str]:
    """A203: в сниппете — три заголовка спеки, каждый с `always`; сниппет — на уровне server
    блока TLS и в каждом его `location` со своим `add_header`; nosniff web скрыт на уровне
    server; `server_tokens off` — в обоих блоках."""
    heads = {args[0]: args[1:] for _, args in pick(snippet, "add_header")}
    problems = [f"в сниппете {words[0]}" for _, words in snippet if words[0] != "add_header"]
    problems += [f"{name} — без always" for name, rest in heads.items() if rest[1:] != ["always"]]
    values = {name: rest[0] for name, rest in heads.items()}
    problems += [f"заголовки сниппета — {values}"] * (values != HEADERS)
    tls = parts.get("tls", [])
    own = {"server"} | {block for block, _ in pick(tls, "add_header")}
    found = pick(tls, "include")
    problems += [
        f"{block}: нет include сниппета" for block in sorted(own) if (block, [SNIPPET]) not in found
    ]
    hidden = pick(tls, "proxy_hide_header")
    want = [("server", ["X-Content-Type-Options"])]
    problems += [f"proxy_hide_header — {hidden}"] * (hidden != want)
    for part in ("plain", "tls"):
        tokens = pick(parts.get(part, []), "server_tokens")
        problems += [f"{part}: server_tokens — {tokens}"] * (tokens != [("server", ["off"])])
    return problems


def plain_problems(parts: Parts) -> list[str]:
    """A204: в блоке обычного порта — только выдача сертификата из своего каталога и
    перенаправление на https своего имени; ни `proxy_pass`, ни пароля."""
    plain = parts.get("plain", [])
    inner = sorted({block for block, _ in plain if block != "server"})
    challenge, rest = (
        f"server / location {path}" for path in ("/.well-known/acme-challenge/", "/")
    )
    problems = [f"обычный порт: блоки — {inner}"] * (inner != sorted([challenge, rest]))
    acme = [words for block, words in plain if block == challenge]
    problems += [f"обычный порт: выдача сертификата — {acme}"] * (acme != [["root", ACME]])
    moved = [words for block, words in plain if block == rest]
    problems += [f"обычный порт: location / — {moved}"] * (
        moved != [["return", "301", f"https://{SITE}$request_uri"]]
    )
    banned = ("proxy_pass", "auth_basic", "auth_basic_user_file")
    return problems + [f"обычный порт: {words[0]}" for _, words in plain if words[0] in banned]


def name_problems(parts: Parts) -> list[str]:
    """A205: `server_name` — ровно имя сайта в обоих блоках; `default_server` нет; слушаем только
    IPv4: на IPv6 у машины сервера по умолчанию может не быть, и им стал бы наш блок."""
    problems = []
    for part in ("plain", "tls"):
        names = pick(parts.get(part, []), "server_name")
        problems += [f"{part}: server_name — {names}"] * (names != [("server", [SITE])])
        problems += [
            f"{part}: listen {' '.join(args)} — сервер по умолчанию"
            for _, args in pick(parts.get(part, []), "listen")
            if "default_server" in args or "default" in args
        ]
        problems += [
            f"{part}: listen {' '.join(args)} — не только IPv4"
            for _, args in pick(parts.get(part, []), "listen")
            if not args[0].isdigit()
        ]
    return problems


def rate_problems(parts: Parts) -> list[str]:
    """A206: зона частоты — на уровне http; предел и код 429 — на уровне server блока TLS, без
    своих пределов в `location`."""
    tls = parts.get("tls", [])
    zones, found = pick(parts["http"], "limit_req_zone"), pick(tls, "limit_req")
    status = pick(tls, "limit_req_status")
    return [
        *[f"limit_req_zone — {zones}"] * (zones != [("http", ZONE)]),
        *[f"limit_req — {found}"] * (found != [("server", LIMIT)]),
        *[f"limit_req_status — {status}"] * (status != [("server", ["429"])]),
    ]


def size(text: str) -> int:
    """`client_max_body_size` в байтах: `m` — МиБ."""
    return int(text.strip("m")) << 20 * text.endswith("m")


def refusal_problems(parts: Parts) -> list[str]:
    """A207: предел тела прокси — предел web и сервиса; `location /` — только `proxy_pass` к web,
    у `/api/` — ещё `error_page` 413, 429, 502, 504 на location с `id` образца; ответы web не
    перехватываются."""
    tls = parts.get("tls", [])
    mine = [size(args[0]) for _, args in pick(tls, "client_max_body_size")]
    web = [size(args[0]) for _, args in pick(webconf.read("nginx.conf"), "client_max_body_size")]
    problems = [f"предел тела: прокси {mine}, web {web}, сервис {limits.BODY_LIMIT_BYTES}"] * (
        mine != [limits.BODY_LIMIT_BYTES] or web != mine
    )
    passed = ["proxy_pass", f"http://{WEB}"]
    root = [words for block, words in tls if block == "server / location /"]
    problems += [f"location / — {root}"] * (root != [passed])
    api = sorted(words for block, words in tls if block == "server / location /api/")
    pages = [["error_page", code, f"@{name}"] for code, name in REFUSALS.items()]
    problems += [f"location /api/ — {api}"] * (api != sorted([passed, *pages]))
    for code, name in REFUSALS.items():
        problems += sample_problems(tls, code, name)
    intercept = pick(parts["all"], "proxy_intercept_errors")
    return problems + [f"proxy_intercept_errors — {intercept}"] * bool(intercept)


def sample_problems(tls: Found, code: str, name: str) -> list[str]:
    """A207: location отказа — сниппет, `no-store`, заголовки образца, пустой `types`, тип, код и
    тело образца раздела «прокси» файла договора."""
    sample = probes.sample(name)
    found = [words for block, words in tls if block == f"server / location @{name}"]
    heads = [["add_header", "Cache-Control", "no-store", "always"]]
    heads += [
        ["add_header", "Retry-After", value, "always"]
        for key, value in sample["headers"].items()
        if key == "retry-after"
    ]
    kind = ["default_type", sample["headers"]["content-type"]]
    shape = sorted([["include", SNIPPET], *heads, ["types"], kind])
    rest = sorted(words for words in found if words[0] != "return")
    returns = [words[1:] for words in found if words[0] == "return"]
    status, body = returns[0] if len(returns) == 1 and len(returns[0]) == 2 else ("", "null")
    return [
        *[f"@{name}: {rest}"] * (rest != shape),
        *[f"@{name}: код {status}, тело {json.loads(body)}"]
        * ({status, str(sample["status"])} != {code} or json.loads(body) != sample["body"]),
    ]


def seconds(text: str) -> int:
    return int(text.rstrip("s"))


def timeout_problems(parts: Parts, web_text: str = "") -> list[str]:
    """A210: пределы ожидания спеки на уровне server блока TLS; ожидание ответа web — дольше
    предела web к api, число — из `deploy/web/nginx.conf`; предел соединения у web — тот же, что у
    прокси."""
    conf = webconf.directives(web_text) if web_text else webconf.read("nginx.conf")
    tls = parts.get("tls", [])
    problems = [
        f"{name} — {pick(tls, name)}"
        for name, value in TIMEOUTS.items()
        if pick(tls, name) != [("server", [value])]
    ]
    connect = pick(conf, "proxy_connect_timeout")
    problems += [f"proxy_connect_timeout web — {connect}"] * (
        connect != [("server / location /api/", [TIMEOUTS["proxy_connect_timeout"]])]
    )
    web = [seconds(args[0]) for _, args in pick(conf, "proxy_read_timeout")]
    for name in ("proxy_read_timeout", "proxy_send_timeout"):
        mine = [seconds(args[0]) for _, args in pick(tls, name)]
        problems += [f"{name} прокси {mine} — не дольше web {web}"] * (
            not web or not mine or min(mine) <= max(web)
        )
    return problems


def problems(texts: dict[str, str]) -> list[str]:
    conf = build(texts[FILES[0]])
    parts = split(webconf.directives(conf))
    return [
        *shape_problems(texts[FILES[0]], parts),
        *password_problems(parts),
        *forwarded_problems(parts),
        *log_problems(parts),
        *tls_problems(parts),
        *header_problems(parts, webconf.directives(texts[FILES[1]])),
        *plain_problems(parts),
        *name_problems(parts),
        *rate_problems(parts),
        *refusal_problems(parts),
        *timeout_problems(parts),
    ]


def texts() -> dict[str, str]:
    return {name: (PROXY / name).read_text(encoding="utf-8") for name in FILES}


def parts() -> Parts:
    return split(webconf.directives(build(texts()[FILES[0]])))


def test_a199_password_covers_the_whole_tls_server() -> None:
    """A199, первая строка: `auth_basic` и `auth_basic_user_file` — на уровне server блока TLS,
    `auth_basic off` нет нигде; подстановок в шаблоне ровно две, блоков server — два."""
    assert shape_problems(texts()[FILES[0]], parts()) == []
    assert password_problems(parts()) == []


BAD_BUILD = [
    ("имя с ; и }", "x.example.test; } server {", WEB, "имя сайта — не имя домена"),
    ("имя с переводом строки", "x.example.test\nlisten 80", WEB, "имя сайта — не имя домена"),
    ("имя с пробелом", "x example.test", WEB, "имя сайта — не имя домена"),
    ("имя без точки", "localhost", WEB, "имя сайта — не имя домена"),
    ("имя с маской", "*.example.test", WEB, "имя сайта — не имя домена"),
    ("имя длиннее 253", ("a" * 60 + ".") * 4 + "example.test", WEB, "имя сайта — не имя домена"),
    ("адрес не на петле", SITE, "0.0.0.0:18080", "адрес web — не 127.0.0.1:<порт>"),
    ("адрес с ;", SITE, "127.0.0.1:18080; }", "адрес web — не 127.0.0.1:<порт>"),
    ("порт 0", SITE, "127.0.0.1:0", "адрес web — не 127.0.0.1:<порт>"),
    ("порт 70000", SITE, "127.0.0.1:70000", "адрес web — не 127.0.0.1:<порт>"),
]


@pytest.mark.parametrize(("case", "site", "web", "why"), BAD_BUILD, ids=[b[0] for b in BAD_BUILD])
def test_a199_build_takes_only_a_site_name_and_a_loopback_web(
    case: str, site: str, web: str, why: str
) -> None:
    """A199, пятая строка: сборка файла прокси берёт только имя домена и адрес на петле с
    портом; `;`, `}`, пробел, перевод строки, маска, другой адрес — отказ до файла, без
    значения."""
    template = texts()[FILES[0]]
    build_file = importlib.import_module("proxy_site").build
    with pytest.raises(Refused, match=f"^файл прокси: {re.escape(why)}$"):
        build_file(template, site, web)
    assert build_file(template, SITE, WEB) == build(template), case


def test_a200_forwarded_headers_are_set_only_at_server_level() -> None:
    """A200, первая строка: `X-Forwarded-For $remote_addr` — перезапись, `X-Request-ID` — свой,
    `Authorization ""`, `Host` и `X-Forwarded-Proto` — на уровне server; своих в `location` нет."""
    assert forwarded_problems(parts()) == []


def test_a201_log_format_has_no_query_or_secrets_and_errors_from_crit() -> None:
    """A201, первая строка: поля формата — спеки, без `$request`, `$request_uri`, `$args`,
    `$query_string`, `$http_authorization`, `$http_x_access_token`; журналы — свои, ошибки —
    с уровня crit."""
    assert log_problems(parts()) == []


def test_a202_tls_versions_ciphers_and_sessions() -> None:
    """A202, первая строка: TLS 1.2 и 1.3, шесть шифров ECDHE, сеансы без билетов, свой кэш,
    без `ssl_stapling`; сертификат — по имени сайта."""
    assert tls_problems(parts()) == []
    assert len(CIPHERS.split()) == 6


def test_a203_headers_snippet_is_always_and_included_where_needed() -> None:
    """A203, первая строка: три заголовка сниппета с `always`, HSTS без `includeSubDomains` и
    `preload`; сниппет — на уровне server и в каждом `location` со своим `add_header`."""
    assert header_problems(parts(), webconf.directives(texts()[FILES[1]])) == []


def test_a204_plain_port_only_serves_the_challenge_and_redirects() -> None:
    """A204, первая строка: обычный порт — выдача сертификата и 301 на https своего имени."""
    assert plain_problems(parts()) == []


def test_a205_no_default_server_and_only_the_site_name() -> None:
    """A205, первая строка: `default_server` нет; `server_name` — ровно имя сайта."""
    assert name_problems(parts()) == []


def test_a206_rate_zone_and_limit_at_server_level() -> None:
    """A206, первая строка: зона 10 запросов в секунду с адреса, запас 40 без задержки, код 429."""
    assert rate_problems(parts()) == []


def test_a207_body_limit_and_refusals_match_the_contract() -> None:
    """A207, первая строка: предел тела — 1 048 576 байт у прокси, web и сервиса; отказы `/api/` —
    образцы раздела «прокси» файла договора; новый образец `proxy-rate-limited` — литерал спеки."""
    assert refusal_problems(parts()) == []
    sample = probes.sample("proxy-rate-limited")
    assert {key: sample[key] for key in RATE_LIMITED} == RATE_LIMITED
    assert limits.BODY_LIMIT_BYTES == 1_048_576


def test_a210_timeouts_and_read_timeout_above_web() -> None:
    """A210, первая строка: пределы ожидания спеки; ожидание ответа web — 35 с, дольше 30 с web;
    соединение web с api — 5 с, как у прокси: без строки nginx ждёт 60 с, и «60s» — то же."""
    assert timeout_problems(parts()) == []
    text = (webconf.WEB / "nginx.conf").read_text(encoding="utf-8")
    limit = "        proxy_connect_timeout 5s;\n"
    assert text.count(limit) == 1
    for spoiled in (text.replace(limit, ""), text.replace(limit, limit.replace("5s", "60s"))):
        found = timeout_problems(parts(), spoiled)
        assert len(found) == 1 and found[0].startswith("proxy_connect_timeout web — "), found


#: Конец `location /` блока TLS — место порч «лишнее в location».
PASS = "proxy_pass http://@WEB@;\n    }\n\n"
LOGGED = "error.log crit;\n\n    # TLS"


def into_root(line: str) -> str:
    """`location /` блока TLS с лишней строкой."""
    return PASS.replace(";\n", f";\n        {line}\n", 1)


SPOILS = [
    (
        "пароль только в location",
        FILES[0],
        '    auth_basic "AI GEO Audit";\n',
        "",
        "auth_basic — []",
    ),
    ("лишний auth_basic off", FILES[0], PASS, into_root("auth_basic off;"), "auth_basic off: se"),
    ("XFF дописан", FILES[0], "For $remote_addr;", "For $proxy_add_x_forwarded_for;", "proxy_set"),
    ("IPv6", FILES[0], "listen 80;", "listen 80;\n    listen [::]:80;", "[::]:80 — не только"),
    ("свой заголовок к web", FILES[0], PASS, into_root("proxy_set_header X-Test 1;"), "свой proxy"),
    ("снят Authorization", FILES[0], 'Authorization "";\n', "", "proxy_set_header на уровне"),
    (
        "$request_uri в формате",
        FILES[0],
        "_method $uri",
        "_method $request_uri",
        "в формате $request_",
    ),
    ("$args в формате", FILES[0], "$request_id';", "$request_id $args';", "в формате $args"),
    ("ошибки с error", FILES[0], LOGGED, LOGGED.replace("crit", "error"), "tls: error_log"),
    ("TLSv1.1 в списке", FILES[0], "ols TLSv1.2", "ols TLSv1.1 TLSv1.2", "ssl_protocols — "),
    (
        "лишний шифр",
        FILES[0],
        "ciphers ECDHE",
        "ciphers DHE-RSA-AES128-GCM-SHA256:ECDHE",
        "ssl_ciph",
    ),
    ("билеты сеансов", FILES[0], "tickets off;", "tickets on;", "ssl_session_tickets — "),
    (
        "заголовок без сниппета",
        FILES[0],
        PASS,
        into_root('add_header X-Test "1";'),
        "/: нет include",
    ),
    (
        "includeSubDomains",
        FILES[1],
        "31536000",
        "31536000; includeSubDomains",
        "заголовки сниппета",
    ),
    ("снят always", FILES[1], '"nosniff" always;', '"nosniff";', "X-Content-Type-Options — без"),
    (
        "web на обычном порту",
        FILES[0],
        "return 301 https://@SITE@$request_uri;",
        PASS[:24],
        "порт: pr",
    ),
    (
        "default_server",
        FILES[0],
        "listen 443 ssl;",
        "listen 443 ssl default_server;",
        "по умолчанию",
    ),
    (
        "имя _",
        FILES[0],
        "listen 80;\n    server_name @SITE@;",
        "listen 80;\n    server_name _;",
        "['_'])]",
    ),
    (
        "снят limit_req",
        FILES[0],
        "    limit_req zone=ai_geo_audit_site burst=40 nodelay;\n",
        "",
        "q — []",
    ),
    ("limit_req_status 503", FILES[0], "status 429;", "status 503;", "limit_req_status — "),
    ("предел прокси 2 МБ", FILES[0], "size 1m;", "size 2m;", "прокси [2097152], web [1048576]"),
    (
        "текст 429 только тут",
        FILES[0],
        "подождите немного",
        "подождите минуту",
        "@proxy-rate-limited: код",
    ),
    (
        "ожидание по умолчанию",
        FILES[0],
        "    client_header_timeout 10s;\n",
        "",
        "header_timeout — []",
    ),
    (
        "ответ web короче web",
        FILES[0],
        "read_timeout 35s;",
        "read_timeout 25s;",
        "[25] — не дольше web [30]",
    ),
]


@pytest.mark.parametrize(("spoil", "name", "old", "new", "why"), SPOILS, ids=[s[0] for s in SPOILS])
def test_a199_to_a210_spoiled_proxy_conf_is_red_with_the_name(
    spoil: str, name: str, old: str, new: str, why: str
) -> None:
    """A199–A207, A210, порчи по строкам примеров: каждая — красное с именем испорченного; файлы
    до порчи — без замечаний."""
    found = texts()
    assert problems(found) == []
    assert found[name].count(old) == 1, spoil
    found[name] = found[name].replace(old, new)
    assert any(why in problem for problem in problems(found)), problems(found)
