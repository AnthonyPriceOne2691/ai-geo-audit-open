"""Служба `browser` на живом стеке — только в джобе `stack`: у службы
только петля, worker входит только с ключом поколения, песочница Chromium включена под собранным
профилем seccomp, сброс даёт новый контейнер и новый ключ, когда старого контейнера уже нет.

Стенд — стек оракула по пути рабочей копии (`oracle_guard.stack_name`) или имя из
`BROWSER_STAND`; поднят ли — по запущенным контейнерам `browser` и `worker` с метками compose
этого имени. Не машина CI — пропуск словами, как у живых шагов оракула; машина CI без поднятого
стенда — красное словами. Ключ поколения тест не видит: пробы в worker читают «готово» сами, в
вывод идут исходы и sha256 файла.

Вывод до пробы: `Seccomp: 2` и глубина `NSpid` у процессов renderer, число фильтров
`Seccomp_filters` больше, чем у процесса браузера, отказ `keyctl` и удачный `unshare` нового
пространства пользователей под собранным профилем, строка `/proc/self/attr/current` с именем
профиля AppArmor, профиль JSON в `HostConfig.SecurityOpt` у `docker inspect`.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import importlib.util
import json
import os
import selectors
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

import pytest
from sandbox_flags import turned_off

from ai_geo_audit.ops import stack_browser
from ai_geo_audit.render import client

#: Метка шага стенда в джобе `stack`; джоба `tests` снимает её явно.
pytestmark = pytest.mark.stand

#: Корень репозитория — первый каталог выше с `deploy/deploy.py`: раскладка копий тестов разная.
ROOT = next(p for p in Path(__file__).resolve().parents if (p / "deploy" / "deploy.py").is_file())
PROJECT_LABEL, SERVICE_LABEL = "com.docker.compose.project", "com.docker.compose.service"
WORKDIR_LABEL = "com.docker.compose.project.working_dir"
SERVICE = "browser"
#: Предел одной команды docker и сброса целиком, секунд; шаг опроса «готово»; ожидание обрыва
#: соединения изнутри службы.
CALL_LIMIT, RESET_LIMIT, POLL, CUT_LIMIT = 25.0, 120.0, 0.5, 5.0
#: Сколько секунд занята страница режима `держать`; предел страницы у службы — 30 с.
HOLD = 10
#: Адрес из диапазона документации (RFC 5737): не ведёт ни в одну настоящую сеть.
NOWHERE = "192.0.2.86:80"
#: Свои сервисы стека, до которых службе дороги нет, — порт внутри сети стека.
NEIGHBORS = {"db": "5432", "redis": "6379", "api": "8107"}
NOT_CI = "пропуск: не машина CI — стенд службы браузера только в джобе stack"
MARK = "стенд браузера"
#: Подпись файла PNG — первые 8 байт снимка, hex.
PNG = b"\x89PNG\r\n\x1a\n".hex()
WRONG_GENERATION = "служба не того поколения"
SOCKET_VOLUME = "render-socket"
#: A1438: вход с ключом, чужой ключ, ссылка на месте сокета, запись worker в том сокета,
#: соединение изнутри контейнера службы.
A1438 = (
    "ключ-поколения",
    "чужой-ключ",
    "ссылка-на-месте-сокета",
    "запись-worker-в-том",
    "вход-из-контейнера-службы",
)

#: Соединения изнутри контейнера: интерфейсы сети и исход на каждую цель (`connected`,
#: `gaierror` или имя errno).
DIAL = r"""
import errno, json, socket, sys
found = {"interfaces": sorted(name for _, name in socket.if_nameindex()), "dial": {}}
for target in sys.argv[1:]:
    host, _, port = target.rpartition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=3):
            outcome = "connected"
    except socket.gaierror:
        outcome = "gaierror"
    except OSError as failure:
        outcome = errno.errorcode.get(failure.errno or 0, type(failure).__name__)
    found["dial"][target] = outcome
print(json.dumps(found))
"""
#: sha256 файла «готово» в томе worker; файла нет — пусто. Ключ наружу не идёт.
READY_SHA = r"""
import hashlib, json, sys
try:
    with open(sys.argv[1], "rb") as ready:
        seen = hashlib.sha256(ready.read()).hexdigest()
