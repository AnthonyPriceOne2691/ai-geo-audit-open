"""Команды прокси хоста в скрипте выката (6б; A199, A208, A209): `proxy password`,
`proxy forget-password`, `proxy install`, `proxy rollback` и `cert` через `main` — журнал хода и
замок общие с `up`, файл собран из шаблона клона и файла сервера, группа файла паролей — из
конфига nginx машины. Шаги самих модулей держат их тесты; здесь — подключение."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
import test_proxy_cert as cert_base
import test_proxy_install as base
from deploy_fakes import ROOT, Refused, make_ctx, server_values, tool, write_env

SITE = base.SITE
#: Главный файл nginx машины: пользователь рабочих процессов.
MAIN = "user www-data;\nworker_processes auto;\n"
TEMPLATE = "deploy/proxy/ai-geo-audit.conf"
HEADERS = "deploy/proxy/ai-geo-audit-headers.conf"


def commands() -> ModuleType:
    """Модуль команд — из папки скрипта выката; нет модуля — падает тест, а не сбор."""
    return importlib.import_module("proxy_commands")


@dataclass
class Machine(cert_base.CertMachine):
    """Машина тестов сертификата и ещё `htpasswd -niB`: хеш своей записи; пароль — из stdin."""

    password: bytes = b""

    def run(self, argv: list[str] | tuple[str, ...], **kw: Any) -> base.Ran:
        if tuple(argv[:2]) == ("htpasswd", "-niB"):
            self.calls.append(tuple(argv))
            self.password = kw["stdin"]
            return base.Ran(0, f"ai-geo-audit:{base.BCRYPT}\n\n")
        return super().run(argv, **kw)


@dataclass
class Stand:
    ctx: Any
    places: Any
    machine: Machine
    sites: Any

    def run(self, *argv: str) -> int:
        code: int = tool.main(list(argv), self.ctx)
        return code

    @property
    def said(self) -> str:
        text: str = self.ctx.out.getvalue()
        return text

    def logs(self) -> list[Path]:
        return sorted(self.ctx.paths.deploy_dir.glob("*.log"))


@pytest.fixture
def stand(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Stand:
    """Скрипт выката на временных корнях, прокси — на своих временных путях; сертификат есть,
    пароля сайта нет; группа nginx машины — группа прогона."""
    ctx = make_ctx(tmp_path, monkeypatch)
    for name in (TEMPLATE, HEADERS):
        (ctx.paths.service / name).parent.mkdir(parents=True, exist_ok=True)
        (ctx.paths.service / name).write_bytes((ROOT / name).read_bytes())
    write_env(ctx, server_values())
    host = tmp_path / "host"
    live = f"le/live/{SITE}"
    for folder in ("available", "enabled", "snippets", "nginx", "etc", "www", live):
        (host / folder).mkdir(parents=True)
    (host / live / "fullchain.pem").write_text("сертификат\n", encoding="utf-8")
    places = importlib.import_module("proxy_site").Places(
        site=host / "available" / "ai-geo-audit",
        enabled=host / "enabled" / "ai-geo-audit",
        snippet=host / "snippets" / "ai-geo-audit-headers.conf",
        passwords=host / "nginx" / "ai-geo-audit.htpasswd",
        acme=host / "www" / "ai-geo-audit-acme",
        plain=host / "etc" / "site-password",
        certbot=host / "etc" / "certbot.ini",
        letsencrypt=host / "le",
        user_cli=host / "home" / "cli.ini",
    )
    machine, sites = Machine(places), base.Sites()
    machine.foreign = {"/etc/nginx/nginx.conf": MAIN} | machine.foreign
    ctx.runner = machine
    ctx.proxy = commands().Kit(
        places=places, probe=sites, stranger=lambda: base.STRANGER, settle=lambda: None
    )
    groups = {"www-data": os.getgid()}
    monkeypatch.setattr(
        commands().grp, "getgrnam", lambda name: SimpleNamespace(gr_gid=groups[name])
    )
    return Stand(ctx, places, machine, sites)


def test_a199_password_command_writes_both_files_and_shows_no_value(stand: Stand) -> None:
    """A199, шестая строка: `proxy password` — оба файла, в выводе и журнале хода пароля нет;
    второй запуск — отказ; `--replace` — новый пароль; `proxy forget-password` снимает открытый
    текст. Файл сервера командам пароля не нужен."""
    stand.ctx.paths.env_file.unlink()
    assert stand.run("proxy", "password") == 0
    first = stand.machine.password.decode()
    assert stand.places.plain.read_text(encoding="utf-8") == f"{first}\n"
    assert stand.places.passwords.stat().st_gid == os.getgid()
    assert "пароль сайта создан — перенести владельцу" in stand.said
    assert stand.run("proxy", "password") == 1
    assert "пароль сайта уже есть — ничего не перезаписано" in stand.said
    assert stand.run("proxy", "password", "--replace") == 0
    second = stand.machine.password.decode()
    assert second != first
    assert stand.run("proxy", "forget-password") == 0
    assert not stand.places.plain.exists() and stand.places.passwords.exists()
    spoken = stand.said + "".join(log.read_text(encoding="utf-8") for log in stand.logs())
    assert first not in spoken and second not in spoken


def test_a208_install_builds_from_the_clone_and_the_server_file(stand: Stand) -> None:
    """A208, первая строка: файл — из шаблона клона, имени сайта и порта web файла сервера; копия
    прежнего — в `.deploy/`; в выводе нет ни имени сайта, ни чужих имён, ни порта (A183). Затем
    `proxy rollback` снимает наше одним шагом — и без файла сервера."""
    assert stand.run("proxy", "password") == 0
    assert stand.run("proxy", "install") == 0, stand.said
    text = stand.places.site.read_text(encoding="utf-8")
    assert f"server_name {SITE};" in text and "127.0.0.1:18100" in text
    assert "@SITE@" not in text and "@WEB@" not in text
    snippet = stand.places.snippet.read_text(encoding="utf-8")
    assert snippet == (ROOT / HEADERS).read_text(encoding="utf-8")
    assert (stand.ctx.paths.deploy_dir / "proxy-first").is_file()
    assert "прокси установлен; чужих сайтов: 2, коды те же" in stand.said
    assert not [word for word in (SITE, "18100", *base.NAMES) if word in stand.said]
    stand.ctx.paths.env_file.unlink()
    assert stand.run("proxy", "rollback") == 0, stand.said
    assert not stand.places.site.exists() and not stand.places.enabled.is_symlink()


@pytest.mark.parametrize("then", ["install", "rollback"])
@pytest.mark.parametrize("first", [True, False], ids=["первая установка", "поверх прежнего"])
def test_a208_bad_file_of_a_killed_install_is_removed_by_the_next_command(
    stand: Stand, monkeypatch: pytest.MonkeyPatch, first: bool, then: str
) -> None:
    """Процесс снят, пока `nginx -t` судил негодный файл: он остался в общем nginx, и `nginx -T` код
    не 0. Повтор — `proxy install` или `proxy rollback` — сперва возвращает прежнее, а уже потом
    читает конфиг машины: «конфиг машины не читается» оставило бы файл лежать."""
    assert stand.run("proxy", "password") == 0
    if not first:
        assert stand.run("proxy", "install") == 0, stand.said
    old = stand.places.site.read_text(encoding="utf-8") if not first else None
    template = stand.ctx.paths.service / TEMPLATE
    good = template.read_text(encoding="utf-8")
    template.write_text(good + "# новое\n", encoding="utf-8")
    stand.machine.unreadable, run = "# новое", stand.machine.run
    base.broken(stand, ("nginx", "-t"), 2, KeyboardInterrupt())
    install = importlib.import_module("proxy_install")
    with monkeypatch.context() as cut, pytest.raises(KeyboardInterrupt):
        cut.setattr(install, "restore", lambda _job: None)
        stand.run("proxy", "install")
    monkeypatch.setattr(stand.machine, "run", run)
    assert stand.machine.run(("nginx", "-T")).code == 1, "файл негоден и лежит в nginx"
    template.write_text(good + "# исправлено\n", encoding="utf-8")
    assert stand.run("proxy", then) == 0, stand.said
    assert "прошлая установка оборвана — прежнее состояние возвращено" in stand.said
    now = stand.places.site.read_text(encoding="utf-8") if stand.places.site.exists() else None
    if then == "install":
        assert now is not None and now.endswith("# исправлено\n")
    else:
        assert now == old
    assert stand.machine.loaded == now


@pytest.mark.parametrize(
    ("over", "why"),
    [
        ({"SITE_DOMAIN": ""}, "SITE_DOMAIN: пусто"),
        ({"SITE_DOMAIN": "*.example.test"}, "SITE_DOMAIN: звёздочка не допускается"),
        ({"WEB_PORT": "0.0.0.0:18100"}, "файл прокси: адрес web — не 127.0.0.1:<порт>"),
    ],
)
def test_a199_bad_server_file_is_refused_before_any_command(
    stand: Stand, over: dict[str, str], why: str
) -> None:
    """A199, сборка: негодное имя сайта или порт в файле сервера — отказ словами до первой
    команды машины; ничего не записано."""
    write_env(stand.ctx, server_values(**over))
    assert stand.run("proxy", "install") == 1
    assert why in stand.said
    assert stand.machine.calls == []
    assert not stand.places.site.exists()


@pytest.mark.parametrize(
    ("argv", "why"),
    [
        (("proxy", "remove"), "действие — password, forget-password, install или rollback"),
        (("proxy", "install", "--replace"), "--replace — только с password"),
    ],
)
def test_unknown_action_is_refused_without_a_journal(
    stand: Stand, capsys: pytest.CaptureFixture[str], argv: tuple[str, ...], why: str
) -> None:
    """Действия нет или флаг не от него — отказ до журнала хода, замка и команд машины."""
    assert stand.run(*argv) == 1
    assert why in capsys.readouterr().err
    assert stand.machine.calls == [] and stand.logs() == []


@pytest.mark.parametrize("argv", [("proxy", "install"), ("proxy", "password"), ("cert",)])
def test_commands_take_the_same_lock_as_up(stand: Stand, argv: tuple[str, ...]) -> None:
    """Замок один на `up`, прокси и сертификат: идёт другой запуск — отказ, машина не тронута."""
    stand.ctx.paths.deploy_dir.mkdir()
    fd, _stale = stand.ctx.files.lock(stand.ctx.paths.deploy_dir / "lock")
    try:
        assert stand.run(*argv) == 1
    finally:
        stand.ctx.files.unlock(fd)
    assert stand.machine.calls == []


def test_a209_cert_command_passes_the_owner_words(
    stand: Stand, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A209, первая строка: флаги `cert` — решения владельца: номер учётки, общие крючки, общий
    `cli.ini`; без флагов — ни одного. Файл прокси и имя сайта — те же, что у `proxy install`."""
    seen: list[Any] = []
    monkeypatch.setattr(commands().proxy_cert, "cert", lambda *args: seen.append(args))
    flags = ("--account", "a1", "--allow-directory-hooks", "--allow-shared-cli")
    assert stand.run("cert") == 0, stand.said
    assert stand.run("cert", *flags) == 0, stand.said
    allowed = importlib.import_module("proxy_cert").Allowed
    assert [args[4] for args in seen] == [allowed(), allowed("a1", True, True)]
    job, site, conf, snippet, _allowed = seen[0]
    assert (site, job.gid(), job.backup) == (SITE, os.getgid(), stand.ctx.paths.deploy_dir)
    assert f"server_name {SITE};" in conf
    assert snippet == (ROOT / HEADERS).read_text(encoding="utf-8")


