"""Репетиция по реестру (6в-5, К4; A180, третья строка) без Docker, root и сети: подставная
машина отвечает за `sudo` и `root` шагов, за `docker` прогона и за `up` в фоне. Порядок —
корни, `env-init`, файл владельца, `up` по обоим дайджестам, `verify`, проверочная строка, второй
`up` с копией, восстановление по памятке, обрыв `SIGKILL` после строки копии и повтор; суд
строк; уборка — и на красном, причина красного не теряется. Модули `scripts/` лежат вне пакета."""

from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from typing import IO, Any

import dbtools
import pytest
from deploy_fakes import tool

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
reh = importlib.import_module("registry_rehearsal")
up_mod = importlib.import_module("stack_oracle_up")
obs_mod = importlib.import_module("stack_oracle_observe")
check = importlib.import_module("stack_oracle_check")

SHA = "a" * 40
ORIGIN = "https://github.com/Owner-X/Repo-Y"
PATHS = ("ghcr.io/owner-x/repo-y-backend", "ghcr.io/owner-x/repo-y-web")
DIGESTS = tuple("sha256:" + digit * 64 for digit in "123")
#: Образ browser — по дайджесту из реестра, выкату он пока не нужен (A1917).
BROWSER = f"ghcr.io/owner-x/repo-y-browser@{DIGESTS[2]}"
REFS = {"BACKEND_IMAGE": f"{PATHS[0]}@{DIGESTS[0]}", "WEB_IMAGE": f"{PATHS[1]}@{DIGESTS[1]}"}
ARGS = ("--rehearsal", SHA, "--backend-digest", DIGESTS[0], "--web-digest", DIGESTS[1])
IDS = {REFS["BACKEND_IMAGE"]: "sha256:id-backend", REFS["WEB_IMAGE"]: "sha256:id-web"}
PID, NEIGHBOR = "4242", 18181
#: Pid нашего `sudo` в фоне; дерево процессов машины — `pgrep -P` по родителю.
SUDO = 777
TREE = {str(SUDO): [PID], PID: ["501"]}
#: Имя копии `up` номер n — по образцу имени копии скрипта выката.
COPY = "20261214T0900{:02d}000000Z-{}"
SINCE = "2026-12-14T09:00:00Z"
RUNNING = f"идёт выкат: процесс {PID} с {SINCE}"
STALE = f"устаревшая метка: процесс {PID} с {SINCE} — процесс не живёт"
UP_DONE = "стек поднят, сверка — ок"
VERIFIED = "сверено строк: 9, красных: 0"
NOT_DIGEST = "не sha256:<64 знака hex>: публикации не было"


class Process:
    """`up` в фоне: живёт, пока его не снимет `kill` машины или пока тест не скажет «кончился»."""

    def __init__(self, machine: Machine, argv: tuple[str, ...], out: IO[bytes]) -> None:
        self.machine, self.argv = machine, argv
        self.returncode: int | None = None
        self.pid = SUDO
        out.write("10:00:00 up: начало\n".encode())
        machine.lock, machine.polls, machine.process = "running", 0, self

    def poll(self) -> int | None:
        if self.machine.finish_early and self.machine.polls >= 1:
            self.returncode, self.machine.lock = 0, "idle"
        return self.returncode

    def wait(self, timeout: float | None = None) -> int | None:
        return self.returncode


