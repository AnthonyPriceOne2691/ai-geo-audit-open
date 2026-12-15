"""Шаги оракула воркера (Ч3.2б; A512, A513) на поднятом стеке: копии `worker` — все контейнеры
сервиса, а не первый; регистрации в Redis по hostname копии; команда здоровья изнутри копий и
разовым контейнером; соединений с базой без задач нет; SIGKILL главному процессу копии; мягкая
остановка копии без задачи и сервиса пробы посреди шага. Сервис пробы — тот же образ, обвязка
`scripts/oracle_worker/` смонтирована только для чтения, второй `-f` — только в шаге A513 (В8).
Шаги стоят до поиска секретов на живом стеке: журналы worker судит он (L158).
"""

from __future__ import annotations

import functools
import ipaddress
import json
import os
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from stack_oracle_compose import (
    StepError,
    compose,
    compose_base,
    output,
    parse_time,
    service_log,
    stack_env,
)
from stack_oracle_roles import superuser
from stack_oracle_stop import STOPPED, child_of_init, judge

if TYPE_CHECKING:
    import subprocess
    from datetime import datetime

    from stack_oracle import Run

SERVICE, PROBE, NUMBER = "worker", "probe", "com.docker.compose.container-number"
#: Файл сервиса пробы и обвязка в нём (A513, В8): второй `-f` — только в командах шага A513.
PROBE_FILE, JOBS = "scripts/oracle_worker/compose.yaml", "/oracle_worker/oracle_jobs.py"
#: Главный процесс воркера и команда здоровья — путь воркера в образе (наследство плана Ч1.5а).
WORKER = ("python", "-m", "ai_geo_audit.worker")
HEALTH = ("python", "-m", "ai_geo_audit.worker.health")
#: Ответ команды здоровья без регистрации этой жизни (`worker/health.py`) и запись входа воркера
#: после `work()` (`worker/service.py`) — довод вердикта «остановлен».
NOT_REGISTERED = "воркер не зарегистрирован в очереди audits"
LOGGER, RECORD = "ai_geo_audit.worker", "воркер: остановлен"
#: Сроки, с: опрос; удержание соединения и оба перехода счёта (решение 2026-12-08); A512 —
#: перезапуск после SIGKILL, новая регистрация от `StartedAt`, healthy от сигнала.
POLL, HOLD, CONTROL, RESTART, FRESH, HEALTHY = 0.5, 5, 10.0, 30.0, 30.0, 60.0
#: A513: регистрация в `state=idle` (L328); остановка копии без задачи и пробы (5 с + 2 с); шаг 1
#: пробной задачи; продолжение после нового старта; копии healthy после `start`.
READY, IDLE_STOP, PROBE_STOP, FIRST, REST, BACK = 30.0, 5.0, 7.0, 20.0, 40.0, 90.0

#: Процессы контейнера, у которых argv начинается словами аргументов сценария: pid и pid родителя.
#: Сверяются слова, а не префикс строки: команда здоровья `…worker.health` и init с той же
#: командой в хвосте не находятся. Корень — `ORACLE_PROC`, без него `/proc` (тест — миниатюра).
FIND = """
import os, pathlib, sys
want = [word.encode() for word in sys.argv[1:]]
for proc in pathlib.Path(os.environ.get("ORACLE_PROC", "/proc")).glob("[0-9]*"):
    try:
        argv = (proc / "cmdline").read_bytes().split(b"\\0")
        parent = (proc / "stat").read_text().rsplit(")", 1)[1].split()[1]
    except OSError:
        continue
    if proc.name != str(os.getpid()) and argv[: len(want)] == want:
        print(proc.name, parent)
"""
#: Удержание соединения с базой изнутри копии: адрес — из окружения контейнера, в строке команды
#: и в выводе его нет; выход — сам, через `sys.argv[1]` с.
HOLDER = """
import asyncio, os, sys
import asyncpg
async def hold():
    connection = await asyncpg.connect(os.environ["DATABASE_URL"].replace("+asyncpg", "", 1))
    await asyncio.sleep(float(sys.argv[1]))
    await connection.close()
asyncio.run(hold())
"""
#: Регистрации реестра очереди договора одним вызовом: ключ, hostname, state, время `death` или «-»,
#: `birth`; пароль — из окружения контейнера redis, в строке команды его нет.
LUA = """
local out = {}
for _, key in ipairs(redis.call('SMEMBERS', KEYS[1])) do
  local f = redis.call('HMGET', key, 'hostname', 'state', 'death', 'birth')
  out[#out + 1] = table.concat({key, f[1] or '-', f[2] or '-', f[3] or '-', f[4] or '-'}, ' ')
end
return out
"""
CLI = 'REDISCLI_AUTH="$REDIS_PASSWORD" exec redis-cli EVAL "$1" 1 rq:workers:audits'
#: Соединения с адресов копий: только `client backend` — автоочистка и служебные не в счёт.
COUNT = (
    "SELECT count(*) FROM pg_stat_activity WHERE backend_type = 'client backend' "
    "AND client_addr = ANY ('{{{}}}'::inet[]);"
)


