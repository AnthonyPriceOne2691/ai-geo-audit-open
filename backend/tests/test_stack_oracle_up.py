"""Шаг оракула «живой подъём» (6в-2б, срез 3; A401; A188; A194; A190) и живая сверка (6в-3б):
`scripts/stack_oracle_up.py` без root и без Docker. Вывод четырёх `deploy.py up --rehearsal` —
настоящий: ядро на подставной машине тестов выката, его история и копии — на временных корнях,
ответ `read` — настоящего помощника по ним; вывод семи `verify` и `check` — настоящий, ядро на
подставных машинах тестов сверки и журналов; ответы docker, базы и журнала — записями проб (Б и
В). Вызов модуля 6в-4 (канарейка на заглушку, `--logs`, пересоздание api, `--journal`; L279) —
здесь, заглушка — подставная, `curl` трёх `up` ядра отвечает, как она; сам модуль — в
`test_stack_oracle_logs.py`. Тесты третьего `up` — смены пароля роли сервиса — в
`test_stack_oracle_up_password.py`; команды памятки (6в-5) — подставные (`memo_fakes.py`), их
красное — в `test_stack_oracle_up_memo.py`. Прогон — в CI."""

from __future__ import annotations

import contextlib
import importlib
import io
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import dbtools
import deploy_records as rec
import memo_fakes
import params_sample
import pytest
import test_deploy_canary as canary
import test_deploy_check_live as live_check
import test_deploy_logs as journal
import test_deploy_verify as sure
import wall_fakes
from deploy_fakes import CURL_OK, compose_file, inspected, make_ctx, tool
from test_deploy_check_live import load_helper
from test_deploy_history import deployed, refused, seed
from test_deploy_raise import stack_ctx
from test_deploy_up import TAGGED

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
compose_mod = importlib.import_module("stack_oracle_compose")
#: Модуль шага — грузится в фикстуре: до кода тесты краснеют на утверждении, а не на импорте
#: при сборе (L199).
STEP = dbtools.ROOT / "scripts" / "stack_oracle_up.py"
#: Ответы `curl` ядра трём `up` — как заглушки шага (A550): `"ok": true`; 401 с токеном в
#: описании; заглушка снята — код 7.
UNAUTHORIZED = '{"ok":false,"error_code":401,"description":"bot 123:a550"}\n401'
CURLS = [(0, CURL_OK), (0, UNAUTHORIZED), (7, "")]
#: Id api, пересозданного шагом после третьего `up` (A196).
RENEWED = "c" * 64
#: Строки `verify --logs` и `--journal` ответов машины (A195, A196): журналы после выката —
#: journald 7 строк и журнал `up` 3; у api два Id.
SCANNED, TWO_IDS = journal.CLEAN.format(n=11), journal.TWO_IDS.format(n=2)
#: Копии worker репетиции — условное число файла сервера шага (`COPIES` сценария, A514 (7)): шаг
#: судит их, как прочие; равенство числу сценария — тест ниже.
COPIES = 2
WORKERS = tuple(f"ai-geo-audit-worker-{copy}" for copy in range(1, COPIES + 1))
NAMES = (*(f"ai-geo-audit-{service}-1" for service in ("api", "web", "db", "redis")), *WORKERS)
API, WEB, DB, REDIS = NAMES[:4]
#: Контейнер migrate стека — у смены пароля роли сервиса: его Id прежний (A194, вторая строка);
#: db, api и копии worker — пересозданы (проба Ч3.2б 2026-12-08T10:36:30Z).
MIGRATE = "ai-geo-audit-migrate-1"
ALL, MOVED = (*NAMES, MIGRATE), (API, DB, *WORKERS)
#: Служба браузера: её контейнер с ключом поколения создаёт сервер сбросом на каждом `up` (К8) —
#: у второго `up` её Id новый, а не прежний, как у прочих (К7).
BROWSER = "ai-geo-audit-browser-1"
#: Собранный профиль seccomp клона джобы (К6) — условный текст: шаг его только копирует.
PROFILE = '{"defaultAction": "SCMP_ACT_ERRNO", "syscalls": []}\n'
LABEL = "com.docker.compose.project.config_files"
#: Ревизия, которой нет в образе, — пробы A и Б; её ставит шаг до четвёртого `up`.
FAKE = "ffffffffffff"
PLANT = "UPDATE alembic_version SET version_num = 'ffffffffffff'"
FIRST = "копия базы: базы нет — копии нет: первый выкат"
#: Итог сверки в конце `up` (6в-3) — судят первый и второй, он же — в строке шага.
VERIFIED = "сверено строк: 9, красных: 0"

