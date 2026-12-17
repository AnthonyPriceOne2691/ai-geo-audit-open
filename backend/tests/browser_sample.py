"""Годная служба `browser` для проб правил стека (Ч4.7а, A1430): образец записи compose, её тома и
журнал. Верный стек — `test_stack_rules.valid()`; вымышлено всё, кроме имён из `stack_browser`.
"""

from __future__ import annotations

from typing import Any

from ai_geo_audit.ops import stack_browser as sb

#: `security_opt` службы — запрет новых прав и путь собранного профиля seccomp; AppArmor — только
#: имя профиля службы, если он нужен (`APPARMOR_PROFILE` не `None`).
NNP = "no-new-privileges:true"
SECCOMP = f"seccomp={sb.SECCOMP_PATH}"
APPARMOR = [] if sb.APPARMOR_PROFILE is None else [f"apparmor={sb.APPARMOR_PROFILE}"]
SECURITY = [NNP, SECCOMP, *APPARMOR]
#: Тома службы: сокет — общий с worker, состояние сброса — только у worker.
SOCKET, STATE = "render-socket", "render-state"
#: Точки томов в контейнерах — вымышленные: правила судят источник тома, а не путь.
TARGETS = {SOCKET: "/run/render", STATE: "/var/lib/render-state"}
#: Том сокета — tmpfs с размером; опции — как в выводе compose.
TMPFS = {"type": "tmpfs", "device": "tmpfs", "o": "size=64k,mode=0770"}
#: Журнал основного файла — с пределом размера; боевое наложение — journald со своей меткой.
JSON_LOG = {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}}


def mount(volume: str, *, read_only: bool = False) -> dict[str, Any]:
    """Том в длинной записи, как в выводе compose."""
    entry: dict[str, Any] = {"type": "volume", "source": volume, "target": TARGETS[volume]}
    if read_only:
        entry["read_only"] = True
    return entry


def browser() -> dict[str, Any]:
    """Годная служба `browser`: `network_mode: none` без сетей, без прав и секретов стека,
    `security_opt` — ровно запрет новых прав и собранный профиль, корень только для чтения,
    `shm_size`, `pids_limit`, журнал с пределом, `restart: "no"`. Ключ поколения — переменная
    без значения: compose берёт его из окружения своего процесса. Команда проверки здоровья
    вымышлена: правила её не судят."""
    return {
        "build": {"context": "/srv/copy", "dockerfile": "deploy/browser/Dockerfile"},
        "image": "ai-geo-audit-browser:local",
        "restart": "no",
        "init": True,
        "network_mode": "none",
        "read_only": True,
        "cap_drop": ["ALL"],
        "security_opt": list(SECURITY),
        "tmpfs": ["/tmp:size=64m"],
        "shm_size": "512m",
        "pids_limit": 256,
        "logging": {**JSON_LOG, "options": dict(JSON_LOG["options"])},
        "environment": {sb.KEY_VAR: None},
        "volumes": [mount(SOCKET)],
        "healthcheck": {"test": ["CMD", "python", "-m", "ai_geo_audit.render.probe"]},
    }