except FileNotFoundError:
    seen = ""
print(json.dumps({"sha": seen}))
"""
#: Запрос сброса — пустой файл в томе worker, как после аудита.
TOUCH = r"""
import json, sys
open(sys.argv[1], "a").close()
print(json.dumps({"ok": True}))
"""
#: Вход worker клиентом сервиса: ключ из «готово» или чужой той же длины; отрисовка метки.
#: Режим `держать` — строка «держу» и отрисовка, что длится `HOLD` секунд: служба закрывает страницу
#: сразу после снимка, и процесс отрисовки живёт только до него.
ENTER = r"""
import asyncio, json, secrets, sys
from ai_geo_audit.render import client, protocol
path, ready, mode, uid, mark, hold = sys.argv[1:7]
with open(ready, encoding="ascii") as found:
    key = bytes.fromhex(found.read().strip())
if mode == "чужой-ключ":
    key = secrets.token_bytes(len(key))
busy = f"<script>const end = Date.now() + {hold}000; while (Date.now() < end) {{}}</script>"
markup = (busy if mode == "держать" else "") + f"<h1>{mark}</h1>"
async def enter():
    limits = protocol.limits()
    view = protocol.View(width=320, height=240)
    try:
        async with client.session(
            path, key=key, service_uid=int(uid), audit_id=7, limits=limits
        ) as live:
            if mode == "держать":
                print(json.dumps({"held": True}), flush=True)
            result = await live.render(url="https://site.example/", markup=markup, view=view)
    except client.RenderError as refused:
        return {"refused": refused.reason, "retry": refused.retry}
    return {
        "rendered": result.outcome == protocol.Outcome.RENDERED,
        "mark": mark in result.dom.decode("utf-8", "replace"),
        "png": result.screen[:8].hex(),
    }
print(json.dumps(asyncio.run(enter()), ensure_ascii=False))
"""
#: Изнутри службы: сокет на ссылку и назад. Ставит ссылку контейнер `browser`: том у него на запись.
RELINK = r"""
import json, os, sys
path, mode = sys.argv[1:3]
real = path + ".real"
if mode == "ссылка":
    os.rename(path, real)
    os.symlink(real, path)
else:
    os.unlink(path)
    os.rename(real, path)
print(json.dumps({"link": os.path.islink(path)}))
"""
#: Из worker: файл, снятие сокета и ссылка в томе сокета — исход каждой попытки.
WRITE = r"""
import errno, json, os, sys
path = sys.argv[1]
folder = os.path.dirname(path)
def outcome(act):
    try:
        act()
    except OSError as failure:
        return errno.errorcode.get(failure.errno or 0, type(failure).__name__)
    return "ok"
print(json.dumps({
    "create": outcome(lambda: open(os.path.join(folder, "worker-probe"), "x").close()),
    "unlink": outcome(lambda: os.unlink(path)),
    "link": outcome(lambda: os.symlink(path, os.path.join(folder, "worker-link"))),
}))
"""
#: Изнутри службы: соединение к своему сокету без единого байта — служба рвёт его до первого
#: кадра (`closed`) или ждёт кадра (`timeout`).
CUT = r"""
import json, socket, sys
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
    sock.settimeout(float(sys.argv[2]))
    sock.connect(sys.argv[1])
    try:
        outcome = "closed" if sock.recv(1) == b"" else "data"
    except TimeoutError:
        outcome = "timeout"
    except ConnectionResetError:
        outcome = "closed"
print(json.dumps({"outcome": outcome}))
"""
#: Изнутри службы: `keyctl` (номер вызова по архитектуре), `unshare` нового пространства
#: пользователей в дочернем процессе, метка AppArmor и строка `Seccomp` своего процесса.
ATTACHED = r"""
import ctypes, errno, json, os, platform
libc = ctypes.CDLL(None, use_errno=True)
number = {"x86_64": 250, "aarch64": 219}[platform.machine()]
keyctl = "ok" if libc.syscall(number, 0, 0, 0, 0, 0) != -1 else errno.errorcode[ctypes.get_errno()]
child = os.fork()
if child == 0:
    try:
        os.unshare(os.CLONE_NEWUSER)
    except OSError as failure:
        os._exit(failure.errno or 1)
    os._exit(0)
code = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
with open("/proc/self/attr/current", encoding="utf-8") as attr:
    label = attr.read().strip("\x00\n")
with open("/proc/self/status", encoding="utf-8") as status:
    seccomp = [row.split(":")[1].strip() for row in status if row.startswith("Seccomp:")]
userns = "ok" if code == 0 else errno.errorcode.get(code, str(code))
print(json.dumps({"keyctl": keyctl, "userns": userns, "attr": label, "seccomp": seccomp}))
"""


@functools.cache
def by_path(name: str, relative: str) -> ModuleType:
    """Модуль по пути файла — при вызове: модуля нет — падает тест, а не сбор."""
    path = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"модуль не загружается: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def reset_tool() -> ModuleType:
    return by_path("render_reset", "deploy/render_reset.py")


def seccomp_tool() -> ModuleType:
    return by_path("seccomp_browser", "deploy/seccomp_browser.py")


def docker(*args: str, data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["docker", *args], input=data, capture_output=True, timeout=CALL_LIMIT, check=False
    )


def must(*args: str) -> str:
    """Вывод команды docker; отказ — красное с кодом и хвостом stderr."""
    done = docker(*args)
    err = done.stderr.decode("utf-8", "replace")[-400:]
    assert done.returncode == 0, f"docker {args[0]}: код {done.returncode}: {err}"
    return done.stdout.decode("utf-8")


def inspect(key: str) -> dict[str, Any]:
    found: dict[str, Any] = json.loads(must("inspect", "--type", "container", key))[0]
    return found


def found(key: str) -> bool:
    """Контейнер по Id ещё находится — и остановленный."""
    return docker("inspect", "--type", "container", key).returncode == 0


def stand_file(path: Path) -> bytes:
    """Файл каталога стенда: каталог закрыт всем, кроме root, — читаем его правами."""
    done = subprocess.run(
        ["sudo", "-n", "cat", str(path)], capture_output=True, timeout=CALL_LIMIT, check=False
    )
    assert done.returncode == 0, f"{path}: {done.stderr.decode('utf-8', 'replace')[-200:]}"
    return done.stdout


def run_in(key: str, script: str, *args: str) -> dict[str, Any]:
    """Сценарий Python внутри контейнера: его ответ — одна строка JSON."""
    answer: dict[str, Any] = json.loads(must("exec", "-i", key, "python", "-c", script, *args))
    return answer


def mount_entry(item: dict[str, Any], volume: str) -> dict[str, Any]:
    """Монтирование тома в контейнере — по имени тома compose."""
    found = [m for m in item["Mounts"] if str(m.get("Name", "")).endswith(volume)]
    assert len(found) == 1, f"том {volume}: монтирований {len(found)}"
    entry: dict[str, Any] = found[0]
    return entry


def mount_of(item: dict[str, Any], volume: str) -> str:
    """Путь тома внутри контейнера — по имени тома compose."""
    return str(mount_entry(item, volume)["Destination"])


def env_of(item: dict[str, Any], name: str) -> str:
    values = dict(row.split("=", 1) for row in item["Config"]["Env"])
    assert name in values, f"в окружении контейнера нет {name}"
    return values[name]


def status_of(pid: int | str) -> dict[str, str]:
    """`/proc/<pid>/status` хоста — поля процесса контейнера."""
    rows = Path(f"/proc/{pid}/status").read_text(encoding="utf-8").splitlines()
    return {name: value.strip() for name, _, value in (row.partition(":") for row in rows)}


@dataclass(frozen=True)
class Stand:
    """Поднятый стек: контейнеры сервиса — по меткам compose имени стенда."""

    name: str

    def ids(self, service: str, *, every: bool = False) -> list[str]:
        flags = ["--all"] if every else []
        labels = [f"label={PROJECT_LABEL}={self.name}", f"label={SERVICE_LABEL}={service}"]
        filters = [word for label in labels for word in ("--filter", label)]
        return must("ps", *flags, "--no-trunc", "--quiet", *filters).split()

    def one(self, service: str) -> str:
        ids = self.ids(service)
        assert len(ids) == 1, f"{service}: запущенных контейнеров {len(ids)}, нужен один"
        return ids[0]

    def copy_of(self, service: str) -> str:
        """Одна из копий сервиса, всегда та же: у worker их две, тома, «готово» и UID общие."""
        ids = sorted(self.ids(service))
        assert ids, f"{service}: запущенных контейнеров нет"
        return ids[0]


@dataclass(frozen=True)
class Generation:
    """Сброс на стенде: Id службы до и после, sha256 «готово» до и после; `early` — новое
    «готово» видно, пока старый Id ещё находится."""

    old: tuple[str, ...]
    new: tuple[str, ...]
    before: str
    after: str
    early: bool


@pytest.fixture(scope="module")
def stand() -> Stand:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        pytest.skip(NOT_CI)
    guard = by_path("oracle_guard", "scripts/oracle_guard.py")
    name = os.environ.get("BROWSER_STAND") or guard.stack_name(ROOT)
    made = Stand(name)
    if missing := [service for service in (SERVICE, "worker") if not made.ids(service)]:
        why = f"нет запущенных {', '.join(missing)} — подъём стенда в джобе stack до этих тестов"
        pytest.fail(f"стенд {name} не поднят: {why}")
    return made


def state_paths(stand: Stand) -> tuple[str, str, str]:
    """Worker, «готово» и запрос в его томе `render-state`."""
    worker = stand.copy_of("worker")
    state = mount_of(inspect(worker), "render-state")
    rr = reset_tool()
    return worker, f"{state}/{rr.READY}", f"{state}/{rr.REQUEST}"


def reset(stand: Stand) -> Generation:
    """Запрос сброса из worker и опрос: новое «готово» — и в тот же миг старые Id не находятся."""
    worker, ready, request = state_paths(stand)
    old = tuple(stand.ids(SERVICE, every=True))
    before = run_in(worker, READY_SHA, ready)["sha"]
    run_in(worker, TOUCH, request)
    deadline = time.monotonic() + RESET_LIMIT
    while time.monotonic() < deadline:
        after = run_in(worker, READY_SHA, ready)["sha"]
        if after and after != before:
            early = any(found(key) for key in old)
            return Generation(old, tuple(stand.ids(SERVICE)), before, after, early)
        time.sleep(POLL)
    pytest.fail(f"сброс не дал нового «готово» за {RESET_LIMIT:g} с")


@pytest.fixture
def generation(stand: Stand) -> Generation:
    """Свежее поколение службы: служба отрабатывает одну сессию, каждый тест — со своей."""
    return reset(stand)


def service_uid(item: dict[str, Any]) -> str:
    """UID процесса службы — первое поле `Uid` его `/proc/<pid>/status` на хосте."""
    return status_of(item["State"]["Pid"])["Uid"].split()[0]


def socket_paths(stand: Stand) -> tuple[str, str]:
    """Сокет у службы — из её окружения, в корне тома сокета; тот же сокет у worker — по точке
    его тома: точки томов у контейнеров могут быть разными."""
    browser = inspect(stand.one(SERVICE))
    own = PurePosixPath(env_of(browser, "RENDER_SOCKET_PATH"))
    assert own.parent == PurePosixPath(mount_of(browser, SOCKET_VOLUME))
    worker = mount_of(inspect(stand.copy_of("worker")), SOCKET_VOLUME)
    return str(own), f"{worker}/{own.name}"


def enter(stand: Stand, mode: str) -> list[str]:
    """Доводы сценария входа в worker: сокет у worker, «готово», режим, UID службы, метка."""
    browser = inspect(stand.one(SERVICE))
    _worker, ready, _request = state_paths(stand)
    _own, path = socket_paths(stand)
    return [path, ready, mode, service_uid(browser), MARK, str(HOLD)]


def neighbors(stand: Stand) -> list[str]:
    """Цели набора: свои сервисы по имени и по адресу в сетях стека, адрес в никуда."""
    targets = [f"{name}:{port}" for name, port in NEIGHBORS.items()]
    for name, port in NEIGHBORS.items():
        nets = inspect(stand.one(name))["NetworkSettings"]["Networks"].values()
        targets += [f"{net['IPAddress']}:{port}" for net in nets if net.get("IPAddress")]
    return [*targets, NOWHERE]


def test_a1437_the_browser_has_only_loopback(stand: Stand, generation: Generation) -> None:
    """A1437: у службы сеть `none` и опубликованных портов нет; изнутри — только интерфейс `lo`,
    свои сервисы по имени не разрешаются, по адресу и адрес в никуда — `ENETUNREACH`."""
    item = inspect(generation.new[0])
    assert item["HostConfig"]["NetworkMode"] == "none"
    assert set(item["NetworkSettings"]["Networks"]) <= {"none"}
    assert not item["HostConfig"].get("PortBindings")
    targets = neighbors(stand)
    answer = run_in(generation.new[0], DIAL, *targets)
    assert answer["interfaces"] == ["lo"]
    named = [f"{name}:{port}" for name, port in NEIGHBORS.items()]
    assert {answer["dial"][t] for t in named} == {"gaierror"}
    assert {answer["dial"][t] for t in targets if t not in named} == {"ENETUNREACH"}


@pytest.mark.parametrize("mode", A1438)
def test_a1438_the_worker_enters_only_with_the_generation_key(
    stand: Stand, generation: Generation, mode: str
) -> None:
    """A1438: worker с ключом из «готово» входит и получает отрисовку метки — DOM с меткой и
    снимок PNG; с чужим ключом той же длины — отказ «служба не того поколения», повтор поможет.
    Ссылка на месте сокета (её ставит контейнер службы) — отказ worker «путь не сокет»; запись
    worker в том сокета — файл, снятие сокета и ссылка — `EROFS`, том у worker только для
    чтения; соединение изнутри контейнера службы — UID там не UID worker, обрыв до первого кадра,
    без единого байта. После каждого из трёх случаев вход с ключом идёт и рисует: сессия
    поколения не потрачена, сокет на месте."""
    browser, worker = generation.new[0], stand.copy_of("worker")
    own, _path = socket_paths(stand)
    with_key = enter(stand, "ключ-поколения")
    if mode == "чужой-ключ":
        answer = run_in(worker, ENTER, *enter(stand, mode))
        assert answer == {"refused": WRONG_GENERATION, "retry": True}
        return
    if mode == "ссылка-на-месте-сокета":
        assert run_in(browser, RELINK, own, "ссылка") == {"link": True}
        try:
            refused = run_in(worker, ENTER, *with_key)
        finally:
            assert run_in(browser, RELINK, own, "назад") == {"link": False}
        assert refused.get("refused") == client.NOT_SOCKET
    elif mode == "запись-worker-в-том":
        assert mount_entry(inspect(worker), SOCKET_VOLUME)["RW"] is False
        tried = run_in(worker, WRITE, with_key[0])
        assert tried == {"create": "EROFS", "unlink": "EROFS", "link": "EROFS"}
    elif mode == "вход-из-контейнера-службы":
        assert service_uid(inspect(browser)) != service_uid(inspect(worker))
        assert run_in(browser, CUT, own, str(CUT_LIMIT)) == {"outcome": "closed"}
    assert run_in(worker, ENTER, *with_key) == {"rendered": True, "mark": True, "png": PNG}


def chromium(key: str) -> list[tuple[str, str]]:
    """Процессы службы на хосте — Id процесса и строка запуска."""
    rows = must("top", key, "-eo", "pid,args").splitlines()[1:]
    return [(pid, args) for pid, _, args in (row.strip().partition(" ") for row in rows)]


def drawing(key: str) -> tuple[list[tuple[str, str]], dict[str, dict[str, str]]]:
    """Процессы службы и поля их `/proc/<pid>/status`, пока страница рисуется."""
    deadline = time.monotonic() + HOLD
    while time.monotonic() < deadline:
        processes = chromium(key)
        if any("--type=renderer" in args for _pid, args in processes):
            with contextlib.suppress(FileNotFoundError):  # процесс кончился между списком и чтением
                return processes, {pid: status_of(pid) for pid, _args in processes}
        time.sleep(POLL)
    pytest.fail(f"за {HOLD} с отрисовки процесса renderer не видно: {chromium(key)}")


def first_line(proc: subprocess.Popen[bytes], limit: float) -> bytes:
    """Первая строка вывода процесса не позже предела."""
    assert proc.stdout is not None
    with selectors.DefaultSelector() as wait:
        wait.register(proc.stdout, selectors.EVENT_READ)
        assert wait.select(limit), f"вход worker не ответил за {limit:g} с"
    return proc.stdout.readline()


def test_a1439_the_sandbox_is_on_under_the_built_profile(
    stand: Stand, generation: Generation
) -> None:
    """A1439: пока страница рисуется, у каждого renderer — `Seccomp: 2`, свой фильтр поверх фильтра
    контейнера и своё пространство процессов глубже процесса браузера; ни у одного процесса
    службы нет флага, что выключает песочницу или её часть (`SANDBOX_OFF`)."""
    key = generation.new[0]
    argv = ["docker", "exec", "-i", stand.copy_of("worker"), "python", "-c", ENTER]
    with subprocess.Popen([*argv, *enter(stand, "держать")], stdout=subprocess.PIPE) as held:
        try:
            assert json.loads(first_line(held, RESET_LIMIT)) == {"held": True}
            processes, statuses = drawing(key)
        finally:
            held.wait(CALL_LIMIT)
    assert not [args for _pid, args in processes if turned_off(args)]
    renderers = [pid for pid, args in processes if "--type=renderer" in args]
    # Без `--type=` идут ещё два процесса отчётов о сбоях, `chrome_crashpad_handler`.
    own_files = [(pid, args, PurePosixPath(args.split()[0]).name) for pid, args in processes]
    browsers = [
        pid for pid, args, name in own_files if name == "chromium" and "--type=" not in args
    ]
    assert renderers and len(browsers) == 1, own_files
    root = statuses[browsers[0]]
    for pid in renderers:
        own = statuses[pid]
        assert own["Seccomp"] == "2"
        assert int(own["Seccomp_filters"]) > int(root["Seccomp_filters"])
        assert len(own["NSpid"].split()) > len(root["NSpid"].split())


def test_a1439_the_built_profile_is_attached_to_the_service(
    stand: Stand, generation: Generation
) -> None:
    """A1439: у службы в `SecurityOpt` — собранный профиль: тот же JSON, что файл профиля стенда
    с отпечатком репозитория; изнутри службы `keyctl` — `EPERM`, новое пространство пользователей
    — можно, `Seccomp: 2`; профиль AppArmor, если он нужен, — своё имя в режиме enforce."""
    item = inspect(generation.new[0])
    opts = [o for o in item["HostConfig"].get("SecurityOpt") or [] if o.startswith("seccomp=")]
    assert len(opts) == 1
    raw = stand_file(Path(item["Config"]["Labels"][WORKDIR_LABEL], stack_browser.SECCOMP_PATH))
    assert hashlib.sha256(raw).hexdigest() == seccomp_tool().BUILT_SHA256
    assert json.loads(opts[0].removeprefix("seccomp=")) == json.loads(raw)
    answer = run_in(generation.new[0], ATTACHED)
    assert (answer["keyctl"], answer["userns"], answer["seccomp"]) == ("EPERM", "ok", ["2"])
    if stack_browser.APPARMOR_PROFILE is not None:
        assert answer["attr"] == f"{stack_browser.APPARMOR_PROFILE} (enforce)"
        assert f"apparmor={stack_browser.APPARMOR_PROFILE}" in item["HostConfig"]["SecurityOpt"]


def test_a1469_a_reset_gives_a_new_container_and_key_after_the_old_is_gone(
    stand: Stand, generation: Generation
) -> None:
    """A1469: сброс — новый контейнер службы с новым Id и новое «готово»; в миг, когда новое
    «готово» видно, ни один старый Id — и остановленный — не находится. Второй сброс подряд —
    снова новый Id и новый ключ."""
    assert generation.before
    assert len(generation.new) == 1 and generation.new[0] not in generation.old
    assert generation.after != generation.before
    assert not generation.early
    assert not [key for key in generation.old if found(key)]
    again = reset(stand)
    assert again.before == generation.after
    assert len(again.new) == 1 and again.new[0] not in {*generation.old, *generation.new}
    assert again.after not in (generation.before, generation.after)
    assert not again.early