NAME = "ai-geo-audit-oracle-0123456789"
#: Порт и подсеть стека прогона — чужие для шага; чистые — свои у шага (ряд A82 от его имени).
PORT, SUBNET, CLEAN_PORT, CLEAN_SUBNET = 18123, "172.16.0.32/28", 18140, "172.16.1.0/28"
ORIGIN = "https://github.com/Example-Owner/ai-geo-audit"
IDS = {name: f"{index:064x}" for index, name in enumerate((*ALL, BROWSER), 1)}
#: Id контейнера, пересозданного сменой пароля роли сервиса.
NEW = "e" * 64
#: Прежняя пара роли сервиса — ответ помощника `pair`: пароль и адреса api и worker, имена по
#: порядку `PAIR`, адрес у обоих один, как в файле сервера; дальше — только окружением (A183).
OLD = "d" * 48
OLD_URL = f"postgresql+asyncpg://app:{OLD}@db/a"
PRIOR = {"POSTGRES_APP_PASSWORD": OLD, "API_DATABASE_URL": OLD_URL, "WORKER_DATABASE_URL": OLD_URL}
#: Строки образов файла сервера после `up --rehearsal` — метки репетиции (test_a401 репетиции): их
#: видит `check` третьего `up`, а метку он не пускает никогда (расхождение 10) — отказ «образы».
LABELS = {name: TAGGED[role] for name, role in tool.ROLES.items()}
#: Ответ входа прежним адресом движком сервиса из контейнера api — код SQLSTATE (проба Б).
INVALID = "28P01"
#: Метка `config_files` с двумя `-f` и безымянный том redis без метки проекта — проба В.
FILES, LEFT = rec.CONFIG_FILES, rec.ANONYMOUS_VOLUME
#: Том стека прогона — был до шага: уборка шага его не трогает.
ORACLE_VOLUME = f"{NAME}_db-data"
#: Метка значения файла сервера в строке красного: подставной `mask` меняет её, как помощник.
MARKED = "value-marked-for-mask"
#: Предупреждение `sudo` в stderr при коде 0: stderr `up` — тоже во входе поиска значений.
SUDO_WARNING = "sudo: unable to resolve host runnervm: Name or service not known"
#: Каталог копии, которой у первого выката быть не должно.
COPY = f"20261202T000000000000Z-{rec.SHA[:12]}"
DOWN = (
    "docker",
    "compose",
    "--project-name",
    "ai-geo-audit",
    "--file",
    "/srv/ai-geo-audit/docker-compose.yml",
    "--file",
    "/srv/ai-geo-audit/docker-compose.prod.yml",
    "down",
    "-v",
    "--remove-orphans",
)
#: Пересоздание api шагом (A196): тот же проект и файлы, что уборка; без сборки, с ожиданием.
RECREATE = "--force-recreate"
RENEW = (*DOWN[:-3], "up", "-d", "--no-build", "--wait", RECREATE, "api")
LINE = (
    "образ browser — с профилем seccomp клона; четыре up и семь verify репетиции: первый — копии "
    f"нет, стек на наложении, api и browser здоровы, {VERIFIED}, канарейка — доставлено, verify — "
    "ок, дошли до api 3, снимок соседа с выката — пропало 0, новых 0, канарейка по записи — "
    f"доставлено; второй — Id {4 + COPIES} прежние, Id browser новый — ключ поколения, ревизия "
    "прежняя и в строке «выкат», копия 600 и PGDMP, канарейка — токен не принят, verify — ок; "
    "заглушка: запросов 2 того вида, снята; третий — смена пароля роли сервиса: verify до up — "
    "красное окружение у api, db и копий worker, check — пары сходятся, отказ только у меток "
    "образов репетиции, Id db, api и копий worker новые, Id redis, web и migrate прежние, прежним "
    f"адресом — 28P01, канарейка — нет связи, verify — ок; verify --logs — {SCANNED}; api "
    f"пересоздан, verify --journal — {TWO_IDS}; {memo_fakes.PROXY}; четвёртый — разовый migrate: "
    "код 255, Id api прежний, ревизия ffffffffffff, копий 3, строка «отказ», журнал migrate — "
    "строка ошибки, verify — красная ревизия, канарейка — запись прежнего выката; хранилище "
    "journald: постоянное — у всех 10 сверок; восстановление по рецепту памятки — "
    f"{memo_fakes.RESTORED}; {memo_fakes.OBSERVED}; {wall_fakes.HELD}; значений файла сервера, "
    "прежней пары и имени соседа в выводе, истории и .deploy — 0; стек оставлен стенду службы "
    "browser"
)
#: Окружение трёх `up` — адрес подставной заглушки шага (A550); строки канарейки второго и третьего.
STUBBED = {canary.STUB_ENV: canary.STUB}
NO_TOKEN, NO_LINK = f"{canary.NOT_DELIVERED}токен не принят", f"{canary.NOT_DELIVERED}нет связи"


def state(
    api: str = "healthy",
    files: str = FILES,
    moved: tuple[str, ...] = (),
    missing: tuple[str, ...] = (),
    bare: tuple[str, ...] = (),
    renewed: tuple[str, ...] = (),
    browser: str = "healthy",
) -> list[dict[str, Any]]:
    """Контейнеры стека после `up` — карты, как их видит `docker inspect`: имя, Id, состояние,
    метки; `moved` — с новым Id, `renewed` — с Id пересоздания шагом, `missing` — контейнеров нет,
    у `bare` в метке файлов нет наложения. migrate вышел с кодом 0, проверки здоровья у него нет —
    нет и ключа `Health` (проба 6в-3б 2026-12-07T11:27:43Z); здоровье службы браузера —
    `browser`."""
    found = []
    for name in (name for name in (*ALL, BROWSER) if name not in missing):
        status = {API: api, BROWSER: browser}.get(name, "healthy")
        health = {"Health": {"Status": status}}
        status = {"Status": "running", **health} if name != MIGRATE else {"Status": "exited"}
        ident = RENEWED if name in renewed else NEW if name in moved else IDS[name]
        mark = files.split(",", maxsplit=1)[0] if name in bare else files
        labels = {"com.docker.compose.project": "ai-geo-audit", LABEL: mark}
        found.append(
            {"Name": f"/{name}", "Id": ident, "State": status, "Config": {"Labels": labels}}
        )
    return found


def real_ups(tmp_path: Path) -> tuple[list[tuple[int, str]], list[str]]:
    """Четыре настоящих `up --rehearsal` ядра на подставной машине CI: первый — на чистой, второй и
    третий — на стеке первого (смена пароля для ядра — тот же повтор), четвёртый — на ревизии,
    которой нет в образе (запись пробы Б); после первого, второго и четвёртого — ответ `read`
    настоящего помощника по корню копий ядра: после смены пароля шаг историю не читает. Адрес
    заглушки — в окружении, `curl` трёх `up` отвечает, как заглушка шага (A550)."""
    ups, reads = [], []
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GITHUB_ACTIONS", "true")
        patch.setenv(canary.STUB_ENV, canary.STUB)
        ctx = stack_ctx(tmp_path, patch)
        for label in TAGGED.values():
            ctx.runner.images[label] = (0, rec.repo_digests())
        helper = load_helper()
        patch.setattr(helper, "BACKUPS", ctx.paths.backups, raising=False)
        read = getattr(helper, "read", None)  # до кода помощника — пусто: красное — в `live`
        for at in range(4):
            if not at:  # прочие — на стеке первого, что поднял крючок `stack_up`
                ctx.runner.become(rec.server_machine())
            volume = rec.volume_line("ai-geo-audit_db-data", "ai-geo-audit")
            ctx.runner.volumes = [volume] if at else []
            if at == 3:
                failed = (255, rec.RUN_MIGRATE_UNKNOWN_OUT, rec.RUN_MIGRATE_UNKNOWN)
                ctx.runner.answers["run migrate"] = failed
            if at < len(CURLS):  # у четвёртого `up` канарейки нет: migrate отказал (A187)
                ctx.runner.answers["curl"] = CURLS[at]
            ctx.out = io.StringIO()
            ups.append((tool.main(["up", rec.SHA, "--rehearsal"], ctx), ctx.out.getvalue()))
            with contextlib.redirect_stdout(io.StringIO()) as said:
                if read is not None:
                    read()
            reads += [said.getvalue()] if at != 2 else []
    return ups, reads


