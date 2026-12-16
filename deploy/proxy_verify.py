"""Прокси хоста для скрипта выката — `verify --proxy` на машине: откуда пробы `proxy_probes` берут
журналы, страницу, образец отказа и пароль. Только стандартная библиотека, только чтение.

Журнал прокси — файл nginx с места, где он был до проб; журналы web и api — journald по метке
сервиса с той же секунды. Не прочитан журнал или страница — отказ, а не пустой ответ: пустой журнал
дал бы зелёное «до web не дошло». Перед каждым чтением — пауза: строка пишется после ответа.
"""

from __future__ import annotations

import http.client
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from proxy_commands import Work, nginx_gid
from proxy_http import Answer, Shake, Target, ask, handshake
from proxy_probes import RED, Pace, Probe, Row, password_row, site_password, utc_now
from proxy_probes import verify as probe_rows
from proxy_site import Runner
from worker_copies import RefusedError

ACCESS = Path("/var/log/nginx/ai-geo-audit.access.log")
#: Метки журналов сервисов — как в боевом наложении compose.
WEB_TAG, API_TAG = "ai-geo-audit-web", "ai-geo-audit-api"
#: Страница — из живого контейнера web: его файлы — файлы выкаченного образа.
PAGE = ("docker", "exec", "ai-geo-audit-web-1", "cat", "/usr/share/nginx/html/index.html")
CONTRACT, SAMPLE = Path("contracts/api-refusals.json"), "proxy-rate-limited"
READ_TIMEOUT = 60.0
LAG = 1.0
NOT_INSTALLED = "не установлен — сначала `proxy install`"


def pause() -> None:
    time.sleep(LAG)


def past_proxy(site: str, port: str) -> Callable[[str], Answer]:
    """Ответ web мимо прокси: его порт на петле."""
    target = Target(site, plain_port=int(port))
    return lambda path: ask(target, "GET", path, tls=False)


@dataclass(frozen=True)
class Eyes:
    """Куда и чем смотрят пробы на машине; стенд оракула ставит свой сертификат, тесты — всё."""

    target: Callable[[str], Target] = Target
    direct: Callable[[str, str], Callable[[str], Answer]] = past_proxy
    access: Path = ACCESS
    lag: Callable[[], None] = pause
    pace: Pace = field(default_factory=Pace)
    shake: Callable[[Target, str], Shake] = handshake
    sleep: Callable[[float], None] = time.sleep
    now: Callable[[], datetime] = utc_now


@dataclass(frozen=True)
class Journal:
    """Журналы с начала проб: файл прокси — с места `start`, web и api — с секунды `since`."""

    runner: Runner
    access: Path
    start: int
    since: str
    lag: Callable[[], None]

    def proxy(self) -> list[str]:
        """Файл короче начала — сменён ротацией во время проб: читается целиком."""
        self.lag()
        with self.access.open("rb") as log:
            size = os.fstat(log.fileno()).st_size
            log.seek(self.start if size >= self.start else 0)
            return log.read().decode("utf-8", "replace").splitlines()

    def web(self) -> list[str]:
        return self.tail(WEB_TAG)

    def api(self) -> list[str]:
        return self.tail(API_TAG)

    def tail(self, tag: str) -> list[str]:
        self.lag()
        argv = ("journalctl", "-t", tag, "--since", self.since, "-o", "cat", "--no-pager")
        done = self.runner.run(argv, timeout=READ_TIMEOUT)
        if done.code:
            raise RefusedError(f"журнал {tag}: код {done.code} — пробы прокси судить нечем")
        return done.out.splitlines()


def live_page(runner: Runner) -> bytes:
    done = runner.run(PAGE, timeout=READ_TIMEOUT)
    if done.code:
        raise RefusedError(f"страница web не прочитана: код {done.code}")
    return done.out.encode()


def refusal_sample(clone: Path) -> dict[str, Any]:
    """Образец отказа 429 раздела «прокси» файла договора — из дерева клона."""
    try:
        found = json.loads((clone / CONTRACT).read_text(encoding="utf-8"))["proxy"]
        return next(item for item in found if item["id"] == SAMPLE)
    except (OSError, ValueError, KeyError, StopIteration):
        raise RefusedError(f"образца {SAMPLE} нет в дереве клона: {CONTRACT}") from None


def log_size(access: Path) -> int:
    try:
        return access.stat().st_size
    except OSError as failure:
        raise RefusedError(f"журнал прокси не прочитан: {failure.strerror}") from None


def rows(work: Work, eyes: Eyes) -> list[Row]:
    """Строки `verify --proxy`: файл паролей, затем пробы. Прокси не установлен — одна красная
    строка. Порт не ответил или связь оборвалась — красное с именем ошибки."""
    places = work.kit.places
    if not places.enabled.is_symlink():
        return [Row(RED, NOT_INSTALLED)]
    gid = nginx_gid(work.runner, work.kit.nginx)
    found = [password_row(places, work.runner, uid=work.uid, gid=gid)]
    journal = Journal(
        work.runner, eyes.access, log_size(eyes.access), f"@{int(time.time())}", eyes.lag
    )
    probe = Probe(
        target=eyes.target(work.site),
        journals=journal,
        page=live_page(work.runner),
        sample=refusal_sample(work.clone),
        direct=eyes.direct(work.site, work.port),
        password=site_password(places),
        pace=eyes.pace,
        shake=eyes.shake,
        sleep=eyes.sleep,
        now=eyes.now,
    )
    try:
        return found + probe_rows(probe)
    except (OSError, http.client.HTTPException) as failure:
        return [*found, Row(RED, f"пробы оборвались: {type(failure).__name__}")]
