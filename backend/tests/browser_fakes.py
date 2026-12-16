"""Подставной Docker службы браузера поверх `FakeRunner` — для тестов выката, сброса и стека:
команды единицы сброса (`compose ps … browser`, пересоздание с ключом, `docker inspect` старых Id,
`docker ps` по меткам) и профилей выката (`docker create`, `docker cp` из созданного контейнера,
`docker rm` созданного, `apparmor_parser` и список профилей ядра). Без Docker и без сети.

`make_ctx` даёт этот исполнитель каждому контексту выката: `up` поднимает `browser` путём сброса и
берёт профили из образа; `browser_server` готовит том `render-state` и профиль в образе.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import importlib.util
import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import deploy_records as rec
import pytest
from deploy_fakes import ROOT, FakeRunner, forbidden, inspected, tool, without_images

#: Проект compose и служба; контейнер службы — имя по правилу compose.
PROJECT, SERVICE = "ai-geo-audit", "browser"
BROWSER = f"{PROJECT}-{SERVICE}-1"
#: Метки compose — по ним живой контейнер службы виден и без ответа `ps`.
PROJECT_LABEL, SERVICE_LABEL = "com.docker.compose.project", "com.docker.compose.service"
#: Отказ `docker compose ps` — выдуман по виду ответа демона.
PS_REFUSED = "Error response from daemon: (выдумано)\n"
#: Разделители JSON записей машины — как у `deploy_fakes.ours_line`.
SEP = (",", ":")
#: Файлы профилей в образе browser — выдуманные байты по виду профилей.
SECCOMP = json.dumps({"defaultAction": "SCMP_ACT_ERRNO", "syscalls": []}).encode() + b"\n"
APPARMOR = b"profile ai-geo-audit-browser flags=(attach_disconnected) {\n  userns,\n}\n"
#: Загруженные профили AppArmor ядра — файл securityfs, строка «имя (режим)».
PROFILES = "/sys/kernel/security/apparmor/profiles"
#: Отказы `docker cp` без файла и `apparmor_parser` — выдуманы по виду ответов.
NO_FILE = "Error response from daemon: Could not find the file {} in container {}\n"
PARSER_REFUSED = "apparmor_parser: (выдумано)\n"
#: Доводы `docker create` со значением: следующее слово — не образ.
CREATE_VALUED = frozenset({"--name", "--network", "--entrypoint", "--pull", "--user", "-u"})
#: Доводы compose со значением: следующее слово — не имя сервиса.
VALUED = frozenset(
    {"--wait-timeout", "--timeout", "-t", "--scale", "--pull", "--name", "--entrypoint", "-e"}
    | {"--env", "-u", "--user", "-w", "--workdir", "-l", "--label", "-p", "--publish", "-v"}
)


@functools.cache
def reset_tool() -> ModuleType:
    """Единица сброса по пути файла — при вызове: модуля нет — падает тест, а не сбор."""
    path = ROOT / "deploy" / "render_reset.py"
    spec = importlib.util.spec_from_file_location("render_reset", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"единица сброса не загружается: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["render_reset"] = module
    spec.loader.exec_module(module)
    return module


def compose_tail(argv: tuple[str, ...]) -> tuple[str, ...] | None:
    """Команда compose нашего проекта после имени проекта и файлов; иная команда — `None`."""
    if argv[:4] != ("docker", "compose", "--project-name", PROJECT):
        return None
    at = 4
    while argv[at : at + 1] == ("--file",):
        at += 2
    return argv[at:]


def named(tail: tuple[str, ...]) -> list[str]:
    """Слова команды compose без доводов и их значений: сервисы `up`, сервис и команда `run`."""
    names, words = [], iter(tail[1:])
    for word in words:
        if word in VALUED:
            next(words, None)
        elif not word.startswith("-"):
            names.append(word)
    return names


def is_recreate(argv: tuple[str, ...]) -> bool:
    """Пересоздание службы: `compose up` с `browser` в списке сервисов."""
    tail = compose_tail(argv)
    return bool(tail) and tail[0] == "up" and SERVICE in named(tail)


def key_of(env: dict[str, str]) -> bytes | None:
    """Ключ поколения из окружения процесса compose — 16 байт hex; иначе `None`."""
    raw = env.get(reset_tool().KEY_ENV, "")
    try:
        key = bytes.fromhex(raw)
    except ValueError:
        return None
    return key if len(key) == 16 else None


def ready_key(ready: Path) -> bytes:
    """Ключ из «готово»: 16 байт hex и перевод строки."""
    key = bytes.fromhex(ready.read_text(encoding="ascii").strip())
    assert len(key) == 16
    return key


def running(line: str) -> bool:
    return bool(json.loads(line)["state"]["Running"])


def as_item(line: str) -> dict[str, Any]:
    """Карта контейнера для шаблона `docker inspect --format` из записи машины."""
    raw = json.loads(line)
    return {
        "Id": raw["id"],
        "Name": raw["name"],
        "State": raw["state"],
        "RestartCount": raw["restarts"],
        "Image": raw["image"],
        "Config": {"Labels": raw["labels"], "Image": raw["image"], "Env": []},
        "HostConfig": {"Memory": raw["memory"], "PortBindings": raw["ports"]},
    }


def inspect_args(argv: tuple[str, ...]) -> tuple[str | None, list[str]]:
    """Шаблон и Id команды `docker inspect` или `docker container inspect`."""
    words = iter(argv[2:] if argv[1] == "inspect" else argv[3:])
    template, ids = None, []
    for word in words:
        if word in ("--format", "-f"):
            template = next(words)
        elif word.startswith("--format="):
            template = word.partition("=")[2]
        elif word == "--type":
            next(words)
        elif not word.startswith("-"):
            ids.append(word)
    return template, ids


class ResetRunner(FakeRunner):
    """Подставной Docker единицы сброса поверх `FakeRunner`: `compose ps … browser` и пересоздание
    `browser` — по контейнерам машины с метками compose; `docker inspect` — шаблоном формата над
    картой контейнера; `docker ps` с фильтром меток. Прочее — записи `FakeRunner`.

    `compose_ps` — ответ `ps` вместо машины; `linger` — сколько вызовов `inspect` старые Id ещё
    находятся после пересоздания; `inspect_answer` — ответ `inspect` старых Id вместо машины (`{}` —
    первый старый Id); `keys` — ключ из окружения каждого пересоздания (hex, как дал
    compose); `ready` — файл «готово» тома: был ли он, пока `inspect` находил старый Id, — в
    `ready_while_old`. Команда compose без образов в окружении — отказ, как у `FakeRunner`: и
    `BROWSER_IMAGE` наложения compose подставляет при любой команде проекта."""

    def __init__(self, lines: list[str]) -> None:
        super().__init__(lines)
        self.compose_ps: tuple[int, str, str] | None = None
        self.linger = 0
        self.inspect_answer: tuple[int, str, str] | None = None
        self.old: list[str] = []
        self.keys: list[str] = []
        self.raised: list[str] = []
        self.up_code = 0
        self.healthy = True
        self.on_recreate: Callable[[], None] | None = None
        self.ready: Path | None = None
        self.ready_while_old: list[bool] = []

    def become(self, lines: list[str]) -> None:
        """Машина к следующей команде; Id контейнеров службы копятся — `inspect` старых Id после
        их ухода отвечает «нет такого», как docker."""
        super().become(lines)
        self.everything = getattr(self, "everything", set()) | set(self.browsers())

    def run(self, argv, *, timeout: float = 30.0, env=None, stdin=None, stdout=None):
        argv = tuple(argv)
        tail = compose_tail(argv)
        if tail and tail[0] in ("ps", "up") and SERVICE in named(tail):
            self.note(argv, env, stdin, timeout)
            if without_images(argv, env) or not (env or {}).get("BROWSER_IMAGE"):
                return tool.Result(1, "", rec.NO_IMAGES)
            return self.answer_ps(tail) if tail[0] == "ps" else self.recreate(tail, env or {})
        # `docker inspect` — команда единицы; `docker container inspect` снимка и сверки выката
        # отвечает `FakeRunner` по своим записям.
        if argv[:2] == ("docker", "inspect") and set(inspect_args(argv)[1]) & self.everything:
            self.note(argv, env, stdin, timeout)
            return self.inspect(argv)
        if argv[:2] == ("docker", "ps") and "--filter" in argv:
            self.note(argv, env, stdin, timeout)
            return self.filtered(argv)
        return super().run(argv, timeout=timeout, env=env, stdin=stdin, stdout=stdout)

    def note(self, argv: tuple[str, ...], env: Any, stdin: Any, timeout: float) -> None:
        self.calls.append((argv, dict(env or {})))
        if self.watch is not None:
            self.seen.append(self.watch.read_bytes() if self.watch.exists() else None)
        self.stdins.append(stdin)
        self.timeouts.append(timeout)
        if rule := forbidden(argv, self.ours):
            raise AssertionError(f"запрещённая команда ({rule}): {' '.join(argv[:3])}")

    def browsers(self) -> list[str]:
        """Id контейнеров службы на машине — по меткам compose."""
        return [
            key
            for key, line in self.lines.items()
            if json.loads(line)["labels"].get(PROJECT_LABEL) == PROJECT
            and json.loads(line)["labels"].get(SERVICE_LABEL) == SERVICE
        ]

    def answer_ps(self, tail: tuple[str, ...]) -> Any:
        if not {"-q", "--quiet"} & set(tail):
            raise AssertionError("compose ps без -q: ответ — таблица, а не Id")
        if self.compose_ps is not None:
            return tool.Result(*self.compose_ps)
        every = bool({"-a", "--all"} & set(tail))
        found = [key for key in self.browsers() if every or running(self.lines[key])]
        return tool.Result(0, "".join(f"{key}\n" for key in found), "")

    def recreate(self, tail: tuple[str, ...], env: dict[str, str]) -> Any:
        """`compose up … browser`: новый контейнер с новым Id и образом `BROWSER_IMAGE` окружения
        compose, окружение — как у прежнего контейнера службы (запись сверки `envs`), ключ
        поколения — из окружения compose; старые остаются ещё `linger` вызовов `inspect`. `--wait`
        при нездоровой службе — код 1, как у compose."""
        self.keys.append(env.get(reset_tool().KEY_ENV, ""))
        if self.on_recreate is not None:
            self.on_recreate()
        if self.up_code:
            return tool.Result(self.up_code, "", f"container {BROWSER} exited (1)\n")
        self.old = self.browsers()
        number = len(self.raised) + 1
        health = "healthy" if self.healthy else "unhealthy"
        ref = env.get("BROWSER_IMAGE", "")
        line = rec.inspect_line(BROWSER, PROJECT, health=health, image=ref)
        new = rec.cid(f"browser-generation-{number}")
        line = rec.vary(line, id=new)
        prior = next((key for key in reversed(self.old) if key in self.envs), None)
        if prior is not None:
            node = json.loads(self.envs[prior])
            given = f"{reset_tool().KEY_ENV}="
            rows = [row for row in node["env"] if not row.startswith(given)]
            node |= {"id": new, "env": [*rows, given + env.get(reset_tool().KEY_ENV, "")]}
            self.envs[new] = json.dumps(node, separators=SEP)
        self.images.setdefault(ref, (0, "sha256:" + rec.cid(ref) + "\n"))
        self.raised.append(new)
        self.everything |= {*self.old, self.raised[-1]}
        self.become([*self.lines.values(), line])
        if not self.healthy and "--wait" in tail:
            return tool.Result(1, "", f"container {BROWSER} is unhealthy\n")
        return tool.Result(0, "", "")

    def inspect(self, argv: tuple[str, ...]) -> Any:
        template, ids = inspect_args(argv)
        if self.inspect_answer is not None:
            code, out, err = self.inspect_answer
            return tool.Result(code, out, err.format(ids[0]))
        asked_old = [key for key in ids if key in self.old and key in self.lines]
        if asked_old and self.linger > 0:
            self.linger -= 1
            if self.ready is not None:
                self.ready_while_old.append(os.path.lexists(self.ready))
        elif asked_old:
            self.become([line for key, line in self.lines.items() if key not in asked_old])
        found = [key for key in ids if key in self.lines]
        lost = [key for key in ids if key not in self.lines]
        err = "".join(f"error: no such object: {key}\n" for key in lost)  # docker 29.9.3, проба
        if template is None:
            out = json.dumps([as_item(self.lines[key]) for key in found], indent=4) + "\n"
            return tool.Result(int(bool(lost)), out, err)
        rows = [inspected(template, as_item(self.lines[key])) for key in found]
        out = "".join(row + "\n" for row in rows if row is not None)
        return tool.Result(int(bool(lost) or None in rows), out, err)

    def filtered(self, argv: tuple[str, ...]) -> Any:
        """`docker ps --filter label=…` по меткам контейнеров машины; без `--all` — запущенные."""
        values = [argv[at + 1] for at, word in enumerate(argv) if word == "--filter"]
        pairs = [v.removeprefix("label=").split("=", 1) for v in values if v.startswith("label=")]
        labels = dict(pairs)
        every = "-a" in argv or "--all" in argv
        found = [
            key
            for key, line in self.lines.items()
            if all(json.loads(line)["labels"].get(k) == v for k, v in labels.items())
            and (every or running(line))
        ]
        return tool.Result(0, "".join(f"{key}\n" for key in found), "")


class DeployRunner(ResetRunner):
    """`ResetRunner` и команды профилей выката: `docker create` (контейнер не запускается),
    `docker cp` файла из созданного контейнера на хост, `docker rm` созданного, `apparmor_parser`
    и список загруженных профилей ядра. `files` — файлы образа browser по пути внутри; `made` —
    созданные контейнеры: имя, Id и образ; `alive` — имена и Id ещё не снятых; `loads` — ядро
    берёт профиль после удачного `apparmor_parser`. `systemctl` единицы сброса: `enabled` и
    `active` — включённые и запущенные единицы, `systemctl_answers` — ответ глагола вместо
    своего; юниты стены хоста (Ч4.1в) — у модели машины `host`."""

    def __init__(self, lines: list[str]) -> None:
        super().__init__(lines)
        self.files: dict[str, bytes] = {}
        self.made: list[tuple[str, str, str]] = []
        self.alive: set[str] = set()
        self.parser_code = 0
        self.loads = True
        self.loaded: set[str] = set()
        self.enabled: set[str] = set()
        self.active: set[str] = set()
        self.systemctl_answers: dict[str, tuple[int, str, str]] = {}

    def run(self, argv, *, timeout: float = 30.0, env=None, stdin=None, stdout=None):
        argv = tuple(argv)
        verb, rest = docker_verb(argv)
        targets = {word for word in rest if not word.startswith("-")}
        mine = verb == "rm" and bool(targets) and targets <= self.alive
        if verb in ("create", "cp") or mine:
            self.note(argv, env, stdin, timeout)
            verbs = {"create": self.create, "cp": self.copy, "rm": self.remove}
            return verbs[verb](rest)
        if argv[:1] == ("apparmor_parser",) or argv == ("cat", PROFILES):
            self.note(argv, env, stdin, timeout)
            return self.parse(argv, stdin) if argv[0] == "apparmor_parser" else self.profiles()
        if argv[:1] == ("systemctl",) and not any("ai-geo-audit-wall" in word for word in argv):
            self.note(argv, env, stdin, timeout)
            return self.systemd(argv[1:])
        return super().run(argv, timeout=timeout, env=env, stdin=stdin, stdout=stdout)

    def systemd(self, args: tuple[str, ...]) -> Any:
        """`systemctl`: перечитка, `enable --now` (включена и запущена), `is-enabled` и
        `is-active` с кодами systemd; иное — красное в момент вызова."""
        verb = args[0]
        if verb in self.systemctl_answers:
            return tool.Result(*self.systemctl_answers[verb])
        if args == ("daemon-reload",):
            return tool.Result(0, "", "")
        if args[:2] == ("enable", "--now") and len(args) == 3:
            self.enabled.add(args[2])
            self.active.add(args[2])
            return tool.Result(0, "", "")
        if verb == "is-enabled" and len(args) == 2:
            on = args[1] in self.enabled
            return tool.Result(0 if on else 1, "enabled\n" if on else "disabled\n", "")
        if verb == "is-active" and len(args) == 2:
            on = args[1] in self.active
            return tool.Result(0 if on else 3, "active\n" if on else "inactive\n", "")
        raise AssertionError("systemctl без записи: " + " ".join(args))

    def create(self, rest: tuple[str, ...]) -> Any:
        name, ref, words = "", "", iter(rest)
        for word in words:
            if word == "--name":
                name = next(words)
            elif word.startswith("--name="):
                name = word.partition("=")[2]
            elif word in CREATE_VALUED:
                next(words, None)
            elif not word.startswith("-") and not ref:
                ref = word
        made = rec.cid(f"created-{len(self.made) + 1}")
        self.made.append((name, made, ref))
        self.alive |= {made} | ({name} if name else set())
        return tool.Result(0, made + "\n", "")

    def copy(self, rest: tuple[str, ...]) -> Any:
        source, dest = [word for word in rest if not word.startswith("-")]
        container, _, inside = source.partition(":")
        if dest == "-":
            raise AssertionError("docker cp в поток: вывод строкой портит байты — файл профиля")
        if container not in self.alive:
            lost = f"Error response from daemon: No such container: {container}\n"
            return tool.Result(1, "", lost)
        if inside not in self.files:
            return tool.Result(1, "", NO_FILE.format(inside, container))
        path = Path(dest) / Path(inside).name if Path(dest).is_dir() else Path(dest)
        path.write_bytes(self.files[inside])
        return tool.Result(0, "", "")

    def remove(self, rest: tuple[str, ...]) -> Any:
        gone = {word for word in rest if not word.startswith("-")}
        for name, made, _ref in self.made:
            if gone & {name, made}:
                self.alive -= {name, made}
        return tool.Result(0, "".join(f"{word}\n" for word in sorted(gone)), "")

    def parse(self, argv: tuple[str, ...], stdin: Any) -> Any:
        """`apparmor_parser`: профиль — на входе или файлом последним доводом."""
        if self.parser_code:
            return tool.Result(self.parser_code, "", PARSER_REFUSED)
        text = stdin if isinstance(stdin, bytes) else Path(argv[-1]).read_bytes()
        if self.loads and (found := re.search(rb"^profile (\S+)", text, re.MULTILINE)):
            self.loaded.add(found[1].decode())
        return tool.Result(0, "", "")

    def profiles(self) -> Any:
        rows = ["docker-default (enforce)", *(f"{name} (enforce)" for name in sorted(self.loaded))]
        return tool.Result(0, "".join(f"{row}\n" for row in rows), "")


def docker_verb(argv: tuple[str, ...]) -> tuple[str | None, tuple[str, ...]]:
    """Глагол команды docker и её доводы: `docker cp …` и `docker container cp …` — одно; иная
    команда — `None`."""
    if argv[:1] != ("docker",) or len(argv) < 2:
        return None, ()
    if argv[1] == "container" and len(argv) > 2:
        return argv[2], argv[3:]
    return argv[1], argv[2:]


def browser_server(ctx: Any, monkeypatch: pytest.MonkeyPatch, state: Path) -> None:
    """Сервер со службой браузера: том `render-state` — каталог 700 `state`, владелец «готово» —
    пользователь прогона вместо UID worker; в образе browser — годный профиль seccomp, отпечаток
    выката — его sha256 (профиля AppArmor выкату не нужно, пока `APPARMOR_SHA256` — `None`); опрос
    единицы сброса — без пауз; каталог единиц systemd — временный."""
    rr = reset_tool()
    ctx.worker_owner = (os.getuid(), os.getgid())
    units = state.parent / "systemd-system"
    ctx.paths = dataclasses.replace(ctx.paths, render_state=state, units=units)
    state.mkdir(mode=0o700)
    units.mkdir(mode=0o755)
    ctx.runner.ready = state / rr.READY
    ctx.runner.files = {tool.browser_up.SECCOMP_IN_IMAGE: SECCOMP}
    monkeypatch.setattr(tool.browser_up, "SECCOMP_SHA256", hashlib.sha256(SECCOMP).hexdigest())
    monkeypatch.setattr(rr, "POLL", 0.0)
