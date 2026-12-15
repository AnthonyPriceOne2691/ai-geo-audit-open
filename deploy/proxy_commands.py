"""Прокси хоста для скрипта выката — команды `proxy password|forget-password|install|rollback` и
`cert`: файл из шаблона клона, имени сайта и порта web, группа nginx машины, ход `proxy_install` и
`proxy_cert`. Только стандартная библиотека; журнал хода и замок — у скрипта."""

from __future__ import annotations

import grp
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import proxy_cert
from proxy_http import site_code, stranger
from proxy_install import NGINX_TIMEOUT, Job, Nginx, install, pause, rollback
from proxy_site import Places, Runner, build, forget_password, make_password
from worker_copies import RefusedError

ACTIONS = ("password", "forget-password", "install", "rollback")
#: Шаблоны прокси в дереве клона.
FOLDER, CONF, SNIPPET = Path("deploy/proxy"), "ai-geo-audit.conf", "ai-geo-audit-headers.conf"
#: Пользователь рабочих процессов nginx и, вторым словом, группа; без неё группа — с именем
#: пользователя, как у самого nginx.
USER_RE = re.compile(r"^\s*user\s+([^\s;]+)(?:\s+([^\s;]+))?\s*;", re.MULTILINE)


@dataclass(frozen=True)
class Kit:
    """Прокси машины: свои пути, команды nginx, проба кода чужого сайта, пауза после
    перезагрузки; стенд оракула и тесты ставят свои."""

    places: Places = field(default_factory=Places)
    nginx: Nginx = field(default_factory=Nginx)
    probe: Callable[[str], int] = site_code
    stranger: Callable[[], object] = stranger
    settle: Callable[[], None] = pause


@dataclass(frozen=True)
class Work:
    """Один запуск команды: прокси машины, исполнитель, строка хода, дерево клона, каталог хода,
    владелец своих файлов; имя сайта и порт web — из файла сервера."""

    kit: Kit
    runner: Runner
    say: Callable[[str], None]
    clone: Path
    backup: Path
    uid: int
    site: str = ""
    port: str = ""

    def job(self, gid: int) -> Job:
        kit = self.kit
        return Job(
            places=kit.places,
            runner=self.runner,
            backup=self.backup,
            probe=kit.probe,
            stranger=kit.stranger,
            say=self.say,
            uid=self.uid,
            gid=gid,
            nginx=kit.nginx,
            settle=kit.settle,
        )

    def files(self) -> tuple[str, str]:
        """Файл прокси и сниппет — из дерева клона."""
        folder = self.clone / FOLDER
        try:
            texts = [(folder / name).read_text(encoding="utf-8") for name in (CONF, SNIPPET)]
        except OSError:
            raise RefusedError(f"шаблонов прокси нет в дереве клона: {FOLDER}") from None
        return build(texts[0], self.site, f"127.0.0.1:{self.port}"), texts[1]


def nginx_gid(runner: Runner, nginx: Nginx) -> int:
    """Группа рабочих процессов nginx машины: ей читать файл паролей."""
    done = runner.run(nginx.dump, timeout=NGINX_TIMEOUT)
    if done.code:
        raise RefusedError(f"nginx -T: код {done.code} — конфиг машины не читается")
    found = USER_RE.search(done.out)
    if not found:
        raise RefusedError("в конфиге nginx нет строки user — группа файла паролей неизвестна")
    try:
        return grp.getgrnam(found[2] or found[1]).gr_gid
    except KeyError:
        raise RefusedError("группы nginx на машине нет — файл паролей некому читать") from None


def refuse_action(action: str, replace: bool) -> None:
    """Действия нет или флаг не от него — отказ до журнала хода."""
    if action not in ACTIONS:
        raise RefusedError(f"proxy: действие — {', '.join(ACTIONS[:-1])} или {ACTIONS[-1]}")
    if replace and action != "password":
        raise RefusedError("proxy: --replace — только с password")


def proxy(action: str, work: Work, *, replace: bool = False) -> None:
    """`proxy <действие>`. Откату файл паролей и группа nginx не нужны."""
    places = work.kit.places
    if action == "forget-password":
        work.say(forget_password(places))
    elif action == "rollback":
        rollback(work.job(-1))
    elif action == "password":
        gid = nginx_gid(work.runner, work.kit.nginx)
        work.say(make_password(places, work.runner, uid=work.uid, gid=gid, replace=replace))
    else:
        conf, snippet = work.files()
        install(work.job(nginx_gid(work.runner, work.kit.nginx)), work.site, conf, snippet)


def cert(work: Work, allowed: proxy_cert.Allowed) -> None:
    """`cert`: первый сертификат сайта; решения владельца — `allowed`."""
    conf, snippet = work.files()
    job = work.job(nginx_gid(work.runner, work.kit.nginx))
    proxy_cert.cert(job, work.site, conf, snippet, allowed)