@pytest.fixture(scope="module")
def answers(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[int, str]]:
    """Настоящие ответы ядра на подставной машине тестов сверки: `verify` после удачного выката,
    запись канарейки — «доставлено» (A549); пара роли сервиса правлена, контейнеры прежние —
    красное окружение у api, db и каждой копии worker; голова образа другая, последняя строка
    истории — «отказ» того же SHA — красная ревизия и «запись прежнего выката»; `--logs` и
    `--journal` — журналы после выката, у api два Id (тесты журналов ядра); `check` чистыми
    значениями после `up --rehearsal` — пары сходятся, код 1 — отказ «образы»: в строках образов
    метки (прогон CI закрытого репозитория 2026-12-07 — «check — код 1»)."""
    found = {}
    with pytest.MonkeyPatch.context() as patch:
        for key in ("ок", "окружение", "ревизия"):
            ctx = sure.fresh(tmp_path_factory.mktemp("verify"), patch)
            if key == "окружение":
                sure.edit_live(ctx, "api", "DATABASE_URL", "stale")
                sure.edit_live(ctx, "db", "POSTGRES_APP_PASSWORD", "stale")
                for copy in range(1, params_sample.ONE.parallel_default + 1):
                    sure.edit_live(ctx, "worker", "DATABASE_URL", "stale", copy=copy)
            else:
                canary.put(ctx, canary.sent())
            if key == "ревизия":
                sure.other_head(ctx)
                seed(ctx, deployed(rec.SHA), refused(rec.SHA))
            ctx.out = io.StringIO()
            found[key] = (tool.main(["verify"], ctx), ctx.out.getvalue())
        for flag in ("--logs", "--journal"):
            ctx = journal.after_up(tmp_path_factory.mktemp("logs"), patch)
            ctx.runner.journal.append(journal.said("api", journal.good(), generation=1))
            ctx.out = io.StringIO()
            found[flag] = (tool.main(["verify", flag], ctx), ctx.out.getvalue())
    clean = (live_check.CLEAN_PORT, live_check.CLEAN_SUBNET)
    found["check"] = live_check.real_check(tmp_path_factory.mktemp("check"), *clean, images=LABELS)
    return found


class FakeStub:
    """Подставная заглушка канарейки шага (A550): адрес — `canary.STUB`; запросы — как у живой
    после двух `up`; ответы снятия — по очереди из `lefts`, дальше — пусто. Подъём и снятия — в
    `calls` машины."""

    def __init__(self, calls: list[tuple[str, ...]]) -> None:
        self.calls, self.given = calls, tuple[str, ...]()
        self.asked: list[list[str]] = [[], []]
        self.lefts: list[list[str]] = []

    def made(self, *given: str) -> FakeStub:
        self.given = given
        return self

    def start(self) -> dict[str, str]:
        self.calls.append(("stub", "start"))
        return dict(STUBBED)

    def close(self) -> list[str]:
        self.calls.append(("stub", "close"))
        return self.lefts.pop(0) if self.lefts else []


class Machine:
    """Подставные `docker` прогона, `sudo` шага и заглушка канарейки: ответы — по ходу четырёх
    `up` и семи `verify`; команды — в `calls`, команды от root с окружением — в `rooted`, окружение
    `docker exec` — в `exec_env`."""

    def __init__(
        self, ups: list[tuple[int, str]], reads: list[str], answers: dict[str, tuple[int, str]]
    ) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.rooted: list[tuple[tuple[str, ...], dict[str, str]]] = []
        self.exec_env: list[dict[str, str] | None] = []
        #: Предел и вход каждого `sudo` шага — по порядку.
        self.given: list[tuple[float, str | None]] = []
        self.images: list[str] = []
        #: Копия прогона: в неё шаг кладёт профиль seccomp клона и собирает образ browser.
        self.copy = Path("copy")
        self.ups, self.reads, self.served = list(ups), list(reads), list[tuple[int, str, str]]()
        #: stderr каждого `up` по порядку: у путей ядра без строки «итог» он не пуст.
        self.errs = ["", "", "", ""]
        self.states = [state(), state(moved=(BROWSER,)), state()]
        self.states += [state(moved=MOVED), state(renewed=(API,))]
        #: Контейнеры после пересоздания api шагом — у `inspect` его Id (A196).
        self.recreated = state(moved=MOVED, renewed=(API,))
        self.queries = ["0003", "0003", "UPDATE 1", FAKE]
        sure_ok = answers["ок"]
        self.memo = memo_fakes.Memo(self.order, compose_mod.StepError, sure_ok[1])
        self.verifies = [sure_ok, sure_ok, answers["окружение"], sure_ok, answers["ревизия"]]
        #: `verify --logs` и `verify --journal` после третьего `up` (6в-4).
        self.flagged = {flag: answers[flag] for flag in ("--logs", "--journal")}
        self.login = f"{INVALID}\n"
        #: Тома машины (проба В): том стека прогона — до шага; `up` заводит безымянный том redis без
        #: метки проекта — `down -v` его не снимает; `volume rm` снимает названный, кроме `stuck`;
        #: пересоздание api добавляет `fresh`. `network ls -q` — пусто.
        self.volumes, self.stuck, self.fresh = {ORACLE_VOLUME}, set[str](), set[str]()
        #: Коды `volume ls` по очереди — до шага, два у пересоздания api, два у уборки; дальше 0.
        self.listings: list[int] = []
        self.stub = FakeStub(self.calls)
        self.answers = dict.fromkeys(("roots", "owner", "clean", "down", "recreate"), (0, ""))
        self.answers |= {"env-init": (0, "создано: 11\n"), "put-secret": (0, "внесено: 7\n")}
        self.answers |= {"leaks": (0, "0\n"), "journalctl": (0, rec.JOURNAL_MIGRATE)}
        self.answers |= {"mask": (0, ""), "check": answers["check"], "pair": (0, json.dumps(PRIOR))}

    def __call__(self, *args: str, limit: str, check: bool = True, **kw: Any) -> str:
        self.calls.append(("docker", *args))
        if args[0] == "inspect":  # как docker: строки названных, что есть и прошли шаблон шага
            found = self.recreated if args[2] == "{{.Id}}" else self.states.pop(0)
            items = {item["Name"][1:]: item for item in found}
            rows = {name: inspected(args[2], items[name]) for name in args[3:] if name in items}
            lost = [name for name in args[3:] if rows.get(name) is None]
            if check and lost:  # обёртка docker оракула: код не 0 — красное хвостом stderr
                tail = " | ".join(f"Error: No such object: {name}" for name in lost)
                raise compose_mod.StepError(f"docker inspect — код 1: {tail}")
            return "".join(f"{rows[name]}\n" for name in args[3:] if name not in lost)
        if args[0] == "exec" and "python" in args:  # вход прежним адресом из контейнера api
            self.exec_env.append(kw.get("env"))
            return self.login
        if args[0] == "exec":
            return self.queries.pop(0) + "\n"
        if args[:2] == ("volume", "ls"):
            code = self.listings.pop(0) if self.listings else 0
            if code and check:  # как обёртка docker оракула: код не 0 — красное хвостом stderr
                raise compose_mod.StepError(f"docker volume — код {code}: x")
            return "" if code else "".join(f"{name}\n" for name in sorted(self.volumes))
        if args[:2] == ("volume", "rm"):
            self.volumes -= set(args[2:]) - self.stuck
        return ""

    def sudo(
        self,
        *argv: str,
        env: dict[str, str] | None = None,
        limit: float = 300,
        data: str | None = None,
    ) -> Any:
        self.calls.append(("sudo", *argv))
        self.given.append((limit, data))
        self.rooted.append((argv, dict(env or {})))
        if argv[1] == "mask":  # как помощник: значения файла сервера и окружения — «<значение>»
            code = self.answers["mask"][0]
            shown = "" if code else (data or "").replace(MARKED, "<значение>")
            for value in sorted((env or {}).values(), key=len, reverse=True):
                shown = shown.replace(value, "<значение>")
            return subprocess.CompletedProcess(list(argv), code, shown, "")
        if argv[1] == "up":
            self.volumes.add(LEFT)
            code, out = self.ups.pop(0)
            err = self.errs.pop(0)
            self.served.append((code, out, err))
            return subprocess.CompletedProcess(list(argv), code, out, err)
        if argv[1] == "verify":
            flag = argv[2]
            code, out = self.flagged[flag] if flag in self.flagged else self.verifies.pop(0)
            self.served.append((code, out, ""))
            return subprocess.CompletedProcess(list(argv), code, out, "")
        if argv[1] == "read" and "read" not in self.answers:
            return subprocess.CompletedProcess(list(argv), 0, self.reads.pop(0), "")
        code, out = self.answers[argv[1]]
        return subprocess.CompletedProcess(list(argv), code, out, "")

    def root(self, *argv: str, env: dict[str, str] | None = None, **_kw: Any) -> Any:
        self.calls.append(("root", *argv))
        self.rooted.append((argv, dict(env or {})))
        key = "recreate" if RECREATE in argv else "down"
        self.volumes |= self.fresh if key == "recreate" else set()
        code, out = self.answers["journalctl" if argv[0] == "journalctl" else key]
        return subprocess.CompletedProcess(list(argv), code, out, "")

    def modes(self) -> list[str]:
        return [call[2] for call in self.calls if call[0] == "sudo"]

    def order(self) -> list[str]:
        """Режимы `sudo`, подъём и снятия заглушки и пересоздание api — по порядку."""
        kept = [call for call in self.calls if call[0] in ("sudo", "stub") or RECREATE in call]
        return [
            call[2] if call[0] == "sudo" else call[1] if call[0] == "stub" else "recreate"
            for call in kept
        ]