def wait[T](
    case: str,
    limit: float,
    look: Callable[[], T],
    done: Callable[[T], bool],
    show: Callable[[T], object] = str,
) -> T:
    """Опрос `look` раз в `POLL` с до `done`, не дольше `limit` с; по пределу — красное: случай
    словами и последний ответ (L162)."""
    deadline = time.monotonic() + limit
    seen = look()
    while not done(seen):
        if time.monotonic() >= deadline:
            raise StepError(f"{case}: {show(seen)}")
        time.sleep(POLL)
        seen = look()
    return seen


def number(item: dict[str, Any]) -> int:
    """Номер копии compose — из метки контейнера."""
    return int(item["Config"]["Labels"][NUMBER])


def copies(run: Run) -> list[dict[str, Any]]:
    """Все контейнеры сервиса worker, а не первый: описания `docker inspect` по номеру копии."""
    ids = compose(run, "ps", "--all", "--quiet", SERVICE, limit="docker").split()
    if not ids:
        raise StepError("контейнеров worker нет")
    found: list[dict[str, Any]] = json.loads(run.docker("inspect", *ids, limit="docker"))
    return sorted(found, key=number)


def life(run: Run, container: str) -> dict[str, Any]:
    """Описание одного контейнера — состояние его текущей жизни."""
    found: dict[str, Any] = json.loads(run.docker("inspect", container, limit="docker"))[0]
    return found


def health_of(item: dict[str, Any]) -> str:
    return str(item["State"].get("Health", {}).get("Status"))


def service(run: Run) -> dict[str, Any]:
    """Сервис worker в `config --no-interpolate`: число копий и имена окружения, значений нет."""
    raw = compose(run, "config", "--no-interpolate", "--format", "json", limit="docker")
    found: dict[str, Any] = json.loads(raw)["services"][SERVICE]
    return found


def registrations(run: Run) -> list[list[str]]:
    """Регистрации реестра очереди audits: ключ, hostname, state, время `death` или «-», `birth`."""
    out = compose(run, "exec", "-T", "redis", "sh", "-c", CLI, "sh", LUA, limit="docker")
    return [line.split() for line in out.splitlines() if line.strip()]


def own(found: list[list[str]], host: str) -> list[list[str]]:
    """Живые регистрации hostname — без `death`."""
    return [reg for reg in found if reg[1] == host and reg[3] == "-"]


def state_of(found: list[list[str]], host: str, started: datetime | None) -> str:
    """`state` единственной живой регистрации hostname этой жизни контейнера; иначе — сколько их.
    Ключ, рождённый раньше `started` (`StartedAt`), — прежней жизни: после SIGKILL rq держит его
    без `death` ещё `worker_ttl` + 60 с (L331), в счёт он не идёт."""
    live = [reg for reg in own(found, host) if not earlier(reg[4], started)]
    return live[0][2] if len(live) == 1 else f"живых регистраций {len(live)}"


def earlier(birth: str, started: datetime | None) -> bool:
    """Регистрация родилась раньше старта жизни контейнера. Рождение не читается или старт
    неизвестен — нет: прежнюю жизнь доказывает только время."""
    born = parse_time(birth)
    return born is not None and started is not None and born < started


def fresh(found: list[list[str]], host: str, before: set[str]) -> list[list[str]]:
    """Новые регистрации hostname копии: имя вне снимка до сигнала, без `death`."""
    return [reg for reg in own(found, host) if reg[0] not in before]


