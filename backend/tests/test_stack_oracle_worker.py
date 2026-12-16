"""Шаги оракула воркера без Docker (Ч3.2б; A512, A513): подставной Docker стека отвечает из
модели состояния копий на часах шага (L344), различает флаги (L84) и не знает чужих команд; у
вынесенных функций — тест на ветку (L88), у помощников — свои (L217); своя поломка — свой случай
(L182). Сценарии внутри контейнеров — на миниатюре `/proc`, Redis и Postgres полосы."""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import asyncpg
import dbtools
import pytest
from redis import Redis

from ai_geo_audit.ops.stop_verdict import verdict

pytestmark = pytest.mark.usefixtures("hang_dump")

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
worker = importlib.import_module("stack_oracle_worker")
compose_mod = importlib.import_module("stack_oracle_compose")
docker_mod = importlib.import_module("stack_oracle_docker")

SECRET, COPY, BASE = "pass-0000-0000", Path("/stack/copy"), datetime(2026, 12, 8, 10, tzinfo=UTC)
#: Сервис worker в `config --no-interpolate`: имена окружения есть, значений нет.
SERVICE = {"deploy": {"replicas": 3}, "environment": {"APP_ENV": "prod", "DATABASE_URL": "${X}"}}
#: Окружение копии: значения — только здесь, в строке разовой команды их быть не должно (L84).
ENV = ["APP_ENV=prod", f"DATABASE_URL=postgresql://audit_app:{SECRET}@db/audit", "PATH=/v/bin"]
TAIL = "журнал {}: {}-1  | url=postgresql://audit:***@db/audit"
#: Запрос счёта соединений знает только адреса копий в сети данных, по номеру копии.
ADDRESSES = "ANY ('{10.0.0.1,10.0.0.2,10.0.0.3}'::inet[])"
CREATE = ("compose", "create", "--no-recreate", "--remove-orphans")
#: События модели по командам: старт пробы, остановка и старт копий, подъём пробы.
EVENTS = {
    ("start", "p1"): "start",
    ("compose", "stop", "worker"): "halt",
    ("compose", "start", "worker"): "back",
    ("probe", "up", "--detach", "--no-deps", "probe"): "up",
}