def sudos(machine: Machine) -> list[tuple[str, ...]]:
    return [call for call in machine.calls if call[0] == "sudo"]


def real_outs(machine: Machine) -> list[tuple[int, str, str]]:
    """Выводы четырёх `up` и пяти `verify`, что машина отдала шагу: код, stdout и stderr."""
    return machine.served


def masked(machine: Machine) -> list[str | None]:
    """Входы помощника `mask` по порядку."""
    given = zip(machine.given, machine.modes(), strict=True)
    return [data for (_limit, data), mode in given if mode == "mask"]


@pytest.fixture
def step(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType | None:
    """Шаг на запросе на слияние машины CI; клон джобы — на SHA, `origin` — адрес GitHub, профиль
    seccomp клона собран, временный каталог раннера — свой. Файла шага нет — `None`: тест
    краснеет на утверждении в `live` (L199)."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    (tmp_path / "runner").mkdir()
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path / "runner"))
    if not STEP.is_file():
        return None
    module = importlib.import_module("stack_oracle_up")
    (tmp_path / "profile.json").write_text(PROFILE, encoding="utf-8")
    monkeypatch.setattr(sys.modules["stack_oracle_browser"], "SECCOMP", tmp_path / "profile.json")
    monkeypatch.setattr(module, "git", lambda *argv: rec.SHA if argv[0] == "rev-parse" else ORIGIN)
    monkeypatch.setattr(module, "free_slot", lambda _run, _step: (CLEAN_PORT, CLEAN_SUBNET))
    return module


@pytest.fixture
def machine(tmp_path: Path, answers: dict[str, tuple[int, str]]) -> Machine:
    made = Machine(*real_ups(tmp_path), answers)
    made.copy = tmp_path / "copy"
    (made.copy / "deploy" / "browser").mkdir(parents=True)
    return made


def live(step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine) -> str:
    """Шаг на подставной машине: `sudo` и `root` шага и модуля 6в-4, его заглушка канарейки."""
    assert step is not None, STEP
    monkeypatch.setattr(step, "sudo", machine.sudo)
    monkeypatch.setattr(step, "root", machine.root)
    monkeypatch.setattr(step, "Stub", machine.stub.made, raising=False)  # до кода 6в-4 — нет
    machine.memo.patch(step, monkeypatch)
    wall_fakes.patch(monkeypatch, machine.calls, step)
    if (logs := sys.modules.get("stack_oracle_logs")) is not None:
        monkeypatch.setattr(logs, "root", machine.root)
    run = SimpleNamespace(name=NAME, image=f"{NAME}-backend:oracle", docker=machine)
    run.copy, run.facts = machine.copy, {"slot": (PORT, SUBNET)}
    return str(step.step_live_up(run, tool))


def test_a401_a188_a194_a190_a550_four_rehearsals_and_seven_verifies_in_order(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """A401, A188, A194, A190, A550: метки образов прогона, корни, `env-init`, файл владельца;
    заглушка канарейки — до первого `up`, снята после второго, её адрес — окружением трёх `up`,
    токен и чат — те, что в файле владельца; `up` и `verify` — первый и второй с чтением истории;
    правка пары, `verify` до третьего `up`, `check`, третий `up`, вход прежним адресом, `verify`;
    `verify --logs`, пересоздание api, `verify --journal`; ревизия ставится до четвёртого, чтение и
    `verify` после него; поиск значений — по выводу всех команд, и в stderr `up`; снятие заглушки;
    строка о хранилище journald — у всех десяти сверок (A548). Уборки на зелёном нет: стек остаётся
    стенду службы browser (К7, `test_stack_oracle_up_browser.py`).
    Значения — окружением, в аргументах — режимы, пути, имена и метки (A183)."""
    machine.errs[1] = f"{SUDO_WARNING}\n"
    assert live(step, monkeypatch, machine) == LINE
    first, password = ["up", "read", "verify"], ["pair", "verify", "check", "up", "verify"]
    middle = [*first, *first, "close", *password, "verify", "recreate", "verify", *first]
    head = ["roots", "env-init", "owner", "put-secret", "start"]
    assert machine.order() == [*head, *middle, "leaks", "close"]
    tags = [call[3:] for call in machine.calls if call[1:3] == ("image", "tag")]
    sources = tuple(f"{NAME}-{role}:oracle" for role in tool.ROLES.values())
    assert tags == list(zip(sources, TAGGED.values(), strict=True))
    queries = [call[-1] for call in machine.calls if call[1:3] == ("exec", "ai-geo-audit-db-1")]
    assert [query.rsplit('"', 2)[1] for query in queries][2] == PLANT
    values = [str(CLEAN_PORT), CLEAN_SUBNET, f"http://127.0.0.1:{PORT}/", "example.test"]
    values += [*PRIOR.values(), canary.STUB]
    assert not [arg for call in machine.calls for arg in call if any(v in arg for v in values)]
    owner = next(env for argv, env in machine.rooted if argv[1:2] == ("owner",))
    assert (owner["WEB_PORT"], owner["NEIGHBOR_HEALTH_URLS"]) == (str(CLEAN_PORT), values[2])
    bot = (owner["ALERT_TELEGRAM_BOT_TOKEN"], owner["ALERT_TELEGRAM_CHAT_ID"], rec.SHA)
    assert machine.stub.given == bot
    renew = next((argv, env) for argv, env in machine.rooted if RECREATE in argv)
    assert renew == (RENEW, LABELS)
    assert not [argv for argv, _env in machine.rooted if "down" in argv]
    assert not [call for call in machine.calls if call[1:3] == ("volume", "rm")]
    given = list(zip(sudos(machine), machine.given, strict=True))
    ups = [(call[2:], limit) for call, (limit, _data) in given if call[2] == "up"]
    assert ups == [(("up", "--rehearsal", rec.SHA), 1200)] * 4
    assert [env for argv, env in machine.rooted if argv[1:2] == ("up",)] == [STUBBED] * 3 + [{}]
    plain = ("verify", "--rehearsal")
    flagged = [("verify", flag, "--rehearsal") for flag in ("--logs", "--journal")]
    verifies = [call[2:] for call, _given in given if call[2] == "verify"]
    assert verifies == [plain] * 4 + flagged + [plain]
    data = machine.given[machine.modes().index("leaks")][1] or ""
    assert all(out + err in data for _code, out, err in real_outs(machine))
    assert SUDO_WARNING in data and machine.answers["check"][1] in data


def test_a514_worker_copies_of_the_step_are_the_copies_of_its_server_file(
    step: ModuleType | None,
) -> None:
    """A514 (7): копии worker в `NAMES` шага — по ключу копий файла сервера репетиции, не меньше
    двух; в основном файле числа копий нет. Иная правка числа без шага — красное здесь, а не
    копия, которую «на наложении» и «Id прежние» не видят."""
    assert step is not None, STEP
    worker = compose_file("docker-compose.yml")["services"]["worker"]
    assert "deploy" not in worker
    assert step.OWNER["AUDIT_PARALLEL_DEFAULT"] == str(COPIES) and COPIES >= 2
    assert [name for name in step.NAMES if "-worker-" in name] == list(WORKERS)


def spoil_text(at: int, old: str, new: str) -> Callable[[Machine], None]:
    """Вывод `up` с номером `at` — с заменой строки."""

    def change(machine: Machine) -> None:
        code, out = machine.ups[at]
        assert old in out
        machine.ups[at] = (code, out.replace(old, new))

    return change


def spoil_read(at: int, edit: Callable[[dict[str, Any]], None]) -> Callable[[Machine], None]:
    """Ответ `read` после `up` с номером `at` — с правкой."""

    def change(machine: Machine) -> None:
        found = json.loads(machine.reads[at])
        edit(found)
        machine.reads[at] = json.dumps(found, ensure_ascii=False)

    return change


def put(field: str, at: int, value: Any) -> Callable[[Machine], None]:
    """Ответ docker, базы или помощника по очереди — подменённый."""
    return lambda machine: getattr(machine, field).__setitem__(at, value)


def spoil_verify(
    at: int | str, old: str, new: str, code: int | None = None
) -> Callable[[Machine], None]:
    """Вывод `verify` с номером `at` или с флагом `at` (`--logs`, `--journal`) — с заменой строки
    и, если задан, с другим кодом."""

    def change(machine: Machine) -> None:
        outs: Any = machine.flagged if isinstance(at, str) else machine.verifies
        was, out = outs[at]
        assert old in out
        outs[at] = (was if code is None else code, out.replace(old, new))

    return change


def revise(at: int, row: int, value: str) -> Callable[[Machine], None]:
    """Ревизия строки истории `row` в ответе `read` после `up` с номером `at` (A541)."""

    def edit(found: dict[str, Any]) -> None:
        line = json.loads(found["history"][row]) | {"revision": value}
        found["history"][row] = json.dumps(line, ensure_ascii=False)

    return spoil_read(at, edit)


SNAP = f"снимок соседа с выката: {sure.SAME}"
NO_SNAP = "первый up: verify: нет «снимок соседа с выката: … пропало 0, новых 0»"
#: Строки о хранилище journald нет или она не того вида — у одной из сверок шага (A548).
NOT_STORED = "хранилище journald: без строки того вида — 1"


def first_unlike(machine: Machine) -> None:
    """Запрос 1 к заглушке не того вида: она отвечает 400, первый `up` красный раньше `removed`."""
    machine.stub.asked = [["text"]]
    spoil_text(0, canary.DELIVERED, f"{canary.NOT_DELIVERED}ответ 400 без ok")(machine)


REDS = [
    (spoil_text(0, "итог: ок", "итог: x"), "первый up: нет «итог: ок»"),
    (spoil_text(0, FIRST, "копия базы: x"), f"первый up: нет «{FIRST}»"),
    (spoil_text(0, VERIFIED, "сверено строк: 8, красных: 0"), f"первый up: нет «{VERIFIED}»"),
    (spoil_text(1, VERIFIED, "сверено строк: 9, красных: 1"), f"второй up: нет «{VERIFIED}»"),
    (spoil_text(0, canary.DELIVERED, canary.SKIP), f"первый up: нет «{canary.DELIVERED}»"),
    (spoil_text(1, NO_TOKEN, canary.DELIVERED), f"второй up: нет «{NO_TOKEN}»"),
    (
        put("states", 0, state(files=FILES.split(",", maxsplit=1)[0])),
        "первый up: " + "; ".join(f"{name}: не на наложении" for name in (*NAMES, BROWSER)),
    ),
    (put("states", 0, state(bare=WORKERS[1:2])), f"первый up: {WORKERS[1]}: не на наложении"),
    (put("states", 0, state(missing=WORKERS[:1])), f"первый up: {WORKERS[0]}: нет контейнера"),
    (put("states", 0, state(api="starting")), "первый up: api не здоров"),
    (
        put("states", 0, state(missing=("ai-geo-audit-web-1",))),
        "первый up: ai-geo-audit-web-1: нет контейнера",
    ),
    (
        put("states", 0, state(missing=(API,))),
        "первый up: ai-geo-audit-api-1: нет контейнера; api не здоров",
    ),
    (
        spoil_read(0, lambda found: found["copies"].append([COPY, "600", True])),
        "первый up: история — не одна строка «выкат» с метками и ревизией, без копии: строк 1",
    ),
    (
        spoil_read(0, lambda found: found["history"].clear()),
        "первый up: история — не одна строка «выкат» с метками и ревизией, без копии: строк 0",
    ),
    (
        revise(0, 0, "0004"),
        "первый up: история — не одна строка «выкат» с метками и ревизией, без копии: строк 1",
    ),
    (
        spoil_verify(0, "итог: ок", "итог: отказ — сверка красная: порты — нужен `up`", 1),
        "первый up: verify — код 1; итог: отказ — сверка красная: порты — нужен `up`",
    ),
    (
        spoil_verify(0, VERIFIED, "сверено строк: 9, красных: 1"),
        f"первый up: verify: нет «{VERIFIED}»",
    ),
    (
        spoil_verify(0, "WEB_ADDRESS дошёл до api", "WEB_ADDRESS"),
        "первый up: verify: нет «WEB_ADDRESS дошёл до api»",
    ),
    (spoil_verify(0, SNAP, SNAP.replace("с выката", "за verify")), NO_SNAP),
    (spoil_verify(0, SNAP, SNAP.replace("пропало 0", "пропало 1")), NO_SNAP),
    (spoil_verify(0, SNAP, SNAP.replace("перезапусков 0", "перезапусков 2")), NO_SNAP),
    (spoil_verify(0, SNAP, SNAP.replace(f"общих {sure.SHARED}", "общих 0")), NO_SNAP),
    (
        spoil_verify(0, canary.CURRENT, canary.NO_RECORD),
        f"первый up: verify: нет «канарейка: доставлено — выкат {rec.SHA[:12]}, …»",
    ),
    (
        lambda machine: setattr(machine.stub, "asked", [["text"], []]),
        "заглушка канарейки: запрос 1 — не тот: text",
    ),
    (
        lambda machine: machine.stub.lefts.append(["порт принимает"]),
        "заглушка канарейки: порт принимает",
    ),
    (
        first_unlike,
        f"первый up: нет «{canary.DELIVERED}»; заглушка канарейки: запрос 1 — не тот: text",
    ),
    (
        spoil_verify("--logs", SCANNED, journal.CLEAN.format(n=0)),
        "verify --logs: нет «журналы: строк просмотрено N, совпадений 0» с N > 0",
    ),
    (
        spoil_verify("--logs", SCANNED, f"{SCANNED}\nT {journal.NOT_READ.format(k=1)}"),
        "verify --logs: есть «строк журнала не прочитано»",
    ),
    (
        lambda machine: machine.answers.__setitem__("recreate", (1, "")),
        "пересоздание api: код 1",
    ),
    (lambda machine: machine.fresh.add(f"{NAME}_extra"), "пересоздание api: новых томов 1"),
    (
        lambda machine: setattr(machine, "recreated", state(moved=MOVED)),
        "пересоздание api: Id api прежний",
    ),
    (
        spoil_verify("--journal", TWO_IDS, journal.ONE_ID),
        "verify --journal: нет «журнал api: Id прежний и новый — N» с N от 2",
    ),
    (spoil_text(0, journal.PERSISTENT, "хранилище journald: x"), NOT_STORED),
    (spoil_verify("--journal", journal.PERSISTENT, ""), NOT_STORED),
    (spoil_verify(4, "красных: 1", "x"), "хранилище journald: сверок 9, а не 10"),
    (
        put("states", 1, state(missing=(DB,), moved=(BROWSER,))),
        "второй up: ai-geo-audit-db-1: нет контейнера",
    ),
    (
        put("states", 1, state(moved=("ai-geo-audit-web-1", BROWSER))),
        "второй up: ai-geo-audit-web-1: Id сменился",
    ),
    (
        put("states", 1, state(moved=(*WORKERS[-1:], BROWSER))),
        f"второй up: {WORKERS[-1]}: Id сменился",
    ),
    (put("queries", 1, "0006"), "второй up: ревизия сменилась"),
    (
        spoil_read(1, lambda found: found["copies"][0].__setitem__(1, "644")),
        "второй up: копия — не одна, 600 и PGDMP: копий 1",
    ),
    (
        spoil_read(1, lambda found: found["copies"][0].__setitem__(2, False)),
        "второй up: копия — не одна, 600 и PGDMP: копий 1",
    ),
    (
        spoil_read(1, lambda found: found["history"].pop()),
        "второй up: история — у второй строки не каталог копии: строк 1",
    ),
    (revise(1, 1, "0004"), "второй up: ревизия строки «выкат» — не та же"),
    (
        spoil_verify(1, VERIFIED, "сверено строк: 9, красных: 1"),
        f"второй up: verify: нет «{VERIFIED}»",
    ),
    (
        spoil_text(3, f"прежний выкат — {rec.SHA[:12]}", "прежний выкат — x"),
        "четвёртый up: нет «прежний выкат» первых up",
    ),
    (
        lambda machine: machine.ups.__setitem__(3, machine.ups[1]),
        "четвёртый up: код 0, отказа migrate нет; итог: ок",
    ),
    (
        put("states", 4, state(missing=(API,))),
        "четвёртый up: ai-geo-audit-api-1: нет контейнера",
    ),
    (put("states", 4, state()), "четвёртый up: Id api сменился"),
    (put("states", 4, state(api="unhealthy", renewed=(API,))), "четвёртый up: api не здоров"),
    (put("queries", 3, "0003"), "четвёртый up: ревизия — не выдуманная"),
    (
        spoil_read(2, lambda found: found["copies"].pop()),
        "четвёртый up: новой копии нет: копий 2",
    ),
    (
        spoil_read(2, lambda found: found["history"].pop()),
        "четвёртый up: строк истории 3, последняя — выкат",
    ),
    (
        spoil_read(2, lambda found: found["history"].pop(0)),
        "четвёртый up: строк истории 3, последняя — отказ",
    ),
    (
        spoil_read(2, lambda found: found["history"].append(found["history"][0])),
        "четвёртый up: строк истории 5, последняя — выкат",
    ),
    (
        lambda machine: machine.answers.__setitem__("read", (2, "")),
        "чтение истории и копий: код 2",
    ),
    (
        lambda machine: machine.answers.__setitem__("journalctl", (0, rec.alembic(*rec.PASS))),
        "четвёртый up: journalctl: код 0, строки ошибки migrate нет",
    ),
    (
        lambda machine: machine.verifies.__setitem__(4, machine.verifies[3]),
        "четвёртый up: verify — код 0, не красная ревизия; итог: ок; нет «канарейка: запись "
        f"прежнего выката {rec.SHA[:12]}, …»",
    ),
    (
        spoil_verify(4, canary.PRIOR, canary.CURRENT),
        f"четвёртый up: нет «канарейка: запись прежнего выката {rec.SHA[:12]}, …»",
    ),
    (
        spoil_verify(4, "красная: ревизия", "красная: окружение"),
        "четвёртый up: verify — код 1, не красная ревизия; итог: отказ — сверка красная: "
        "окружение — нужен `up` или разбор",
    ),
    (
        lambda machine: machine.answers.__setitem__("leaks", (0, "API_DATABASE_URL\n")),
        "значения в выводе, истории или журнале хода: API_DATABASE_URL",
    ),
    (
        lambda machine: machine.answers.__setitem__("leaks", (0, "PRIOR_API_DATABASE_URL\n")),
        "значения в выводе, истории или журнале хода: PRIOR_API_DATABASE_URL",
    ),
    (lambda machine: machine.answers.__setitem__("leaks", (2, "")), "поиск значений: код 2"),
]


@pytest.mark.parametrize(("spoil", "why"), REDS)
def test_a401_a188_a194_a190_red_on_each_judged_line_and_teardown_runs(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    spoil: Callable[[Machine], None],
    why: str,
) -> None:
    """План, «шаг красный, если»: каждое расхождение — красное словами, без значений; снятие
    заглушки и уборка — и на красном."""
    assert step is not None, STEP
    spoil(machine)
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == why
    assert (machine.modes()[-1], ("stub", "close") in machine.calls) == ("clean", True)


def test_a401_red_before_teardown_keeps_its_reason(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """Причина красного до уборки не теряется и при несъятой уборке."""
    machine.answers["clean"] = (2, "")
    machine.ups[0] = (1, machine.ups[0][1])
    with pytest.raises(
        compose_mod.StepError, match=r"^первый up: код 1; итог: ок; уборка: не снято — корни$"
    ):
        live(step, monkeypatch, machine)


def test_a401_roots_refused_is_red_without_teardown(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """`sudo -n` отказал на корнях — красное с кодом; убирать нечего: корни не заведены, метки —
    в образах прогона, их снимет уборка оракула."""
    machine.answers["roots"] = (1, "sudo: a password is required\n")
    with pytest.raises(compose_mod.StepError, match=r"^корни сервера: код 1$"):
        live(step, monkeypatch, machine)
    assert machine.modes() == ["roots"]
    assert machine.images == [f"{NAME}-browser:oracle", *TAGGED.values()]


def test_a401_origin_not_of_github_form_is_red_before_any_command(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """Путь меток — ядром выката от `origin` клона джобы (расхождение 10): адрес не вида
    https://github.com/<владелец>/<имя> — красное с отказом ядра до меток и корней: шаг ничего
    не тронул."""
    assert step is not None, STEP
    plain = ORIGIN.replace("https://", "http://", 1)
    monkeypatch.setattr(step, "git", lambda *argv: rec.SHA if argv[0] == "rev-parse" else plain)
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    form = "https://github.com/<владелец>/<имя>"
    assert str(red.value) == f"адрес origin клона: адрес origin — не {form}: схема не https"
    assert (machine.calls, machine.images) == ([], [])


def test_a401_git_reads_the_job_clone_and_names_its_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`git` шага только читает клон джобы — `git -C <клон>`: ответ без перевода строки; код не 0
    — красное с подкомандой и кодом; `git` не запустился — с именем сбоя, без текста исключения."""
    module = importlib.import_module("stack_oracle_up")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "remote", "add", "origin", ORIGIN], check=True)
    monkeypatch.setattr(module, "CLONE", tmp_path)
    assert module.git("remote", "get-url", "origin") == ORIGIN
    with pytest.raises(compose_mod.StepError, match=r"^git rev-parse: код 128$"):
        module.git("rev-parse", "HEAD")
    monkeypatch.setenv("PATH", "")
    with pytest.raises(compose_mod.StepError, match=r"^git remote: FileNotFoundError$"):
        module.git("remote", "get-url", "origin")


