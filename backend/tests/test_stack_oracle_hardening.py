"""Чистые части шагов защиты стека оракула без Docker (A83, A86, A87): права контейнера, итоги
соединений изнутри контейнеров, сети сервисов, поле `client` строк доступа api. Шаги Ч4.1б
(A532, A533) — на подставном Docker стенда: ответ по команде, незнакомая — KeyError (L84); у
каждой ветки — свой случай (L88). Модуль `scripts/stack_oracle_hardening.py` лежит вне пакета.
"""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import dbtools
import pytest

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
hard = importlib.import_module("stack_oracle_hardening")
compose_mod = importlib.import_module("stack_oracle_compose")
docker_mod = importlib.import_module("stack_oracle_docker")

GOOD = {"CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges:true"], "ReadonlyRootfs": True}
#: `HostConfig.Tmpfs` у db — путь и его опции (A87, первая строка).
DB_TMPFS = {"/var/run/postgresql": "", "/tmp": ""}


@pytest.mark.parametrize(
    ("name", "change", "problem"),
    [
        ("api", {}, ""),
        ("db", {"Tmpfs": DB_TMPFS}, ""),
        ("db", {"Tmpfs": DB_TMPFS, "ReadonlyRootfs": False}, "db: ReadonlyRootfs False"),
        ("db", {}, "db: Tmpfs []"),
        ("db", {"Tmpfs": {"/tmp": ""}}, "db: Tmpfs ['/tmp']"),
        (
            "db",
            {"Tmpfs": DB_TMPFS | {"/var/lib/postgresql/data": ""}},
            "db: Tmpfs ['/tmp', '/var/lib/postgresql/data', '/var/run/postgresql']",
        ),
        ("api", {"CapDrop": None}, "api: CapDrop None"),
        ("redis", {"CapDrop": ["NET_RAW"]}, "redis: CapDrop ['NET_RAW']"),
        ("web", {"SecurityOpt": None}, "web: SecurityOpt []"),
        ("migrate", {"SecurityOpt": ["label=disable"]}, "migrate: SecurityOpt ['label=disable']"),
        ("web", {"ReadonlyRootfs": False}, "web: ReadonlyRootfs False"),
        ("migrate", {"ReadonlyRootfs": None}, "migrate: ReadonlyRootfs None"),
    ],
)
def test_a87_container_privileges_are_judged_by_host_config(
    name: str, change: dict[str, object], problem: str
) -> None:
    """A87, первая строка: у каждого — `CapDrop` `["ALL"]` и `no-new-privileges:true`; корень
    только для чтения у db, redis, migrate, api и web — флаг `True`, без флага красное; у db в
    `HostConfig.Tmpfs` — ровно `/var/run/postgresql` и `/tmp` (слово владельца
    2026-11-23T14:12:15Z), лишний путь — база в памяти; иначе — красное с именем."""
    assert hard.SERVICES == ("db", "redis", "migrate", "api", "web")
    assert hard.TMPFS == {"db": ["/tmp", "/var/run/postgresql"]}
    found = hard.privilege_problems(name, GOOD | change)
    assert found == ([problem] if problem else [])


def test_a86_dial_lines_are_read_per_target() -> None:
    """A86: итог соединений — по целям: итог и секунды; строки другого вида пропускаются."""
    text = (
        "192.0.2.86:80 ENETUNREACH 0.001\n"
        "Traceback (most recent call last):\n"
        "db:5432 gaierror 0.020\n"
    )
    assert hard.dialed(text) == {
        "192.0.2.86:80": ("ENETUNREACH", 0.001),
        "db:5432": ("gaierror", 0.02),
    }


@pytest.mark.parametrize(
    ("found", "problem"),
    [
        ({"192.0.2.86:80": ("ENETUNREACH", 0.001)}, ""),
        (
            {"192.0.2.86:80": ("TimeoutError", 5.003)},
            "api → 192.0.2.86:80: TimeoutError за 5.003 с",
        ),
        ({"192.0.2.86:80": ("ENETUNREACH", 1.0)}, "api → 192.0.2.86:80: ENETUNREACH за 1.0 с"),
        ({"192.0.2.86:80": ("EHOSTUNREACH", 0.2)}, "api → 192.0.2.86:80: EHOSTUNREACH за 0.2 с"),
        ({}, "api → 192.0.2.86:80: итога нет"),
    ],
    ids=["сети нет", "тайм-аут", "секунда", "хост", "нет итога"],
)
def test_a86_outward_is_enetunreach_in_under_a_second(
    found: dict[str, tuple[str, float]], problem: str
) -> None:
    """A86: адрес из диапазона документации (RFC 5737) из сети данных — `ENETUNREACH` меньше чем за
    секунду; тайм-аут, другая ошибка и пропавший итог — красное с причиной."""
    assert hard.NOWHERE.split(":")[0] == "192.0.2.86"
    assert hard.outward_problems("api", found) == ([problem] if problem else [])