class Machine:
    """Подставная машина джобы: `sudo` и `root` шагов — в запись, ответы — по состоянию замка и
    счёту `up`; история растёт строкой «выкат» на каждый удачный `up`."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.envs: dict[str, dict[str, str]] = {}
        self.history: list[dict[str, Any]] = []
        self.ups, self.polls, self.lock = 0, 0, "idle"
        self.drop: set[str] = set()
        self.up_code, self.leaks, self.down_code = 0, "0", 0
        self.finish_early, self.release = False, True
        self.process: Process | None = None
        self.started: list[tuple[str, ...]] = []
        self.limits: list[float | None] = []
        self.tree: dict[str, list[str]] = dict(TREE)

    def done(self, argv: tuple[str, ...], code: int, out: str) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(list(argv), code, out, "")

    def up(self, argv: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        self.ups += 1
        copy = None if self.ups == 1 else COPY.format(self.ups, str(self.ups) * 12)
        rows = ["up: начало", "вход сверен: SHA, репетиция по реестру, дерево на SHA, адрес origin"]
        rows += [STALE + ", метка снята"] if self.lock == "stale" else []
        rows.append(reh.PULLED)
        rows.append(reh.FIRST if copy is None else f"копия базы: {copy}, 600, PGDMP")
        rows += [UP_DONE, reh.SKIPPED, "итог: ок" if not self.up_code else "итог: отказ — сбой"]
        if self.lock == "stale" and self.release:
            self.lock = "idle"
        if not self.up_code:
            row = {"outcome": "выкат", "sha": SHA, "copy": copy}
            self.history.append(row | {"backend": REFS["BACKEND_IMAGE"], "web": REFS["WEB_IMAGE"]})
        out = "".join(f"10:00:0{self.ups} {row}\n" for row in rows if row not in self.drop)
        return self.done(argv, self.up_code, out)

    def last(self, argv: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        if self.lock == "running":
            self.polls += 1
            log = "10:00:00 up: начало\n" + ("10:00:01 копия базы: c4\n" if self.polls > 1 else "")
            return self.done(argv, 0, f"журнал x-up.log: строк 2\n{log}{RUNNING}\n")
        state = STALE if self.lock == "stale" else reh.NO_UP
        return self.done(argv, 0, f"журнал x-up.log: строк 9\n{state}\n")

    def sudo(
        self, *argv: str, env: dict[str, str] | None = None, data: str | None = None, **kw: Any
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append(("sudo", *argv))
        if env:
            self.envs[argv[1]] = env
        if argv[:2] == (check.DEPLOY, "up"):
            self.limits.append(kw.get("limit"))
            return self.up(argv)
        if argv[:2] == (check.DEPLOY, "last"):
            return self.last(argv)
        if argv[:2] == (check.DEPLOY, "verify"):
            rows = ("verify: начало", VERIFIED, "итог: ок")
            return self.done(argv, 0, "".join(f"10:00:00 {row}\n" for row in rows))
        if argv == (check.HELPER, "read"):
            rows = [json.dumps(row) for row in self.history]
            return self.done(argv, 0, json.dumps({"history": rows, "copies": []}))
        if argv == (check.HELPER, "mask"):
            return self.done(argv, 0, data or "")
        if argv == (check.HELPER, "leaks"):
            return self.done(argv, 0, f"{self.leaks}\n")
        return self.done(argv, 0, "")

    def root(self, *argv: str, **_kw: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(("root", *argv))
        if argv[:2] == ("kill", "-KILL"):
            self.lock = "stale"
            if self.process is not None:
                self.process.returncode = -9
        if argv[:2] == ("docker", "compose") and "down" in argv:
            return self.done(argv, self.down_code, "")
        return self.done(argv, 0, "")

    def start_up(self, args: tuple[str, ...], out: IO[bytes]) -> Process:
        self.started.append(args)
        self.calls.append(("background", "up", *args))
        return Process(self, args, out)

    def named(self) -> list[tuple[str, ...]]:
        """Команды скрипта выката и помощника по порядку — без опроса `last`."""
        keep: list[tuple[str, ...]] = []
        for call in self.calls:
            if call[2:3] == ("last",) and keep and keep[-1][2:3] == ("last",):
                continue
            keep.append(call[:3] if call[0] == "sudo" else call[:2])
        return keep


class Docker:
    """Подставной `docker` прогона: тома, сети, Id образов по ссылке, образ контейнера, запросы
    к db; `cleanup` — в запись."""

    def __init__(self) -> None:
        self.images: list[str] = []
        self.calls: list[tuple[str, ...]] = []
        self.on: dict[str, str] = {}
        self.cleaned, self.left = False, list[str]()
        self.no_pull = False

    def __call__(self, *argv: str, **_kw: Any) -> str:
        self.calls.append(argv)
        if argv[0] == "pull" and self.no_pull:
            raise reh.StepError("docker pull — код 1: manifest unknown")
        if argv[:2] == ("image", "inspect"):
            return IDS[argv[-1]] + "\n"
        if argv[:1] == ("inspect",):
            name = argv[-1]
            role = "BACKEND_IMAGE" if "-web-" not in name else "WEB_IMAGE"
            return self.on.get(name, IDS[REFS[role]]) + "\n"
        if argv[:1] == ("exec",):
            return f"{obs_mod.ROW}\n" if obs_mod.READ_ROW in argv[-1] else ""
        return ""

    def masked(self, text: str) -> str:
        return text

    def cleanup(self) -> list[str]:
        self.cleaned = True
        return self.left


class Server:
    def __init__(self) -> None:
        self.killed = False

    def kill(self) -> None:
        self.killed = True

    def wait(self, timeout: float | None = None) -> int:
        return 0


@pytest.fixture
def machine(monkeypatch: pytest.MonkeyPatch) -> Machine:
    fake = Machine()
    for module in (reh, up_mod, obs_mod):
        monkeypatch.setattr(module, "sudo", fake.sudo)
        monkeypatch.setattr(module, "root", fake.root)
    monkeypatch.setattr(reh, "start_up", fake.start_up)
    monkeypatch.setattr(reh, "children", lambda pid: fake.tree.get(pid, []))
    monkeypatch.setattr(reh, "settle", lambda pids: fake.calls.append(("settle", *pids)))
    monkeypatch.setattr(reh, "POLL", 0)
    monkeypatch.setattr(reh, "git", lambda *argv: ORIGIN if argv[0] == "remote" else SHA)
    return fake


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Server:
    fake = Server()
    monkeypatch.setattr(reh, "serve", lambda _place: (fake, NEIGHBOR))
    return fake


def job() -> SimpleNamespace:
    return SimpleNamespace(docker=Docker(), name="ai-geo-audit-registry", facts={})


def rehearse(run: SimpleNamespace) -> str:
    return str(reh.rehearse(run, tool, SHA, DIGESTS))


def test_k4_order_from_roots_to_repeat_and_cleanup(machine: Machine, server: Server) -> None:
    """К4: корни с портом чужого стека, `env-init`, файл владельца, `put-secret`; первый `up` по
    обоим дайджестам и `verify`; проверочная строка; второй `up`; восстановление — история, шаги
    памятки, `up`; обрыв — `up` в фоне, `last` до строки копии, `kill -KILL` его pid, ожидание
    дочерних, `last`; повтор, `last`, `verify`; поиск значений; уборка — стек, корни, заглушка
    чужого стека, образы."""
    run = job()
    line = rehearse(run)
    deploy_up = ("sudo", check.DEPLOY, "up")
    assert machine.named() == [
        ("sudo", check.HELPER, "roots"),
        ("sudo", check.DEPLOY, "env-init"),
        ("sudo", check.HELPER, "owner"),
        ("sudo", check.DEPLOY, "put-secret"),
        deploy_up,
        ("sudo", check.DEPLOY, "verify"),
        deploy_up,
        ("sudo", check.HELPER, "read"),
        ("sudo", check.HELPER, "read"),
        *[("root", "bash")] * 4,
        deploy_up,
        ("background", "up"),
        ("sudo", check.DEPLOY, "last"),
        ("root", "kill"),
        ("settle", "501"),
        ("sudo", check.DEPLOY, "last"),
        deploy_up,
        ("sudo", check.DEPLOY, "last"),
        ("sudo", check.DEPLOY, "verify"),
        ("sudo", check.HELPER, "leaks"),
        ("root", "docker"),
        ("sudo", check.HELPER, "clean"),
    ]
    ups = [call[3:] for call in machine.calls if call[:3] == deploy_up]
    assert ups == [ARGS] * 4
    assert machine.limits == [up_mod.UP_LIMIT] * 4 == [1200] * 4
    assert machine.started == [ARGS]
    assert ("root", "kill", "-KILL", PID) in machine.calls
    assert machine.envs["roots"] == {"NB_DECLARED_PORT": str(NEIGHBOR)}
    assert machine.envs["owner"]["NEIGHBOR_HEALTH_URLS"] == f"http://127.0.0.1:{NEIGHBOR}/"
    assert server.killed and run.docker.cleaned
    labels = [f"{path}:{SHA}" for path in PATHS]
    assert run.docker.images == [*REFS.values(), BROWSER, *labels]
    copy = COPY.format(2, "2" * 12)
    assert f"восстановление — копия {copy}, шагов 4, up — сверка ок, проверочная строка" in line
    assert "обрыв — процесс снят после копии, метка устаревшая; повтор — метка снята" in line


def test_k4_containers_checked_against_digest_image_ids(machine: Machine, server: Server) -> None:
    """К4: api, web и копии worker — на образах по дайджесту; Id образа каждого контейнера
    сверяется с Id ссылки."""
    run = job()
    rehearse(run)
    asked = {argv[-1] for argv in run.docker.calls if argv[:1] == ("inspect",)}
    assert asked == {
        name for name in up_mod.NAMES if not any(s in name for s in ("-db-", "-redis-"))
    }
    inspected = [argv[-1] for argv in run.docker.calls if argv[:2] == ("image", "inspect")]
    assert inspected == list(REFS.values())


def test_a1917_browser_image_is_pulled_by_digest_before_the_first_up(
    machine: Machine, server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1917: образ browser скачан из реестра по дайджесту до корней и первого `up`, под пределом
    передачи образа; `up` идёт с двумя дайджестами — их сверяет тест порядка."""
    run, seen = job(), list[tuple[tuple[str, ...], int, object]]()
    original = run.docker.__class__.__call__

    def watched(docker: Docker, *argv: str, **kw: Any) -> str:
        seen.append((argv, len(machine.calls), kw.get("limit")))
        return original(docker, *argv, **kw)

    monkeypatch.setattr(Docker, "__call__", watched)
    line = rehearse(run)
    assert [call for call in seen if call[0][0] == "pull"] == [(("pull", BROWSER), 0, "push")]
    assert line.startswith("образ browser — скачан по дайджесту; ")