@pytest.mark.parametrize(
    ("env", "said"),
    [
        ({"GITHUB_ACTIONS": None}, "пропуск: не машина CI"),
        ({"GITHUB_EVENT_NAME": "push"}, "пропуск: не запрос на слияние"),
    ],
    ids=["не-CI", "не-запрос"],
)
def test_a401_skips_outside_a_pull_request_in_words(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    env: dict[str, str | None],
    said: str,
) -> None:
    """Вне машины CI и не на запросе на слияние — пропуск словами, ни одной команды (decisions:
    живой подъём — только на запросе)."""
    for name, value in env.items():
        if value is None:
            monkeypatch.delenv(name)
        else:
            monkeypatch.setenv(name, value)
    assert live(step, monkeypatch, machine).startswith(said)
    assert machine.calls == []


def refused_up(tmp_path: Path) -> tuple[int, str]:
    """Настоящий отказ `up --rehearsal` ядра до стека — A400: `GITHUB_ACTIONS` не «true»."""
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("GITHUB_ACTIONS", raising=False)
        ctx = stack_ctx(tmp_path, patch)
        ctx.runner.become(rec.server_machine())
        ctx.out = io.StringIO()
        return tool.main(["up", rec.SHA, "--rehearsal"], ctx), ctx.out.getvalue()