def test_a209_live_certificate_goes_through_the_command(stand: Stand) -> None:
    """A209, первая строка: сертификат уже есть — срок в выводе, certbot не зовётся."""
    assert stand.run("cert") == 0, stand.said
    assert "сертификат есть, действует до 2027-03-01T12:00:00Z" in stand.said
    assert stand.machine.certbot() == []


@pytest.mark.parametrize(
    ("main", "group"),
    [
        (MAIN, "www-data"),
        ("user  www-data  web;\n", "web"),
        ("# user old;\nuser nginx;\n", "nginx"),
    ],
)
def test_a199_password_file_group_is_the_nginx_group(
    stand: Stand, monkeypatch: pytest.MonkeyPatch, main: str, group: str
) -> None:
    """A199, пятая строка: группа файла паролей — группа рабочих процессов nginx машины: вторым
    словом `user`, а без него — группа с именем пользователя."""
    asked: list[str] = []

    def getgrnam(name: str) -> SimpleNamespace:
        asked.append(name)
        return SimpleNamespace(gr_gid=4242)

    monkeypatch.setattr(commands().grp, "getgrnam", getgrnam)
    stand.machine.foreign["/etc/nginx/nginx.conf"] = main
    assert commands().nginx_gid(stand.machine, stand.ctx.proxy.nginx) == 4242
    assert asked == [group]