@pytest.mark.parametrize(
    ("db", "redis", "problems"),
    [
        ("gaierror", "gaierror", []),
        ("ECONNREFUSED", "TimeoutError", []),
        ("connected", "gaierror", ["web → db:5432: connected"]),
        (None, "connected", ["web → db:5432: итога нет", "web → redis:6379: connected"]),
    ],
    ids=["имени нет", "соединения нет", "база видна", "без итога"],
)
def test_a86_web_has_no_connection_to_db_and_redis(
    db: str | None, redis: str, problems: list[str]
) -> None:
    """A86: из web до db и redis по имени соединения нет — имя не распознаётся или соединение не
    устанавливается; установленное соединение или цель без итога — красное с её именем."""
    found = {"redis:6379": (redis, 0.01)} | ({"db:5432": (db, 0.01)} if db else {})
    assert hard.inside_problems(found) == problems


#: Сети сервисов стенда по `docker inspect` и флаг `internal` по `network inspect` (A86, Ч4.1б).
NETS = {
    "db": ["s_data"],
    "redis": ["s_data"],
    "migrate": ["s_data"],
    "api": ["s_data", "s_front"],
    "web": ["s_front", "s_edge"],
    "worker": ["s_data", "s_out"],
}
INTERNAL = {"s_data": True, "s_front": True, "s_edge": False, "s_out": False}


@pytest.mark.parametrize(
    ("change", "flags", "problems"),
    [
        ({}, {}, []),
        ({"redis": ["s_data", "s_edge"]}, {}, ["redis: обычная сеть s_edge"]),
        ({"api": ["s_data", "s_front", "s_out"]}, {}, ["api: обычная сеть s_out"]),
        ({"db": ["s_other"]}, {}, ["db: обычная сеть s_other"]),
        (
            {},
            {"s_data": False},
            [
                "api: обычная сеть s_data",
                "db: обычная сеть s_data",
                "migrate: обычная сеть s_data",
                "redis: обычная сеть s_data",
                "worker: обычных сетей 2, положена одна: s_data, s_out",
            ],
        ),
        ({"worker": ["s_data"]}, {}, ["worker: обычных сетей 0, положена одна"]),
        ({}, {"s_out": True}, ["worker: обычных сетей 0, положена одна"]),
        (
            {"web": ["s_front", "s_edge", "s_out"]},
            {},
            [
                "web: обычных сетей 2, положена одна: s_edge, s_out",
                "worker: общая сеть с web s_out",
            ],
        ),
        ({"worker": ["s_data", "s_edge"]}, {}, ["worker: общая сеть с web s_edge"]),
        ({"worker": ["s_data", "s_front", "s_out"]}, {}, ["worker: общая сеть с web s_front"]),
    ],
    ids=[
        "годно",
        "у redis обычная",
        "out у api",
        "о сети молчат",
        "data без internal",
        "worker без out",
        "out с internal",
        "web в out",
        "worker в edge",
        "worker в front",
    ],
)
def test_a86_ordinary_network_is_at_web_and_worker_one_each(
    change: dict[str, list[str]], flags: dict[str, bool], problems: list[str]
) -> None:
    """A86 с Ч4.1б: db, redis, migrate и api — только во внутренних сетях; обычная сеть — у web и
    у worker, по одной; worker не делит сетей с web; сеть, о которой докер не сказал, — обычная.
    Шаг судит и worker."""
    assert hard.network_problems(NETS | change, INTERNAL | flags) == problems
    assert (*hard.SERVICES, "worker") == hard.NETWORKED


def test_a83_client_field_is_read_per_request_id() -> None:
    """A83, первая строка: поле `client` строки доступа api — по номеру запроса; строки не JSON,
    не объект и без `client` пропускаются; у повтора номера — последняя строка."""
    lines = [
        json.dumps({"message": "запрос", "request_id": "a", "client": "198.51.100.83"}),
        "uvicorn: не JSON",
        json.dumps(["client"]),
        json.dumps({"message": "старт", "request_id": "b"}),
        json.dumps({"message": "запрос", "request_id": "c", "client": "172.16.0.3"}),
        json.dumps({"message": "запрос", "request_id": "c", "client": "172.16.0.4"}),
    ]
    assert hard.clients("\n".join(lines)) == {"a": "198.51.100.83", "c": "172.16.0.4"}
    assert hard.SENT == "198.51.100.83"


