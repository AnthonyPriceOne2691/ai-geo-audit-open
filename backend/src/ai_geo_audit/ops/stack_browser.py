"""Правила службы браузера (A1430): отрезанность `browser` — `browser-isolation`, тома сокета и
состояния сброса — `render-volumes`, пределы общей памяти, процессов и журнала — `browser-limits`.
Перечень, порядок и вывод — в `stack_rules`: там коды 28–30 ведут сюда; там же прежние правила
понимают службу: `restart` — у неё ровно `"no"`, `segments` — у `network_mode: none` сетей нет.

Служба судится перечнями годного, а не списком запретного: ключ сервиса вне перечня, переменная
вне своего пространства имён, том не свой — находка, и новое поле compose молча не пройдёт. Ключ
со значением `null` compose выводит и незаданным — он не в счёт. Вход — `Stack` правил стека
(вывод `docker compose config --no-interpolate`); модуль берёт его только для типов, поэтому
`stack_rules` импортирует отсюда без круга.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Any

from ai_geo_audit.ops.stack_hardening import NO_NEW_PRIVILEGES
from ai_geo_audit.ops.stack_prod import UNLIMITED

if TYPE_CHECKING:
    from ai_geo_audit.ops.stack_rules import Finding, Stack

SERVICE, WORKER = "browser", "worker"
#: Тома службы: сокет — общий с worker (у worker — только для чтения), состояние сброса — только у
#: worker: в него сервер кладёт «готово» с ключом поколения (К8).
SOCKET, STATE = "render-socket", "render-state"
#: Собранный профиль seccomp службы (К6) — путь от каталога проекта compose: файл туда кладёт
#: выкат из образа browser, сверив отпечаток (К9).
SECCOMP_PATH = "deploy/browser/seccomp.json"
#: Профиль AppArmor службы (К6): `None` — не нужен, и `apparmor=` у службы — находка; нужен ли —
#: проба на сервере.
APPARMOR_PROFILE: str | None = None
#: Ключ поколения — переменная окружения контейнера без значения в файле: её задаёт сервер (К8).
KEY_VAR = "RENDER_GENERATION_KEY"
#: Пространство имён переменных службы: базы, Redis, ключей стека и прочих переменных у неё нет.
ENV_PREFIX = "RENDER_"
#: Ключи годной службы в основном файле и боевом наложении. Вне перечня — сети, секреты, права,
#: пространства, устройства и cgroup хоста, `sysctls`, `user:` (пользователь — из образа),
#: `deploy` (копия одна).
KEYS = frozenset(
    {
        "build",
        "image",
        "pull_policy",
        "restart",
        "init",
        "network_mode",
        "read_only",
        "cap_drop",
        "security_opt",
        "tmpfs",
        "shm_size",
        "pids_limit",
        "mem_limit",
        "cpus",
        "logging",
        "environment",
        "volumes",
        "healthcheck",
    }
)


def _mount(entry: object) -> tuple[str, str, bool]:
    """Вид, источник и «только чтение» тома; короткая запись `источник:путь[:режимы]` — том."""
    if isinstance(entry, dict):
        source = str(entry.get("source") or "")
        return str(entry.get("type")), source, entry.get("read_only") is True
    parts = str(entry).split(":")
    return "volume", parts[0], len(parts) > 2 and "ro" in parts[2].split(",")


def _security() -> set[str]:
    """`security_opt` службы — ровно запрет новых прав, собранный профиль seccomp и профиль
    AppArmor службы, если он нужен."""
    apparmor = [] if APPARMOR_PROFILE is None else [f"apparmor={APPARMOR_PROFILE}"]
    return {NO_NEW_PRIVILEGES, f"seccomp={SECCOMP_PATH}", *apparmor}


def _own_mount(kind: str, source: str) -> bool:
    """Том службы: свой tmpfs или том сокета либо состояния (их место судит `render-volumes`)."""
    return kind == "tmpfs" or (kind == "volume" and source in (SOCKET, STATE))


def browser_isolation(stack: Stack) -> Iterator[Finding]:
    service = stack.services.get(SERVICE)
    if service is None:
        return
    if service.get("network_mode") != "none":
        yield SERVICE, None, "сеть — не network_mode: none"
    for key in sorted({key for key, value in service.items() if value is not None} - KEYS):
        yield SERVICE, None, f"ключ {key} вне перечня годной службы"
    for var in sorted(stack.env[SERVICE]):
        if not var.startswith(ENV_PREFIX):
            yield SERVICE, var, f"переменная вне пространства службы {ENV_PREFIX}…"
    if set(service.get("security_opt") or []) != _security():
        yield SERVICE, None, "security_opt — не ровно запрет новых прав и профили службы"
    for kind, source, _ in map(_mount, service.get("volumes") or []):
        if not _own_mount(kind, source):
            yield SERVICE, None, f"том не свой: только {SOCKET}, {STATE} и tmpfs"


def _sized_tmpfs(options: dict[str, Any]) -> bool:
    """Опции тома `driver_opts`: tmpfs и `size=` в `o`."""
    sizes = [part for part in str(options.get("o") or "").split(",") if part.startswith("size=")]
    return options.get("type") == "tmpfs" and bool(sizes)


def render_volumes(stack: Stack) -> Iterator[Finding]:
    if SOCKET in stack.volumes and not _sized_tmpfs(stack.volumes[SOCKET].get("driver_opts") or {}):
        yield None, None, f"том {SOCKET} — не tmpfs с размером"
    for name, service in stack.services.items():
        for _, source, read_only in map(_mount, service.get("volumes") or []):
            if source == SOCKET and name not in (SERVICE, WORKER):
                yield name, None, f"том {SOCKET} — только у {SERVICE} и {WORKER}"
            elif source == SOCKET and name == WORKER and not read_only:
                yield name, None, f"том {SOCKET} у {WORKER} — не только для чтения"
            elif source == STATE and name != WORKER:
                yield name, None, f"том {STATE} — только у {WORKER}"


def _journal_limited(journal: dict[str, Any]) -> bool:
    """Журнал с пределом: journald боевого наложения (метку судит `journald`) или драйвер с
    `max-size`."""
    limited = (journal.get("options") or {}).get("max-size")
    return journal.get("driver") == "journald" or bool(limited)


def browser_limits(stack: Stack) -> Iterator[Finding]:
    service = stack.services.get(SERVICE)
    if service is None:
        return
    if service.get("shm_size") in UNLIMITED:
        yield SERVICE, None, "нет shm_size: общая память — своя и с пределом"
    pids = service.get("pids_limit")
    # Без предела у докера — и ноль, и минус один.
    if pids in UNLIMITED or not isinstance(pids, int) or pids < 0:
        yield SERVICE, None, "нет pids_limit больше нуля"
    if not _journal_limited(service.get("logging") or {}):
        yield SERVICE, None, "журнал без предела размера: нужен max-size или journald наложения"


CHECKS: tuple[tuple[str, Callable[[Stack], Iterator[Finding]]], ...] = (
    ("browser-isolation", browser_isolation),
    ("render-volumes", render_volumes),
    ("browser-limits", browser_limits),
)
