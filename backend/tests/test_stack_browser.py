"""Правила стека службы браузера (A1430) над выводом
`docker compose config --no-interpolate --format json`: `browser-isolation`, `render-volumes`,
`browser-limits` и прежние `restart` и `segments`.

Конфиги — верный стек `test_stack_rules.valid()`: в нём годная служба `browser` Ч4.7а без сети,
прав, секретов стека и базы, с томом сокета у неё и у worker (у worker — только для чтения) и
томом `render-state` только у worker; служба, её тома и опции — оттуда же. Каждая порча — ровно её
находки: код, сервис и переменная; без правила порча проходит, и тест красный. Значений в находках
нет нигде.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from browser_sample import (
    APPARMOR,
    JSON_LOG,
    NNP,
    SECCOMP,
    SECURITY,
    SOCKET,
    STATE,
    mount,
)
from deploy_fakes import compose_file
from test_dockerfiles import BACKEND_IMAGE, final_stage, last_user, spoiled
from test_stack_prod import prod
from test_stack_rules import (
    Found,
    drop,
    env,
    put,
    svc,
    valid,
)

from ai_geo_audit.ops import stack_browser as sb
from ai_geo_audit.ops import stack_rules as sr

#: Правила браузера — сразу после `db-connections`, по порядку.
BROWSER_RULES = ("browser-isolation", "render-volumes", "browser-limits")
JOURNALD = {"driver": "journald", "options": {"tag": "ai-geo-audit-browser"}}
MASTER_KEY = {"source": "master_key", "target": "/run/secrets/master_key"}
#: UID worker — `USER` образа backend: у службы свой UID из её образа, `user:` в compose нет.
WORKER_UID = "10001"
#: Устройство хоста, сокет Docker и путь хоста — в длинной записи, как в выводе compose.
DEVICE = {"source": "/dev/fuse", "target": "/dev/fuse", "permissions": "rwm"}
DOCKER_SOCK = {
    "type": "bind",
    "source": "/var/run/docker.sock",
    "target": "/var/run/docker.sock",
    "bind": {"create_host_path": True},
}
FOREIGN_VOLUME = {"type": "volume", "source": "db-data", "target": "/data"}
#: Свой tmpfs в списке томов — годен: том сокета и tmpfs — всё, что службе можно.
OWN_TMPFS = {"type": "tmpfs", "target": "/var/cache/render", "tmpfs": {"size": 1048576}}


def sound() -> dict[str, Any]:
    """Верный основной стек `valid()` — с годной службой `browser`, её томами и томами worker."""
    return valid()


def sound_prod() -> dict[str, Any]:
    """Верный слитый вывод с боевым наложением `prod()`: у `browser` — образ из файла сервера без
    сборки и скачивания, лимиты и journald со своей меткой; здесь они названы явно, не полагаясь
    на `LIMITS` и `SERVER_IMAGES` теста боевых правил."""
    config = prod()
    service = config["services"]["browser"]
    service.pop("build", None)
    service |= {
        "image": "${BROWSER_IMAGE:?образ из файла сервера}",
        "pull_policy": "never",
        "mem_limit": "1g",
        "cpus": 1,
        "logging": {**JOURNALD, "options": dict(JOURNALD["options"])},
    }
    return config


def found(config: dict[str, Any], *, prod_set: bool = False) -> Found:
    return {(v.code, v.service, v.variable) for v in sr.check(config, prod=prod_set)}


def one(code: str, service: str | None = "browser", variable: str | None = None) -> Found:
    return {(code, service, variable)}


def isolation(variable: str | None = None) -> Found:
    return one("browser-isolation", variable=variable)


def options(*given: str) -> Callable[[dict[str, Any]], None]:
    """`security_opt` службы — ровно эти опции."""
    return put(svc("browser"), "security_opt", list(given))


def mounted(service: str, entry: object) -> Callable[[dict[str, Any]], None]:
    """Ещё один том у сервиса; у кого томов нет — список заводится."""

    def spoil(config: dict[str, Any]) -> None:
        config["services"][service].setdefault("volumes", []).append(entry)

    return spoil


def volume(name: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    return lambda config: config["volumes"][name]


def in_data(config: dict[str, Any]) -> None:
    """Служба в сети `data`: compose не даёт `network_mode` вместе с `networks`."""
    service = config["services"]["browser"]
    del service["network_mode"]
    service["networks"] = {"data": None}


# A1430: порча файла compose и ровно её находки — код, сервис, переменная.
A1430 = [
    ("сеть-data", in_data, isolation()),
    (
        "network-mode-не-none",
        put(svc("browser"), "network_mode", "bridge"),
        isolation() | one("segments"),
    ),
    (
        "секрет-master-key",
        put(svc("browser"), "secrets", [MASTER_KEY]),
        isolation() | one("master-key"),
    ),
    (
        "переменная-DATABASE_URL",
        put(env("browser"), "DATABASE_URL", "${API_DATABASE_URL:?адрес базы}"),
        isolation("DATABASE_URL") | one("foreign-secret", variable="DATABASE_URL"),
    ),
    ("ipc-host", put(svc("browser"), "ipc", "host"), isolation()),
    ("без-shm-size", drop(svc("browser"), "shm_size"), one("browser-limits")),
    ("без-restart", drop(svc("browser"), "restart"), one("restart")),
    ("restart-unless-stopped", put(svc("browser"), "restart", "unless-stopped"), one("restart")),
    ("сокет-у-api", mounted("api", mount(SOCKET, read_only=True)), one("render-volumes", "api")),
    ("render-state-у-api", mounted("api", mount(STATE)), one("render-volumes", "api")),
    ("render-state-у-browser", mounted("browser", mount(STATE)), one("render-volumes")),
    ("cap-add-SYS_ADMIN", put(svc("browser"), "cap_add", ["SYS_ADMIN"]), isolation()),
    ("seccomp-unconfined", options(NNP, "seccomp=unconfined", *APPARMOR), isolation()),
    ("apparmor-unconfined", options(NNP, SECCOMP, "apparmor=unconfined"), isolation()),
    ("без-seccomp", options(NNP, *APPARMOR), isolation()),
    (
        "seccomp-чужой-путь",
        options(NNP, "seccomp=/srv/other/seccomp.json", *APPARMOR),
        isolation(),
    ),
]


@pytest.mark.parametrize(
    ("spoil", "expected"), [case[1:] for case in A1430], ids=[case[0] for case in A1430]
)
def test_a1430_each_spoiled_browser_service_is_a_finding(spoil: Callable, expected: Found) -> None:
    """A1430: у `browser` сеть `data`, `network_mode` не `none`, `secrets: [master_key]`,
    переменная `DATABASE_URL`, `ipc: host`, нет `shm_size`, нет строки `restart:`,
    `restart: unless-stopped`, том сокета у `api`, том `render-state` у `api` и у `browser`,
    `cap_add: [SYS_ADMIN]`, в `security_opt` — `seccomp=unconfined`, `apparmor=unconfined`, нет
    `seccomp=` или `seccomp=` с чужим путём: на каждую порчу — находка с именем правила, у
    переменной — с её именем; прежние правила, которые порча задевает, называют её тоже."""
    config = sound()
    spoil(config)
    assert found(config) == expected


def test_a1430_a_sound_browser_service_has_no_findings() -> None:
    """A1430, годный файл: у `browser` `network_mode: none` без сетей, `restart: "no"`,
    `security_opt` — `no-new-privileges:true` и `seccomp=` собранного профиля (и `apparmor=`
    профиля службы, если он нужен): находок нет ни у одного правила — ни `restart`, ни
    `segments`: сети `default` у `browser` нет."""
    config = sound()
    service = config["services"]["browser"]
    assert (service["network_mode"], "networks" in service) == ("none", False)
    assert (service["restart"], service["security_opt"]) == ("no", SECURITY)
    assert sr.check(config) == []


def test_browser_rules_follow_db_connections_in_order() -> None:
    """Три правила браузера — перечнем модуля `stack_browser`, в основном наборе — сразу после
    `db-connections` и последними; боевой набор — основной и правила наложения за ним."""
    assert tuple(code for code, _ in sb.CHECKS) == BROWSER_RULES
    assert sr.RULES[sr.RULES.index("db-connections") :] == ("db-connections", *BROWSER_RULES)
    assert sr.PROD_RULES[: len(sr.RULES)] == sr.RULES


# Условия службы сверх порч A1430 и ровно их находки; том верхнего уровня — находка стека.
FURTHER = [
    ("без-network-mode", drop(svc("browser"), "network_mode"), isolation() | one("segments")),
    ("privileged", put(svc("browser"), "privileged", True), isolation()),
    (
        "переменная-REDIS_URL",
        put(env("browser"), "REDIS_URL", "${WORKER_REDIS_URL:?адрес очереди}"),
        isolation("REDIS_URL") | one("foreign-secret", variable="REDIS_URL"),
    ),
    (
        "переменная-JWT_SECRET",
        put(env("browser"), "JWT_SECRET", "${JWT_SECRET:?секрет подписи}"),
        isolation("JWT_SECRET") | one("foreign-secret", variable="JWT_SECRET"),
    ),
    ("лишняя-опция", options(*SECURITY, "label=disable"), isolation()),
    ("без-pids-limit", drop(svc("browser"), "pids_limit"), one("browser-limits")),
    ("pids-limit-без-предела", put(svc("browser"), "pids_limit", -1), one("browser-limits")),
    ("shm-size-0", put(svc("browser"), "shm_size", "0"), one("browser-limits")),
    ("без-журнала", drop(svc("browser"), "logging"), one("browser-limits")),
    (
        "журнал-без-предела",
        put(svc("browser"), "logging", {"driver": "json-file"}),
        one("browser-limits"),
    ),
    (
        "сокет-у-worker-на-запись",
        put(svc("worker"), "volumes", [mount(SOCKET), mount(STATE)]),
        one("render-volumes", "worker"),
    ),
    (
        "сокет-у-web-строкой",
        mounted("web", "render-socket:/run/render:ro"),
        one("render-volumes", "web"),
    ),
    ("сокет-не-tmpfs", put(volume(SOCKET), "driver_opts", {}), one("render-volumes", None)),
    (
        "tmpfs-без-размера",
        put(volume(SOCKET), "driver_opts", {"type": "tmpfs", "device": "tmpfs"}),
        one("render-volumes", None),
    ),
    # Форма службы закрыта: сеть — только `none`, пространств хоста, устройств, чужих томов и
    # `user:` нет. Прочие `network_mode` для прежних правил — сеть compose, как без поля.
    (
        "network-mode-host",
        put(svc("browser"), "network_mode", "host"),
        isolation() | one("ports") | one("segments"),
    ),
    (
        "сеть-worker",
        put(svc("browser"), "network_mode", "service:worker"),
        isolation() | one("segments"),
    ),
    (
        "сеть-контейнера",
        put(svc("browser"), "network_mode", "container:0123456789ab"),
        isolation() | one("segments"),
    ),
    ("pid-host", put(svc("browser"), "pid", "host"), isolation()),
    ("userns-host", put(svc("browser"), "userns_mode", "host"), isolation()),
    ("uts-host", put(svc("browser"), "uts", "host"), isolation()),
    ("устройство", put(svc("browser"), "devices", [DEVICE]), isolation()),
    ("сокет-docker", mounted("browser", DOCKER_SOCK), isolation()),
    ("путь-хоста-строкой", mounted("browser", "/mnt/host:/data"), isolation()),
    ("чужой-том", mounted("browser", FOREIGN_VOLUME), isolation()),
    ("volumes-from", put(svc("browser"), "volumes_from", ["worker"]), isolation()),
    ("user-root", put(svc("browser"), "user", "root"), isolation()),
    ("user-0", put(svc("browser"), "user", "0:0"), isolation()),
    ("user-worker", put(svc("browser"), "user", WORKER_UID), isolation()),
    # Ключи вне перечня годного: правило судит закрытым перечнем, а не списком запретного.
    ("cgroup-host", put(svc("browser"), "cgroup", "host"), isolation()),
    (
        "sysctls",
        put(svc("browser"), "sysctls", {"kernel.unprivileged_userns_clone": "1"}),
        isolation(),
    ),
]


@pytest.mark.parametrize(
    ("spoil", "expected"), [case[1:] for case in FURTHER], ids=[case[0] for case in FURTHER]
)
def test_each_further_browser_condition_is_a_finding(spoil: Callable, expected: Found) -> None:
    """Сверх порч A1430: нет `network_mode` (сеть `default`), `privileged`, переменные Redis и
    секрета подписи, опция сверх списка; нет `pids_limit` или он без предела, `shm_size` 0, нет
    журнала или он без предела размера; том сокета у worker на запись или у web короткой записью;
    том сокета не tmpfs или tmpfs без размера — находка стека, без сервиса. Форма службы закрыта:
    `network_mode` — `host`, сеть worker или чужого контейнера; `pid`, `userns_mode` или `uts` —
    хоста; устройство; сокет Docker, путь хоста, чужой том или `volumes_from`; `user:` — root, 0
    или UID worker; ключ вне перечня годного — `cgroup: host`, `sysctls` — находка
    `browser-isolation`: правило сравнивает с `none` и с перечнем годного, а не ищет
    запретное."""
    config = sound()
    spoil(config)
    assert found(config) == expected


CALM = [
    ("опции-в-другом-порядке", options(*reversed(SECURITY))),
    (
        "тома-worker-строками",
        put(svc("worker"), "volumes", ["render-socket:/run/render:ro", "render-state:/state"]),
    ),
    ("тома-browser-строкой", put(svc("browser"), "volumes", ["render-socket:/run/render"])),
    ("shm-size-числом", put(svc("browser"), "shm_size", 536870912)),
    ("свой-tmpfs-в-томах", mounted("browser", OWN_TMPFS)),
]


@pytest.mark.parametrize("change", [case[1] for case in CALM], ids=[case[0] for case in CALM])
def test_other_forms_of_a_sound_browser_are_not_findings(change: Callable) -> None:
    """Другая форма записи годной службы — не находка: опции `security_opt` в другом порядке,
    тома короткой записью `источник:путь[:ro]`, `shm_size` числом байт, свой tmpfs в списке
    томов."""
    config = sound()
    change(config)
    assert found(config) == set()


def test_apparmor_is_only_the_profile_of_the_service() -> None:
    """`apparmor=` у `browser` — только имя профиля службы и только если он нужен: профиль нужен —
    без него находка; чужое имя — находка всегда."""
    config = sound()
    if sb.APPARMOR_PROFILE is not None:
        options(NNP, SECCOMP)(config)
        assert found(config) == isolation()
    options(NNP, SECCOMP, "apparmor=docker-default")(config)
    assert found(config) == isolation()


def test_under_prod_the_browser_journal_is_judged_by_journald() -> None:
    """Под `--prod` журнал `browser` — journald наложения с меткой `ai-geo-audit-browser`: предел
    журнала `browser-limits` не требует, метку судит `journald`. Журнал json-file с пределом —
    только `journald`; журнала нет — находки обоих правил."""
    config = sound_prod()
    assert found(config, prod_set=True) == set()
    put(svc("browser"), "logging", JSON_LOG)(config)
    assert found(config, prod_set=True) == one("journald")
    drop(svc("browser"), "logging")(config)
    assert found(config, prod_set=True) == one("journald") | one("browser-limits")


def test_segments_sees_no_default_network_under_network_mode_none() -> None:
    """`segments` понимает `network_mode: none` у любого сервиса: сети `default` у него нет — ни
    `segments`, ни `internal`; без `network_mode` и сетей — сеть `default`, находка `segments`."""
    config = sound()
    redis = config["services"]["redis"]
    del redis["networks"]
    redis["network_mode"] = "none"
    assert found(config) == set()
    del redis["network_mode"]
    assert found(config) == one("segments", "redis")


def volume_parts(entry: str | dict[str, Any]) -> tuple[str, str, bool]:
    """Том или файл машины, место в контейнере и «только для чтения» — у короткой записи compose
    и у длинной."""
    if isinstance(entry, str):
        name, target, *mode = entry.split(":")
        return name, target, mode == ["ro"]
    return entry["source"], entry["target"], bool(entry.get("read_only"))


def unowned_volumes(config: dict[str, Any], image: Path = BACKEND_IMAGE) -> list[str]:
    """Тома, куда worker пишет, без своей папки в образе backend. Пустой том Docker берёт владельца
    и права папки образа на месте монтирования, нет папки — том от root, и worker в него не пишет.
    Папку заводит `install -d` итоговой стадии с UID и GID из её `USER`, режим 0700; том tmpfs
    задаёт владельца опциями, том только для чтения worker не пишет."""
    _, user = last_user(image)
    want = f"install -d -o {user} -g {user} -m 0700 "
    runs = " && ".join(args for _, word, args in final_stage(image) if word == "RUN")
    made = {
        path for part in runs.split(" && ") if part.startswith(want) for path in part.split()[7:]
    }
    found = []
    for name, target, read_only in map(volume_parts, config["services"]["worker"]["volumes"]):
        options = (config["volumes"].get(name) or {}).get("driver_opts", {})
        if not read_only and options.get("type") != "tmpfs" and target not in made:
            found.append(f"{name} → {target}")
    return found


def test_every_volume_the_worker_writes_has_its_folder_in_the_image() -> None:
    """Настоящие compose и образ backend: запрос сброса worker кладёт в том `render-state` — папка
    тома есть в образе с владельцем worker. Том сокета — только для чтения."""
    config = compose_file("docker-compose.yml")
    assert f"{STATE}:/var/lib/render-state" in config["services"]["worker"]["volumes"]
    assert unowned_volumes(config) == []


def test_a_long_volume_of_the_worker_is_judged_as_a_short_one() -> None:
    """Стоп-лист отчётов — длинная запись, файл машины только для чтения: папки в образе не ждёт.
    Без `read_only` он — находка, как короткая запись без `:ro`."""
    config = copy.deepcopy(compose_file("docker-compose.yml"))
    (bind,) = (v for v in config["services"]["worker"]["volumes"] if isinstance(v, dict))
    del bind["read_only"]
    assert unowned_volumes(config) == [f"{bind['source']} → {bind['target']}"]


@pytest.mark.parametrize(
    ("pattern", "repl"),
    [
        (r" \\\n    && install -d [^\n]*", ""),
        (r"install -d -o 10001", "install -d -o 0"),
        (r"-m 0700 /var", "-m 0755 /var"),
        (r"0700 /var/lib/render-state", "0700 /var/lib/other"),
    ],
    ids=["папки-нет", "владелец-root", "права-шире", "другая-папка"],
)
def test_a_spoiled_folder_of_the_worker_volume_is_found(
    tmp_path: Path, pattern: str, repl: str
) -> None:
    """Папки в образе нет, владелец не worker, права шире или папка не та — том назван."""
    image, _ = spoiled(tmp_path, BACKEND_IMAGE, pattern, repl)
    found = unowned_volumes(compose_file("docker-compose.yml"), image)
    assert found == [f"{STATE} → /var/lib/render-state"]