def test_a1917_browser_image_not_in_the_registry_is_red_before_the_first_up(
    machine: Machine, server: Server
) -> None:
    """A1917: образ browser по дайджесту не скачался — красное причиной docker, `up` нет, уборка
    прошла."""
    run = job()
    run.docker.no_pull = True
    with pytest.raises(reh.StepError, match=r"^образ browser: docker pull — код 1: manifest"):
        rehearse(run)
    assert machine.ups == 0 and run.docker.cleaned and server.killed


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("ai-geo-audit-api-1", "BACKEND_IMAGE"),
        (up_mod.WORKERS[-1], "BACKEND_IMAGE"),
        ("ai-geo-audit-web-1", "WEB_IMAGE"),
    ],
)
def test_k4_container_on_another_image_is_red_and_cleaned(
    machine: Machine, server: Server, name: str, role: str
) -> None:
    """Порча «контейнер на образе не по дайджесту» — у api, у последней копии worker, у web:
    красное с именем контейнера; уборка прошла."""
    assert len(up_mod.WORKERS) > 1
    run = job()
    run.docker.on[name] = "sha256:id-other"
    wrong = f"первый up: {name}: образ — не {role} по дайджесту"
    with pytest.raises(reh.StepError, match=wrong):
        rehearse(run)
    assert server.killed and run.docker.cleaned
    assert ("sudo", check.HELPER, "clean") in machine.calls