def records(log: str) -> list[dict[str, Any]]:
    """Записи журнала нашего формата — строки-объекты JSON; прочие строки не в счёт."""
    found: list[dict[str, Any]] = []
    for line in log.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            found.append(entry)
    return found


def utc_problems(copy: int, log: str) -> tuple[int, list[str]]:
    """Время записей журнала копии — UTC (`+0000` формата журнала); записей нет — судить не по
    чему. Число записей и расхождения."""
    stamps = [str(entry.get("ts")) for entry in records(log)]
    if not stamps:
        return 0, [f"копия {copy}: записей журнала нашего формата нет"]
    other = [stamp for stamp in stamps if not stamp.endswith("+0000")]
    return len(stamps), [f"копия {copy}: время записи не UTC — {stamp}" for stamp in other[:1]]


def stopped_count(log: str) -> int:
    """Записи «воркер: остановлен» нашего формата от логгера воркера."""
    return sum(e.get("logger") == LOGGER and e.get("message") == RECORD for e in records(log))


def log_of(run: Run, container: str) -> str:
    """Журнал контейнера целиком: записи идут и в stdout, и в stderr."""
    return output(run.docker.result("logs", container, limit="docker"))


def address(run: Run, item: dict[str, Any]) -> str:
    """Адрес копии в сети данных стека: сетей у контейнера может быть несколько."""
    network = item["NetworkSettings"]["Networks"].get(f"{run.name}_data") or {}
    if not network.get("IPAddress"):
        raise StepError(f"копия {number(item)}: адреса в сети data нет")
    return str(ipaddress.ip_address(network["IPAddress"]))


def connections(run: Run, addresses: list[str]) -> int:
    """Соединения `client backend` с адресов копий по `pg_stat_activity` — запрос суперпользователем
    образа в db; адреса — только разобранные `ip_address`."""
    return int(superuser(run, COUNT.format(",".join(addresses)))[-1])


def restarted(state: dict[str, Any], before: datetime | None) -> bool:
    """Перезапуск копии: `Status` — `running` (у `restarting` `Running` тоже true, проба 6), старт
    новой жизни позже выхода и позже прежнего старта."""
    started, finished = parse_time(state["StartedAt"]), parse_time(state["FinishedAt"])
    if state["Status"] != "running" or started is None or finished is None:
        return False
    return started > finished and (before is None or started > before)


def once(run: Run, item: dict[str, Any]) -> subprocess.CompletedProcess[bytes]:
    """Команда здоровья разовым контейнером того же образа в сети данных, с hostname копии, без
    своего воркера. Окружение — именами `-e` из сервиса, значения копии — окружением команды (L84):
    в её строке их нет. Контейнер — в учёте уборки."""
    values = dict(entry.split("=", 1) for entry in item["Config"]["Env"])
    names = list(service(run)["environment"])
    container = f"{run.name}-health-once"
    run.docker.containers.append(container)
    flags = ["--rm", "--name", container, "--network", f"{run.name}_data"]
    flags += ["--hostname", item["Config"]["Hostname"], *(f for n in names for f in ("-e", n))]
    env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
    env |= {name: values[name] for name in names}
    return run.docker.result("run", *flags, run.image, *HEALTH, env=env)


def stop_one(run: Run, container: str) -> tuple[float, int, str]:
    """`docker stop` одного контейнера — один SIGTERM (L327): секунды от команды до выхода, код
    выхода и вердикт разбора пакета в образе по коду и новой записи «воркер: остановлен»."""
    before = stopped_count(log_of(run, container))
    start = time.monotonic()
    run.docker("stop", container, limit="up")
    seconds = time.monotonic() - start
    code: int = life(run, container)["State"]["ExitCode"]
    return seconds, code, judge(run, code, stopped_count(log_of(run, container)) > before)


def probe_problems(seconds: float, code: int, said: str) -> list[str]:
    """A513: остановка пробы посреди шага — код 0, вердикт «остановлен», не дольше 5 с + 2 с."""
    problems = [f"код {code}"] * (code != 0)
    problems += [f"разбор — «{said}»"] * (said != STOPPED)
    return problems + [f"остановка {seconds:.1f} с"] * (seconds > PROBE_STOP)


