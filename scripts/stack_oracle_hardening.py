"""Шаги оракула стека Ч1.5б — защита стека на поднятом compose: права контейнеров (A87), выход
наружу и сети (A86), адрес клиента api через web и напрямую (A83, первая строка); с Ч4.1б — выход
наружу у worker и его отсутствие у db и redis (A532), защита адресов в контейнере worker (A533).

Импорт в одну сторону: `stack_oracle.py` ставит эти шаги на живом стеке до шага A67.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from stack_oracle_compose import StepError, compose, inspect
from stack_oracle_web import fetch, web_url

if TYPE_CHECKING:
    from stack_oracle import Run

#: Сервисы стека: у каждого корень только для чтения (A87); у db запись — только в tmpfs (слово
#: владельца 2026-11-23T14:12:15Z).
SERVICES = ("db", "redis", "migrate", "api", "web")
#: Сервисы пробы сетей (A86): и worker — у него свой допуск обычной сети (Ч4.1б).
NETWORKED = (*SERVICES, "worker")
#: Обычная сеть — только у этих сервисов, по одной у каждого (A86, Ч4.1б): у web — для
#: опубликованного порта, у worker — для обхода.
ORDINARY = ("web", "worker")
TMPFS = {"db": ["/tmp", "/var/run/postgresql"]}  # noqa: S108 -- tmpfs контейнера, не файл машины
NO_NEW_PRIVILEGES = "no-new-privileges:true"
#: Адреса из диапазона документации (RFC 5737): не ведут ни в одну настоящую сеть.
NOWHERE, SENT = "192.0.2.86:80", "198.51.100.83"
#: Из web — по имени до базы и очереди (A86).
INSIDE = ("db:5432", "redis:6379")
#: Наружу из сетевого пространства db и redis — пробой образа backend, как у web (A532).
SEALED = ("db", "redis")
#: Адрес метаданных облака — внутренний: защита адресов отказывает ему до соединения (A533).
METADATA = "169.254.169.254"
#: Начало итога клиента обхода, когда защита адресов отказала (A533).
REFUSED = "отказ защиты: "
#: Номера запросов шага A83: по ним — свои строки доступа api.
VIA_WEB, DIRECT = "oracle-request-a83-web", "oracle-request-a83-direct"
#: Соединения изнутри контейнера: на каждую цель — цель, итог (`connected`, имя errno или
#: исключения) и секунды.
DIAL = """
import errno, socket, sys, time
for target in sys.argv[2:]:
    host, port = target.rsplit(":", 1)
    started = time.monotonic()
    try:
        socket.create_connection((host, int(port)), timeout=float(sys.argv[1])).close()
        found = "connected"
    except OSError as error:
        found = errno.errorcode.get(error.errno or 0, type(error).__name__)
    print(target, found, f"{time.monotonic() - started:.3f}")
"""
#: Маршрут наружу изнутри контейнера: UDP-соединение пакета не шлёт и судит только маршрут ядра —
#: нет маршрута, `ENETUNREACH` сразу; вывод — как у `DIAL` (A532).
ROUTE = """
import errno, socket, sys, time
for target in sys.argv[1:]:
    host, port = target.rsplit(":", 1)
    started = time.monotonic()
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect((host, int(port)))
        found = "connected"
    except OSError as error:
        found = errno.errorcode.get(error.errno or 0, type(error).__name__)
    finally:
        probe.close()
    print(target, found, f"{time.monotonic() - started:.3f}")
"""
#: Клиент обхода с защитой адресов изнутри контейнера: на каждый адрес — строка «адрес, таб,
#: итог»: «отказ защиты: текст», «ошибка сети: имя исключения» или «ответ: код» (A533).
GUARD = """
import asyncio, sys
from ai_geo_audit.net.addresses import UnsafeUrlError
from ai_geo_audit.net.transport import guarded_client

async def main():
    async with guarded_client() as client:
        for url in sys.argv[1:]:
            try:
                found = f"ответ: {(await client.get(url)).status_code}"
            except UnsafeUrlError as error:
                found = f"отказ защиты: {error}"
            except Exception as error:
                found = f"ошибка сети: {type(error).__name__}"
            print(url, found, sep="\\t", flush=True)