@pytest.mark.parametrize(
    "line",
    [
        "образы backend и web: скачаны по метке SHA, дайджесты сверены",
        "канарейка: пропуск — на репетиции нет адреса заглушки",
        "копия базы: базы нет — копии нет: первый выкат",
    ],
)
def test_k4_first_up_without_a_line_is_red(machine: Machine, server: Server, line: str) -> None:
    """Суд строк первого `up`: нет строки скачивания по дайджестам, пропуска канарейки или
    первого выката — красное с этой строкой; дальше `up` нет."""
    machine.drop = {line}
    with pytest.raises(reh.StepError, match=f"первый up: нет «{line}»"):
        rehearse(job())
    assert machine.ups == 1


def test_k4_failed_up_red_keeps_reason_and_names_cleanup_left(
    machine: Machine, server: Server
) -> None:
    """Красный `up` и неснятый стек — одной строкой: причина красного до уборки не теряется."""
    machine.up_code, machine.down_code = 1, 1
    with pytest.raises(reh.StepError) as red:
        rehearse(job())
    assert str(red.value) == "первый up: код 1; итог: отказ — сбой; уборка: не снято — стек"


def test_k4_second_up_history_not_by_digest_is_red(
    machine: Machine, server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Строка «выкат» второго `up` — по меткам, не по дайджестам: красное."""
    original = machine.up

    def labelled(argv: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        done = original(argv)
        if machine.ups == 2:
            machine.history[-1]["backend"] = f"{PATHS[0]}:{SHA}"
        return done

    monkeypatch.setattr(machine, "up", labelled)
    with pytest.raises(reh.StepError, match="второй up: последняя строка истории — не «выкат»"):
        rehearse(job())


def test_k4_up_ending_before_the_copy_line_is_red_without_kill(
    machine: Machine, server: Server
) -> None:
    """Обрыв не случился — `up` в фоне кончился до строки копии: красное, `kill` нет."""
    machine.finish_early = True
    with pytest.raises(reh.StepError, match="обрыв: up закончился до строки копии — код 0"):
        rehearse(job())
    assert not [call for call in machine.calls if call[:2] == ("root", "kill")]


def test_k4_no_copy_line_in_time_kills_only_our_sudo_tree(
    machine: Machine, server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Строки копии нет за предел `up` — красное; `up` в фоне жив — `kill -KILL` всем потомкам
    нашего `sudo` и ему самому, а не каждому процессу скрипта выката на машине; уборка после."""
    monkeypatch.setattr(reh, "UP_LIMIT", 0)
    with pytest.raises(reh.StepError, match="обрыв: строки «копия базы: …» нет за 0 с"):
        rehearse(job())
    assert ("root", "kill", "-KILL", PID, "501", str(SUDO)) in machine.calls
    assert not [call for call in machine.calls if call[:2] == ("root", "pkill")]
    assert server.killed


def test_k4_lock_pid_outside_our_sudo_is_red_and_not_killed(
    machine: Machine, server: Server
) -> None:
    """Pid из строки замка — не потомок нашего `sudo`: красное до `kill`, по нему сигнала нет;
    наш `up` в фоне снят по своему дереву."""
    machine.tree = {str(SUDO): ["9001"]}
    with pytest.raises(reh.StepError, match=f"обрыв: процесс {PID} из замка — не потомок нашего"):
        rehearse(job())
    kills = [call for call in machine.calls if call[:2] == ("root", "kill")]
    assert kills == [("root", "kill", "-KILL", "9001", str(SUDO))]
    assert server.killed


def test_k4_lock_pid_under_a_sudo_monitor_is_ours(machine: Machine, server: Server) -> None:
    """Между `sudo` и скриптом выката — процесс-монитор `sudo` (`use_pty`): pid из замка — внук
    нашего `sudo`, обрыв идёт как обычно."""
    machine.tree = {str(SUDO): ["778"], "778": [PID], PID: ["501"]}
    rehearse(job())
    assert ("root", "kill", "-KILL", PID) in machine.calls


def test_k4_repeat_keeping_the_lock_is_red(
    machine: Machine, server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Повтор после обрыва не снял метку: в его строках нет «метка снята», замок после — тот же —
    красное с обоими."""
    machine.release = False
    original = machine.up

    def keeping(argv: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        done = original(argv)
        done.stdout = done.stdout.replace(", метка снята", "")
        done.stdout = "\n".join(r for r in done.stdout.splitlines() if "устаревшая" not in r)
        return done

    monkeypatch.setattr(machine, "up", keeping)
    with pytest.raises(reh.StepError) as red:
        rehearse(job())
    assert str(red.value).startswith(
        f"повтор после обрыва: метка не снята; замок после — «{STALE}»"
    )


def test_k4_leaked_value_is_red(machine: Machine, server: Server) -> None:
    """Поиск значений нашёл имя — красное с именем, уборка прошла."""
    machine.leaks = "API_DATABASE_URL"
    run = job()
    with pytest.raises(reh.StepError, match="значения в выводе, истории или журнале: API_DATA"):
        rehearse(run)
    assert run.docker.cleaned


def test_k4_images_left_are_named(machine: Machine, server: Server) -> None:
    """Образ не снялся — уборка называет его."""
    run = job()
    run.docker.left = [REFS["WEB_IMAGE"]]
    with pytest.raises(
        reh.StepError, match=re.escape(f"уборка: не снято — образ {REFS['WEB_IMAGE']}")
    ):
        rehearse(run)


@pytest.mark.parametrize(
    ("env", "why"),
    [
        ({"GITHUB_ACTIONS": "false"}, "не машина CI"),
        ({"GITHUB_EVENT_NAME": "pull_request"}, "событие не push"),
        ({"GITHUB_REF": "refs/heads/other"}, "ветка не main"),
    ],
)
def test_k4_only_on_push_to_main_on_ci(
    machine: Machine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    env: dict[str, str],
    why: str,
) -> None:
    """Не машина CI, не push или не main — отказ, код 1, ни одной команды от root."""
    place = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "push"}
    for name, value in (place | {"GITHUB_REF": "refs/heads/main"} | env).items():
        monkeypatch.setenv(name, value)
    assert reh.main() == 1
    assert f"репетиция по реестру: отказ — {why}" in capsys.readouterr().out
    assert machine.calls == []


@pytest.mark.parametrize(
    ("env", "why"),
    [
        ({"PUBLISHED_SHA": "abc"}, "PUBLISHED_SHA — не 40 знаков hex"),
        ({"BACKEND_DIGEST": ""}, f"BACKEND_DIGEST — {NOT_DIGEST}"),
        ({"WEB_DIGEST": "sha256:12"}, f"WEB_DIGEST — {NOT_DIGEST}"),
        ({"BROWSER_DIGEST": ""}, f"BROWSER_DIGEST — {NOT_DIGEST}"),
        ({"PUBLISHED_SHA": "b" * 40}, "SHA клона — не SHA публикации"),
    ],
)
def test_k4_input_must_be_this_publication(machine: Machine, env: dict[str, str], why: str) -> None:
    """Вход — SHA и дайджесты итога публикации; SHA — тот, на котором клон."""
    given = {"PUBLISHED_SHA": SHA, "BACKEND_DIGEST": DIGESTS[0], "WEB_DIGEST": DIGESTS[1]}
    given["BROWSER_DIGEST"] = DIGESTS[2]
    assert reh.published(tool, given) == (SHA, DIGESTS)
    with pytest.raises(reh.StepError, match=f"вход: {why}"):
        reh.published(tool, given | env)
    assert machine.calls == []


def test_settle_waits_for_living_children_up_to_its_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Дочерние процессы оборванного `up`: живой — ожидание до предела и красное; снятый — нет
    ожидания; пустой список — сразу."""
    monkeypatch.setattr(reh, "SETTLE", 0.2)
    monkeypatch.setattr(reh, "POLL", 0.05)
    reh.settle([])
    with pytest.raises(reh.StepError, match=r"обрыв: дочерние процессы up живы через 0\.2 с"):
        reh.settle([str(os.getpid())])
    gone = subprocess.Popen(["true"])
    gone.wait()
    reh.settle([str(gone.pid)])


def test_serve_answers_on_loopback(tmp_path: Path) -> None:
    """Заглушка чужого стека на петле отвечает 200 по своему адресу здоровья."""
    process, port = reh.serve(tmp_path)
    try:
        address = f"http://127.0.0.1:{port}/"
        with urllib.request.urlopen(address, timeout=5) as answer:
            assert answer.status == 200
    finally:
        process.kill()
        process.wait(timeout=10)
