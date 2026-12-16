"""Публикация проверенных образов из прогона оракула (6в-5; A180, первая и вторая строки): после
зелёного итога всех шагов, пока образы прогона живы, — метки `<путь>:<SHA>` в реестр; Id
сверяется до и после push — отправлен ровно проверенный, пересборки нет; дайджест каждого образа
— из ответа реестра, строкой итога джобы и выходом шага для репетиции по реестру. Только в джобе
публикации (`ORACLE_PUBLISH=1`) на машине CI, событие — push в main; красный шаг — push нет. Путь
— ядром выката от `origin` клона, как у `up` на сервере. Вход в реестр — у джобы до оракула:
токена оракул не видит. Метки — в уборку прогона: локально их не остаётся.

Образов три (Ч4.7а3): browser собирается и проходит тесты Chromium здесь же, до отправки. Половины
в реестре быть не должно: список сверяется целиком до первой метки (A1914), сбой реестра —
повтор с пределом, дайджесты — только когда ушли все (A1916).
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from time import sleep
from types import ModuleType
from typing import TYPE_CHECKING, NamedTuple

from oracle_guard import say
from stack_oracle_browser import checked_browser
from stack_oracle_compose import StepError, tag
from stack_oracle_deploy import load_core
from stack_oracle_up import git

if TYPE_CHECKING:
    from stack_oracle import Run

#: Образы публикации — по порядку отправки; образы выката (`IMAGES` ядра) среди них все (A1919).
ROLES = ("backend", "web", "browser")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
#: Попыток одной отправки и пауза между ними, секунды: повтор push той же метки безвреден.
ATTEMPTS, PAUSE = 3, 10.0


class Image(NamedTuple):
    """Образ списка публикации: роль, метка прогона, путь в реестре и Id проверенного."""

    role: str
    source: str
    path: str
    ident: str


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


def checked_list(run: Run, core: ModuleType, sources: Mapping[str, str]) -> list[Image]:
    """A1914: список целиком до первой метки и отправки — каждый образ выката в нём есть, путей
    ядра от `origin` клона по одному на образ, каждый образ на машине; Id — проверенного. Иное —
    красное со всеми причинами, ничего не отправлено."""
    try:
        paths = core.image_paths(git("remote", "get-url", "origin"), tuple(sources))
    except core.RefusedError as refused:
        raise StepError(f"адрес origin клона: {refused}") from None
    needed = [name.removesuffix("_IMAGE").lower() for name in core.IMAGES]
    wrong = [
        f"выкат ждёт образ {role}, в списке публикации его нет"
        for role in needed
        if role not in sources
    ]
    if [path.rpartition("-")[2] for path in paths] != list(sources):
        wrong.append(f"пути не по одному на образ {', '.join(sources)}")
    idents = {}
    for role, source in sources.items():
        try:
            idents[role] = image_id(run, source)
        except StepError as failure:
            wrong.append(f"образ {role}: {failure}")
    if wrong:
        raise StepError(f"список образов: {'; '.join(wrong)}; ничего не отправлено")
    return [
        Image(role, source, path, idents[role])
        for (role, source), path in zip(sources.items(), paths, strict=True)
    ]


def send(run: Run, label: str) -> None:
    """A1916: push метки — до `ATTEMPTS` попыток с паузой; последняя не вышла — красное."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            run.docker("push", label, limit="push")
        except StepError as failure:
            if attempt == ATTEMPTS:
                raise StepError(f"{label}: {failure}; попыток {ATTEMPTS}") from None
            tries = f"попытка {attempt} из {ATTEMPTS} не удалась, повтор через {PAUSE:g} с"
            say(f"публикация: {label} — {tries}")
            sleep(PAUSE)
        else:
            return


def push_one(run: Run, image: Image, sha: str) -> str:
    """Образ прогона под меткой `<путь>:<SHA>` — в реестр; Id после push — тот же; ответ —
    дайджест реестра."""
    label = f"{image.path}:{sha}"
    run.docker.images.append(label)
    run.docker("image", "tag", image.source, label, limit="docker")
    send(run, label)
    if image_id(run, label) != image.ident:
        raise StepError(f"{label}: Id после push — не Id проверенного")
    show = ("image", "inspect", "--format", "{{json .RepoDigests}}", label)
    digests = json.loads(str(run.docker(*show, limit="docker")) or "[]") or []
    found = [d.split("@", 1)[1] for d in digests if d.startswith(f"{image.path}@")]
    if len(found) != 1 or not DIGEST.fullmatch(found[0]):
        raise StepError(f"{label}: дайджеста реестра нет")
    return str(found[0])


def push_all(run: Run, images: Sequence[Image], sha: str) -> list[tuple[str, str, str]]:
    """Образы списка по порядку: роль, путь и дайджест; сбой — красное с ушедшими до него."""
    found: list[tuple[str, str, str]] = []
    for image in images:
        try:
            found.append((image.role, image.path, push_one(run, image, sha)))
        except StepError as failure:
            sent = ", ".join(role for role, _, _ in found) or "ничего"
            why = f"до сбоя отправлено: {sent}; дайджесты не объявлены"
            raise StepError(f"{failure}; {why}") from None
    return found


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
        core = load_core(run)
        made = (run.image, tag(run, "web"), checked_browser(run))
        images = checked_list(run, core, dict(zip(ROLES, made, strict=True)))
        lines = report(push_all(run, images, sha), sha, os.environ)
    except (StepError, OSError, KeyError, ValueError) as failure:
        say(run.docker.masked(f"публикация — КРАСНОЕ: {failure}"))
        return 1
    for line in lines:
        say(f"публикация — ок: {line}")
    return 0
