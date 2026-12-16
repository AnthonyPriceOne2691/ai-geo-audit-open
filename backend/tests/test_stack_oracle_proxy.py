"""Стенд прокси хоста шагом оракула (6б; вторые строки A199–A207, A210; A208): шаг
`scripts/stack_oracle_proxy.py` и помощник root-части `scripts/deploy_check_proxy.py` — без root,
без Docker и без nginx. Команды скрипта выката отвечают строками, что печатает он сам; живой прогон
— в джобе `stack`."""

from __future__ import annotations

import base64
import importlib
import io
import json
import os
import socket
import ssl
import subprocess
import sys
import threading
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import api_probes as probes
import dbtools
import pytest

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
compose_mod = importlib.import_module("stack_oracle_compose")

SITE = "ai-geo-audit.example.test"
SAMPLES = {sample["id"]: sample for sample in probes.SAMPLES["proxy"]}
SLOW = "прокси: ок — медленный клиент закрыт в срок, до api не дошёл; заголовки — через 20 с"
GREEN = [*(f"прокси: ок — строка {n}" for n in range(10)), SLOW]
NGINX = "nginx/1.24.0 (Ubuntu)"
INSTALLED = "прокси установлен; чужих сайтов: 2, коды те же"
#: Чужие сайты стенда — с `http2`, наш — без: nginx предупреждает, установка это печатает.
MIXED = (
    "nginx предупредил: protocol options redefined — у чужих сайтов в listen есть http2, у нашего "
    "нет; установке это не мешает"
)
NO_TLS11 = "прокси: не проверено — TLS 1.1 не проверено: клиент не умеет"
NOW, PRIOR = "now-secret-of-the-site-01", "prior-secret-of-the-site-1"
#: Номер запроса в ответе сервиса.
RID = "0f" * 16
#: Страница отказа самого nginx: версии в ней нет (`server_tokens off`).
PAGE_502 = "<html><head><title>502 Bad Gateway</title></head><hr><center>nginx</center></html>"
#: Прежняя пара роли сервиса — шаг получает её окружением (L339).
PAIR = {"PRIOR_DB": "prior-pair-of-the-service-1"}


def module(name: str) -> ModuleType:
    """Модуль стенда; файла нет — падает тест, а не сбор."""
    return importlib.import_module(name)


def served(status: int, rid: str | None = None) -> str:
    """Ответ помощника на тело ровно в предел."""
    return json.dumps({"status": status, "rid": rid})


def page(**over: Any) -> str:
    """Ответ помощника на `/` при остановленном web: страница nginx; `over` — чем она не та."""
    found = {"status": 502, "type": "text/html", "server": "nginx", "body": PAGE_502}
    return json.dumps(found | over, ensure_ascii=False)


def refusal(name: str, **over: Any) -> dict[str, Any]:
    sample = SAMPLES[name]
    found = {"status": sample["status"], "type": sample["headers"]["content-type"], "took": 0.1}
    return found | {"cache": "no-store", "body": json.dumps(sample["body"])} | over