def probe(run: Run, *args: str, **kw: Any) -> str:
    """Команда compose стека с файлом сервиса пробы вторым `-f` — только в шаге A513 (В8)."""
    base = compose_base(run)
    at = base.index("--env-file")
    files = [*base[:at], "-f", str(run.copy / PROBE_FILE), *base[at:]]
    return run.docker(*files, *args, env=stack_env(run), **kw)


def harness(run: Run, *words: str) -> str:
    """Команда обвязки в сервисе пробы — ответ одной строкой."""
    return probe(run, "exec", "-T", PROBE, "python", JOBS, *words, limit="docker").strip()


def probe_log(run: Run) -> str:
    """Хвост журнала пробы для причины красного; секреты прогона — звёздочками (L89)."""
    log = probe(run, "logs", "--no-color", "--tail", "20", PROBE, limit="docker", check=False)
    return f"журнал пробы: {run.docker.masked(' | '.join(log.strip().splitlines()[-6:]))}"


def idle(run: Run, who: str, item: dict[str, Any]) -> None:
    """Готовность — регистрация этой жизни контейнера `item` в `state=idle`, а не сама регистрация
    (L328): ключ прежней жизни того же hostname после SIGKILL A512 — не в счёте (L331). Красное —
    итог правила жизни, `StartedAt` и регистрации последнего опроса."""
    host, start = item["Config"]["Hostname"], item["State"]["StartedAt"]
    started = parse_time(start)
    case = f"{who}: регистрация не idle за {READY:g} с"
    wait(
        case,
        READY,
        lambda: registrations(run),
        lambda found: state_of(found, host, started) == "idle",
        lambda found: told_registry(found, host, started, start),
    )


def told_registry(found: list[list[str]], host: str, started: datetime | None, start: str) -> str:
    """Последний ответ красного готовности: итог правила жизни, `StartedAt` копии, как его дал
    Docker, и каждая регистрация реестра — ключ, hostname, state, `death`, `birth`; пуст — «нет»."""
    listed = "; ".join(" ".join(reg) for reg in found) or "нет"
    return f"{state_of(found, host, started)}; StartedAt {start}; регистрации: {listed}"


def restore(run: Run) -> None:
    """Сервиса пробы нет (`--remove-orphans` по файлу стека), копии продукта запущены и healthy:
    шаг A513 возвращает их и при красном."""
    compose(run, "create", "--no-recreate", "--remove-orphans", limit="up")
    compose(run, "start", SERVICE, limit="up")
    want = ["healthy"] * replicas(service(run))
    case = f"worker после start: не {len(want)} healthy за {BACK:g} с"
    wait(case, BACK, lambda: [health_of(i) for i in copies(run)], lambda seen: seen == want)


def tailed(measure: Callable[[Run], str]) -> Callable[[Run], str]:
    """Шаг A512 под обвязкой: красное — с хвостом журнала worker, секреты звёздочками (L89,
    L134); имя и докстрока — у шага."""

    def step(run: Run) -> str:
        try:
            return measure(run)
        except StepError as failure:
            raise StepError(f"{failure}; {service_log(run, SERVICE)}") from None

    return functools.wraps(measure)(step)


def replicas(item: dict[str, Any]) -> int:
    """Копий сервиса по конфигу стека: без наложения копий — одна, как у compose."""
    return int((item.get("deploy") or {}).get("replicas", 1))


def step_copies(run: Run) -> str:
    """A512: копии `worker` — все контейнеры сервиса, их число — по конфигу стека, каждая
    `healthy` (номер копии в причине); у каждой в Redis регистрация с `hostname` своей копии;
    `python -m ai_geo_audit.worker.health` внутри каждой — код 0 без вывода; время записей журнала
    каждой копии — UTC."""
    items, want = copies(run), replicas(service(run))
    found, total = registrations(run), 0
    problems = [f"копий {len(items)}, по конфигу {want}"] * (len(items) != want)
    for item in items:
        copy, host, status = number(item), item["Config"]["Hostname"], health_of(item)
        problems += [f"копия {copy} — {status}"] * (status != "healthy")
        problems += [f"копия {copy}: регистрации с hostname {host} нет"] * (not own(found, host))
        done = run.docker.result("exec", item["Id"], *HEALTH, limit="docker")
        said = run.docker.masked(output(done).strip())
        if done.returncode or said:
            problems.append(f"копия {copy}: здоровье изнутри — код {done.returncode}: {said[:80]}")
        count, late = utc_problems(copy, log_of(run, item["Id"]))
        total, problems = total + count, problems + late
    if problems:
        raise StepError("; ".join(problems))
    return (
        f"копий {want} — по конфигу, все healthy; у каждой регистрация со своим hostname; "
        f"здоровье изнутри — код 0 без вывода; записей журнала {total}, время UTC"
    )


