"""Проба стены хоста из worker (Ч4.1в, К6): правила хоста закрывают его подсети адреса машины и
внутренние диапазоны, и worker на старте проверяет их сам — обычным `socket.connect`, мимо защиты
адресов в процессе, без особых прав. Без стены — тревога и работа дальше: до починки держит защита
в процессе (`net.addresses`).

Стена отвечает `icmp-admin-prohibited`, и соединение сразу кончается `EHOSTUNREACH`. Закрытый порт
(`ECONNREFUSED`) и тишина — не стена: адрес доступен или ответа нет. Адрес машины — шлюз сети `out`.
У моста `data` адреса машины нет (`inhibit_ipv4`), первый адрес этой сети — у соседнего контейнера:
его ответ был бы ложной тревогой. Адресов в журнале и тревоге нет.

`python -m ai_geo_audit.worker.wall` — та же проба командой живого шага: код 0 — стена стоит.
"""

from __future__ import annotations

import errno
import ipaddress
import logging
import socket
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ai_geo_audit import alerts, config

log = logging.getLogger(__name__)

#: Маршруты и адреса IPv6 контейнера — файлы ядра.
ROUTES, INET6 = Path("/proc/net/route"), Path("/proc/net/if_inet6")
#: Адрес метаданных облака и его порт; у машины — порт 9: служб на нём нет, проба никого не трогает.
METADATA, METADATA_PORT, MACHINE_PORT = "169.254.169.254", 80, 9
#: Срок соединения: адреса, которого в сети нет, ядро ищет 3 с (ARP) и отвечает тем же
#: `EHOSTUNREACH`; срок больше, чтобы дождаться ответа, а не принять его за тишину.
DIAL_SECONDS = 5.0
LOOPBACK6 = "0" * 31 + "1"
TODO = "на сервере от root: deploy.py wall; причина пропажи — journalctl -u ai-geo-audit-wall-check"
#: Начала строк команды: по ним её судит стенд.
STANDS, HOLE = "стена хоста стоит: ", "стены хоста нет: "

type Dial = Callable[[str, int], int | None]


def _address(word: str) -> ipaddress.IPv4Address:
    """Адрес из `/proc/net/route`: hex, младший байт первым."""
    return ipaddress.IPv4Address(bytes.fromhex(word)[::-1])


def machine_addresses(table: str) -> list[str]:
    """Адреса машины в сетях worker — шлюзы маршрутов, без повторов; сеть без шлюза адреса машины не
    даёт. Строка не того вида пропущена."""
    found: dict[str, None] = {}
    for row in table.splitlines():
        words = row.split()
        try:
            gateway = _address(words[2])
        except (IndexError, ValueError):
            continue
        if int(gateway):
            found[str(gateway)] = None
    return list(found)


def dial(host: str, port: int) -> int | None:
    """Обычное соединение TCP: 0 — открылось, иначе errno; ответа за срок нет — None."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(DIAL_SECONDS)
        try:
            sock.connect((host, port))
        except TimeoutError:
            return None
        except OSError as failure:
            return failure.errno
    return 0


def _said(answer: int | None) -> str | None:
    """Чем ответ отличается от ответа стены; стена — None."""
    if answer == errno.EHOSTUNREACH:
        return None
    if answer == 0:
        return "соединение открылось"
    if answer == errno.ECONNREFUSED:
        return "порт закрыт, но адрес доступен"
    return "ответа стены нет"


def targets(routes: str) -> list[tuple[str, str, int]]:
    """Что проверяет проба: вид адреса словами, адрес, порт."""
    machine = [("адрес машины", host, MACHINE_PORT) for host in machine_addresses(routes)]
    return [*machine, ("адрес метаданных", METADATA, METADATA_PORT)]


def holes(routes: str, inet6: str, call: Dial) -> list[str]:
    """Дыры стены словами, без адресов; пусто — стена стоит. Соединения — разом: без стены каждое
    ждёт свой срок."""
    asked = targets(routes)
    with ThreadPoolExecutor(len(asked)) as pool:
        answers = list(pool.map(lambda item: call(item[1], item[2]), asked))
    found = [
        f"{what} — {said}"
        for (what, _host, _port), answer in zip(asked, answers, strict=True)
        if (said := _said(answer))
    ]
    if not machine_addresses(routes):
        found.insert(0, "адрес машины не узнан: маршруты не прочитаны")
    if any(row.split()[0] != LOOPBACK6 for row in inet6.splitlines() if row.strip()):
        found.append("у worker есть адрес IPv6")
    return found


def _text(path: Path) -> str:
    """Файл ядра; нет его — пусто: без IPv6 в ядре нет и его файла."""
    try:
        return path.read_text(encoding="ascii")
    except OSError:
        return ""


def probe() -> list[str]:
    """Проба в этом контейнере."""
    return holes(_text(ROUTES), _text(INET6), dial)


def check_at_start() -> None:
    """Проба на старте worker — только в бою: вне его правил хоста нет. Без стены — строка ERROR и
    тревога, worker идёт дальше."""
    if config.app.env != "prod":
        return
    found = probe()
    if not found:
        log.info("воркер: стена хоста стоит")
        return
    log.error("воркер: правил хоста нет: %s", "; ".join(found))
    alerts.queue_alert("СБОЙ", "правил хоста для worker нет", found, TODO)


def main() -> int:
    """Команда живого шага: строка «стоит» и код 0 или строка на дыру и код 1."""
    found = probe()
    for hole in found:
        sys.stdout.write(f"{HOLE}{hole}\n")
    if not found:
        sys.stdout.write(f"{STANDS}адресов {len(targets(_text(ROUTES)))}\n")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