class Stand:
    """Машина шага: команды выката и помощника — по порядку в `calls`, ответы — по умолчанию
    верные; `over` — чем ответить вместо них."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.envs: dict[str, dict[str, str]] = {}
        self.over: dict[str, Any] = {}
        self.down: set[str] = set()
        self.config = "http { }"
        self.go: Any = None

    def docker(self, *argv: str, **_kw: Any) -> str:
        self.calls.append("docker " + " ".join(argv))
        verb, name = argv
        (self.down.add if verb in ("stop", "pause") else self.down.discard)(name)
        return ""

    def sudo(self, script: str, *argv: str, **kw: Any) -> SimpleNamespace:
        name = " ".join(argv[:1] if script.endswith("deploy_check_proxy.py") else argv)
        if name == "ask":
            name = " ".join(argv)
        self.calls.append(name)
        self.envs[name] = kw.get("env") or {}
        if name == "mask" and name not in self.over:
            ours = script.endswith("deploy_check_proxy.py")
            hidden = NOW if ours else self.envs[name].get("PRIOR_DB", "пары нет")
            text = kw["data"].replace(hidden, "<значение>")
            return SimpleNamespace(returncode=0, stdout=text, stderr="")
        if name == "leaks":
            self.searched = kw["data"]
        answer = self.over.get(name, self.answer(name))
        if isinstance(answer, int):
            return SimpleNamespace(returncode=answer, stdout="", stderr="")
        if isinstance(answer, tuple):
            return SimpleNamespace(returncode=answer[0], stdout="", stderr=answer[1])
        text = "\n".join(answer) if isinstance(answer, list) else answer
        return SimpleNamespace(returncode=0, stdout=text, stderr=f"{name}: поток ошибок\n")

    def answer(self, name: str) -> str | list[str]:
        at = "09:00:00Z "
        if name.startswith("ask"):
            return json.dumps(self.ask(name.split()[1:]))
        return {
            "proxy password": [f"{at}пароль сайта создан — перенести владельцу"],
            "proxy password --replace": [f"{at}пароль сайта создан — перенести владельцу"],
            "cert": [f"{at}сертификат есть, действует до 2027-03-15T09:00:00Z"],
            "proxy install": [f"{at}{MIXED}", f"{at}{INSTALLED}"],
            "proxy rollback": [f"{at}прокси откатан; чужих сайтов: 2, коды те же"],
            "verify --proxy --rehearsal": [at + row for row in [*GREEN, "итог: ок"]],
            "leaks": "0",
            "stand": f"{NGINX}\n",
        }.get(name, "")

    def ask(self, argv: list[str]) -> dict[str, Any]:
        method, path, size, whose = argv
        if int(size) > 1 << 20:
            return refusal("proxy-too-large")
        if "ai-geo-audit-web-1" in self.down:
            return json.loads(page()) if path == "/" else refusal("proxy-bad-gateway")
        if "ai-geo-audit-api-1" in self.down:
            return refusal("proxy-gateway-timeout", took=30.4)
        if int(size):
            return {"status": 404, "took": 0.1, "rid": RID}
        return {"status": 401 if whose == "prior" else 200, "took": 0.1, "method": method}

    def root(self, *argv: str, **_kw: Any) -> SimpleNamespace:
        self.calls.append(" ".join(argv))
        return SimpleNamespace(returncode=0, stdout=self.config, stderr="")


@pytest.fixture
def stand(monkeypatch: pytest.MonkeyPatch) -> Any:
    step, made = module("stack_oracle_proxy"), Stand()
    monkeypatch.setattr(step, "sudo", made.sudo)
    monkeypatch.setattr(step, "root", made.root)
    monkeypatch.setattr(step, "BACK", 0.0)
    monkeypatch.setattr(step.time, "sleep", lambda _s: None)
    run, said = SimpleNamespace(docker=made.docker), list[str]()
    made.go = lambda: step.proxied(run, said, PAIR)
    return made


ORDER = [
    "stand",
    "stranger",
    "http2",
    "proxy password",
    "cert",
    "proxy install",
    "stranger",
    "http2",
    "verify --proxy --rehearsal",
    "query",
    "locked",
    "ask POST /api/x 1048577 now",
    "ask POST /api/x 1048576 now",
    "docker stop ai-geo-audit-web-1",
    "ask GET /api/health 0 now",
    "ask GET / 0 now",
    "docker start ai-geo-audit-web-1",
    "ask GET /api/health 0 now",
    "docker pause ai-geo-audit-api-1",
    "ask GET /api/health 0 now",
    "docker unpause ai-geo-audit-api-1",
    "ask GET /api/health 0 now",
    "keep",
    "proxy password --replace",
    "ask GET /api/health 0 prior",
    "ask GET /api/health 0 now",
    "proxy rollback",
    "nginx -T",
    "proxy install",
    "ask GET /api/health 0 now",
    "leaks",
    "clean",
]


def test_a199_to_a210_stand_runs_the_memo_order_and_searches_the_password(stand: Any) -> None:
    """Порядок памятки, затем отказы 413, 502 и 504, замена пароля, откат и снова установка;
    клиенту проб корень — сертификат стенда; весь вывод — в поиске пароля; уборка — последней.
    Версия nginx машины — в строке шага. Чужому имени до установки и после отвечает сервер по
    умолчанию машины (A205, вторая строка), чужой сайт говорит на http2."""
    line = stand.go()
    assert stand.calls == ORDER
    chain = f"/etc/letsencrypt/live/{SITE}/fullchain.pem"
    assert stand.envs["verify --proxy --rehearsal"] == {"SSL_CERT_FILE": chain}
    assert stand.envs["cert"] == stand.envs["proxy install"] == {}
    assert "прокси откатан" in stand.searched and SLOW in stand.searched
    assert "cert: поток ошибок" in stand.searched
    assert line == (
        "прокси: nginx/1.24.0 (Ubuntu); пароль, cert, install — чужих сайтов 2, коды те же; "
        "чужому имени до и после отвечает сервер машины, чужой сайт говорит на http2; "
        "предупреждение nginx о http2 — строкой, установка прошла; verify --proxy — 11 из 11 ок; "
        "незаконченные заголовки закрыты через 20 с; "
        "строки запроса в журналах прокси нет; без пароля и по http2 — 401; 413, 502 и 504 по "
        "образцам договора, тело ровно 1 МиБ — ответ сервиса, 504 — через 30 с; "
        "прежний пароль — 401, новый — 200; "
        "откат снял всё своё, повторная установка — 200; пароля в выводе — 0"
    )


def test_a202_only_tls_1_1_may_be_unchecked(stand: Any) -> None:
    """Клиент машины джобы не умеет TLS 1.1 — не красное, но в строке шага; иное «не проверено»,
    «предупреждение» — у чужого сервера стенда срок свой, — красная строка и пропавшая проба —
    красное."""
    name = "verify --proxy --rehearsal"
    stand.over[name] = [f"t {row}" for row in [*GREEN[1:], NO_TLS11]]
    assert "10 из 11 ок, TLS 1.1 клиент машины не умеет" in stand.go()
    for rows in (
        [*GREEN[1:], "прокси: не проверено — пробы с паролем пропущены"],
        [*GREEN[1:], "прокси: красное — TLS 1.2"],
        [*GREEN[:-1], "прокси: предупреждение — незаконченные заголовки держат соединение 66 с"],
        GREEN[1:],
    ):
        stand.over[name] = [f"t {row}" for row in rows]
        with pytest.raises(compose_mod.StepError, match=r"^verify --proxy: строк"):
            stand.go()


@pytest.mark.parametrize(
    ("name", "answer", "why"),
    [
        ("stand", 2, "стенд прокси: код 2$"),
        ("stand", (2, "отказ: на машине нет: nginx\n"), "стенд прокси: на машине нет: nginx$"),
        ("stranger", (2, "отказ: коды 401 и 301\n"), "чужое имя, до установки: коды 401 и 301$"),
        ("proxy install", 1, "proxy install: код 1; вывода нет$"),
        (
            "proxy install",
            (1, "строка nginx\nотказ: nginx -t не прошёл — файл прежний\n"),
            "^proxy install: код 1; отказ: nginx -t не прошёл — файл прежний$",
        ),
        ("proxy install", (0, f"t {INSTALLED}"), "install: нет"),
        ("proxy install", [f"t {INSTALLED}"], "^proxy install: нет «nginx предупредил: protocol"),
        ("proxy install", [f"t {MIXED}"], "^proxy install: нет «прокси установлен; чужих"),
        ("http2", (2, "отказ: без ALPN\n"), "^http2 чужого сайта, до установки: без ALPN$"),
        (
            "ask POST /api/x 1048577 now",
            (2, "отказ: ask: ConnectionRefusedError\n"),
            "^запрос POST /api/x: ask: ConnectionRefusedError$",
        ),
        ("proxy password", ["t пароль сайта уже есть"], "proxy password: нет"),
        ("cert", ["t сертификат выпущен"], "cert: нет «сертификат есть"),
        ("proxy install", ["t прокси установлен; чужих сайтов: 0, коды те же"], "install: нет"),
        ("ask POST /api/x 1048577 now", json.dumps(refusal("proxy-bad-gateway")), "too-large"),
        (
            "ask POST /api/x 1048577 now",
            json.dumps(refusal("proxy-too-large", cache=None)),
            "proxy-too-large: ответ без no-store",
        ),
        (
            "ask POST /api/x 1048577 now",
            json.dumps(refusal("proxy-too-large", body="<html>413</html>")),
            "proxy-too-large: 413, не образец договора",
        ),
        ("ask GET /api/health 0 prior", json.dumps({"status": 200}), "прежний — 200, новый — 200"),
        ("locked", (2, "отказ: /: 2 200, а не 2 401\n"), "^вход без пароля по http2: /: 2 200, а"),
        ("query", (2, "отказ: метка строки запроса — в журналах прокси\n"), "запроса — в журналах"),
        ("ask POST /api/x 1048576 now", json.dumps(refusal("proxy-too-large")), "1 МиБ: 413, не"),
        ("ask POST /api/x 1048576 now", served(502), "^тело ровно 1 МиБ: 502, не ответ сервиса$"),
        ("ask POST /api/x 1048576 now", served(500, RID), "1 МиБ: 500, не ответ сервиса"),
        ("ask POST /api/x 1048576 now", served(404), "1 МиБ: 404, не ответ сервиса"),
        ("ask GET / 0 now", page(body="пусто"), "^страница отказа на /: 502, не страница nginx"),
        ("ask GET / 0 now", page(body=PAGE_502.replace(">nginx<", ">nginx/1.2.3<")), "без версии$"),
        ("ask GET / 0 now", page(server="nginx/1.2.3"), "страница отказа на /"),
        ("ask GET / 0 now", page(type="application/json"), "страница отказа на /"),
        ("ask GET / 0 now", page(status=200), "страница отказа на /: 200"),
        ("proxy rollback", ["t прокси откатан; чужих сайтов: 1, коды те же"], "rollback: нет"),
        ("leaks", "пароль сайта", "пароль сайта в выводе или журнале: пароль сайта"),
        ("clean", 2, "уборка стенда прокси: код 2"),
    ],
)
def test_a208_every_red_names_itself_and_the_stand_is_cleaned(
    stand: Any, name: str, answer: Any, why: str
) -> None:
    """Красное каждой команды — со своим именем; стенд снят и на красном, а не собран — не
    снимается."""
    stand.over[name] = answer
    with pytest.raises(compose_mod.StepError, match=why):
        stand.go()
    assert (stand.calls[-1] == "clean") == (name != "stand")


@pytest.mark.parametrize("took", [5.1, 31.6, 35.2], ids=["рано", "позже 31 с", "поздно"])
def test_a210_early_or_late_504_is_red_and_api_goes_on(
    stand: Any, monkeypatch: pytest.MonkeyPatch, took: float
) -> None:
    """504 через 35 с — свой отказ прокси, а не web; через 5 с — отказ соединения, а не молчания
    api. Api снят с паузы и на красном."""
    answer = stand.ask

    def late(argv: list[str]) -> dict[str, Any]:
        found = answer(argv)
        return found | {"took": took} if found["status"] == 504 else found

    monkeypatch.setattr(stand, "ask", late)
    why = f"proxy-gateway-timeout: через {took:.0f} с, а не 30"
    with pytest.raises(compose_mod.StepError, match=why):
        stand.go()
    assert stand.down == set()


def test_a208_rollback_must_leave_no_names_in_nginx(stand: Any) -> None:
    stand.config = "limit_req_zone $binary_remote_addr zone=ai_geo_audit_site:10m rate=10r/s;"
    with pytest.raises(compose_mod.StepError, match="имена прокси остались в nginx -T"):
        stand.go()


def test_a199_red_reason_survives_a_failed_cleanup(stand: Any) -> None:
    stand.over |= {"cert": 1, "clean": 2}
    with pytest.raises(
        compose_mod.StepError, match=r"^cert: код 1; вывода нет; уборка стенда прокси"
    ):
        stand.go()


def test_a183_every_red_of_the_stand_is_masked_before_the_cleanup(stand: Any) -> None:
    """Красное стенда идёт в открытый журнал: пароль сайта прячет помощник стенда, пока файлы
    пароля на месте, прежнюю пару роли сервиса — помощник подъёма по окружению шага; маска не
    ответила — вывода нет вовсе."""
    stand.over["cert"] = (1, f"отказ: {NOW} и {PAIR['PRIOR_DB']}\n")
    with pytest.raises(compose_mod.StepError, match=r"^cert: код 1; отказ: <значение> и <знач"):
        stand.go()
    assert stand.calls[-3:] == ["mask", "mask", "clean"]
    stand.over["mask"] = 2
    with pytest.raises(compose_mod.StepError, match=r"^причина не показана: код 2$"):
        stand.go()


@pytest.fixture
def helper(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Помощник на машине CI от root: пути — во временном каталоге, команды — подставные, `openssl`
    настоящий."""
    tool = module("deploy_check_proxy")
    for folder in ("available", "enabled", "snippets", "log", "srv/.deploy", "etc"):
        (tmp_path / folder).mkdir(parents=True)
    places = module("proxy_site").Places(
        site=tmp_path / "available" / "ai-geo-audit",
        enabled=tmp_path / "enabled" / "ai-geo-audit",
        snippet=tmp_path / "snippets" / "headers.conf",
        passwords=tmp_path / "htpasswd",
        acme=tmp_path / "acme",
        plain=tmp_path / "etc" / "site-password",
        letsencrypt=tmp_path / "le",
    )
    (tmp_path / "enabled" / "default").symlink_to(tmp_path / "available" / "default")
    values = {"PLACES": places, "ENABLED": tmp_path / "enabled", "ASIDE": tmp_path / "aside"}
    values |= {"LOGS": tmp_path / "log", "DEPLOYED": tmp_path / "srv" / ".deploy"}
    for name, value in values.items():
        monkeypatch.setattr(tool, name, value)
    programs = tmp_path / "bin"
    programs.mkdir()
    (programs / "nginx").write_text(f"#!/bin/sh\necho 'nginx version: {NGINX}' >&2\n")
    (programs / "nginx").chmod(0o755)
    monkeypatch.setenv("PATH", f"{programs}:{os.environ['PATH']}")
    codes = {"is-active": 3}
    real = tool.run

    def run(*argv: str) -> int:
        if argv[0] != "systemctl":
            return int(real(*argv))
        ran.append(argv[1])
        return codes.get(argv[1], 0)

    ran: list[str] = []
    monkeypatch.setattr(tool, "run", run)
    monkeypatch.setattr(tool.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("PROXY_SITE", SITE)
    return SimpleNamespace(tool=tool, places=places, root=tmp_path, codes=codes, ran=ran)


def speaker(chain: Path, protocols: Sequence[str]) -> tuple[int, list[str | None]]:
    """Сервер TLS на одно рукопожатие: сертификат — из `chain`, протоколы ALPN — `protocols`;
    второе — имена, с которыми к нему пришли."""
    ctx, seen = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER), list[str | None]()
    ctx.load_cert_chain(chain, chain.with_name("privkey.pem"))
    if protocols:
        ctx.set_alpn_protocols(list(protocols))
    ctx.sni_callback = lambda _sock, name, _ctx: seen.append(name)
    listener = socket.create_server(("127.0.0.1", 0))

    def serve() -> None:
        with listener, listener.accept()[0] as raw, ctx.wrap_socket(raw, server_side=True) as sock:
            sock.recv(1)

    threading.Thread(target=serve, daemon=True).start()
    return int(listener.getsockname()[1]), seen