def step_connections(run: Run) -> str:
    """A512: без задач соединений воркера в `pg_stat_activity` нет — счёт `client backend` по
    адресам копий в сети данных. Контроль (решение 2026-12-08): тем же запросом и списком адресов
    соединение процесса в копии 1 (адрес базы — из окружения копии) — больше нуля, после его выхода
    — снова ноль, процесса нет; все три числа — в выводе."""
    items = copies(run)
    addresses = [address(run, item) for item in items]
    count = functools.partial(connections, run, addresses)
    if rest := count():
        raise StepError(f"соединений копий worker без задач — {rest}")
    first = items[0]["Id"]
    run.docker("exec", "-d", first, "python", "-c", HOLDER, str(HOLD), limit="docker")
    peak = wait(f"удержание в копии 1: соединений 0 за {CONTROL:g} с", CONTROL, count, bool)
    late = f"после выхода удержания: соединения не ушли за {CONTROL:g} с"
    wait(late, CONTROL, count, lambda found: found == 0)
    find = ("exec", first, "python", "-c", FIND, "python", "-c", HOLDER)
    if left := run.docker(*find, limit="docker").split():
        raise StepError(f"процесс удержания жив после выхода соединения: {left}")
    return (
        f"соединений с адресов копий ({len(addresses)}): в покое 0, при удержании в копии 1 — "
        f"{peak}, после выхода — 0; процесса удержания нет"
    )


def step_kill(run: Run) -> str:
    """A512: SIGKILL главному процессу воркера копии 1 (ребёнок init) изнутри — `docker exec` и
    Python образа (L109); перезапуск политикой `restart` — `Status` `running` и старт позже выхода
    (проба 6); новая регистрация с тем же `hostname` — имя вне снимка до сигнала — не позже 30 с
    от `StartedAt`; копия `healthy` не позже 60 с от сигнала: старый ключ без `death` не мешает."""
    first = copies(run)[0]
    container, host = first["Id"], first["Config"]["Hostname"]
    found = run.docker("exec", container, "python", "-c", FIND, *WORKER, limit="docker").split()
    if not child_of_init(found):
        raise StepError(f"копия 1: воркер — не дочерний процесс init: {found}")
    before = {reg[0] for reg in registrations(run) if reg[1] == host}
    started, signal_at = parse_time(first["State"]["StartedAt"]), time.monotonic()
    kill = f"import os, signal; os.kill({found[0]}, signal.SIGKILL)"
    run.docker("exec", container, "python", "-c", kill, limit="docker", check=False)
    state = wait(
        f"копия 1: не перезапущена за {RESTART:g} с",
        RESTART,
        lambda: life(run, container)["State"],
        lambda seen: restarted(seen, started),
        lambda seen: seen["Status"],
    )
    new = wait(
        f"копия 1: новой регистрации с hostname {host} нет за {FRESH:g} с",
        FRESH,
        lambda: fresh(registrations(run), host, before),
        bool,
        lambda seen: f"новых {len(seen)}, до сигнала {len(before)}",
    )
    born, start = parse_time(new[0][4]), parse_time(state["StartedAt"])
    gap = (born - start).total_seconds() if born and start else None
    if gap is None or gap > FRESH:
        late = f"новая регистрация {new[0][4]}, старт новой жизни {state['StartedAt']}"
        raise StepError(f"копия 1: {late} — позже {FRESH:g} с")
    healthy = f"копия 1: не healthy за {HEALTHY:g} с от сигнала"
    remaining = max(0.0, HEALTHY - (time.monotonic() - signal_at))
    wait(healthy, remaining, lambda: health_of(life(run, container)), "healthy".__eq__)
    return (
        f"убит pid {found[0]} — дочерний процесс init; перезапуск — running, старт позже выхода; "
        f"новая регистрация через {gap:.1f} с от старта, прежних {len(before)}; healthy через "
        f"{time.monotonic() - signal_at:.1f} с от сигнала"
    )