IMAGE = "o-backend:oracle"
#: Сети контейнеров стенда в `docker inspect`: у worker — `data` и `out` со шлюзом (A533).
GATEWAY = "172.31.0.1"
HELD: dict[str, dict[str, Any]] = {
    "worker": {"o_data": {"Gateway": "172.30.0.1"}, "o_out": {"Gateway": GATEWAY}},
    "db": {"o_data": {}},
    "redis": {"o_data": {}},
}
ROUTE_OK = "192.0.2.86:80 connected 0.000\n"
SEALED_OK = "192.0.2.86:80 ENETUNREACH 0.001\n"
#: Итоги клиента обхода в worker по адресам — отказы защиты текстом защиты адресов (A533).
GUARDED = {
    "http://db:5432/": "отказ защиты: имя db ведёт на внутренний адрес 172.30.0.2",
    "http://redis:6379/": "отказ защиты: имя redis ведёт на внутренний адрес 172.30.0.3",
    "http://169.254.169.254/": "отказ защиты: внутренний адрес 169.254.169.254 запрещён",
    f"http://{GATEWAY}/": f"отказ защиты: внутренний адрес {GATEWAY} запрещён",
}
GUARD_OK = f"из worker — отказ защиты до соединения: db, redis, 169.254.169.254, шлюз out {GATEWAY}"


class Stand(docker_mod.Docker):
    """Подставной Docker стенда шагов A532 и A533: ответ — по команде, незнакомая — KeyError (L84).
    `said` — вывод сценариев в контейнерах: `route` — маршрут из worker, `db` и `redis` — проба в
    их сетевом пространстве, `guard` — клиент обхода в worker."""

    def __init__(self, said: dict[str, str], held: dict[str, dict[str, Any]]) -> None:
        super().__init__()
        self.said, self.held = said, held
        self.seen: list[tuple[str, ...]] = []

    def result(
        self, *args: str, limit: str = "run", **kw: Any
    ) -> subprocess.CompletedProcess[bytes]:
        if args[0] == "compose":  # имя стека и файл — у `compose_base`, шагу они не важны
            args = ("compose", *args[args.index("--env-file") + 2 :])
        self.seen.append(args)
        return subprocess.CompletedProcess(["docker", *args], 0, self.answer(args).encode(), b"")

    def answer(self, args: tuple[str, ...]) -> str:
        match args:
            case ("compose", "ps", "--all", "--quiet", name):
                return f"{name}-id\n"
            case ("inspect", cid):
                nets = self.held[cid.removesuffix("-id")]
                return json.dumps([{"Id": cid, "NetworkSettings": {"Networks": nets}}])
            case ("compose", "exec", "-T", "worker", "python", "-c", hard.ROUTE, hard.NOWHERE):
                return self.said["route"]
            case ("run", "--rm", "--name", _, "--network", own, "--entrypoint", "python", *rest):
                if rest == [IMAGE, "-c", hard.DIAL, "1", hard.NOWHERE]:
                    return self.said[own.removeprefix("container:").removesuffix("-id")]
            case ("compose", "exec", "-T", "worker", "python", "-c", hard.GUARD, *urls):
                if urls == list(GUARDED):
                    return self.said["guard"]
        raise KeyError(args)


def stand(
    monkeypatch: pytest.MonkeyPatch, said: dict[str, str], held: dict[str, dict[str, Any]] = HELD
) -> SimpleNamespace:
    """Прогон на подставном стенде: окружение compose без секретов, имя стека — `o`."""
    monkeypatch.setattr(compose_mod, "stack_env", lambda run, wrong=None: {"STACK": "env"})
    return SimpleNamespace(
        name="o", copy=Path("/stack/copy"), image=IMAGE, docker=Stand(said, held)
    )