def names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def test_stand_is_built_beside_the_runner_sites_and_taken_off(
    helper: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """Сайты раннера — в сторону и обратно; сервер по умолчанию — на обоих портах IPv4, чужих
    сайтов два, все — с `http2`, и файл их читается раньше нашего; сертификат — на имя сайта; уборка
    снимает и то, что завели `proxy password` и `proxy install`: стек после неё остаётся стенду
    службы browser. Печатает стенд одну строку — версию nginx машины."""
    assert helper.tool.main(["stand"]) == 0
    assert capsys.readouterr().out == f"{NGINX}\n"
    (alone,) = names(helper.root / "enabled")
    assert alone < helper.places.enabled.name
    conf = (helper.root / "enabled" / alone).read_text(encoding="utf-8")
    assert (conf.count("default_server;"), conf.count(".stand.test;")) == (2, 2)
    assert conf.count("listen 443 ssl http2") == conf.count("listen 443") == 3
    assert "{aside}" not in conf and "ai_geo_audit_" not in conf
    # Срок заголовков чужого сервера — ни наши 10 с, ни обычные 60: по нему видно, чей он.
    first, *others = conf.split("server {")[1:]
    assert "default_server" in first and "client_header_timeout 20s;" in first
    assert not any("client_header_timeout" in block for block in others)
    chain = helper.root / "le" / "live" / SITE / "fullchain.pem"
    text = subprocess.run(
        ["openssl", "x509", "-noout", "-text", "-in", str(chain)],
        capture_output=True, text=True, check=True, timeout=30,
    )  # fmt: skip
    assert f"DNS:{SITE}" in text.stdout
    helper.places.site.write_text("наш\n", encoding="utf-8")
    helper.places.enabled.symlink_to(helper.places.site)
    helper.places.plain.write_text(f"{NOW}\n", encoding="utf-8")
    (helper.root / "log" / "ai-geo-audit.access.log").write_text("x\n", encoding="utf-8")
    assert helper.tool.main(["clean"]) == 0
    assert names(helper.root / "enabled") == ["default"]
    left = [helper.places.site, helper.places.plain, helper.root / "le", helper.root / "aside"]
    assert not [path for path in left if path.exists()] and names(helper.root / "log") == []
    assert helper.ran == ["is-active", "start", "stop"]


#: Пути, которые снимает уборка стенда: были до него — стенд не собирается.
OCCUPIED = {
    "сниппет прокси есть": "snippets/headers.conf",
    "каталог выдачи есть": "acme",
    "журнал прокси есть": "log/ai-geo-audit.error.log",
    "пароль сайта есть": "etc/site-password",
}


@pytest.mark.parametrize(
    ("case", "why"),
    [
        ("нет программы", "на машине нет: nginx, htpasswd, openssl, curl"),
        ("нет htpasswd", "на машине нет: htpasswd"),
        ("нет версии", "nginx -v: версии в ответе нет"),
        ("nginx работает", "nginx машины уже работает — ничего не тронуто"),
        ("второй стенд", "стенд уже стоит — ничего не тронуто"),
        ("сниппет прокси есть", "стенд уже стоит — ничего не тронуто"),
        ("каталог выдачи есть", "стенд уже стоит — ничего не тронуто"),
        ("журнал прокси есть", "стенд уже стоит — ничего не тронуто"),
        ("пароль сайта есть", "стенд уже стоит — ничего не тронуто"),
        ("не root", "нужен root"),
        ("не машина CI", "только на машине джобы CI"),
    ],
)
def test_stand_refuses_before_any_write(
    helper: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: str,
    why: str,
) -> None:
    """Отказ — до записи и с причиной словами: по ней видно, чего не хватило машине джобы."""
    if case == "нет программы":
        monkeypatch.setattr(helper.tool.shutil, "which", lambda _name: None)
    elif case == "нет htpasswd":
        there = {"nginx", "openssl", "curl"}
        monkeypatch.setattr(helper.tool.shutil, "which", lambda name: name if name in there else "")
    elif case == "нет версии":
        (helper.root / "bin" / "nginx").write_text("#!/bin/sh\nexit 0\n")
    elif case == "nginx работает":
        helper.codes["is-active"] = 0
    elif case == "второй стенд":
        (helper.root / "le").mkdir()
    elif case in OCCUPIED:
        (helper.root / OCCUPIED[case]).write_text("чужое\n", encoding="utf-8")
    elif case == "не машина CI":
        monkeypatch.delenv("GITHUB_ACTIONS")
    else:
        monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert helper.tool.main(["stand"]) == 2
    assert why in capsys.readouterr().err
    assert names(helper.root / "enabled") == ["default"] and not (helper.root / "aside").exists()
    if case in OCCUPIED:
        assert (helper.root / OCCUPIED[case]).read_text(encoding="utf-8") == "чужое\n"


def test_cleanup_without_a_stand_touches_nothing(
    helper: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """Метки стенда нет — чужой nginx не останавливается, файлы на месте."""
    helper.places.site.write_text("чужой\n", encoding="utf-8")
    assert helper.tool.main(["clean"]) == 2
    assert "стенд не заведён — ничего не тронуто" in capsys.readouterr().err
    assert helper.ran == [] and helper.places.site.exists()


def test_stand_that_did_not_start_is_taken_off(helper: Any) -> None:
    helper.codes["start"] = 1
    assert helper.tool.main(["stand"]) == 2
    assert names(helper.root / "enabled") == ["default"] and not (helper.root / "aside").exists()


def test_a205_unknown_name_is_answered_by_the_machine_server(
    helper: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A205, вторая строка: чужому имени — сертификат машины стенда и её 404 на обоих портах; наш
    сертификат или наш код — отказ с кодами."""
    assert helper.tool.main(["stand"]) == 0

    def mark(folder: Path) -> str:
        argv = ["openssl", "x509", "-noout", "-fingerprint", "-sha256", "-in"]
        argv.append(str(folder / "fullchain.pem"))
        done = subprocess.run(argv, capture_output=True, text=True, check=True, timeout=30)
        return done.stdout.strip().partition("=")[2].replace(":", "").lower()

    machine, ours = mark(helper.root / "aside"), mark(helper.root / "le" / "live" / SITE)
    for answer, code in (
        ((machine, 404, 404), 0),
        ((ours, 404, 404), 2),
        ((machine, 401, 404), 2),
        ((machine, 404, 301), 2),
        (("", 0, 0), 2),
    ):
        monkeypatch.setattr(helper.tool.proxy_http, "stranger", lambda found=answer: found)
        capsys.readouterr()
        assert helper.tool.main(["stranger"]) == code, answer
        said = capsys.readouterr().err
        assert (f"коды {answer[1]} и {answer[2]}" in said) == bool(code)


@pytest.mark.parametrize(
    ("protocols", "why"),
    [
        (["h2", "http/1.1"], ""),
        (["http/1.1"], "чужой сайт: http/1.1, а не h2"),
        ([], "чужой сайт: без ALPN, а не h2"),
    ],
    ids=["h2", "http/1.1", "без ALPN"],
)
def test_a208_foreign_site_still_speaks_http2(
    helper: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    protocols: list[str],
    why: str,
) -> None:
    """Наш `listen` без `http2` его у чужих сайтов не гасит: сайт стенда по своему имени выбирает
    `h2`; выбрал иное — отказ словами."""
    assert helper.tool.main(["stand"]) == 0
    port, seen = speaker(helper.root / "aside" / "fullchain.pem", protocols)
    client = helper.tool.proxy_http
    real = client.connect
    monkeypatch.setattr(
        client, "connect", lambda target, **kw: real(replace(target, tls_port=port), **kw)
    )
    capsys.readouterr()
    assert helper.tool.main(["http2"]) == (2 if why else 0)
    assert why in capsys.readouterr().err
    assert seen == ["one.stand.test"]


@pytest.mark.parametrize(
    ("answers", "why"),
    [
        (("2 401", "2 401"), ""),
        (("1.1 401", "2 401"), "/: 1.1 401, а не 2 401"),
        (("2 401", "2 200"), "/api/health: 2 200, а не 2 401"),
        (("", "2 401"), "/: ответа нет, а не 2 401"),
    ],
    ids=["закрыто", "не http2", "вход без пароля", "curl не ответил"],
)
def test_a199_site_is_locked_over_http2_too(
    helper: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    answers: tuple[str, str],
    why: str,
) -> None:
    """A199, первая строка, по http2: с ним у чужих сайтов nginx отдаёт его и нашему — порт общий, а
    пробы `verify --proxy` идут по HTTP/1.1. Без пароля `/` и `/api/health` — 401. Запрос — на адрес
    машины, корень — сертификат стенда, настройки машины curl не читает."""
    said, asked = iter(answers), list[tuple[str, ...]]()

    def called(*argv: str) -> Any:
        asked.append(argv)
        return SimpleNamespace(returncode=0, stdout=next(said), stderr="")

    monkeypatch.setattr(helper.tool, "called", called)
    assert helper.tool.main(["locked"]) == (2 if why else 0)
    assert why in capsys.readouterr().err
    chain = str(helper.root / "le" / "live" / SITE / "fullchain.pem")
    for argv, path in zip(asked, ("/", "/api/health"), strict=False):
        assert argv[:3] == ("curl", "-q", "--http2") and argv[-1] == f"https://{SITE}{path}"
        assert argv[argv.index("--resolve") + 1] == f"{SITE}:443:127.0.0.1"
        assert argv[argv.index("--cacert") + 1] == chain
    assert len(asked) == (1 if why.startswith("/:") else 2)


def test_a207_helper_asks_the_site_with_the_named_password_and_waits_for_504(
    helper: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Запрос помощника: имя сайта и корень стенда, пароль — нынешний или прежний, тело — нужного
    размера, ожидание — дольше 30 с отказа web; наружу — код, тип, кэш и тело ответа."""
    helper.places.plain.write_text(f"{NOW}\n", encoding="utf-8")
    helper.tool.ASIDE.mkdir()
    (helper.root / "aside" / "prior").write_text(f"{PRIOR}\n", encoding="utf-8")
    client = helper.tool.proxy_http
    monkeypatch.setattr(client, "TIMEOUT", client.TIMEOUT)
    asked: list[Any] = []

    def answer(target: Any, method: str, path: str, *, headers: Any, body: bytes) -> Any:
        word = base64.b64decode(dict(headers)["Authorization"].removeprefix("Basic ")).decode()
        asked.append((target.site, target.cafile, method, path, word, len(body), client.TIMEOUT))
        kinds = (("Content-Type", "application/json"), ("Cache-Control", "no-store"))
        kinds += (("X-Request-ID", RID), ("Server", "nginx"))
        return client.Answer(413, kinds, b"{}")

    monkeypatch.setattr(client, "ask", answer)
    chain = str(helper.root / "le" / "live" / SITE / "fullchain.pem")
    for whose, value in (("now", NOW), ("prior", PRIOR)):
        assert helper.tool.main(["ask", "POST", "/api/health", "7", whose]) == 0
        out = capsys.readouterr().out
        found = json.loads(out)
        assert found.pop("took") >= 0
        assert found == {
            "status": 413,
            "type": "application/json",
            "cache": "no-store",
            "rid": RID,
            "server": "nginx",
            "body": "{}",
        }
        assert value not in out
        user = helper.tool.USER
        assert asked.pop() == (SITE, chain, "POST", "/api/health", f"{user}:{value}", 7, 45.0)


@pytest.mark.parametrize(
    ("case", "why"),
    [
        ("чисто", ""),
        ("метка в журнале доступа", "метка строки запроса — в журналах прокси"),
        ("метка в журнале ошибок", "метка строки запроса — в журналах прокси"),
        ("путь с вопросом", "путь в журнале прокси — со строкой запроса"),
        ("запроса нет в журнале", "запросов пробы в журнале прокси: 1, ждали 2"),
    ],
)
def test_a201_query_string_is_searched_in_both_proxy_logs(
    helper: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: str,
    why: str,
) -> None:
    """A201, вторая строка: `/api/health?token=<метка>` с паролем и `/?token=<метка>` без него —
    метки нет ни в журнале доступа, ни в журнале ошибок, путь в строке — без `?`. Запросов в
    журнале нет — судить нечем, тоже отказ. Прежние строки журнала не в счёт."""
    helper.places.plain.write_text(f"{NOW}\n", encoding="utf-8")
    access, errors = (helper.root / "log" / f"ai-geo-audit.{n}.log" for n in ("access", "error"))
    was = [f"1.0 127.0.0.1 GET {path} 200 1 0.1 aa\n" for path in ("/", "/api/health")]
    access.write_text("".join(was), encoding="utf-8")
    errors.write_text("", encoding="utf-8")
    client, asked = helper.tool.proxy_http, list[Any]()

    def answer(
        _target: Any, method: str, path: str, *, headers: Any = (), body: bytes = b""
    ) -> Any:
        asked.append((method, path.partition("=")[0], bool(headers), body))
        bare, _, query = path.partition("?")
        shown = path if case == "метка в журнале доступа" else bare
        shown = f"{bare}?" if case == "путь с вопросом" else shown
        if not (case == "запроса нет в журнале" and headers):
            with access.open("a", encoding="utf-8") as log:
                log.write(f"2.0 127.0.0.1 {method} {shown} 200 1 0.1 bb\n")
        if case == "метка в журнале ошибок":
            errors.write_text(f"crit: {query}\n", encoding="utf-8")
        return client.Answer(200, (), b"")

    monkeypatch.setattr(client, "ask", answer)
    monkeypatch.setattr(helper.tool, "LAG", 0.0)
    assert helper.tool.main(["query"]) == (2 if why else 0)
    assert why in capsys.readouterr().err
    assert asked == [("GET", "/api/health?token", True, b""), ("GET", "/?token", False, b"")]


def test_a183_helper_hides_both_passwords_and_their_headers(
    helper: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """До `proxy password` прятать нечего — текст как есть; после замены — оба пароля и их вид в
    заголовке."""

    def masked(text: str) -> str:
        monkeypatch.setattr(sys, "stdin", io.StringIO(text))
        assert helper.tool.main(["mask"]) == 0
        return capsys.readouterr().out

    assert masked("proxy password: код 1") == "proxy password: код 1"
    helper.tool.ASIDE.mkdir()
    for path, value in ((helper.tool.ASIDE / "prior", PRIOR), (helper.places.plain, NOW)):
        path.write_text(f"{value}\n", encoding="utf-8")
    values = [PRIOR, NOW, helper.tool.basic("prior"), helper.tool.basic("now")]
    assert masked("; ".join(values)) == "; ".join(["<значение>"] * 4)


@pytest.mark.parametrize(
    ("where", "found"),
    [("", "0"), ("вывод", "прежний пароль сайта"), ("журнал хода", "пароль сайта"), ("nginx", "и")],
)
def test_a183_password_is_searched_in_every_place_and_not_shown(
    helper: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    where: str,
    found: str,
) -> None:
    """Пароль сайта ищется в выводе, журналах хода и nginx, и видом заголовка; наружу — имя."""
    helper.places.plain.write_text(f"{PRIOR}\n", encoding="utf-8")
    helper.tool.ASIDE.mkdir()
    assert helper.tool.main(["keep"]) == 0
    helper.places.plain.write_text(f"{NOW}\n", encoding="utf-8")
    if where == "журнал хода":
        (helper.root / "srv" / ".deploy" / "up.log").write_text(NOW, encoding="utf-8")
    if where == "nginx":
        log = helper.root / "log" / "ai-geo-audit.error.log"
        log.write_text(helper.tool.basic("now"), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"строка {PRIOR}" if where == "вывод" else ""))
    assert helper.tool.main(["leaks"]) == 0
    out = capsys.readouterr().out
    assert out.strip() == {"и": "пароль сайта"}.get(found, found)
    assert NOW not in out and PRIOR not in out