REFUSED = "итог: отказ — вход: режим репетиции — только на машине джобы CI"


@pytest.mark.parametrize(("at", "label"), [(0, "первый up"), (1, "второй up")])
def test_a401_up_refused_before_the_stack_names_its_result_line(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    tmp_path: Path,
    at: int,
    label: str,
) -> None:
    """Разбор третьей 2026-12-02 (прогон CI закрытого репозитория 2026-12-03): `up` отказал до стека
    — красное сразу, с кодом и строкой «итог» его вывода под маской помощника, а не «No such object»
    сверки контейнеров: контейнеры сверяются только после кода 0. Уборка — и тут."""
    assert step is not None, STEP
    code, said = refused_up(tmp_path / "refused")
    assert (code, REFUSED in said) == (1, True)
    machine.ups[at] = (code, said)
    machine.states[at] = state(missing=ALL)
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == f"{label}: код 1; {REFUSED}"
    assert machine.modes()[-1] == "clean"
    assert masked(machine) == [REFUSED]


def core_outside_session(tmp_path: Path) -> tuple[int, str, str]:
    """Настоящий отказ ядра вне сессии — каталога сервиса нет: код 1, «отказ: …» в stderr, строки
    «итог» нет (`main` ядра)."""
    with pytest.MonkeyPatch.context() as patch:
        ctx = make_ctx(tmp_path, patch)
        ctx.paths.sample.unlink()  # образец клона, что кладёт контекст: каталог — пустой
        ctx.paths.service.rmdir()
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = tool.main(["up", rec.SHA, "--rehearsal"], ctx)
        return code, ctx.out.getvalue(), err.getvalue()


