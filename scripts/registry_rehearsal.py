"""Репетиция по реестру (6в-5, К4; A180, третья строка; план 6в, срез 4): после публикации, в
джобе `publish` на push в main, — образы из реестра и на них репетиция скрипта выката путём выката
на сервер. `env-init` и файл владельца с выдуманными значениями; `up --rehearsal` с обоими
дайджестами итога публикации — `docker pull` по метке SHA со сверкой дайджестов, канарейка — по
правилу репетиции, в Telegram запроса нет; образ browser выкату пока не нужен — он скачивается по
дайджесту до первого `up` (Ч4.7а3, A1917); `verify`; проверочная строка, копия, снос базы и
восстановление по рецепту памятки — строка та же; обрыв посреди `up` — `SIGKILL` процесса выката
после строки копии — и повтор той же команды: метка устаревшая снята, выкат доведён, метки «идёт
выкат» нет. Только на машине CI на push в main; от root — `sudo -n`, значения — окружением (A183);
уборка — и на красном, причина красного до уборки не теряется.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import IO

from oracle_guard import say
from stack_oracle import Run
from stack_oracle_check import DEPLOY, HELPER, INCOMING, OWNER, free_slot, must, root, sudo
from stack_oracle_compose import StepError, web_address
from stack_oracle_deploy import load_core
from stack_oracle_docker import Docker
from stack_oracle_observe import READ_ROW, ROW, UP_DONE, database, plant, restore
from stack_oracle_publish import ROLES as PUBLISHED
from stack_oracle_publish import place_refusal
from stack_oracle_up import CLONE, FIRST, NAMES, UP_LIMIT, deploy, files, git, green, ran, teardown

NAME = "ai-geo-audit-registry"
ROLES = {"BACKEND_IMAGE": ("api", "worker"), "WEB_IMAGE": ("web",)}
PULLED = "образы backend и web: скачаны по метке SHA, дайджесты сверены"
SKIPPED = "канарейка: пропуск — на репетиции нет адреса заглушки"
COPIED = "копия базы: "
RUNNING = re.compile(r"идёт выкат: процесс (\d+) с ")
STALE = "устаревшая метка: процесс {} с "
NO_UP = "выката нет"
#: Опрос `last` до строки копии и ожидание дочерних процессов оборванного `up`, секунды.
POLL, SETTLE = 0.5, 600


def published(core: ModuleType, env: Mapping[str, str]) -> tuple[str, tuple[str, ...]]:
    """SHA и дайджесты публикации, по порядку её образов, — из окружения шага: SHA — тот, на
    котором стоит клон."""
    sha = env.get("PUBLISHED_SHA", "")
    names = [f"{role.upper()}_DIGEST" for role in PUBLISHED]
    digests = tuple(env.get(name, "") for name in names)
    problems = [] if core.SHA_RE.fullmatch(sha) else ["PUBLISHED_SHA — не 40 знаков hex"]
    for name, digest in zip(names, digests, strict=True):
        if not core.DIGEST_RE.fullmatch(digest):
            problems.append(f"{name} — не sha256:<64 знака hex>: публикации не было")
    if not problems and git("rev-parse", "HEAD") != sha:
        problems.append("SHA клона — не SHA публикации")
    if problems:
        raise StepError("вход: " + "; ".join(problems))
    return sha, digests


def references(core: ModuleType, digests: tuple[str, ...]) -> tuple[dict[str, str], str]:
    """Ссылки по дайджесту: образы выката — по именам строк файла сервера, и образ browser отдельно;
    путь — ядром выката от `origin` клона, как у `up` на сервере."""
    try:
        paths = core.image_paths(git("remote", "get-url", "origin"), PUBLISHED)
    except core.RefusedError as refused:
        raise StepError(f"адрес origin клона: {refused}") from None
    *ours, browser = [f"{path}@{digest}" for path, digest in zip(paths, digests, strict=True)]
    return dict(zip(ROLES, ours, strict=True)), browser


def in_registry(run: Run, ref: str) -> None:
    """A1917: образ browser скачивается из реестра по дайджесту — публикация третьего образа
    состоялась; не скачался — красное до корней и первого `up`."""
    try:
        run.docker("pull", ref, limit="push")
    except StepError as failure:
        raise StepError(f"образ browser: {failure}") from None


def serve(place: Path) -> tuple[subprocess.Popen[bytes], int]:
    """Заглушка чужого стека на петле: адрес здоровья для файла владельца — каталог без файлов
    отвечает 200."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = int(probe.getsockname()[1])
    argv = [sys.executable, "-I", "-m", "http.server", "--bind", "127.0.0.1"]
    server = subprocess.Popen(  # noqa: S603 — свой интерпретатор, без оболочки
        [*argv, "--directory", str(place), str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(40):
        with socket.socket() as knock:
            if knock.connect_ex(("127.0.0.1", port)) == 0:
                return server, port
        time.sleep(0.25)
    server.kill()
    raise StepError("заглушка чужого стека не ответила за 10 с")


def on_digests(run: Run, refs: dict[str, str]) -> list[str]:
    """Контейнеры стека — на образах по дайджесту: Id образа контейнера равен Id ссылки."""
    wrong = []
    for name, ref in refs.items():
        want = run.docker("image", "inspect", "--format", "{{.Id}}", ref, limit="docker").strip()
        for container in [n for n in NAMES if any(f"-{r}-" in n for r in ROLES[name])]:
            got = run.docker("inspect", "--format", "{{.Image}}", container, limit="docker")
            if got.strip() != want:
                wrong.append(f"{container}: образ — не {name} по дайджесту")
    return wrong


def first_up(run: Run, refs: dict[str, str], args: tuple[str, ...], said: list[str]) -> None:
    """Первый выкат на чистой машине — образы из реестра по метке и дайджесту, канарейка —
    пропуск; `verify` — «ок»."""
    code, rows, last = deploy(said, "up", *args, limit=UP_LIMIT)
    ran("первый up", code, last)
    wrong = [f"нет «{text}»" for text in (FIRST, PULLED, SKIPPED, UP_DONE) if text not in rows]
    if wrong := wrong + on_digests(run, refs):
        raise StepError(f"первый up: {'; '.join(wrong)}")
    green("первый up", said)


def second_up(refs: dict[str, str], args: tuple[str, ...], said: list[str]) -> None:
    """Второй `up` того же SHA — копия базы с проверочной строкой; строка «выкат» — по
    дайджестам и с копией."""
    code, rows, last = deploy(said, "up", *args, limit=UP_LIMIT)
    ran("второй up", code, last)
    history, _copies = files()
    row = history[-1] if history else {}
    want = {"outcome": "выкат", "backend": refs["BACKEND_IMAGE"], "web": refs["WEB_IMAGE"]}
    wrong = [] if UP_DONE in rows else [f"нет «{UP_DONE}»"]
    if {key: row.get(key) for key in want} != want or not row.get("copy"):
        wrong.append("последняя строка истории — не «выкат» по дайджестам с копией")
    if wrong:
        raise StepError(f"второй up: {'; '.join(wrong)}")


def lock_line(said: list[str]) -> tuple[str, str]:
    """`deploy.py last`: весь вывод и последняя строка — состояние замка."""
    done = sudo(DEPLOY, "last")
    must(done, "last")
    said.append(done.stdout)
    return done.stdout, (done.stdout.strip().splitlines() or [""])[-1]


def start_up(args: tuple[str, ...], out: IO[bytes]) -> subprocess.Popen[bytes]:
    """`up` в фоне от root — как `sudo` шага, вывод — в файл."""
    command = ["sudo", "-n", "--preserve-env=GITHUB_ACTIONS", "python3", "-I", DEPLOY, "up"]
    return subprocess.Popen(  # noqa: S603 — список без оболочки, значения — окружением
        [*command, *args], stdout=out, stderr=subprocess.STDOUT
    )


def midway(started: subprocess.Popen[bytes], said: list[str]) -> str:
    """Pid процесса выката, когда в журнале хода уже есть строка копии, а замок держится."""
    deadline = time.monotonic() + UP_LIMIT
    while time.monotonic() < deadline:
        if started.poll() is not None:
            raise StepError(f"обрыв: up закончился до строки копии — код {started.returncode}")
        shown, last = lock_line([])
        if (found := RUNNING.match(last)) and COPIED in shown:
            said.append(shown)
            return found[1]
        time.sleep(POLL)
    raise StepError(f"обрыв: строки «{COPIED}…» нет за {UP_LIMIT} с")


def children(pid: str) -> list[str]:
    """Дочерние процессы `up` до обрыва — их доживание ждёт `settle`."""
    done = subprocess.run(  # noqa: S603 — список без оболочки
        ["pgrep", "-P", pid], capture_output=True, text=True, check=False
    )
    return done.stdout.split()


def descendants(pid: str) -> list[str]:
    """Все потомки процесса — дети, их дети и дальше: при `use_pty` между `sudo` и командой стоит
    процесс-монитор `sudo` (вывод по описанию `use_pty`, не проба)."""
    found, queue = list[str](), [pid]
    while queue:
        kids = children(queue.pop())
        found += kids
        queue += kids
    return found


def settle(pids: list[str]) -> None:
    """Дочерние процессы оборванного `up` — `docker compose` и разовые — доживают сами: повтор
    ждёт их, а не спорит с ними за стек."""
    deadline = time.monotonic() + SETTLE
    while pids and time.monotonic() < deadline:
        argv = ["ps", "-p", ",".join(pids)]
        if subprocess.run(argv, capture_output=True, check=False).returncode:  # noqa: S603
            return
        time.sleep(POLL)
    if pids:
        raise StepError(f"обрыв: дочерние процессы up живы через {SETTLE} с")


def broken_up(run: Run, args: tuple[str, ...], said: list[str]) -> str:
    """Обрыв посреди `up` после копии — `SIGKILL` процесса выката, метка остаётся устаревшей;
    повтор той же команды снимает её и доводит выкат; метки «идёт выкат» нет, строка та же.
    Сигнал — только pid из замка, который потомок нашего `sudo`; запасной путь на красном —
    `kill` дерева нашего `sudo`, чужие процессы скрипта выката не задеты."""
    with tempfile.TemporaryFile() as out:
        started = start_up(args, out)
        try:
            pid = midway(started, said)
            if pid not in descendants(str(started.pid)):
                mine = f"не потомок нашего sudo {started.pid}, kill не шлю"
                raise StepError(f"обрыв: процесс {pid} из замка — {mine}")
            waited = children(pid)
            must(root("kill", "-KILL", pid), "обрыв: kill")
            started.wait(timeout=30)
            settle(waited)
        finally:
            if started.poll() is None:
                root("kill", "-KILL", *descendants(str(started.pid)), str(started.pid))
                started.wait(timeout=30)
            out.seek(0)
            said.append(out.read().decode("utf-8", "replace"))
    if not (state := lock_line(said)[1]).startswith(STALE.format(pid)):
        raise StepError(f"обрыв: замок — «{state}», а не устаревшая метка процесса {pid}")
    code, rows, last = deploy(said, "up", *args, limit=UP_LIMIT)
    ran("повтор после обрыва", code, last)
    wrong = [] if any(r.startswith(STALE.format(pid)) for r in rows) else ["метка не снята"]
    wrong += [] if UP_DONE in rows else [f"нет «{UP_DONE}»"]
    wrong += [] if (state := lock_line(said)[1]) == NO_UP else [f"замок после — «{state}»"]
    wrong += [] if database(run, READ_ROW) == ROW else ["проверочной строки нет"]
    if wrong:
        raise StepError(f"повтор после обрыва: {'; '.join(wrong)}")
    green("повтор после обрыва", said)
    return f"процесс снят после копии, метка устаревшая; повтор — метка снята, {UP_DONE}"


def rehearse(run: Run, core: ModuleType, sha: str, digests: tuple[str, ...]) -> str:
    """Образ browser из реестра, корни, `env-init`, файл владельца, пять `up` по реестру — с
    восстановлением и обрывом, поиск значений; уборка — стек, тома, корни, заглушка чужого стека и
    образы — и на красном."""
    refs, browser = references(core, digests)
    labels = [ref.partition("@")[0] + f":{sha}" for ref in refs.values()]
    run.docker.images.extend([*refs.values(), browser, *labels])  # уборка — и скачанного `up`
    args = ("--rehearsal", sha, "--backend-digest", digests[0], "--web-digest", digests[1])
    port, subnet = free_slot(run, "registry")
    start = set(run.docker("volume", "ls", "-q", limit="docker").split())
    red, said = "", list[str]()
    with tempfile.TemporaryDirectory() as place:
        server, neighbor = serve(Path(place))
        try:
            in_registry(run, browser)
            must(sudo(HELPER, "roots", env={"NB_DECLARED_PORT": str(neighbor)}), "корни сервера")
            must(sudo(DEPLOY, "env-init"), "env-init")
            values = OWNER | {"WEB_PORT": str(port), "FRONT_SUBNET": subnet}
            values |= {"WEB_ADDRESS": web_address(subnet)}
            values |= {"NEIGHBOR_HEALTH_URLS": f"http://127.0.0.1:{neighbor}/"}
            must(sudo(HELPER, "owner", env=values), "файл владельца")
            must(sudo(DEPLOY, "put-secret", INCOMING), "put-secret")
            first_up(run, refs, args, said)
            plant(run)
            second_up(refs, args, said)
            restored = restore(run, core, args, said)
            broken = broken_up(run, args, said)
            leaks = sudo(HELPER, "leaks", data="\n".join(said))
            must(leaks, "поиск значений")
            if leaks.stdout.strip() != "0":
                raise StepError(f"значения в выводе, истории или журнале: {leaks.stdout.strip()}")
        except StepError as failure:
            red = f"{failure}; "
            raise
        finally:
            server.kill()
            server.wait(timeout=10)
            left = teardown(run, refs, start) + [f"образ {i}" for i in run.docker.cleanup()]
            if left:
                raise StepError(f"{red}уборка: не снято — {', '.join(left)}")
    return (
        f"образ browser — скачан по дайджесту; первый up — копии нет, {PULLED}, контейнеры на них, "
        "канарейка — пропуск, verify — ок; "
        f"второй — копия, строка «выкат» по дайджестам; восстановление — {restored}; обрыв — "
        f"{broken}; значений в выводе — 0"
    )


def main() -> int:
    env = dict(os.environ)
    if why := place_refusal(env):
        say(f"репетиция по реестру: отказ — {why}")
        return 1
    run = Run(Docker(), CLONE, NAME, "registry", {})
    try:
        core = load_core(run)
        sha, digests = published(core, env)
        line = rehearse(run, core, sha, digests)
    except StepError as failure:
        say(f"репетиция по реестру — КРАСНОЕ: {run.docker.masked(str(failure))}")
        return 1
    say(f"репетиция по реестру — ок: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
