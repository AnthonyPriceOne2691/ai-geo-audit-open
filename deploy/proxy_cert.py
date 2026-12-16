"""Прокси хоста для скрипта выката — `cert`: первый сертификат сайта на своё имя. Только
стандартная библиотека.

Сертификат есть — срок, certbot не зовётся. Нет — отказы до любого шага (общие крючки certbot,
ключи общего `cli.ini`, учётки ACME), файл прокси только с обычным портом — шагами `proxy
install`, затем пробный выпуск, выпуск с крючком `nginx -t` и перезагрузки, пробное продление.
Каждая команда certbot — со своим файлом настроек, только своё имя через выдачу в свой каталог,
без плагина nginx и без общих крючков: certbot машины общий, его крючки и `cli.ini` — чужие.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from proxy_install import Job, install
from proxy_site import Places, need_folder, put
from worker_copies import RefusedError

CERTBOT_TIMEOUT = 600.0
OPENSSL_TIMEOUT = 30.0
SERVER = "https://acme-v02.api.letsencrypt.org/directory"
#: Учётки ACME боевого сервера — каталоги certbot под `accounts/`.
ACCOUNTS = Path("accounts/acme-v02.api.letsencrypt.org/directory")
HOOK_STAGES = ("pre", "deploy", "post")
#: Ключи общего `cli.ini`, что ставит пакет certbot ОС и что выпуска не касаются: число копий
#: журнала и отметка о продлении пакетом — по коду certbot 2.9.0 она меняет только текст
#: «следующих шагов» и строку о продлении в отчёте.
OS_KEYS = frozenset({"max-log-backups", "preconfigured-renewal"})
KEY_RE = re.compile(r"([A-Za-z0-9_-]+)")
#: Блок `server` верхнего уровня шаблона со строками примечаний над ним.
BLOCK_RE = re.compile(r"^(?:#[^\n]*\n)*server \{\n.*?^\}\n", re.MULTILINE | re.DOTALL)
TLS_RE = re.compile(r"^\s*listen\s+[^;]*\bssl\b", re.MULTILINE)
#: Срок из `openssl x509 -enddate`: «notAfter=Mar  1 12:00:00 2027 GMT».
DATE_FORMAT = "%b %d %H:%M:%S %Y %Z"


@dataclass(frozen=True)
class Allowed:
    """Решения владельца для `cert`: номер учётки ACME, общие крючки, ключи общего `cli.ini`."""

    account: str | None = None
    directory_hooks: bool = False
    shared_cli: bool = False


def settings(places: Places) -> str:
    """Свой файл настроек certbot: без вопросов, боевой сервер ACME, каталог certbot — тот, что
    проверен до выпуска."""
    return (
        "# Свой файл настроек certbot сайта ai-geo-audit: команды `cert` скрипта выката — с -c.\n"
        "non-interactive = true\n"
        f"server = {SERVER}\n"
        f"config-dir = {places.letsencrypt}\n"
    )


def plain_only(conf: str) -> str:
    """Файл прокси только с обычным портом: блоки `server` с `listen … ssl` сняты вместе со
    строками примечаний над ними; блок TLS остался — отказ."""
    plain = BLOCK_RE.sub(lambda block: "" if TLS_RE.search(block[0]) else block[0], conf)
    if TLS_RE.search(plain) or "ssl_certificate" in plain:
        raise RefusedError("файл обычного порта не собрался: блок TLS остался")
    return plain


def stamp(moment: datetime) -> str:
    return f"{moment:%Y-%m-%dT%H:%M:%SZ}"


def expiry(job: Job, path: Path) -> datetime:
    argv = ("openssl", "x509", "-enddate", "-noout", "-in", str(path))
    done = job.runner.run(argv, timeout=OPENSSL_TIMEOUT)
    value = " ".join(done.out.strip().removeprefix("notAfter=").split())
    try:
        if done.code:
            raise ValueError(done.code)
        return datetime.strptime(value, DATE_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        raise RefusedError(f"срок сертификата не прочитан: код {done.code}") from None


def directory_hooks(places: Places) -> int:
    """Общие крючки certbot: файлы в `renewal-hooks/` — их certbot зовёт на каждом продлении."""
    root = places.letsencrypt / "renewal-hooks"
    return sum(not entry.is_dir() for stage in HOOK_STAGES for entry in (root / stage).glob("*"))


def shared_configs(places: Places) -> list[Path]:
    """Общие `cli.ini`, что certbot читает и рядом со своим файлом `-c`."""
    return [places.letsencrypt / "cli.ini", places.user_cli]


def shared_keys(places: Places) -> list[str]:
    """Ключи общих `cli.ini` сверх ключей пакета ОС — только имена."""
    keys = set()
    for path in shared_configs(places):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if text and text[0] not in "#;[" and (key := KEY_RE.match(text)):
                keys.add(key[1])
    return sorted(keys - OS_KEYS)


def account_args(places: Places, allowed: Allowed) -> tuple[str, ...]:
    folder = places.letsencrypt / ACCOUNTS
    found = sorted(path.name for path in folder.glob("*") if path.is_dir())
    if not found:
        raise RefusedError("учётки ACME на машине нет — регистрация словом владельца")
    if allowed.account is None:
        if len(found) > 1:
            raise RefusedError(f"учёток ACME на машине: {len(found)} — нужен `--account`")
        return ()
    if allowed.account not in found:
        raise RefusedError("учётки ACME с таким номером на машине нет")
    return ("--account", allowed.account)


def refusals(places: Places, allowed: Allowed) -> tuple[str, ...]:
    """Отказы до любого шага; итог — аргументы учётки для выпуска."""
    if (hooks := directory_hooks(places)) and not allowed.directory_hooks:
        raise RefusedError(f"на машине общие крючки certbot: {hooks} — решение владельца")
    if (keys := shared_keys(places)) and not allowed.shared_cli:
        raise RefusedError(
            f"общий cli.ini certbot задаёт ключи: {', '.join(keys)} — решение владельца"
        )
    return account_args(places, allowed)


def acme_folder(places: Places, uid: int) -> None:
    """Свой каталог выдачи: нет — создать 755; ссылка или файл на его месте — отказ."""
    path = places.acme
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise RefusedError("каталог выдачи сертификата — не каталог: не тронут")
    if not path.exists():
        path.mkdir()
        os.chown(path, uid, -1)
        path.chmod(0o755)


def certbot(places: Places, *args: str) -> tuple[str, ...]:
    return ("certbot", "-c", str(places.certbot), *args)


def step(job: Job, argv: tuple[str, ...], failure: str) -> None:
    done = job.runner.run(argv, timeout=CERTBOT_TIMEOUT)
    if done.code:
        raise RefusedError(failure.format(code=done.code))


def cert(
    job: Job,
    site: str,
    conf: str,
    snippet: str,
    allowed: Allowed | None = None,
    *,
    now: datetime | None = None,
) -> None:
    """`cert`: сертификат есть — срок; нет — отказы, файл обычного порта, свой файл настроек,
    пробный выпуск, выпуск, пробное продление. Своих повторов нет: сбой шага — отказ с кодом."""
    places = job.places
    path = places.letsencrypt / "live" / site / "fullchain.pem"
    if path.is_file():
        until = expiry(job, path)
        if until <= (now or datetime.now(UTC)):
            raise RefusedError(f"сертификат на имя сайта истёк {stamp(until)} — разбор человеком")
        job.say(f"сертификат есть, действует до {stamp(until)}")
        return
    need_folder(places.certbot)
    account = refusals(places, allowed or Allowed())
    acme_folder(places, job.uid)
    install(job, site, plain_only(conf), snippet)
    put(places.certbot, settings(places).encode(), mode=0o644, uid=job.uid, gid=-1)
    issue = ("certonly", "--webroot", "-w", str(places.acme), "-d", site, "--cert-name", site)
    hook = " && ".join(shlex.join(argv) for argv in (job.nginx.test, job.nginx.reload))
    no_hooks = "--no-directory-hooks"
    step(
        job,
        certbot(places, *issue, "--dry-run", no_hooks),
        "пробный выпуск не прошёл: код {code} — выпуска не было",
    )
    step(
        job,
        certbot(places, *issue, *account, no_hooks, "--deploy-hook", hook),
        "выпуск не прошёл: код {code}",
    )
    renew = ("renew", "--cert-name", site, "--dry-run", "--no-random-sleep-on-renew", no_hooks)
    step(
        job,
        certbot(places, *renew),
        "пробное продление не прошло: код {code} — сертификат выпущен, продление — за человеком",
    )
    job.say("сертификат выпущен; дальше — `proxy install`")
