"""Стена хоста на живом подъёме оракула (Ч4.1в, A538): шаг `deploy.py wall` ставит правила в
настоящий iptables машины джобы, и копия worker обычным соединением мимо защиты в процессе получает
ответ стены. Та же проба из worker стека прогона, чьей подсети правил нет, обязана быть красной:
проба, зелёная всегда, ничего не доказывает. Уборка — `wall --off`.

Шаг идёт только на машине CI, в живом подъёме (`stack_oracle_up`, `registry_rehearsal`).
"""

from __future__ import annotations

from stack_oracle_check import DEPLOY, must, root, sudo
from stack_oracle_compose import StepError

#: Проба — команда образа: та же, что worker зовёт на старте, и та же, что на живом шаге A539.
PROBE = ("python", "-m", "ai_geo_audit.worker.wall")
WORKER = "ai-geo-audit-worker-1"
STANDS, HOLE = "стена хоста стоит: ", "стены хоста нет: "


def wall_raised() -> None:
    """Шаг правил — до первого `up`: без него `up` отказывает; повтор безвреден."""
    for turn in ("правила хоста", "правила хоста — повтор"):
        must(sudo(DEPLOY, "wall"), turn)


def wall_holds(bare: str | None = None) -> str:
    """Из worker — ответ стены на каждом адресе, сверка таймера зелёная; из `bare`, worker без
    правил, — дыра. Адресов в строке нет."""
    if bare is not None:
        seen = root("docker", "exec", bare, *PROBE, limit=60)
        if seen.returncode != 1 or HOLE not in seen.stdout:
            raise StepError(f"проба стены без правил: код {seen.returncode}, дыры не видит")
    held = root("docker", "exec", WORKER, *PROBE, limit=60)
    if held.returncode or not held.stdout.startswith(STANDS):
        raise StepError(f"стена хоста: код {held.returncode} — {held.stdout.strip()}")
    must(sudo(DEPLOY, "wall-check"), "wall-check")
    return "стена хоста стоит, без правил проба красная" if bare else "стена хоста стоит"


def wall_dropped() -> list[str]:
    """Снятие — до снятия корней: юниты лежат в клоне. Не снята — имя для уборки."""
    return ["стена хоста"] if sudo(DEPLOY, "wall", "--off").returncode else []
