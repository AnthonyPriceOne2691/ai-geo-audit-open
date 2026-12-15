"""Первый сертификат сайта — `cert` (6б; A209, первая строка) без root, без certbot и без сети:
модуль `deploy/proxy_cert.py` на временном каталоге, подставная машина тестов установки отвечает
ещё за `certbot` и `openssl`. Отказы до certbot (общие крючки, общий `cli.ini`, учётки ACME),
файл прокси только с обычным портом — шагами `proxy install`, пробный выпуск, выпуск с крючком
`nginx -t` и перезагрузки, пробное продление; каждая команда certbot — свой файл настроек, своё
имя, без плагина nginx и без общих крючков. Сертификат есть — certbot не зовётся."""

from __future__ import annotations

import importlib
import os
import pwd
import stat
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import envguard
import pytest
import test_proxy_install as base
from deploy_fakes import Refused

SITE = base.SITE
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
AFTER = "notAfter=Mar  1 12:00:00 2027 GMT\n"
BEFORE = "notAfter=Dec  1 12:00:00 2026 GMT\n"
ACCOUNTS = "accounts/acme-v02.api.letsencrypt.org/directory"
#: Файл прокси с обоими портами: `cert` ставит только обычный.
CONF = (
    "limit_req_zone $binary_remote_addr zone=ai_geo_audit_site:10m rate=10r/s;\n\n"
    "# Обычный порт.\nserver {\n    listen 80;\n    server_name ai-geo-audit.example.test;\n"
    "    location /.well-known/acme-challenge/ {\n        root /var/www/x;\n    }\n}\n\n"
    "# Порт TLS:\n# только своё имя.\nserver {\n    listen 443 ssl;\n"
    "    server_name ai-geo-audit.example.test;\n"
    "    ssl_certificate /etc/letsencrypt/live/ai-geo-audit.example.test/fullchain.pem;\n}\n"
)
PLAIN = CONF[: CONF.index("# Порт TLS:")]
HOOK = "nginx -t && systemctl reload nginx"


def certs() -> ModuleType:
    """Модуль сертификата — из папки скрипта выката; нет модуля — падает тест, а не сбор."""
    return importlib.import_module("proxy_cert")


@dataclass
class CertMachine(base.Machine):
    """Машина тестов установки и ещё `certbot` — коды по очереди, иначе 0 — и `openssl` — срок
    сертификата."""

    certbot_codes: list[int] = field(default_factory=list)
    until: str = AFTER
    limits: list[object] = field(default_factory=list)

    def run(self, argv: list[str] | tuple[str, ...], **kw: object) -> base.Ran:
        argv = tuple(argv)
        if argv[0] == "certbot":
            self.calls.append(argv)
            self.limits.append(kw.get("timeout"))
            return base.Ran(self.certbot_codes.pop(0) if self.certbot_codes else 0)
        if argv[0] == "openssl":
            self.calls.append(argv)
            return base.Ran(0, self.until)
        return super().run(argv, **kw)

    def certbot(self) -> list[tuple[str, ...]]:
        return [argv for argv in self.calls if argv[0] == "certbot"]