def test_a199_unknown_nginx_group_is_refused(stand: Stand, monkeypatch: pytest.MonkeyPatch) -> None:
    """Группа nginx неизвестна — отказ, а не группа по умолчанию: файл паролей читал бы не тот."""
    stand.machine.foreign["/etc/nginx/nginx.conf"] = "worker_processes auto;\n"
    with pytest.raises(Refused, match="в конфиге nginx нет строки user"):
        commands().nginx_gid(stand.machine, stand.ctx.proxy.nginx)
    stand.machine.foreign["/etc/nginx/nginx.conf"] = "user nobody-here;\n"
    with pytest.raises(Refused, match="группы nginx на машине нет"):
        commands().nginx_gid(stand.machine, stand.ctx.proxy.nginx)


def test_template_paths_are_the_places_of_the_script() -> None:
    """Пути в шаблоне — те же, куда скрипт кладёт файлы: иначе nginx читал бы чужой файл паролей
    или каталог выдачи."""
    places = importlib.import_module("proxy_site").Places()
    text = (ROOT / TEMPLATE).read_text(encoding="utf-8")
    assert f"include {places.snippet};" in text
    assert f"auth_basic_user_file {places.passwords};" in text
    assert f"root {places.acme};" in text
    assert f"ssl_certificate {places.letsencrypt}/live/@SITE@/fullchain.pem;" in text