def stamp(seconds: float) -> str:
    """Время Docker модели: секунды от начала, наносекунды и Z."""
    return (BASE + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S.%f000Z")


def entry(message: str, ts: str = "2026-12-08T10:00:00.000+0000", logger: str = "") -> str:
    return json.dumps({"ts": ts, "logger": logger or worker.LOGGER, "message": message})


def lived(status: str, health: str, started: float, finished: float | None, code: int = 0) -> dict:
    """`State` описания: у `restarting` `Running` тоже true (проба 6)."""
    end = "0001-01-01T00:00:00Z" if finished is None else stamp(finished)
    head = {"Status": status, "Running": status in ("running", "restarting"), "ExitCode": code}
    return head | {"StartedAt": stamp(started), "FinishedAt": end, "Health": {"Status": health}}


def described(cid: str, now: dict[str, Any], ip: str = "10.0.0.") -> dict[str, Any]:
    """Описание `docker inspect`: номер копии — меткой, адрес — во второй из двух сетей."""
    nets = {
        "o_edge": {"IPAddress": "10.9.0.9"},
        "o_data": {"IPAddress": f"{ip}{cid[1]}" * bool(ip)},
    }
    config = {"Hostname": f"h{cid}", "Labels": {worker.NUMBER: cid[1]}, "Env": ENV}
    return {"Id": cid, "Config": config, "State": now, "NetworkSettings": {"Networks": nets}}


def clock_at(start: float = 100.0) -> SimpleNamespace:
    """Часы шага: монотонное время модели, сон двигает его."""
    clock = SimpleNamespace(now=start, monotonic=lambda: clock.now)
    clock.sleep = lambda seconds: setattr(clock, "now", clock.now + seconds)
    return clock


class Stack(docker_mod.Docker):
    """Подставной Docker стека: три копии worker (`one` — одна, как в стеке без числа копий) и
    сервис пробы. Ответ — из модели на часах шага (L344): SIGKILL копии 1 — `restarting` при
    `Running` true 1 с, затем новая жизнь, регистрация через 3 с и healthy через 21 с; удержание —
    соединение с 1-й по 6-ю с; задача пробы — шаг за 5 с. Незнакомая команда — KeyError (L84).
    `spoil` — одна поломка."""

    def __init__(self, clock: SimpleNamespace, spoil: dict[str, Any]) -> None:
        super().__init__(mask=[SECRET])
        self.clock, self.spoil, self.at, self.done = clock, spoil, {}, 0
        self.seen: list[tuple[str, ...]] = []
        self.envs: list[dict[str, str]] = []
        first = [entry("воркер: слушаю очередь audits"), "строка", "[1, 2]"]
        self.logs = {c: list(first) for c in ("c1", "c2", "c3", "p1")}
        self.logs["c1"] += [entry("x", ts="2026-12-08T15:00:00.000+0500")] * ("local" in spoil)

    def result(self, *args: str, limit: str = "run", **kw: Any) -> subprocess.CompletedProcess:
        if args[0] == "compose":
            kind = "probe" if str(COPY / worker.PROBE_FILE) in args else "compose"
            args = (kind, *args[args.index("--env-file") + 2 :])
        self.seen.append(args)
        self.envs.append(kw.get("env", {}))
        code, out = self.answer(args, kw.get("stdin", b"").decode())
        streams = (out.encode(), b"") if code == 0 else (b"", out.encode())
        return subprocess.CompletedProcess(["docker", *args], code, *streams)

    def answer(self, args: tuple[str, ...], sql: str) -> tuple[int, str]:
        now, at, spoil = self.clock.now, self.at, self.spoil
        match args:
            case ("compose", "ps", "--all", "--quiet", "worker"):
                listed = "c1\n" if "one" in spoil else "c3\nc1\nc2\n"
                return 0, listed * ("no_copies" not in spoil)
            case ("probe", "ps", "--all", "--quiet", "probe"):
                return 0, "p1\n" * ("up" in at and "no_probe" not in spoil)
            case ("inspect", *ids):
                ip = "" if "no_ip" in spoil else "10.0.0."
                return 0, json.dumps([described(cid, self.state(cid), ip) for cid in ids])
            case ("compose", "config", "--no-interpolate", "--format", "json"):
                replicas = {"deploy": {"replicas": spoil.get("replicas", 3)}}
                replicas = {"deploy": {}} if "one" in spoil else replicas
                return 0, json.dumps({"services": {"worker": SERVICE | replicas}})
            case ("compose", "exec", "-T", "redis", "sh", "-c", worker.CLI, "sh", worker.LUA):
                return 0, "".join(" ".join(reg) + "\n" for reg in self.registrations())
            case ("compose", "exec", "-T", "db", "psql", *_) if ADDRESSES in sql:
                held = "hold" in at and at["hold"] + 1 <= now < at["hold"] + 6
                return 0, f"{spoil.get('rest', 0) + held * ('no_hold' not in spoil)}\n"
            case ("exec", cid, "python", "-m", "ai_geo_audit.worker.health"):
                return spoil.get("inside", (0, ""))
            case ("logs", cid):
                return 0, "\n".join(
                    self.logs[cid][: len(self.logs[cid]) * ("no_logs" not in spoil)]
                )
            case ("exec", "-d", "c1", "python", "-c", worker.HOLDER, "5"):
                at["hold"] = now
                return 0, ""
            case ("exec", "c1", "python", "-c", worker.FIND, *words):
                if tuple(words) == worker.WORKER:
                    return 0, "7 0" if "orphan" in spoil else "7 1"
                alive = now < at["hold"] + 6 or "hold_alive" in spoil
                return 0, "41 0" * (alive and tuple(words) == ("python", "-c", worker.HOLDER))
            case ("exec", "c1", "python", "-c", "import os, signal; os.kill(7, signal.SIGKILL)"):
                at["kill"] = now
                return 137, ""
            case ("run", "--rm", "--name", "o-health-once", "--network", "o_data", *rest):
                wanted = ("--hostname", "hc1", "-e", "APP_ENV", "-e", "DATABASE_URL")
                if tuple(rest) == (*wanted, "o-backend:oracle", *worker.HEALTH):
                    return spoil.get("once", (1, worker.NOT_REGISTERED))
            case ("stop", cid):
                return 0, self.stop(cid)
            case _ if args in EVENTS:
                at[EVENTS[args]] = now
                return 0, ""
            case ("probe", "exec", "-T", "probe", "python", worker.JOBS, *words):
                return 0, self.harness(words)
            case ("compose" | "probe", "logs", "--no-color", "--tail", "20", name):
                return 0, f"{name}-1  | url=postgresql://audit:{SECRET}@db/audit\n"
            case ("compose", "create", "--no-recreate", "--remove-orphans"):
                at.pop("up", None)
                return 0, ""
        raise KeyError(args)

    def state(self, cid: str) -> dict[str, Any]:
        now, at, spoil = self.clock.now, self.at, self.spoil
        if cid == "p1":
            stop = at.get("stop-p1")
            down = stop is not None and at.get("start", 0) < stop
            return lived("exited" if down else "running", "healthy", 0, stop, spoil.get("code", 0))
        stop = at.get(f"stop-{cid}", at.get("halt"))
        if "back" in at:
            healthy = now >= at["back"] + 20 and "not_back" not in spoil
            return lived("running", "healthy" if healthy else "starting", at["back"], stop)
        if stop is not None:
            return lived("exited", "unhealthy", 0, stop)
        if cid == "c1" and "kill" in at:
            kill = at["kill"]
            if now < kill + 1 or "no_restart" in spoil:
                return lived("restarting", "unhealthy", 0, kill, 137)
            healthy = now >= kill + 21 and "never_healthy" not in spoil
            return lived("running", "healthy" if healthy else "starting", kill + 1, kill)
        return lived("running", spoil.get("sick", {}).get(cid, "healthy"), 0, None)

    def registrations(self) -> list[list[str]]:
        """Регистрации: по одной у копии, мёртвая прежняя у копии 2, новые — по часам модели."""
        now, at, spoil = self.clock.now, self.at, self.spoil
        found = [[f"rq:worker:{c}", f"h{c}", "idle", "-", stamp(2)] for c in ("c1", "c2", "c3")]
        found[2][1] = "hother" if "foreign" in spoil else "hc3"
        found.append(["rq:worker:c2-old", "hc2", "busy", "death", stamp(1)])
        if now >= at.get("kill", 1e9) + 3 and "no_new" not in spoil:
            born = at["kill"] + 1 + spoil.get("late", 2)
            found.append(["rq:worker:c1-new", "hc1", "idle", "-", stamp(born)])
        life = at.get("start", at.get("up", 1e9))
        if "up" in at and now >= life + 1 and self.state("p1")["Status"] == "running":
            found.append([f"rq:worker:p1-{life}", "hp1", "idle", "-", stamp(life)])
        return found

    def stop(self, cid: str) -> str:
        """`docker stop`: копия без задачи выходит за 1,2 с, проба — на границе шага в работе."""
        now, at, spoil = self.clock.now, self.at, self.spoil
        took = spoil.get("idle_slow", 1.2)
        if cid == "p1":
            self.done = int((now - at["enqueue"]) // 5) + 1
            took = at["enqueue"] + 5 * self.done - now + spoil.get("slow", 0)
        self.clock.now += took
        at[f"stop-{cid}"] = self.clock.now
        logger = "rq.worker" if cid == "p1" and "no_record" in spoil else worker.LOGGER
        self.logs[cid].append(entry(worker.RECORD, logger=logger))
        return cid

    def harness(self, words: list[str]) -> str:
        """Обвязка пробы: постановка, счётчики шагов по часам модели, упавшие пробные."""
        now, at = self.clock.now, self.at
        if words[0] == "enqueue":
            at["enqueue"] = now
            return "job-1\n"
        if words == ["failed"]:
            return f"{self.spoil.get('failed', 0)}\n"
        if "stop-p1" not in at:
            done = min(4, int((now - at["enqueue"]) // 5))
            return " ".join("1" if n <= done else "0" for n in range(1, 5)) + "\n"
        later = at.get("start", 1e9)
        flags = [n <= self.done or now >= later + 1 + 5 * (n - self.done) for n in range(1, 5)]
        counts = [int(flag) for flag in flags]
        counts[self.done - 1] += "twice" in self.spoil and flags[-1]
        return " ".join(map(str, counts)) + "\n"


def stack(monkeypatch: pytest.MonkeyPatch, **spoil: Any) -> SimpleNamespace:
    """Прогон на подставном стеке: часы шага — модели, окружение compose без секретов, вердикт —
    разбор пакета, как в образе."""
    clock = clock_at()
    monkeypatch.setattr(worker, "time", clock)
    for module in (worker, compose_mod):
        monkeypatch.setattr(module, "stack_env", lambda run, wrong=None: {"STACK": "env"})
    judged = (lambda run, code, done: verdict(code, finished=done, stopped=True),)
    monkeypatch.setattr(worker, "judge", judged[0])
    return SimpleNamespace(
        name="o", copy=COPY, image="o-backend:oracle", docker=Stack(clock, spoil)
    )


def test_a512_a513_steps_are_green_on_a_live_stack_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """A512, A513: шаги по порядку на одной модели стека — итоги строками целиком. Второй `-f` —
    только в командах шага A513 (В8); у разового контейнера в строке только имена окружения,
    значения — в окружении команды (L84), контейнер — в учёте уборки."""
    run = stack(monkeypatch)
    assert [step(run) for _, _, step, _ in worker.WORKER_STEPS] == [
        "копий 3 — по конфигу, все healthy; у каждой регистрация со своим hostname; "
        "здоровье изнутри — код 0 без вывода; записей журнала 3, время UTC",
        "соединений с адресов копий (3): в покое 0, при удержании в копии 1 — 1, после выхода — "
        "0; процесса удержания нет",
        "убит pid 7 — дочерний процесс init; перезапуск — running, старт позже выхода; новая "
        "регистрация через 2.0 с от старта, прежних 1; healthy через 21.0 с от сигнала",
        f"разовый контейнер с hostname hc1 — код 1: «{worker.NOT_REGISTERED}»",
        "копия 3 без задачи — «остановлен» за 1.2 с; проба посреди шага 2 — код 0, «остановлен» "
        "за 5.0 с; счётчики 1 1 1 1; упавших пробных 0; копии снова healthy",
    ]
    names = [step.__name__ for _, _, step, _ in worker.WORKER_STEPS]
    assert names == ["step_copies", "step_connections", "step_kill", "step_once", "step_soft_stop"]
    seen = run.docker.seen
    probes = [at for at, args in enumerate(seen) if args[0] == "probe"]
    assert seen.index(("compose", "stop", "worker")) < probes[0] < probes[-1] < seen.index(CREATE)
    assert seen[seen.index(CREATE) + 1] == ("compose", "start", "worker")
    once = next(at for at, args in enumerate(seen) if args[0] == "run")
    assert run.docker.envs[once]["DATABASE_URL"] == ENV[1].split("=", 1)[1]
    assert SECRET not in " ".join(seen[once])
    assert run.docker.containers == ["o-health-once"]


#: Своя поломка — свой случай (L182): имя, поломка модели, номер шага в группе, причина.
CASES = [
    ("no-copies", {"no_copies": 1}, 0, "контейнеров worker нет"),
    ("unhealthy", {"sick": {"c2": "unhealthy"}}, 0, "копия 2 — unhealthy"),
    ("replicas", {"replicas": 2}, 0, "копий 3, по конфигу 2"),
    ("foreign-host", {"foreign": 1}, 0, "копия 3: регистрации с hostname hc3 нет"),
    ("inside", {"inside": (1, "нет")}, 0, "копия 1: здоровье изнутри — код 1: нет"),
    ("local-time", {"local": 1}, 0, "копия 1: время записи не UTC — 2026-12-08T15:00:00.000+0500"),
    ("no-records", {"no_logs": 1}, 0, "копия 1: записей журнала нашего формата нет"),
    ("no-address", {"no_ip": 1}, 1, "копия 1: адреса в сети data нет"),
    ("at-rest", {"rest": 1}, 1, "соединений копий worker без задач — 1"),
    ("control-zero", {"no_hold": 1}, 1, "удержание в копии 1: соединений 0 за 10 с: 0"),
    ("holder-alive", {"hold_alive": 1}, 1, "процесс удержания жив после выхода соединения"),
    ("not-init-child", {"orphan": 1}, 2, "копия 1: воркер — не дочерний процесс init"),
    ("restarting", {"no_restart": 1}, 2, "копия 1: не перезапущена за 30 с: restarting"),
    ("no-new", {"no_new": 1}, 2, "hc1 нет за 30 с: новых 0, до сигнала 1"),
    ("late-new", {"late": 31}, 2, "старт новой жизни 2026-12-08T10:01:41"),
    ("not-healthy", {"never_healthy": 1}, 2, "копия 1: не healthy за 60 с от сигнала: starting"),
    ("once-code-0", {"once": (0, "")}, 3, "разовый контейнер с hostname копии 1 — код 0: «»"),
    ("idle-slow", {"idle_slow": 6.0}, 4, "копия 3 без задачи — «остановлен» за 6.0 с"),
    ("no-probe", {"no_probe": 1}, 4, "контейнера пробы нет"),
    ("killed", {"code": 137}, 4, "шага 2: код 137; разбор — «убит по сроку»"),
    ("crashed", {"no_record": 1}, 4, "шага 2: разбор — «упал»"),
    ("probe-slow", {"slow": 2.5}, 4, "шага 2: остановка 7.5 с"),
    ("twice", {"twice": 1}, 4, "проба: счётчики не 1 1 1 1 за 40 с: 1 2 1 1"),
    ("product-took", {"failed": 1}, 4, "в упавших очереди — 1: досталась копии продукта"),
]


@pytest.mark.parametrize(("spoil", "at", "why"), [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_a512_a513_own_breakage_is_red_with_the_log_tails(
    monkeypatch: pytest.MonkeyPatch, spoil: dict[str, Any], at: int, why: str
) -> None:
    """A512, A513: поломка — красное с причиной (предел в цикле называет случай, L162), хвостом
    журнала worker, у A513 — и пробы, секреты звёздочками (L89, L134); шаг A513 возвращает копии
    и при красном: запись мягкой остановки чужого логгера — не довод, вердикт «упал»."""
    run = stack(monkeypatch, **spoil)
    with pytest.raises(worker.StepError) as red:
        worker.WORKER_STEPS[at][2](run)
    reason = str(red.value)
    assert why in reason, reason
    assert TAIL.format("worker", "worker") in reason
    assert SECRET not in reason
    if at == 4:
        assert TAIL.format("пробы", "probe") in reason
        assert run.docker.seen[run.docker.seen.index(CREATE) + 1] == ("compose", "start", "worker")


def test_a513_copies_not_back_after_start_are_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """A513: после `docker compose start worker` копии не healthy за 90 с — красное и у зелёной
    остановки: возврат судится сам."""
    with pytest.raises(worker.StepError) as red:
        worker.step_soft_stop(stack(monkeypatch, not_back=1))
    assert str(red.value) == "worker после start: не 3 healthy за 90 с: " + str(["starting"] * 3)


def test_a513_one_copy_killed_by_a512_is_idle_by_the_registration_of_its_life(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A513 при одной копии (стек без числа копий, как в CI): A512 убил её SIGKILL, ключ прежней
    жизни без `death` ещё жив (`worker_ttl` + 60 с, L331); мягкая остановка берёт ту же копию и
    судит готовность по регистрации этой жизни, а не по hostname: две жизни — не «живых
    регистраций 2»."""
    run = stack(monkeypatch, one=1)
    assert [step(run) for _, _, step, _ in worker.WORKER_STEPS[2:]] == [
        "убит pid 7 — дочерний процесс init; перезапуск — running, старт позже выхода; новая "
        "регистрация через 2.0 с от старта, прежних 1; healthy через 21.0 с от сигнала",
        f"разовый контейнер с hostname hc1 — код 1: «{worker.NOT_REGISTERED}»",
        "копия 1 без задачи — «остановлен» за 1.2 с; проба посреди шага 2 — код 0, «остановлен» "
        "за 4.5 с; счётчики 1 1 1 1; упавших пробных 0; копии снова healthy",
    ]
    lives = [reg[0] for reg in run.docker.registrations() if reg[1] == "hc1" and reg[3] == "-"]
    assert lives == ["rq:worker:c1", "rq:worker:c1-new"]


def test_a513_registration_born_before_the_life_start_is_not_counted() -> None:
    """A513: ключ hostname, рождённый раньше `StartedAt` контейнера, — прежней жизни, не в счёте
    (L331); рождённый в миг старта и позже — в счёте; рождение не читается или старт неизвестен —
    ключ в счёте: прежнюю жизнь доказывает только время."""
    start = compose_mod.parse_time(stamp(60))
    old, new = ["k1", "h", "idle", "-", stamp(2)], ["k2", "h", "busy", "-", stamp(63)]
    edge, odd = ["k3", "h", "idle", "-", stamp(60)], ["k4", "h", "idle", "-", "-"]
    assert worker.state_of([old, new], "h", start) == "busy"
    assert worker.state_of([old], "h", start) == "живых регистраций 0"
    assert worker.state_of([old, edge], "h", start) == "idle"
    assert worker.state_of([old, odd], "h", start) == "idle"
    assert worker.state_of([new, odd], "h", start) == "живых регистраций 2"
    assert worker.state_of([old, new], "h", None) == "живых регистраций 2"


#: Реестр очереди для красного готовности A513: этой жизни копии `h` (`busy`), прежней жизни
#: (рождена раньше старта), мёртвая, чужого hostname.
REGISTRY = [
    ["rq:worker:k1", "h", "idle", "-", stamp(2)],
    ["rq:worker:k2", "h", "busy", "-", stamp(63)],
    ["rq:worker:k0", "h", "idle", stamp(40), stamp(1)],
    ["rq:worker:o1", "o", "idle", "-", stamp(5)],
]
LISTED = (
    f"rq:worker:k1 h idle - {stamp(2)}; rq:worker:k2 h busy - {stamp(63)}; "
    f"rq:worker:k0 h idle {stamp(40)} {stamp(1)}; rq:worker:o1 o idle - {stamp(5)}"
)


@pytest.mark.parametrize(
    ("found", "told"),
    [
        (REGISTRY, f"busy; StartedAt {stamp(60)}; регистрации: {LISTED}"),
        ([], f"живых регистраций 0; StartedAt {stamp(60)}; регистрации: нет"),
    ],
    ids=["registry", "empty"],
)
def test_a513_idle_red_names_the_life_start_and_every_registration(
    monkeypatch: pytest.MonkeyPatch, found: list[list[str]], told: str
) -> None:
    """A513: регистрация копии не стала idle за срок — красное называет случай, итог правила жизни,
    `StartedAt` копии, как его дал Docker, и каждую регистрацию последнего опроса реестра: ключ,
    hostname, state, `death`, `birth` — этой и прежней жизни, мёртвую и чужого hostname; реестр
    пуст — «нет». Одно число «живых регистраций N» не говорит, чья регистрация лишняя (запрос №1,
    прогон 49276983714)."""
    run = stack(monkeypatch)
    monkeypatch.setattr(worker, "registrations", lambda _run: found)
    item = {"Config": {"Hostname": "h"}, "State": {"StartedAt": stamp(60)}}
    with pytest.raises(worker.StepError) as red:
        worker.idle(run, "копия 1", item)
    assert str(red.value) == f"копия 1: регистрация не idle за 30 с: {told}"


def test_a512_wait_polls_until_done_and_names_the_case_at_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Помощник опроса (L217): ответ — как только `done`, сон по `POLL`; по пределу — красное со
    случаем и последним ответом в виде `show` (L162)."""
    clock = clock_at()
    monkeypatch.setattr(worker, "time", clock)
    answers = iter([0, 0, 2])
    assert worker.wait("случай", 10, lambda: next(answers), bool) == 2
    assert clock.now == 101.0
    with pytest.raises(worker.StepError, match=r"^случай: 0$"):
        worker.wait("случай", 1, lambda: 0, bool)
    assert clock.now == 102.0
    with pytest.raises(worker.StepError, match=r"^случай: x$"):
        worker.wait("случай", 0, lambda: {"S": "x"}, lambda seen: False, lambda seen: seen["S"])


@pytest.mark.parametrize(
    ("status", "started", "finished", "before", "wanted"),
    [
        ("running", 31, 30, 0, True),
        ("restarting", 31, 30, 0, False),
        ("running", 31, None, 0, False),
        ("running", 29, 30, 0, False),
        ("running", 31, 30, 31, False),
        ("running", 31, 30, None, True),
    ],
    ids=[
        "новая-жизнь",
        "restarting",
        "не-выходила",
        "старт-до-выхода",
        "прежний-старт",
        "без-него",
    ],
)
def test_a512_restart_is_running_with_a_start_after_the_exit(
    status: str, started: float, finished: float | None, before: float | None, wanted: bool
) -> None:
    """A512: перезапуск — `Status` `running`, старт позже выхода и прежнего старта, а не `Running`:
    у `restarting` он тоже true (проба 6)."""
    prior = None if before is None else compose_mod.parse_time(stamp(before))
    assert worker.restarted(lived(status, "starting", started, finished), prior) is wanted


def test_a512_live_registrations_of_a_host_and_new_ones_after_the_snapshot() -> None:
    """A512: живая регистрация hostname — без `death`; `state` — только у единственной; новая —
    имя вне снимка до сигнала."""
    old, dead, new = ["k1", "h", "idle", "-", "b"], ["k0", "h", "idle", "death", "b"], ["k3", "h"]
    new += ["busy", "-", "b"]
    assert worker.own([old, dead, ["k2", "x", "busy", "-", "b"]], "h") == [old]
    assert worker.state_of([old, dead], "h", None) == "idle"
    assert worker.state_of([old, new], "h", None) == "живых регистраций 2"
    assert worker.state_of([dead], "h", None) == "живых регистраций 0"
    assert worker.fresh([old, dead, new], "h", {"k1"}) == [new]


#: Процессы копии в миниатюре `/proc`: init с командой воркера в хвосте, главный процесс воркера —
#: его сын, проба здоровья и удержание — сыновья нулевого процесса.
PROCESSES = {
    "1": (b"/sbin/docker-init\0--\0python\0-m\0ai_geo_audit.worker\0", "1 (docker-init) S 0"),
    "7": (b"python\0-m\0ai_geo_audit.worker\0", "7 (python) S 1"),
    "33": (b"python\0-m\0ai_geo_audit.worker.health\0", "33 (python) S 0"),
    "41": (b"python\0-c\0" + worker.HOLDER.encode() + b"\0" + b"5\0", "41 (python) S 0"),
}


@pytest.mark.parametrize(
    ("words", "found"),
    [(worker.WORKER, ["7", "1"]), (("python", "-c", worker.HOLDER), ["41", "0"])],
    ids=["воркер", "удержание"],
)
def test_a512_find_takes_processes_by_argv_words(
    tmp_path: Path, words: tuple[str, ...], found: list[str]
) -> None:
    """A512: поиск сверяет слова argv: главный процесс воркера — без init с той же командой в
    хвосте и без команды здоровья `…worker.health`; удержание — по своему сценарию; исчезнувший
    процесс и не-числа пропускаются."""
    for pid, (cmdline, stat) in PROCESSES.items():
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "cmdline").write_bytes(cmdline)
        (tmp_path / pid / "stat").write_text(stat, encoding="utf-8")
    (tmp_path / "40").mkdir()
    (tmp_path / "self").mkdir()
    env = os.environ | {"ORACLE_PROC": str(tmp_path)}
    script = [sys.executable, "-c", worker.FIND, *words]
    done = subprocess.run(script, capture_output=True, encoding="utf-8", env=env, check=True)
    assert done.stdout.split() == found


def test_a512_registrations_script_reads_the_audits_registry(redis_url: str) -> None:
    """A512: сценарий Lua читает реестр очереди audits: ключ, hostname, state, время `death` или
    «-», `birth`; поля нет — «-»; другой реестр не читается."""
    client = Redis.from_url(redis_url)
    try:
        client.sadd("rq:workers:audits", "rq:worker:a", "rq:worker:b", "rq:worker:gone")
        client.sadd("rq:workers", "rq:worker:c")
        client.hset("rq:worker:a", mapping={"hostname": "h1", "state": "idle", "birth": "b1"})
        client.hset("rq:worker:b", mapping={"hostname": "h1", "death": "d", "birth": "b2"})
        found = sorted(line.decode() for line in client.eval(worker.LUA, 1, "rq:workers:audits"))
    finally:
        client.close()
    assert found == [
        "rq:worker:a h1 idle - b1",
        "rq:worker:b h1 - d b2",
        "rq:worker:gone - - - -",
    ]
    assert worker.CLI.endswith(' EVAL "$1" 1 rq:workers:audits')


def test_a512_count_and_holder_work_on_postgres() -> None:
    """A512: счёт — по адресу и `client backend`: своё соединение со своего адреса в счёте, чужой
    адрес — ноль; удержание берёт адрес базы из окружения и выходит само, молча."""
    url = dbtools.server_url().render_as_string(hide_password=False)

    async def counted() -> list[int]:
        connection = await asyncpg.connect(url.replace("+asyncpg", "", 1))
        try:
            own = "SELECT client_addr FROM pg_stat_activity WHERE pid = pg_backend_pid()"
            addresses = [await connection.fetchval(own), "192.0.2.1"]
            return [await connection.fetchval(worker.COUNT.format(a)) for a in addresses]
        finally:
            await connection.close()

    mine, other = asyncio.run(counted())
    assert mine >= 1
    assert other == 0
    script, env = [sys.executable, "-c", worker.HOLDER, "0.1"], os.environ | {"DATABASE_URL": url}
    done = subprocess.run(script, capture_output=True, env=env, check=False, timeout=30)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
