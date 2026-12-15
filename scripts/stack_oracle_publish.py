"""Публикация проверенных образов из прогона оракула (6в-5; A180, первая и вторая строки): после
зелёного итога всех шагов, пока образы прогона живы, — метки `<путь>:<SHA>` в реестр; Id
сверяется до и после push — отправлен ровно проверенный, пересборки нет; дайджест каждого образа
— из ответа реестра, строкой итога джобы и выходом шага для репетиции по реестру. Только в джобе
публикации (`ORACLE_PUBLISH=1`) на машине CI, событие — push в main; красный шаг — push нет. Путь
— ядром выката от `origin` клона, как у `up` на сервере. Вход в реестр — у джобы до оракула:
токена оракул не видит. Метки — в уборку прогона: локально их не остаётся.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from types import ModuleType
from typing import TYPE_CHECKING

from oracle_guard import say
from stack_oracle_compose import StepError, tag
from stack_oracle_deploy import load_core
from stack_oracle_up import git

if TYPE_CHECKING:
    from stack_oracle import Run

ROLES = ("backend", "web")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def publishing() -> bool:
    """Прогон публикации (`ORACLE_PUBLISH=1`): его образы едут на сервер — пробы A62 в них нет."""
    return os.environ.get("ORACLE_PUBLISH") == "1"


def place_refusal(env: Mapping[str, str]) -> str:
    """Где публиковать нельзя: не машина CI, не push, не main — причины словами."""
    checks = (
        (env.get("GITHUB_ACTIONS") == "true", "не машина CI"),
        (env.get("GITHUB_EVENT_NAME") == "push", "событие не push"),
        (env.get("GITHUB_REF") == "refs/heads/main", "ветка не main"),
    )
    return "; ".join(why for ok, why in checks if not ok)


def image_id(run: Run, image: str) -> str:
    return str(run.docker("image", "inspect", "--format", "{{.Id}}", image, limit="docker")).strip()


def push_one(run: Run, source: str, path: str, sha: str) -> str:
    """Образ прогона под меткой `<путь>:<SHA>` — в реестр; Id после push — тот же; ответ —
    дайджест реестра."""
    before, label = image_id(run, source), f"{path}:{sha}"
    run.docker.images.append(label)
    run.docker("image", "tag", source, label, limit="docker")
    run.docker("push", label, limit="push")
    if image_id(run, label) != before:
        raise StepError(f"{label}: Id после push — не Id проверенного")
    show = ("image", "inspect", "--format", "{{json .RepoDigests}}", label)
    digests = json.loads(str(run.docker(*show, limit="docker")) or "[]") or []
    found = [d.split("@", 1)[1] for d in digests if d.startswith(f"{path}@")]
    if len(found) != 1 or not DIGEST.fullmatch(found[0]):
        raise StepError(f"{label}: дайджеста реестра нет")
    return str(found[0])


def push_all(run: Run, core: ModuleType, sha: str) -> list[tuple[str, str, str]]:
    """Оба образа прогона: роль, путь и дайджест; путь — ядром выката от `origin` клона."""
    try:
        paths = core.image_paths(git("remote", "get-url", "origin"))
    except core.RefusedError as refused:
        raise StepError(f"адрес origin клона: {refused}") from None
    sources = (run.image, tag(run, "web"))
    return [
        (role, path, push_one(run, source, path, sha))
        for role, source, path in zip(ROLES, sources, paths, strict=True)
    ]


def report(found: list[tuple[str, str, str]], sha: str, env: Mapping[str, str]) -> list[str]:
    """Строки итога джобы `<роль>: <путь>@<дайджест>` и выход шага `<роль>_digest=`."""
    lines = [f"{role}: {path}@{digest}" for role, path, digest in found]
    with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write(f"### публикация {sha}\n\n" + "".join(f"- `{x}`\n" for x in lines))
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write("".join(f"{role}_digest={digest}\n" for role, _, digest in found))
    return lines


def publish(run: Run, red: int) -> int:
    """После шагов, до уборки: без `ORACLE_PUBLISH=1` — итог шагов как есть; красные шаги — push
    нет; иначе — публикация, итог 0 или 1."""
    if not publishing():
        return red
    if red:
        say(f"публикация: нет — красных шагов {red}")
        return red
    if why := place_refusal(os.environ):
        say(f"публикация: отказ — {why}")
        return 1
    try:
        sha = git("rev-parse", "HEAD")
        if sha != os.environ.get("GITHUB_SHA"):
            raise StepError("SHA клона — не SHA события")
        lines = report(push_all(run, load_core(run), sha), sha, os.environ)
    except (StepError, OSError, KeyError) as failure:
        say(run.docker.masked(f"публикация — КРАСНОЕ: {failure}"))
        return 1
    for line in lines:
        say(f"публикация — ок: {line}")
    return 0