@pytest.fixture
def places(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Свои пути без сертификата: одна учётка ACME, ни крючков, ни `cli.ini`. Окружение
    оператора указывает на его дом: там `cli.ini` с ключами, которого certbot не прочтёт."""
    alien = tmp_path / "operator" / "letsencrypt"
    alien.mkdir(parents=True)
    (alien / "cli.ini").write_text("server = https://operator.invalid/d\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "operator"))
    monkeypatch.setenv("HOME", str(tmp_path / "operator"))
    for folder in ("available", "enabled", "snippets", "nginx", "etc", "www", "le/" + ACCOUNTS):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "le" / ACCOUNTS / "a1").mkdir()
    found = importlib.import_module("proxy_site").Places(
        site=tmp_path / "available" / "ai-geo-audit",
        enabled=tmp_path / "enabled" / "ai-geo-audit",
        snippet=tmp_path / "snippets" / "ai-geo-audit-headers.conf",
        passwords=tmp_path / "nginx" / "ai-geo-audit.htpasswd",
        acme=tmp_path / "www" / "ai-geo-audit-acme",
        plain=tmp_path / "etc" / "site-password",
        certbot=tmp_path / "etc" / "certbot.ini",
        letsencrypt=tmp_path / "le",
        user_cli=tmp_path / "home" / "cli.ini",
    )
    found.passwords.write_text(f"ai-geo-audit:{base.BCRYPT}\n", encoding="utf-8")
    found.passwords.chmod(0o640)
    return found


@dataclass
class Setup:
    places: Any
    machine: CertMachine
    said: list[str]
    backup: Path
    sites: base.Sites = field(default_factory=base.Sites)

    def job(self) -> Any:
        return base.proxy().Job(
            places=self.places,
            runner=self.machine,
            backup=self.backup,
            probe=self.sites,
            stranger=lambda: base.STRANGER,
            say=self.said.append,
            uid=os.getuid(),
            gid=os.getgid(),
            settle=lambda: self.sites.settle(self.machine.loaded),
        )

    def cert(self, conf: str = CONF, **allowed: Any) -> None:
        job = self.job()
        certs().cert(job, SITE, conf, base.SNIPPET, certs().Allowed(**allowed), now=NOW)

    def install(self, conf: str = CONF) -> None:
        base.proxy().install(self.job(), SITE, conf, base.SNIPPET)


@pytest.fixture
def setup(places: Any, tmp_path: Path) -> Setup:
    backup = tmp_path / "deploy"
    backup.mkdir()
    return Setup(places, CertMachine(places), [], backup)


def live(places: Any) -> Path:
    path = places.letsencrypt / "live" / SITE / "fullchain.pem"
    path.parent.mkdir(parents=True)
    path.write_text("сертификат\n", encoding="utf-8")
    return path


def test_a209_live_certificate_is_named_and_certbot_is_not_called(setup: Setup) -> None:
    """A209, первая строка: сертификат уже есть — «есть, действует до <дата>»; certbot не
    зовётся, файл прокси не тронут."""
    path = live(setup.places)
    setup.cert()
    assert setup.machine.calls == [("openssl", "x509", "-enddate", "-noout", "-in", str(path))]
    assert setup.said == ["сертификат есть, действует до 2027-03-01T12:00:00Z"]
    assert not setup.places.site.exists()


def test_a209_expired_certificate_is_refused_without_certbot(setup: Setup) -> None:
    """Сверх строки: срок вышел — не «действует до», а отказ; certbot не зовётся."""
    live(setup.places)
    setup.machine.until = BEFORE
    with pytest.raises(Refused, match="сертификат на имя сайта истёк 2026-12-01T12:00:00Z"):
        setup.cert()
    assert not setup.machine.certbot()


ISSUE = [
    ("nginx", "-T"),
    ("htpasswd", "-vb"),
    ("nginx", "-t"),
    ("nginx", "-t"),
    ("systemctl", "reload", "nginx"),
    "certonly --dry-run",
    "certonly",
    "renew --dry-run",
]


def shape(argv: tuple[str, ...]) -> str | tuple[str, ...]:
    if argv[0] != "certbot":
        return argv
    return " ".join(word for word in argv[3:] if word in {"certonly", "renew", "--dry-run"})


def test_a209_issue_runs_the_steps_in_order(setup: Setup) -> None:
    """A209, первая строка: сертификата нет — файл прокси только с обычным портом теми же шагами,
    что `proxy install`; свой файл настроек certbot и каталог выдачи; пробный выпуск, выпуск,
    пробное продление; в конце — «дальше — `proxy install`»."""
    setup.cert()
    places = setup.places
    assert [shape(argv) for argv in setup.machine.calls] == ISSUE
    assert places.site.read_text(encoding="utf-8") == PLAIN
    assert os.readlink(places.enabled) == str(places.site)
    assert stat.S_IMODE(places.certbot.stat().st_mode) == 0o644
    assert places.certbot.read_text(encoding="utf-8") == certs().settings(places)
    assert places.acme.is_dir() and stat.S_IMODE(places.acme.stat().st_mode) == 0o755
    assert setup.said[-1] == "сертификат выпущен; дальше — `proxy install`"


def test_a209_every_certbot_call_is_ours(setup: Setup) -> None:
    """A209, первая строка: каждая команда certbot — со своим файлом настроек и без общих
    крючков; выпуск — только наше имя через выдачу в свой каталог, без плагина nginx; крючок
    выпуска — `nginx -t` и перезагрузка; продление — только наш сертификат. Предел каждой —
    10 минут: выпуск ждёт проверки имени дольше общего предела команд."""
    setup.cert()
    assert setup.machine.limits == [600.0] * 3
    dry, real, renew = setup.machine.certbot()
    own = ("certbot", "-c", str(setup.places.certbot))
    issue = ["--webroot", "-w", str(setup.places.acme), "-d", SITE, "--cert-name", SITE]
    assert dry == (*own, "certonly", *issue, "--dry-run", "--no-directory-hooks")
    assert real == (*own, "certonly", *issue, "--no-directory-hooks", "--deploy-hook", HOOK)
    assert renew == (
        *own,
        "renew",
        "--cert-name",
        SITE,
        "--dry-run",
        "--no-random-sleep-on-renew",
        "--no-directory-hooks",
    )
    words = [word for argv in (dry, real, renew) for word in argv]
    assert "--nginx" not in words
    assert words.count("-d") == 2


def test_a209_directory_hooks_refuse_before_any_step(setup: Setup) -> None:
    """A209, первая строка: общие крючки в `renewal-hooks/` — отказ с числом до любого шага:
    ни nginx, ни certbot, ни записи."""
    for stage, name in (("deploy", "x.sh"), ("post", "y.sh")):
        folder = setup.places.letsencrypt / "renewal-hooks" / stage
        folder.mkdir(parents=True)
        (folder / name).write_text("#!/bin/sh\n", encoding="utf-8")
    (setup.places.letsencrypt / "renewal-hooks" / "pre").mkdir()
    with pytest.raises(Refused, match="на машине общие крючки certbot: 2 — решение владельца"):
        setup.cert()
    assert setup.machine.calls == []
    assert not setup.places.site.exists() and not setup.places.certbot.exists()


def test_a209_directory_hooks_after_owner_word_go_on(setup: Setup) -> None:
    """A209, первая строка: флаг `--allow-directory-hooks` после слова владельца — выпуск идёт,
    наши команды по-прежнему без общих крючков."""
    folder = setup.places.letsencrypt / "renewal-hooks" / "deploy"
    folder.mkdir(parents=True)
    (folder / "x.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    setup.cert(directory_hooks=True)
    assert all("--no-directory-hooks" in argv for argv in setup.machine.certbot())
    assert setup.said[-1] == "сертификат выпущен; дальше — `proxy install`"


@pytest.mark.parametrize("where", ["letsencrypt", "дом"])
def test_a209_shared_cli_keys_refuse_before_any_step(setup: Setup, where: str) -> None:
    """A209, первая строка, «общий `cli.ini` не читается»: certbot читает его и рядом со своим
    файлом настроек, поэтому ключи общего файла сверх двух ключей пакета ОС — отказ до любого
    шага, с именами только прочих ключей, без значений."""
    places = setup.places
    shared = places.letsencrypt / "cli.ini" if where == "letsencrypt" else places.user_cli
    shared.parent.mkdir(parents=True, exist_ok=True)
    shared.write_text(
        "# журнал\nmax-log-backups = 0\npreconfigured-renewal = True\n\n"
        "server = https://x.invalid/d\ndeploy-hook=/opt/h\n",
        encoding="utf-8",
    )
    found = r"^общий cli.ini certbot задаёт ключи: deploy-hook, server — решение владельца$"
    with pytest.raises(Refused, match=found):
        setup.cert()
    assert setup.machine.calls == []


def test_a209_user_cli_is_of_the_process_user_not_of_the_operator(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Общий `cli.ini` пользователя — в доме из учётной записи: исполнитель даёт certbot его, а
    `HOME` и `XDG_CONFIG_HOME` оператора под sudo указывают на чужой дом."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    home = Path(pwd.getpwuid(os.geteuid()).pw_dir)
    found = importlib.import_module("proxy_site").Places().user_cli
    assert found == home / ".config" / "letsencrypt" / "cli.ini"


def test_a209_shared_cli_with_os_package_keys_or_owner_word_goes_on(setup: Setup) -> None:
    """Два ключа пакета ОС в общем `cli.ini` — число копий журнала и отметка о продлении пакетом
    (по коду certbot 2.9.0 меняет только текст «следующих шагов») — не отказ; прочие ключи —
    флаг после слова владельца."""
    shared = setup.places.letsencrypt / "cli.ini"
    shared.write_text("max-log-backups = 0\npreconfigured-renewal = True\n", encoding="utf-8")
    setup.cert()
    shared.write_text("server = https://x.invalid/d\n", encoding="utf-8")
    setup.cert(shared_cli=True)
    assert setup.said[-1] == "сертификат выпущен; дальше — `proxy install`"


def test_a209_accounts_more_than_one_need_the_account_flag(setup: Setup) -> None:
    """A209, первая строка: учёток ACME больше одной — нужен `--account`; номер не с машины —
    отказ; свой номер — в выпуске."""
    (setup.places.letsencrypt / ACCOUNTS / "b2").mkdir()
    with pytest.raises(Refused, match="учёток ACME на машине: 2 — нужен `--account`"):
        setup.cert()
    with pytest.raises(Refused, match="учётки ACME с таким номером на машине нет"):
        setup.cert(account="c3")
    assert setup.machine.calls == []
    setup.cert(account="b2")
    real = setup.machine.certbot()[1]
    assert real[real.index("--account") :][:2] == ("--account", "b2")


def test_a209_no_account_is_the_owner_word(setup: Setup) -> None:
    """Сверх строки: учётки ACME нет — регистрация (согласие с условиями, почта) — словом
    владельца; отказ до любого шага."""
    (setup.places.letsencrypt / ACCOUNTS / "a1").rmdir()
    with pytest.raises(Refused, match="учётки ACME на машине нет — регистрация словом владельца"):
        setup.cert()
    assert setup.machine.calls == []


@pytest.mark.parametrize(
    ("codes", "message", "left"),
    [
        ([1], "пробный выпуск не прошёл: код 1 — выпуска не было", 1),
        ([0, 2], "выпуск не прошёл: код 2", 2),
        ([0, 0, 3], "пробное продление не прошло: код 3 — сертификат выпущен", 3),
    ],
)
def test_a209_certbot_failure_stops_the_next_step(
    setup: Setup, codes: list[int], message: str, left: int
) -> None:
    """A209, первая строка: сбой шага certbot — отказ с кодом, следующий шаг не идёт; своих
    повторов нет."""
    setup.machine.certbot_codes = codes
    with pytest.raises(Refused, match=message):
        setup.cert()
    assert len(setup.machine.certbot()) == left


def test_a209_no_service_folder_names_env_init_before_any_step(setup: Setup) -> None:
    """Каталога `/etc/ai-geo-audit` нет — свой файл настроек certbot писать некуда: отказ словами
    до любого шага, а не падение после установки обычного порта."""
    setup.places.certbot.parent.rmdir()
    with pytest.raises(Refused, match=r"каталога .*/etc нет — сначала env-init"):
        setup.cert()
    assert setup.machine.calls == [] and not setup.places.site.exists()
    assert not setup.places.acme.exists()


def test_a209_install_refusal_comes_before_certbot(setup: Setup) -> None:
    """A209, первая строка: файл обычного порта идёт шагами `proxy install` — их отказ (нет
    сервера по умолчанию) останавливает до certbot."""
    setup.machine.foreign = {"other": base.OTHER}
    with pytest.raises(Refused, match="нет сервера по умолчанию"):
        setup.cert()
    assert not setup.machine.certbot()


def test_a209_acme_folder_must_be_a_folder(setup: Setup, tmp_path: Path) -> None:
    """Каталог выдачи — свой путь: ссылка или файл на его месте — отказ до certbot."""
    setup.places.acme.symlink_to(tmp_path)
    with pytest.raises(Refused, match="каталог выдачи сертификата — не каталог"):
        setup.cert()
    assert not setup.machine.certbot()


def test_a209_plain_only_of_the_real_template_keeps_only_the_plain_port() -> None:
    """Файл обычного порта из настоящего шаблона: уровень http и блок порта 80 на месте, блока
    TLS и путей сертификата нет."""
    template = (envguard.ROOT / "deploy" / "proxy" / "ai-geo-audit.conf").read_text("utf-8")
    full = importlib.import_module("proxy_site").build(template, SITE, "127.0.0.1:18080")
    plain = certs().plain_only(full)
    assert "listen 443" not in plain and "ssl_" not in plain and "auth_basic" not in plain
    assert "listen 80;" in plain and "acme-challenge" in plain and "return 301" in plain
    assert "zone=ai_geo_audit_site" in plain and "log_format ai_geo_audit_safe" in plain


def test_a209_plain_only_refuses_a_template_it_cannot_cut() -> None:
    """Блок TLS не вырезан (нет строки `server {` с начала строки) — отказ, а не файл с путём
    к сертификату, которого нет."""
    with pytest.raises(Refused, match="файл обычного порта не собрался"):
        certs().plain_only(CONF.replace("\nserver {\n    listen 443", "\n  server {\n listen 443"))


@pytest.fixture
def issued(setup: Setup) -> Setup:
    """Машина после `cert`: файл обычного порта со ссылкой стоит, сертификат выпущен."""
    setup.cert()
    live(setup.places)
    setup.machine.calls.clear()
    setup.sites.asked.clear()
    return setup


def empty(places: Any) -> bool:
    return not any(path.exists() or path.is_symlink() for path in ours(places))


def ours(places: Any) -> tuple[Path, ...]:
    return (places.enabled, places.site, places.snippet)


@pytest.mark.parametrize("again", [False, True], ids=["один `cert`", "`cert` дважды"])
def test_a208_rollback_after_cert_takes_the_link_off(setup: Setup, again: bool) -> None:
    """A208, пятая строка: `cert` — часть первой установки. Откат после `cert` и `proxy install`
    снимает ссылку и свои файлы, а не оставляет один обычный порт: он отвечал бы переходом на
    порт TLS, где сайта уже нет."""
    setup.cert()
    if again:
        setup.cert("# новый шаблон\n" + CONF)
    live(setup.places)
    setup.install()
    assert setup.places.site.read_text(encoding="utf-8") == CONF
    setup.machine.calls.clear()
    base.proxy().rollback(setup.job())
    assert empty(setup.places)
    assert setup.machine.calls == [("nginx", "-T"), ("nginx", "-t"), base.RELOAD]
    assert setup.said[-1] == "прокси откатан; чужих сайтов: 2, коды те же"


def test_a208_rollback_right_after_cert_takes_the_link_off(issued: Setup) -> None:
    """То же без `proxy install`: до `cert` ссылки не было."""
    base.proxy().rollback(issued.job())
    assert empty(issued.places)


def test_a208_failed_install_after_cert_returns_the_plain_port(issued: Setup) -> None:
    """Сбой самой установки после `cert` — шаг назад, а не откат всего: обычный порт со ссылкой на
    месте, по нему сертификат продлевается."""
    issued.machine.tests = [base.Ran(0, "", base.OK_TEST), base.Ran(1, "", "nginx: [emerg] x\n")]
    with pytest.raises(Refused, match="проверка конфига не прошла"):
        issued.install()
    assert issued.places.site.read_text(encoding="utf-8") == PLAIN
    assert issued.places.enabled.is_symlink()
    assert base.RELOAD not in issued.machine.calls


def test_a208_shifted_sites_after_cert_return_the_plain_port(issued: Setup) -> None:
    """То же, когда после установки сдвинулись коды чужих сайтов."""
    issued.sites.shift = {"a.other.test": 502}
    with pytest.raises(Refused, match="чужие сайты ответили иначе: 1 из 2 — откат сделан"):
        issued.install()
    assert issued.places.site.read_text(encoding="utf-8") == PLAIN
    assert issued.places.enabled.is_symlink()


def test_a208_rollback_of_the_second_install_returns_the_first(issued: Setup) -> None:
    """Первая установка с `cert` позади: откат второй возвращает прежний файл целиком."""
    issued.install()
    issued.install(CONF + "# новое\n")
    base.proxy().rollback(issued.job())
    assert issued.places.site.read_text(encoding="utf-8") == CONF
    assert issued.places.enabled.is_symlink()