asyncio.run(main())
"""
#: Запрос к api напрямую с присланным адресом клиента: код ответа и свой адрес в сети.
ASK = """
import http.client, sys
connection = http.client.HTTPConnection(sys.argv[1], int(sys.argv[2]), timeout=10)
headers = {"X-Forwarded-For": sys.argv[3], "X-Request-ID": sys.argv[4]}
connection.request("GET", "/api/health", headers=headers)
own = connection.sock.getsockname()[0]
print(connection.getresponse().status, own)
"""


def privilege_problems(name: str, host: dict[str, Any]) -> list[str]:
    """A87: `CapDrop` — ровно `["ALL"]`, в `SecurityOpt` — `no-new-privileges:true`, корень —
    только для чтения; у сервиса из `TMPFS` — ровно его пути в `Tmpfs`."""
    problems = [f"{name}: CapDrop {host.get('CapDrop')}"] * (host.get("CapDrop") != ["ALL"])
    options = host.get("SecurityOpt") or []
    problems += [f"{name}: SecurityOpt {options}"] * (NO_NEW_PRIVILEGES not in options)
    root, tmpfs = host.get("ReadonlyRootfs"), sorted(host.get("Tmpfs") or {})
    problems += [f"{name}: ReadonlyRootfs {root}"] * (root is not True)
    return problems + [f"{name}: Tmpfs {tmpfs}"] * (name in TMPFS and tmpfs != TMPFS[name])


def dialed(text: str) -> dict[str, tuple[str, float]]:
    """Итоги `DIAL` по целям; строки другого вида пропускаются."""
    rows = (line.split() for line in text.splitlines())
    return {row[0]: (row[1], float(row[2])) for row in rows if len(row) == 3}


def outward_problems(where: str, found: dict[str, tuple[str, float]]) -> list[str]:
    """A86: из сети данных наружу — `ENETUNREACH` меньше чем за секунду, а не тайм-аут."""
    got = found.get(NOWHERE)
    if got and got[0] == "ENETUNREACH" and got[1] < 1:
        return []
    return [f"{where} → {NOWHERE}: {' за '.join(map(str, got)) + ' с' if got else 'итога нет'}"]


def inside_problems(found: dict[str, tuple[str, float]]) -> list[str]:
    """A86: из web соединения с db и redis нет — имя не распознаётся или соединение не
    устанавливается; цели без итога — красное: судить не по чему."""
    got = {target: found.get(target, ("итога нет", 0.0))[0] for target in INSIDE}
    return [
        f"web → {target}: {kind}"
        for target, kind in got.items()
        if kind in ("connected", "итога нет")
    ]


def network_problems(nets: dict[str, list[str]], internal: dict[str, bool]) -> list[str]:
    """A86 (с Ч4.1б): обычная сеть — у web и worker, по одной; у прочих сети только внутренние;
    worker не делит сетей с web. Сеть, о которой докер не сказал, — обычная."""
    problems: list[str] = []
    for name, found in sorted(nets.items()):
        ordinary = [net for net in found if not internal.get(net, False)]
        if name not in ORDINARY:
            problems += [f"{name}: обычная сеть {net}" for net in ordinary]
        elif len(ordinary) != 1:
            listed = f": {', '.join(ordinary)}" if ordinary else ""
            problems.append(f"{name}: обычных сетей {len(ordinary)}, положена одна{listed}")
    shared = sorted(set(nets.get("web", ())) & set(nets.get("worker", ())))
    return problems + [f"worker: общая сеть с web {net}" for net in shared]


def clients(log: str) -> dict[str, str]:
    """A83: поле `client` строк доступа api (Ч1.3, A47) по номеру запроса."""
    found = {}
    for line in log.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict) and "client" in record:
            found[str(record.get("request_id"))] = str(record["client"])
    return found


def step_privileges(run: Run) -> str:
    """A87, первая строка: у db, redis, migrate, api, web — `CapDrop` `["ALL"]` и
    `no-new-privileges:true`; корень только для чтения у всех, у db — с `tmpfs`."""
    problems = [
        p for name in SERVICES for p in privilege_problems(name, inspect(run, name)["HostConfig"])
    ]
    if problems:
        raise StepError("; ".join(problems))
    return f"{', '.join(SERVICES)}: CapDrop [ALL], {NO_NEW_PRIVILEGES}; корень — только чтение"


def step_networks(run: Run) -> str:
    """A86: из api и разового migrate наружу — `ENETUNREACH` меньше чем за секунду; из web до db и
    redis по имени соединения нет; обычная сеть — у web и worker, по одной (Ч4.1б)."""
    outward = {
        "api": compose(
            run, "exec", "-T", "api", "python", "-c", DIAL, "5", NOWHERE, limit="docker"
        ),
        "migrate": compose(
            run,
            "run",
            "--rm",
            "-T",
            "--no-deps",
            "--entrypoint",
            "python",
            "migrate",
            "-c",
            DIAL,
            "5",
            NOWHERE,
        ),
    }
    problems = [p for where, text in outward.items() for p in outward_problems(where, dialed(text))]
    web = inspect(run, "web")["Id"]
    probe = f"{run.name}-a86"
    run.docker.containers.append(probe)
    flags = ["--rm", "--name", probe, "--network", f"container:{web}", "--entrypoint", "python"]
    inside = dialed(run.docker("run", *flags, run.image, "-c", DIAL, "2", *INSIDE))
    problems += inside_problems(inside)
    nets = {name: list(inspect(run, name)["NetworkSettings"]["Networks"]) for name in NETWORKED}
    names = sorted({net for found in nets.values() for net in found})
    shown = run.docker(
        "network", "inspect", "--format", "{{.Name}} {{.Internal}}", *names, limit="docker"
    )
    internal = {
        row[0]: row[1] == "true" for row in map(str.split, shown.splitlines()) if len(row) == 2
    }
    problems += network_problems(nets, internal)
    if problems:
        raise StepError("; ".join(problems))
    kinds = ", ".join(f"{target} — {inside[target][0]}" for target in INSIDE)
    return f"api и migrate наружу — ENETUNREACH; из web: {kinds}; обычная сеть — у web и worker"


def route_problems(found: dict[str, tuple[str, float]]) -> list[str]:
    """A532 (1): у worker маршрут наружу есть — UDP-соединение с адресом из диапазона
    документации успешно; иной итог или его нет — красное."""
    got = found.get(NOWHERE)
    if got and got[0] == "connected":
        return []
    return [f"worker → {NOWHERE} по UDP: {got[0] if got else 'итога нет'}"]


def sealed_dial(run: Run, name: str) -> dict[str, tuple[str, float]]:
    """Соединение наружу из сетевого пространства сервиса — разовым контейнером образа backend с
    пределом в секунду, тем же приёмом, что у web (A86); контейнер — в учёте уборки."""
    probe = f"{run.name}-a532-{name}"
    run.docker.containers.append(probe)
    own = f"container:{inspect(run, name)['Id']}"
    flags = ["--rm", "--name", probe, "--network", own, "--entrypoint", "python"]
    return dialed(run.docker("run", *flags, run.image, "-c", DIAL, "1", NOWHERE))


def step_outward(run: Run) -> str:
    """A532: у worker маршрут наружу есть; из сетевого пространства db и redis наружу —
    `ENETUNREACH` меньше чем за секунду; api и migrate судит шаг A86."""
    shown = compose(run, "exec", "-T", "worker", "python", "-c", ROUTE, NOWHERE, limit="docker")
    problems = route_problems(dialed(shown))
    for name in SEALED:
        problems += outward_problems(name, sealed_dial(run, name))
    if problems:
        raise StepError("; ".join(problems))
    return f"worker → {NOWHERE} по UDP: маршрут есть; db и redis наружу — ENETUNREACH"


def guard_targets(gateway: str) -> dict[str, str]:
    """A533: адрес запроса и вид текста отказа защиты: у имён db и redis — «ведёт на внутренний
    адрес» (адрес не сверяется), у адреса метаданных и шлюза `out` — «внутренний адрес …
    запрещён»."""
    return {
        "http://db:5432/": r"имя db ведёт на внутренний адрес \S+",
        "http://redis:6379/": r"имя redis ведёт на внутренний адрес \S+",
        f"http://{METADATA}/": re.escape(f"внутренний адрес {METADATA} запрещён"),
        f"http://{gateway}/": re.escape(f"внутренний адрес {gateway} запрещён"),
    }


def guard_problems(text: str, gateway: str) -> list[str]:
    """A533: у каждого адреса — отказ защиты до соединения текстом защиты; ответ, ошибка сети,
    отказ не того вида или пропавший итог — красное. Строки не того вида пропускаются."""
    rows = (line.split("\t") for line in text.splitlines())
    said = {row[0]: row[1] for row in rows if len(row) == 2}
    problems: list[str] = []
    for url, wanted in guard_targets(gateway).items():
        found = said.get(url, "итога нет")
        reason = found.removeprefix(REFUSED)
        if reason == found:
            problems.append(f"{url}: {found}")
        elif not re.fullmatch(wanted, reason):
            problems.append(f"{url}: отказ не того вида — {reason}")
    return problems


def out_gateway(run: Run) -> str:
    """Шлюз сети `out` стека — из состояния контейнера worker; сети или шлюза нет — красное."""
    net = f"{run.name}_out"
    found = inspect(run, "worker")["NetworkSettings"]["Networks"].get(net) or {}
    gateway = str(found.get("Gateway") or "")
    if not gateway:
        raise StepError(f"у worker нет шлюза сети {net}")
    return gateway


def step_guard(run: Run) -> str:
    """A533: из контейнера worker клиент обхода с защитой адресов к db, redis, адресу метаданных и
    шлюзу `out` — у каждого отказ защиты до соединения, а не ошибка сети и не ответ."""
    gateway = out_gateway(run)
    urls = list(guard_targets(gateway))
    shown = compose(run, "exec", "-T", "worker", "python", "-c", GUARD, *urls, limit="docker")
    problems = guard_problems(shown, gateway)
    if problems:
        raise StepError("; ".join(problems))
    return f"из worker — отказ защиты до соединения: db, redis, {METADATA}, шлюз out {gateway}"


def front_net(run: Run) -> str:
    """Сеть front стека — общая у web и api."""
    web, api = (inspect(run, name)["NetworkSettings"]["Networks"] for name in ("web", "api"))
    shared = [str(name) for name in web if name in api]
    if len(shared) != 1:
        raise StepError(f"общих сетей у web и api {len(shared)}, а не одна front: {shared}")
    return shared[0]


def step_client_address(run: Run) -> str:
    """A83, первая строка: `X-Forwarded-For` с адресом из диапазона документации через web — в
    строке доступа api присланный адрес; тот же запрос напрямую из разового контейнера в сети
    front — адрес контейнера, а не присланный."""
    head = {"X-Forwarded-For": SENT, "X-Request-ID": VIA_WEB}
    code = fetch(web_url(run, "/api/health"), head)[0]
    env = dict(e.split("=", 1) for e in inspect(run, "api")["Config"]["Env"])
    probe = f"{run.name}-a83"
    run.docker.containers.append(probe)
    flags = ["--rm", "--name", probe, "--network", front_net(run), "--entrypoint", "python"]
    port = env.get("API_PORT", "8107")
    answer = run.docker("run", *flags, run.image, "-c", ASK, "api", port, SENT, DIRECT).split()
    found = clients(compose(run, "logs", "--no-color", "--no-log-prefix", "api", limit="docker"))
    own = answer[1] if len(answer) == 2 else "?"
    problems = [f"через web — {code}, напрямую — {' '.join(answer)}"] * (
        code != 200 or answer[:1] != ["200"]
    )
    problems += [f"через web client — {found.get(VIA_WEB)}, а не {SENT}"] * (
        found.get(VIA_WEB) != SENT
    )
    problems += [f"напрямую client — {found.get(DIRECT)}, а не {own}"] * (
        found.get(DIRECT) != own or own == SENT
    )
    if problems:
        raise StepError("; ".join(problems))
    return f"через web client — {SENT}; напрямую из front — {own}, присланный не принят"


#: Шаги защиты стека — на живом стеке, до шага A67.
HARDENING_STEPS: list[tuple[str, str, Callable[[Run], str], bool]] = [
    ("A87", "права и корень контейнеров", step_privileges, False),
    ("A86", "выход наружу и сети", step_networks, False),
    ("A532", "выход наружу у worker, у db и redis его нет", step_outward, False),
    ("A533", "защита адресов в контейнере worker", step_guard, False),
    ("A83", "адрес клиента api через web и напрямую", step_client_address, False),
]