def interpreter_without_core(tmp_path: Path) -> tuple[int, str, str]:
    """Настоящий ответ `python3 -I` без файла ядра — код 2, его строка в stderr."""
    argv = [sys.executable, "-I", str(tmp_path / "deploy.py"), "up", "--rehearsal", rec.SHA]
    done = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=60)
    return done.returncode, done.stdout, done.stderr


def sudo_refused(_tmp_path: Path) -> tuple[int, str, str]:
    """`sudo -n` без права — код 1, его строка в stderr."""
    return 1, "", "sudo: a password is required\n"


@pytest.mark.parametrize(
    ("at", "made", "head"),
    [
        (0, core_outside_session, "первый up: код 1"),
        (1, interpreter_without_core, "второй up: код 2"),
        (3, sudo_refused, "четвёртый up: код 1, отказа migrate нет"),
    ],
    ids=["ядро-вне-сессии", "python3-без-файла", "sudo-n"],
)
def test_a401_up_without_result_line_is_red_with_its_last_stderr_line(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    tmp_path: Path,
    at: int,
    made: Callable[[Path], tuple[int, str, str]],
    head: str,
) -> None:
    """Приёмка третьей к `d59a1f1`: строки «итог» нет — отказ ядра вне сессии, `python3 -I` без
    файла, отказ `sudo -n`; красное — кодом (не только 1) и последней строкой stderr под маской;
    четвёртый `up` с кодом 1, но не отказом migrate, — красный. Уборка — и тут."""
    assert step is not None, STEP
    code, out, err = made(tmp_path / "made")
    last = err.strip().splitlines()[-1]
    assert (code != 0, "итог: " in out) == (True, False)
    machine.ups[at], machine.errs[at] = (code, out), err
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == f"{head}; {last}"
    assert masked(machine) == [last]
    assert machine.modes()[-1] == "clean"