def verdict(step: Any, run: SimpleNamespace) -> str:
    """Итог шага строкой: зелёный — его итог, красный — «красное: причина»."""
    try:
        return str(step(run))
    except hard.StepError as red:
        return f"красное: {red}"


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({}, "worker → 192.0.2.86:80 по UDP: маршрут есть; db и redis наружу — ENETUNREACH"),
        (
            {"route": "192.0.2.86:80 ENETUNREACH 0.000\n"},
            "красное: worker → 192.0.2.86:80 по UDP: ENETUNREACH",
        ),
        (
            {"route": "Traceback (most recent call last):\n"},
            "красное: worker → 192.0.2.86:80 по UDP: итога нет",
        ),
        (
            {"db": "192.0.2.86:80 ENETUNREACH 1.002\n"},
            "красное: db → 192.0.2.86:80: ENETUNREACH за 1.002 с",
        ),
        (
            {"redis": "192.0.2.86:80 connected 0.010\n"},
            "красное: redis → 192.0.2.86:80: connected за 0.01 с",
        ),
    ],
    ids=["маршрут есть", "маршрута нет", "итога нет", "долго", "соединение"],
)
def test_a532_worker_has_a_route_out_and_db_and_redis_have_none(
    monkeypatch: pytest.MonkeyPatch, change: dict[str, str], said: str
) -> None:
    """A532: из worker UDP-соединение с адресом диапазона документации успешно — маршрут есть;
    из сетевого пространства db и redis — разовый контейнер образа backend с `--rm`, в учёте
    уборки, — `ENETUNREACH` меньше чем за секунду. Иное — красное с причиной; db и redis
    пробуются и после красного маршрута."""
    run = stand(monkeypatch, {"route": ROUTE_OK, "db": SEALED_OK, "redis": SEALED_OK} | change)
    assert verdict(hard.step_outward, run) == said
    assert run.docker.containers == ["o-a532-db", "o-a532-redis"]
    probes = [args[5] for args in run.docker.seen if args[0] == "run"]
    assert probes == ["container:db-id", "container:redis-id"]


def guard_text(change: dict[str, str | None]) -> str:
    """Вывод клиента обхода: строка «адрес, таб, итог» на адрес; `None` — строки нет."""
    found = GUARDED | change
    return "".join(f"{url}\t{said}\n" for url, said in found.items() if said is not None)


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({}, GUARD_OK),
        (
            {"http://db:5432/": "ошибка сети: ConnectError"},
            "красное: http://db:5432/: ошибка сети: ConnectError",
        ),
        (
            {"http://169.254.169.254/": "ответ: 200"},
            "красное: http://169.254.169.254/: ответ: 200",
        ),
        ({"http://redis:6379/": None}, "красное: http://redis:6379/: итога нет"),
        (
            {"http://db:5432/": "отказ защиты: имя db ведёт на внутренний адрес 172.30.0.2\tещё"},
            "красное: http://db:5432/: итога нет",
        ),
        (
            {"http://db:5432/": "отказ защиты: служебное имя db запрещено"},
            "красное: http://db:5432/: отказ не того вида — служебное имя db запрещено",
        ),
        (
            {f"http://{GATEWAY}/": "отказ защиты: внутренний адрес 10.0.0.9 запрещён"},
            f"красное: http://{GATEWAY}/: отказ не того вида — внутренний адрес 10.0.0.9 запрещён",
        ),
    ],
    ids=[
        "отказ защиты",
        "ошибка сети",
        "ответ",
        "итога нет",
        "строка не того вида",
        "имя",
        "адрес",
    ],
)
def test_a533_guard_refuses_every_inner_address_from_worker(
    monkeypatch: pytest.MonkeyPatch, change: dict[str, str | None], said: str
) -> None:
    """A533: из контейнера worker клиент обхода к db, redis, адресу метаданных и шлюзу `out` (из
    состояния контейнера worker) — у каждого отказ защиты текстом защиты адресов: у имён — «ведёт
    на внутренний адрес» с любым адресом, у адресов — «внутренний адрес … запрещён» ровно с ним.
    Ответ, ошибка сети, отказ не того вида, строка не того вида или её нет — красное; посторонние
    строки вывода пропускаются."""
    run = stand(monkeypatch, {"guard": "Traceback (most recent call last):\n" + guard_text(change)})
    assert verdict(hard.step_guard, run) == said


@pytest.mark.parametrize(
    "worker",
    [{"o_data": {"Gateway": "172.30.0.1"}}, {"o_data": {}, "o_out": {"Gateway": ""}}],
    ids=["сети out нет", "шлюза нет"],
)
def test_a533_without_the_out_gateway_is_red_before_any_request(
    monkeypatch: pytest.MonkeyPatch, worker: dict[str, Any]
) -> None:
    """A533: у worker нет сети `out` или у неё нет шлюза — красное с именем сети, клиент обхода не
    запускается."""
    run = stand(monkeypatch, {}, HELD | {"worker": worker})
    assert verdict(hard.step_guard, run) == "красное: у worker нет шлюза сети o_out"
    assert [args for args in run.docker.seen if "exec" in args] == []