def step_once(run: Run) -> str:
    """A512: команда здоровья разовым контейнером того же образа в сети данных, с hostname копии 1
    (после SIGKILL у него две регистрации), без своего воркера — код 1 и «воркер не
    зарегистрирован в очереди audits»: чужая регистрация того же hostname не довод (L331)."""
    first = copies(run)[0]
    done = once(run, first)
    said = run.docker.masked(output(done).strip())
    if done.returncode != 1 or said != NOT_REGISTERED:
        raise StepError(f"разовый контейнер с hostname копии 1 — код {done.returncode}: «{said}»")
    return f"разовый контейнер с hostname {first['Config']['Hostname']} — код 1: «{said}»"


def softly(run: Run) -> str:
    still = copies(run)[-1]
    copy = number(still)
    idle(run, f"копия {copy}", still)
    seconds, _, said = stop_one(run, still["Id"])
    if said != STOPPED or seconds > IDLE_STOP:
        raise StepError(f"копия {copy} без задачи — «{said}» за {seconds:.1f} с")
    compose(run, "stop", SERVICE, limit="up")
    probe(run, "up", "--detach", "--no-deps", PROBE, limit="up")
    ids = probe(run, "ps", "--all", "--quiet", PROBE, limit="docker").split()
    if not ids:
        raise StepError("контейнера пробы нет")
    idle(run, "проба", life(run, ids[0]))
    harness(run, "enqueue", run.name)
    steps = functools.partial(harness, run, "steps", run.name)
    first = f"проба: шаг 1 не кончен за {FIRST:g} с"
    wait(first, FIRST, steps, lambda seen: seen.split()[:1] == ["1"])
    took, code, verdict = stop_one(run, ids[0])
    if problems := probe_problems(took, code, verdict):
        raise StepError("остановка пробы посреди шага 2: " + "; ".join(problems))
    run.docker("start", ids[0], limit="docker")
    wait(f"проба: счётчики не 1 1 1 1 за {REST:g} с", REST, steps, "1 1 1 1".__eq__)
    if (failed := harness(run, "failed")) != "0":
        raise StepError(f"пробных задач в упавших очереди — {failed}: досталась копии продукта")
    return (
        f"копия {copy} без задачи — «остановлен» за {seconds:.1f} с; проба посреди шага 2 — код "
        f"0, «остановлен» за {took:.1f} с; счётчики 1 1 1 1; упавших пробных 0; копии снова healthy"
    )


def step_soft_stop(run: Run) -> str:
    """A513: копия без задачи (`state=idle`, L328) — `docker stop`, один сигнал (L327) —
    «остановлен» не позже 5 с; копии остановлены (`docker compose stop worker`); проба — задача 4
    шага по 5 с, `docker stop` посреди шага 2 (момент — по счётчику шага 1 в Redis): код 0 и новая
    запись «воркер: остановлен» — вердикт «остановлен» не дольше 5 с + 2 с от команды; после
    нового старта счётчики 1, 1, 1, 1, в упавших пробной задачи нет; в конце `docker compose start
    worker` — копии healthy, и при красном; красное — с хвостами журналов worker и пробы (L89)."""
    try:
        return softly(run)
    except StepError as failure:
        raise StepError(f"{failure}; {service_log(run, SERVICE)}; {probe_log(run)}") from None
    finally:
        restore(run)


#: Шаги воркера: после шагов отказа старта, до поиска секретов на живом стеке (L163); SIGKILL —
#: после счёта соединений, разовый контейнер — после SIGKILL (A512), остановка — последней (A513).
WORKER_STEPS: list[tuple[str, str, Callable[[Run], str], bool]] = [
    ("A512", "worker: копии, регистрации, здоровье, время журнала", tailed(step_copies), False),
    ("A512", "worker: соединения с базой без задач и контроль", tailed(step_connections), False),
    ("A512", "worker: SIGKILL главному процессу копии", tailed(step_kill), False),
    ("A512", "worker: здоровье разовым контейнером с hostname копии", tailed(step_once), False),
    ("A513", "worker: мягкая остановка копии и пробы посреди шага", step_soft_stop, False),
]