@pytest.mark.parametrize(
    ("at", "head"),
    [(0, "первый up: код 1"), (3, "четвёртый up: код 1, отказа migrate нет")],
    ids=["первый", "четвёртый"],
)
def test_a183_red_line_of_up_is_the_answer_of_the_helper_mask(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    tmp_path: Path,
    at: int,
    head: str,
) -> None:
    """A183, приёмка третьей к `d59a1f1`: строка красного `up` — ответ помощника `mask`, а не его
    вход: значение файла сервера в ней — «<значение>», у красного четвёртого `up` тоже."""
    assert step is not None, STEP
    code, said = refused_up(tmp_path / "refused")
    line = f"{REFUSED}: {MARKED}"
    machine.ups[at] = (code, said.replace(REFUSED, line))
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == f"{head}; {REFUSED}: <значение>"
    assert masked(machine) == [line]


def test_a183_helper_mask_refused_shows_no_line_and_names_its_code(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine, tmp_path: Path
) -> None:
    """Помощник `mask` отказал — строка `up` не показана: красное с кодом помощника, вход без
    маски не печатается (A183)."""
    assert step is not None, STEP
    machine.answers["mask"] = (2, "")
    machine.ups[0] = refused_up(tmp_path / "refused")
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == "первый up: код 1; строка не показана: код 2"


def test_inspect_runs_the_template_over_the_map_as_docker_29() -> None:
    """Запись пробы 6в-3б (2026-12-07T11:27:43Z, docker 29.9.3; прогон CI закрытого репозитория —
    «третий up: ai-geo-audit-migrate-1: нет контейнера»): шаблон исполняется над картой контейнера —
    у migrate без проверки здоровья `{{if .State.Health}}` даёт отказ шаблона, строки нет; у api —
    строка со здоровьем; узел `State` через json — строка migrate есть."""
    old = "{{.Name}} {{.Id}} {{if .State.Health}}{{.State.Health.Status}}{{else}}-{{end}} "
    old += "{{json .Config.Labels}}"
    items = {item["Name"][1:]: item for item in state()}
    assert inspected(old, items[MIGRATE]) is None
    assert (inspected(old, items[API]) or "").startswith(f"/{API} {IDS[API]} healthy {{")
    assert inspected("{{json .State}}", items[MIGRATE]) == '{"Status":"exited"}'


def test_the_step_images_are_the_images_of_the_deploy(step: ModuleType | None) -> None:
    """Метки репетиции, окружение уборки и отказ «образы» шага — по тем же именам и в том же
    порядке, что `IMAGES` выката: образ, добавленный выкату, шаг не потеряет молча."""
    assert step is not None, STEP
    assert step.IMAGES == tool.IMAGES
