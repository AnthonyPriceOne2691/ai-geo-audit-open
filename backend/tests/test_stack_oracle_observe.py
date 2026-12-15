"""Разовые наблюдения памятки выката (A213; A195, вторая строка) без Docker: блоки памятки с
меткой `id=` разбираются в команду и ожидаемый вывод, суд — код, ожидаемые строки подряд, ни
`Traceback`, ни подменённого значения. `psql` в команде наблюдения — отказ разбора. Модули
`scripts/` лежат вне пакета."""

from __future__ import annotations

import importlib
import inspect
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

import dbtools
import pytest
from deploy_fakes import tool
from redis import Redis

from ai_geo_audit import config
from ai_geo_audit.storage import engine as storage_engine
from ai_geo_audit.worker import jobs

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
memo = importlib.import_module("deploy_memo")

#: Наблюдения подписанной строки — по порядку памятки.
WANTED = (
    "observe-api-stub",
    "observe-migrate-stub",
    "observe-migrate-lock-wait",
    "observe-migrate-short-password",
    "observe-migrate-twice",
    "observe-alembic-check",
    "observe-database",
    "observe-worker-stub",
    "observe-worker-exits",
    "observe-worker-journal",
)
#: Адрес роли миграций из памятки без пароля — пароль подставляет тест.
URL_HEAD, URL_TAIL = "postgresql+asyncpg://audit_migrate:", "@db:5432/audit"
#: Адрес роли сервиса — у worker.
APP_HEAD = "postgresql+asyncpg://audit_app:"
#: Шум докера вокруг вывода процесса: суд его не считает.
NOISE = " Container ai-geo-audit-migrate-run-3abc12  Creating\n"


def real() -> str:
    return memo.MEMO.read_text(encoding="utf-8")


def found(name: str) -> Any:
    return next(o for o in memo.observations(real()) if o.name == name)


def test_a213_memo_has_every_observation_in_order() -> None:
    """A213: в памятке — каждое разовое наблюдение строки, по порядку, у каждого — код и
    ожидаемые строки."""
    seen = memo.observations(real())
    assert tuple(o.name for o in seen) == WANTED
    assert all(o.expected and o.code for o in seen)


def test_a213_no_observation_command_runs_psql() -> None:
    """A213: `psql` нет ни в одной команде наблюдения; база — движком сервиса из api."""
    seen = memo.observations(real())
    assert not [o.name for o in seen if "psql" in o.command]
    assert "build_engine" in found("observe-database").command
    assert "dc exec -T api python" in found("observe-database").command


def test_a213_psql_in_observation_is_refused() -> None:
    """Порча «`psql` в команде памятки»: разбор отказывает с именем наблюдения."""
    spoiled = real().replace(
        "dc run --rm -T --no-deps migrate alembic check",
        "dc exec -T db psql -X -U audit -d audit -c 'SELECT 1'",
    )
    with pytest.raises(memo.MemoError, match="psql в команде наблюдения: observe-alembic-check"):
        memo.observations(spoiled)


def test_a213_observation_without_expected_output_is_refused() -> None:
    """Команда без блока ожидаемого вывода — отказ разбора, а не наблюдение без суда."""
    spoiled = real().replace("```text id=observe-alembic-check code=0", "```text")
    with pytest.raises(memo.MemoError, match="нет ожидаемого вывода: observe-alembic-check"):
        memo.observations(spoiled)


def test_a195_refusal_output_as_expected_is_green_with_noise() -> None:
    """A195, вторая строка: отказ migrate — код 1, ожидаемые строки подряд среди шума докера —
    зелёно."""
    obs = found("observe-migrate-lock-wait")
    out = NOISE + "\n".join(obs.expected) + "\n"
    assert memo.judge(obs, 1, out) == []


@pytest.mark.parametrize(
    ("name", "code", "why"),
    [
        ("observe-migrate-lock-wait", 0, "код 0, ждали не 0"),
        ("observe-alembic-check", 1, "код 1, ждали 0"),
        ("observe-database", 1, "код 1, ждали 0"),
    ],
)
def test_a213_wrong_exit_code_is_red(name: str, code: int, why: str) -> None:
    """Код выхода не тот, что в памятке, — красное с кодом."""
    obs = found(name)
    assert memo.judge(obs, code, "\n".join(obs.expected)) == [why]


def test_a213_expected_lines_apart_are_red() -> None:
    """Ожидаемые строки не подряд — красное: причина отказа не та или их несколько."""
    obs = found("observe-api-stub")
    head, reason = obs.expected
    out = f"{head}\n  REDIS_URL — пароль очереди короче 12 знаков\n{reason}\n"
    assert memo.judge(obs, 1, out) == ["ожидаемых строк подряд нет"]


def test_a195_traceback_and_injected_value_are_red() -> None:
    """A195, вторая строка: `Traceback` и подменённое значение в выводе — красное, каждое своей
    строкой; значение — словом целиком, а не куском имени контейнера."""
    obs = found("observe-migrate-short-password")
    out = "\n".join(obs.expected) + "\n"
    leaked = out + "Traceback (most recent call last):\n  url short-pw-11 rejected\n"
    assert memo.judge(obs, 1, leaked) == [
        "Traceback в выводе",
        "подменённое значение в выводе",
    ]
    lock = found("observe-migrate-lock-wait")
    tail = "\n".join(lock.expected)
    assert memo.judge(lock, 1, NOISE + tail) == []
    assert memo.judge(lock, 1, f"{tail}\n  got abc\n") == ["подменённое значение в выводе"]


def test_a213_injected_values_are_the_quoted_assignments() -> None:
    """Подменённые значения — присваивания `имя='значение'` в команде: заглушка секрета подписи
    у api, адреса с заглушкой и с коротким паролем у migrate и пароли в них, `abc` у ожидания
    замка."""
    assert memo.injected(found("observe-api-stub").command) == ["CHANGE_ME"]
    assert memo.injected(found("observe-migrate-lock-wait").command) == ["abc"]
    short = memo.injected(found("observe-migrate-short-password").command)
    assert short == [URL_HEAD + "short-pw-11" + URL_TAIL, "short-pw-11"]
    stub = memo.injected(found("observe-migrate-stub").command)
    assert stub == [URL_HEAD + "CHANGE_ME" + URL_TAIL, "CHANGE_ME"]
    worker = memo.injected(found("observe-worker-stub").command)
    assert worker[:2] == [APP_HEAD + "CHANGE_ME" + URL_TAIL, "CHANGE_ME"]
    assert len(worker) == 4 and worker[3] == urlsplit(worker[2]).password
    for name in ("observe-database", "observe-worker-exits", "observe-worker-journal"):
        assert memo.injected(found(name).command) == [], name


def test_a213_script_runs_command_after_compose_preamble() -> None:
    """Сценарий наблюдения — вступление памятки с `dc` и команда наблюдения, без `set -e`: отказ
    — ожидаемый код, а не обрыв сценария."""
    obs = found("observe-alembic-check")
    text = memo.script(real(), obs.command)
    assert text.startswith("set -u\nexec 2>&1\ncd /srv/ai-geo-audit\ndc() {")
    assert text.endswith("dc run --rm -T --no-deps migrate alembic check\n")
    assert "set -e" not in text


# Наблюдения worker (A213, сверх строки К6): разовый старт с заглушкой, соединения задач, коды
# выхода копий и журнал копий. Сценарии — под `bash` с подставными `docker` и `journalctl`.

#: Имя движка задачи worker — им помечены его соединения в `pg_stat_activity`.
TASK = inspect.signature(storage_engine.task_engine).parameters["name"].default
STARTED = '{"message": "воркер: слушаю очередь audits"}\n'
IDLE = '{"message": "задача аудита: в очереди нет ждущих аудитов"}\n'
MISSED = '{"message": "воркер: звонок на старте не прошёл: ConnectionError"}\n'
STOPPED = '{"message": "воркер: остановлен"}\n'
#: Ответ копии worker о реестре упавших.
EMPTY = "упавших задач в реестре: 0\n"
#: Подставные `docker` и `journalctl`: вызов — в файл; ответы — из окружения и из файлов
#: `$JOURNALS`: журнал копии — `<Id>`, без отбора по копии — `all`; события копии — `die-<Id>`.
#: На вызове с началом `$CUT` — Ctrl-C: сигнал всей группе, как от терминала; с `$CATCH` клиент
#: докера ловит его сам и выходит с кодом 130, без — умирает от сигнала.
FAKES = {
    "docker": (
        'printf \'docker %s\\n\' "$*" >> "$CALLS"\n'
        '[ -z "$CATCH" ] || trap "exit 130" INT\n'
        '[ -z "$CUT" ] || case "$*" in "$CUT"*) kill -INT 0 ;; esac\n'
        'case "$*" in\n  events*) for arg in "$@"; do case "$arg" in container=*)\n'
        '    cat "$JOURNALS/die-${arg#*=}" 2>/dev/null ;; esac; done ;;\n'
        '  restart*) printf \'%s\\n\' "$2"; [ "$2" != "$STUCK" ] || exit 130 ;;\n'
        "  'ps -aq '*) printf '%s' \"${EVERY:-$COPIES}\" ;;\n"
        "  *' ps -q worker') printf '%s' \"$COPIES\" ;;\n"
        "  *' exec '*) cat > /dev/null; printf '%s' \"$REGISTRY\" ;;\nesac\n"
    ),
    "journalctl": (
        'printf \'journalctl %s\\n\' "$*" >> "$CALLS"\nfile=all\n'
        'for arg in "$@"; do\n  case "$arg" in CONTAINER_ID_FULL=*) file=${arg#*=} ;; esac\n'
        'done\ncat "$JOURNALS/$file" 2>/dev/null\n'
    ),
    # Запись, что приходит после паузы: файл `late-<копия>` — в журнал копии.
    "sleep": (
        'printf \'sleep %s\\n\' "$*" >> "$CALLS"\n[ "$CUT" != sleep ] || kill -INT 0\n'
        'for late in "$JOURNALS"/late-*; do [ -f "$late" ] || continue\n'
        '  cat "$late" >> "$JOURNALS/${late##*/late-}"; rm "$late"; done\n'
    ),
}


def worker_block(
    tmp_path: Path, name: str, journals: dict[str, str], **said: str
) -> tuple[list[str], str, list[str]]:
    """Команда наблюдения памятки под `bash`, как `memo.script`, но `dc` — подставной `docker
    compose` без каталога сервиса. Ответ — причины суда, вывод одним потоком и вызовы. Код
    выхода — тот, что видит оператор: красное — не 0, даже когда суд строк уже красный. Блок
    вставляют в свою оболочку: после него она цела, строка за блоком исполняется."""
    tools, folder, kept = tmp_path / "bin", tmp_path / "journals", tmp_path / "kept"
    tools.mkdir()
    folder.mkdir()
    for tool_name, body in FAKES.items():
        (tools / tool_name).write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
        (tools / tool_name).chmod(0o755)
    for copy, text in journals.items():
        (folder / copy).write_text(text, encoding="utf-8")
    calls, obs = tmp_path / "calls.txt", found(name)
    calls.touch()
    # `trap` — как у интерактивной оболочки: Ctrl-C прерывает команду, а не её саму.
    body = f'set -u\ntrap : INT\nexec 2>&1\ndc() {{ docker compose "$@"; }}\n{obs.command}'
    body += '\ncode=$?\n: > "$KEPT"\nexit "$code"'
    env = {
        "KEPT": str(kept),
        "PATH": f"{tools}:/usr/bin:/bin",
        "CALLS": str(calls),
        "LC_ALL": "C.UTF-8",
    }
    env |= {
        "STUCK": "",
        "CUT": "",
        "CATCH": "",
        "EVERY": "",
        "COPIES": "",
        "REGISTRY": EMPTY,
        "JOURNALS": str(folder),
    } | said
    done = subprocess.run(
        ["bash", "-c", body],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
        start_new_session=True,
    )
    out = done.stdout + done.stderr
    assert kept.exists(), f"блок закрыл оболочку оператора: {out}"
    problems = memo.judge(obs, done.returncode, out)
    problems += [] if (done.returncode == 0) == (not problems) else ["код выхода не по суду"]
    return problems, out, calls.read_text(encoding="utf-8").split("\n")


def test_a213_worker_stub_refusal_names_the_address() -> None:
    """Разовый старт worker с заглушкой адреса базы — только ему: отказ словами с именем ключа,
    код не 0; заглушка — роли сервиса, чужая роль дала бы другую причину. Очередь у разовой
    копии — неотвечающий адрес на петле контейнера: пропусти проверка старта заглушку, копия не
    возьмёт ждущие аудиты из настоящей очереди, а откажет «очередь не ответила»."""
    obs = found("observe-worker-stub")
    run = 'DATABASE_URL="$stub" REDIS_URL="$silent" dc run --rm -T --no-deps -e DATABASE_URL'
    assert f"{run} -e REDIS_URL worker" in " ".join(obs.command.replace("\\\n", " ").split())
    silent = urlsplit(memo.injected(obs.command)[2])
    assert (silent.scheme, silent.hostname, silent.port) == ("redis", "127.0.0.1", 1)
    assert len(silent.password or "") >= 12
    assert obs.code == "!0"
    assert obs.expected == (
        "Процесс «worker» не стартует в боевом режиме:",
        "  DATABASE_URL — стоит заглушка из .env.example — подключение",
    )


def test_a213_database_counts_worker_task_connections() -> None:
    """Соединения worker без задач — по имени движка задачи: его берёт задача (`task_engine`,
    исход потолка), в ожидаемом — 0."""
    name = f"{config.app.service_name}:{TASK}"
    assert f'build_engine("{TASK}"' in inspect.getsource(jobs)
    obs = found("observe-database")
    assert f"application_name = '{name}'" in obs.command
    assert f"соединений {name}: 0" in obs.expected


#: Id копий worker от `dc ps -q worker`.
WORKER_IDS = "a1\nb2\n"

#: Мягкий перезапуск копии: событие `die` с кодом 0, одна запись «воркер: остановлен» и старт.
SOFT = {"die-a1": "0\n", "die-b2": "0\n", "a1": STOPPED + STARTED, "b2": STOPPED + STARTED}
#: Строки наблюдения выходов, у которых «все» сменяется на «k из n».
ZERO = "копии worker с кодом выхода 0 после мягкого перезапуска: "
ONCE = "копии worker с одной записью «воркер: остановлен»: "
BACK = "копии worker снова слушают очередь: "
#: Перечитываний журнала — старт копии после перезапуска, исходы звонка: раз в секунду, до предела.
READS = 30
#: Все копии стека, и остановленные, без разовых контейнеров — полными Id, как в журнале.
LISTED = "docker ps -aq --no-trunc --filter label=com.docker.compose.project=ai-geo-audit"
LISTED += " --filter label=com.docker.compose.service=worker"
LISTED += " --filter label=com.docker.compose.oneoff=False"
#: Шаблон кода выхода в строке события докера.
CODE = "{{.Actor.Attributes.exitCode}}"
#: Задачи копий до перезапуска: свободны — первая строка блока; заняты или не прочитаны — она же
#: и отказ без перезапуска.
FREE = "задач в работе: 0, ждут в очереди: 0"
NOT_NOW = "перезапуск копий не делаю"
UNREAD = "задачи копий worker не прочитаны"


@pytest.mark.parametrize(
    ("copies", "changed", "red", "busy"),
    [
        (WORKER_IDS, {}, "", FREE + "\n"),
        (WORKER_IDS, {"die-b2": "137\n"}, ZERO + "1 из 2", FREE + "\n"),
        (WORKER_IDS, {"die-b2": ""}, ZERO + "1 из 2", FREE + "\n"),
        (WORKER_IDS, {"a1": STARTED}, ONCE + "1 из 2", FREE + "\n"),
        (WORKER_IDS, {"a1": STOPPED * 2 + STARTED}, ONCE + "1 из 2", FREE + "\n"),
        (WORKER_IDS, {"b2": STOPPED}, BACK + "1 из 2", FREE + "\n"),
        (WORKER_IDS, {"b2": STOPPED, "late-b2": STARTED}, "", FREE + "\n"),
        ("", {}, ZERO + "0 из 0", FREE + "\n"),
        (WORKER_IDS, {}, NOT_NOW, "задач в работе: 1, ждут в очереди: 0\n"),
        (WORKER_IDS, {}, NOT_NOW, "задач в работе: 0, ждут в очереди: 1\n"),
        (WORKER_IDS, {}, NOT_NOW, ""),
    ],
)
def test_a213_worker_exits_soft_restart_each_copy(
    tmp_path: Path, copies: str, changed: dict[str, str], red: str, busy: str
) -> None:
    """До перезапуска — задачи в работе и в очереди из копии worker, только чтение: не ноль или
    не прочитаны — красное, и ни одного `docker restart`: перезапуск прервал бы идущий аудит на
    границе шага. Ноль — мягкий перезапуск копий по одной; у каждой — событие `die` с кодом 0 и
    одна запись «воркер: остановлен», то и другое — по Id копии и с секунды её перезапуска; окно
    событий с концом на секунду позже «сейчас» — команда кончается сама, а `--until 0s` теряет
    события текущей секунды (проба событий демона, 10:38Z). Выходы прежних `up` не судятся.
    После всех перезапусков — каждая копия из списка, взятого до них, снова слушает очередь:
    старт по её Id и с секунды её перезапуска, журнал перечитывается раз в секунду до предела.
    Упавшая копия в новый `dc ps -q` не вошла бы. Копий нет — красное, во всех строках «0 из 0»."""
    journals = SOFT | changed
    problems, out, calls = worker_block(
        tmp_path, "observe-worker-exits", journals, COPIES=copies, REGISTRY=busy
    )
    assert (problems == []) == (not red), out
    assert "код выхода не по суду" not in problems, out
    assert not red or red in out.splitlines()
    assert calls[0] == "docker compose exec -T worker python -"
    if red == NOT_NOW:
        assert (out.splitlines(), calls[1:]) == ([busy.strip() or UNREAD, red], [""]), calls
        return
    assert out.splitlines()[0] == FREE, out
    none = [line + "0 из 0" for line in (ZERO, ONCE, BACK)]
    assert copies or out.splitlines()[1:] == none, out
    assert calls[1] == LISTED
    rows, again = iter(calls[2:]), list[str]()
    for copy in copies.split():
        assert next(rows) == f"docker restart {copy}"
        tail = f" --filter container={copy} --filter event=die --format {CODE}"
        events = re.fullmatch(
            f"docker events --since ([0-9]+) --until ([0-9]+){re.escape(tail)}", next(rows)
        )
        assert events, calls
        assert int(events[2]) > int(events[1]), "конец окна — позже начала: секунда выхода в окне"
        journal = f"journalctl -t ai-geo-audit-worker CONTAINER_ID_FULL={copy} --since "
        again.append(f"{journal}@{events[1]} -o cat --no-pager")
        assert next(rows) == again[-1]
    reads = READS if red.startswith(BACK) else 1 + ("late-b2" in changed)
    assert list(rows) == [*[*again, "sleep 1"] * (reads - 1), *again, ""], calls


def test_a213_worker_exits_counts_a_stopped_copy(tmp_path: Path) -> None:
    """Копия b2 лежит после прошлого прогона: в `dc ps -q` её нет, а в списке блока — есть. Блок
    её поднимает, но он красный: мягкого выхода у неё не было. По одним работающим повтор был бы
    зелёным, пока копия лежит."""
    journals = SOFT | {"die-b2": "", "b2": STARTED}
    problems, out, calls = worker_block(
        tmp_path, "observe-worker-exits", journals, COPIES="a1\n", EVERY=WORKER_IDS, REGISTRY=FREE
    )
    assert problems, out
    assert out.splitlines() == [FREE, ZERO + "1 из 2", ONCE + "1 из 2", BACK + "все"]
    assert "docker restart b2" in calls


@pytest.mark.parametrize(
    "said",
    [
        pytest.param({"STUCK": "a1"}, id="отказ"),
        pytest.param({"CUT": "restart a1"}, id="Ctrl-C на перезапуске"),
        pytest.param({"CUT": "events"}, id="Ctrl-C на чтении событий"),
        pytest.param({"CUT": "restart a1", "CATCH": "1"}, id="Ctrl-C ловит клиент, перезапуск"),
        pytest.param({"CUT": "events", "CATCH": "1"}, id="Ctrl-C ловит клиент, события"),
    ],
)
def test_a213_worker_exits_stops_at_a_failed_restart(tmp_path: Path, said: dict[str, str]) -> None:
    """Перезапуск первой копии не удался или прерван Ctrl-C, хоть и на чтении её исхода, — вторую
    копию блок не трогает и называет, отказ — словами, код не 0. Клиент докера от сигнала и
    выходит с кодом, и умирает: блок жив в обоих случаях."""
    problems, out, calls = worker_block(
        tmp_path, "observe-worker-exits", SOFT, COPIES=WORKER_IDS, REGISTRY=FREE, **said
    )
    assert problems, out
    stop = "копия a1: перезапуск или чтение исхода не удались или прерваны — остальные не трогаю"
    assert out.splitlines() == [FREE, stop, "не перезапускались: b2"]
    assert calls[1:3] == [LISTED, "docker restart a1"]
    assert "docker restart b2" not in calls


def test_a213_worker_exits_ctrl_c_ends_the_wait(tmp_path: Path) -> None:
    """Ctrl-C на ожидании старта копий кончает блок сразу, а не после 30 чтений: код не 0,
    зелёных строк нет."""
    journals = SOFT | {"a1": STOPPED}
    problems, out, calls = worker_block(
        tmp_path, "observe-worker-exits", journals, COPIES=WORKER_IDS, REGISTRY=FREE, CUT="sleep"
    )
    assert problems, out
    assert out.splitlines() == [FREE]
    assert calls.count("sleep 1") == 1


def test_a213_memo_blocks_leave_the_operator_shell_open() -> None:
    """Команды памятки вставляют в свою оболочку root: `exit` и `set -e` в блоке без скобок закрыли
    бы её. Блок с ними — целиком в `( … )`."""
    blocks = re.findall(r"^```sh[^\n]*\n(.*?)^```$", real(), re.MULTILINE | re.DOTALL)
    closes = re.compile(r"(?:^|[;&|({]|\bthen|\belse|\bdo)\s*(?:exit\b|set\s+-\w*e)", re.MULTILINE)
    bare = [b for b in blocks if closes.search(b) and not re.fullmatch(r"\(\n.*\n\)\n", b, re.S)]
    assert blocks
    assert bare == []


#: Журнал копий по тегу: старты двух копий и исходы звонка — по одному на старт.
WHOLE = STARTED * 2 + IDLE * 2
#: Строка исходов звонка, у которой «да» сменяется на «нет — i при стартах s».
ENOUGH = "исходов «в очереди нет ждущих аудитов» не меньше стартов: "


@pytest.mark.parametrize(
    ("copies", "journals", "registry", "red"),
    [
        (WORKER_IDS, {"a1": STARTED, "b2": STARTED, "all": WHOLE}, EMPTY, ""),
        (
            WORKER_IDS,
            {"a1": STARTED, "all": STARTED + IDLE},
            EMPTY,
            "копии worker со стартом за 2 ч: 1 из 2",
        ),
        (
            WORKER_IDS,
            {"a1": STARTED + MISSED, "b2": STARTED, "all": WHOLE},
            EMPTY,
            "звонок на старте не прошёл: 1",
        ),
        (
            WORKER_IDS,
            {"a1": STARTED, "b2": STARTED, "all": STARTED * 2 + IDLE},
            EMPTY,
            ENOUGH + "нет — 1 при стартах 2",
        ),
        (
            WORKER_IDS,
            {"a1": STARTED * 2, "b2": STARTED * 2, "all": STARTED * 4 + IDLE * 2},
            EMPTY,
            ENOUGH + "нет — 2 при стартах 4",
        ),
        ("", {"all": IDLE}, EMPTY, "копии worker со стартом за 2 ч: 0 из 0"),
        (
            WORKER_IDS,
            {"a1": STARTED, "b2": STARTED, "all": WHOLE},
            "упавших задач в реестре: 2\n",
            "упавших задач в реестре: 2",
        ),
    ],
)
def test_a213_worker_journal_ring_outcome_and_failed_registry(
    tmp_path: Path, copies: str, journals: dict[str, str], registry: str, red: str
) -> None:
    """Журнал каждой копии за окно — по её Id: старт есть, звонок на старте без сбоя. Звонок идёт
    на каждый старт, а его задачу берёт любая копия, поэтому исходы «в очереди нет ждущих
    аудитов» считаются по тегу и не меньше стартов за то же окно — у копии стартов бывает больше
    одного. Исход после недавнего старта пишется не сразу: журнал по тегу перечитывается раз в
    секунду, до предела. Реестр упавших rq читает копия worker — пуст."""
    problems, out, calls = worker_block(
        tmp_path, "observe-worker-journal", journals, COPIES=copies, REGISTRY=registry
    )
    assert (problems == []) == (not red), out
    assert "код выхода не по суду" not in problems, out
    assert not red or red in out.splitlines()
    assert calls[0].endswith(" ps -q worker")
    each = "-t ai-geo-audit-worker CONTAINER_ID_FULL={} --since 2 hours ago -o cat --no-pager"
    ids = copies.split()
    assert calls[1 : 1 + len(ids)] == [f"journalctl {each.format(i)}" for i in ids]
    whole = "journalctl -t ai-geo-audit-worker --since 2 hours ago -o cat --no-pager"
    reads = READS if red.startswith(ENOUGH) else 1
    waited = [whole, "sleep 1"] * (reads - 1) + [whole]
    assert calls[1 + len(ids) : 1 + len(ids) + len(waited)] == waited
    assert " exec -T worker python -" in calls[1 + len(ids) + len(waited)]


class Registry:
    """Подставной клиент Redis копии: счёт реестра (`zcard`) и длина очереди (`llen`) — ключ в
    запись; иных вызовов нет — запись в Redis упала бы."""

    def __init__(self, counted: int, waiting: int = 0) -> None:
        self.counted, self.waiting, self.keys = counted, waiting, list[str]()

    def __enter__(self) -> Registry:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def zcard(self, key: str) -> int:
        self.keys.append(key)
        return self.counted

    def llen(self, key: str) -> int:
        self.keys.append(key)
        return self.waiting


def run_copy_script(monkeypatch: pytest.MonkeyPatch, name: str, client: Registry) -> list[str]:
    """Сценарий Python блока `name`, что идёт в копию worker через stdin, — здесь, с подставным
    клиентом Redis. Ответ — адреса, с которыми клиент открыт."""
    urls = list[str]()

    def connect(url: str, **_kw: object) -> Registry:
        urls.append(url)
        return client

    monkeypatch.setattr(Redis, "from_url", connect)
    command = found(name).command
    code = command.split("<<'EOF'\n", 1)[1].split("\nEOF\n", 1)[0]
    exec(compile(code, name, "exec"), {"__name__": "__main__"})
    return urls


@pytest.mark.parametrize(("started", "waiting"), [(0, 0), (1, 0), (0, 3), (2, 5)])
def test_a213_worker_busy_reads_started_and_waiting_without_cleanup(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], started: int, waiting: int
) -> None:
    """Счёт до перезапуска — задачи в работе (реестр начатых) и ждущие в очереди аудитов, адресом
    очереди из конфига, только чтение: уборка реестра rq писала бы в Redis."""
    client = Registry(started, waiting)
    urls = run_copy_script(monkeypatch, "observe-worker-exits", client)
    assert capsys.readouterr().out == f"задач в работе: {started}, ждут в очереди: {waiting}\n"
    assert client.keys == ["rq:wip:audits", "rq:queue:audits"]
    assert urls == [config.storage.redis_url.get_secret_value()]


@pytest.mark.parametrize("failed", [0, 2])
def test_a213_worker_registry_reads_failed_jobs_without_cleanup(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], failed: int
) -> None:
    """Реестр упавших — очереди аудитов, адресом очереди из конфига, только чтение: уборка rq
    писала бы в Redis, подставной клиент её не знает."""
    client = Registry(failed)
    urls = run_copy_script(monkeypatch, "observe-worker-journal", client)
    assert capsys.readouterr().out == f"упавших задач в реестре: {failed}\n"
    assert client.keys == ["rq:failed:audits"]
    assert urls == [config.storage.redis_url.get_secret_value()]


# Шаг оракула (К7): восстановление по рецепту памятки и наблюдения в живом подъёме.

step = importlib.import_module("stack_oracle_observe")
check = importlib.import_module("stack_oracle_check")
compose_mod = importlib.import_module("stack_oracle_compose")

SHA = "a" * 40
#: Аргументы `up` живого подъёма: репетиция по метке прогона.
LIVE = ("--rehearsal", SHA)
SERVER_VALUE = "server-value-1234567890"
#: История живого подъёма к восстановлению: первый выкат без копии, два «выкат» с копиями и
#: «отказ» четвёртого `up` с копией на выдуманной ревизии.
COPIES = [f"20261214T0900{n:02d}000000Z-{str(n) * 12}" for n in (2, 3, 4)]
HISTORY = [
    {"outcome": "выкат", "copy": None},
    {"outcome": "выкат", "copy": COPIES[0]},
    {"outcome": "выкат", "copy": COPIES[1]},
    {"outcome": "отказ", "copy": COPIES[2]},
]


class Machine:
    """Подставные `root` и `sudo` шага: сценарии `bash -c` — в запись, ответы — по куску
    сценария; помощник читает историю и прячет значения, `up` — строкой конца."""

    def __init__(self, history: list[dict[str, Any]] = HISTORY) -> None:
        self.history, self.scripts, self.ups = history, list[str](), list[tuple[str, ...]]()
        self.answers: dict[str, tuple[int, str]] = {}
        self.up_answer = (0, "10:00:00 стек поднят, сверка — ок\n")

    def root(self, *argv: str, **_kw: Any) -> subprocess.CompletedProcess[str]:
        assert argv[:2] == ("bash", "-c")
        self.scripts.append(argv[2])
        code, out = next((a for k, a in self.answers.items() if k in argv[2]), (0, ""))
        return subprocess.CompletedProcess(list(argv), code, out, "")

    def sudo(
        self, *argv: str, data: str | None = None, env: dict[str, str] | None = None, **_kw: Any
    ) -> subprocess.CompletedProcess[str]:
        if argv == (check.HELPER, "read"):
            rows = [json.dumps(row) for row in self.history]
            return subprocess.CompletedProcess(list(argv), 0, json.dumps({"history": rows}), "")
        if argv == (check.HELPER, "mask"):  # как помощник: значения файла и окружения
            shown = (data or "").replace(SERVER_VALUE, "<значение>")
            for value in (env or {}).values():
                shown = shown.replace(value, "<значение>")
            return subprocess.CompletedProcess(list(argv), 0, shown, "")
        assert argv[:2] == (check.DEPLOY, "up")
        self.ups.append(argv[2:])
        return subprocess.CompletedProcess(list(argv), *self.up_answer, "")


class Db:
    """Подставной `docker` прогона: запросы суперпользователем к db — в запись; проверочная
    строка — та, что дана."""

    def __init__(self, row: str = step.ROW) -> None:
        self.row, self.queries = row, list[str]()

    def __call__(self, *argv: str, **_kw: Any) -> str:
        assert argv[:3] == ("exec", "ai-geo-audit-db-1", "sh")
        self.queries.append(argv[-1])
        return f"{self.row}\n" if step.READ_ROW in argv[-1] else ""


@pytest.fixture
def machine(monkeypatch: pytest.MonkeyPatch) -> Machine:
    fake = Machine()
    monkeypatch.setattr(step, "root", fake.root)
    monkeypatch.setattr(step, "sudo", fake.sudo)
    return fake


def run_with(db: Db) -> SimpleNamespace:
    return SimpleNamespace(docker=db)


def edited(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: str, new: str) -> str:
    """Памятка с правкой одной команды — шагу вместо настоящей."""
    text = real().replace(old, new)
    assert text != real()
    copy = tmp_path / "README.md"
    copy.write_text(text, encoding="utf-8")
    monkeypatch.setattr(memo, "MEMO", copy)
    return text


def test_k7_plant_puts_check_row_in_own_schema() -> None:
    """Проверочная строка — суперпользователем в своей схеме `rehearsal`: копии следующих `up`
    несут её, `alembic check` её не сравнивает (проба, decisions)."""
    db = Db()
    step.plant(run_with(db))
    assert len(db.queries) == 1
    assert "CREATE SCHEMA rehearsal" in db.queries[0] and step.ROW in db.queries[0]


def test_k7_restore_runs_memo_recipe_then_up_and_finds_row(machine: Machine) -> None:
    """К7: копия последней строки «выкат» истории, шаги рецепта памятки по порядку — `set -e` и
    вступление памятки, `up --rehearsal` того же SHA, проверочная строка та же."""
    db, said = Db(), list[str]()
    said_line = step.restore(run_with(db), tool, LIVE, said)
    where = f"{tool.Paths().backups}/{tool.PREDEPLOY}/{COPIES[1]}"
    steps = memo.recipe(real(), {"копия": where})
    preamble = memo.command(real(), memo.PREAMBLE)
    assert machine.scripts == [f"set -eu -o pipefail\n{preamble}{body}" for _, body in steps]
    assert machine.ups == [("--rehearsal", SHA)]
    assert db.queries == [step.database_sql(step.READ_ROW)]
    assert said_line == (
        f"копия {COPIES[1]}, шагов {len(steps)}, up — сверка ок, проверочная строка та же"
    )
    assert "стек поднят, сверка — ок" in said[-1]


def test_k7_restore_takes_commands_from_memo_not_a_copy(
    machine: Machine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Порча «команда копией, а не из памятки»: правка команды в памятке — правка шага."""
    edited(tmp_path, monkeypatch, "dc stop api worker\n", "dc stop api worker  # правка памятки\n")
    step.restore(run_with(Db()), tool, LIVE, [])
    assert any("# правка памятки" in script for script in machine.scripts)


def test_k7_restore_red_on_failed_recipe_step_masks_output(machine: Machine) -> None:
    """Шаг рецепта с кодом не 0 — красное с именем шага, кодом и выводом под маской; дальше
    шаги и `up` не идут."""
    machine.answers["docker volume rm"] = (1, f"Error: volume in use {SERVER_VALUE}\n")
    with pytest.raises(compose_mod.StepError) as red:
        step.restore(run_with(Db()), tool, LIVE, [])
    assert str(red.value).startswith("восстановление, restore-stop: код 1; ")
    assert "<значение>" in str(red.value) and SERVER_VALUE not in str(red.value)
    assert len(machine.scripts) == 2 and machine.ups == []


def test_k7_restore_red_without_copy_in_history(machine: Machine) -> None:
    """В истории нет строки «выкат» с копией — красное до любого шага."""
    machine.history = HISTORY[:1]
    with pytest.raises(compose_mod.StepError, match="в истории нет строки «выкат» с копией"):
        step.restore(run_with(Db()), tool, LIVE, [])
    assert machine.scripts == []


def test_k7_restore_red_when_copy_name_is_not_a_copy_name(machine: Machine) -> None:
    """Имя копии из истории идёт в сценарий `bash` от root: не по образцу имени копии скрипта
    выката — красное до любого шага, имя в причину не попадает."""
    machine.history = [*HISTORY[:2], {"outcome": "выкат", "copy": f"{COPIES[1]}; touch x"}]
    with pytest.raises(compose_mod.StepError) as red:
        step.restore(run_with(Db()), tool, LIVE, [])
    assert str(red.value) == "восстановление: имя копии в истории — не по образцу копии"
    assert machine.scripts == [] and machine.ups == []


def test_k7_restore_red_when_up_fails_or_row_lost(machine: Machine) -> None:
    """`up` после восстановления не ок — красное его строкой; строки нет — красное."""
    machine.up_answer = (1, "10:00:00 итог: отказ — разовый migrate: код 1\n")
    with pytest.raises(compose_mod.StepError, match="восстановление: up — код 1; итог: отказ"):
        step.restore(run_with(Db()), tool, LIVE, [])
    machine.up_answer = (0, "10:00:00 стек поднят, сверка — ок\n")
    with pytest.raises(compose_mod.StepError, match="проверочной строки нет"):
        step.restore(run_with(Db(row="")), tool, LIVE, [])


def answer(machine: Machine, wrong: dict[str, tuple[int, str]] | None = None) -> None:
    """Ответ каждого наблюдения памятки — его ожидаемый вывод с кодом, кроме `wrong`."""
    for obs in memo.observations(real()):
        code = 1 if obs.code.startswith("!") else int(obs.code)
        out = NOISE + "\n".join(obs.expected) + "\n"
        machine.answers[obs.command] = (wrong or {}).get(obs.name, (code, out))


def test_k7_observe_runs_every_memo_observation_and_is_green(machine: Machine) -> None:
    """К7: каждое наблюдение памятки — её сценарием, вывод по ожидаемому — зелёное; вывод — в
    `said` для поиска значений."""
    answer(machine)
    said = list[str]()
    assert step.observe(said) == f"наблюдений памятки {len(WANTED)} — по ожидаемому"
    seen = memo.observations(real())
    assert machine.scripts == [memo.script(real(), obs.command) for obs in seen]
    assert len(said) == len(WANTED)


def test_k7_observe_red_names_each_failed_observation(machine: Machine) -> None:
    """Красное — имя каждого наблюдения с причинами и выводом под маской; прочие идут дальше."""
    answer(
        machine,
        {
            "observe-alembic-check": (
                1,
                f"FAILED: Target database is not up to date {SERVER_VALUE}\n",
            ),
            "observe-database": (0, "строк alembic_version: 2\n"),
        },
    )
    with pytest.raises(compose_mod.StepError) as red:
        step.observe([])
    text = str(red.value)
    assert text.startswith("наблюдения памятки: observe-alembic-check: код 1, ждали 0; ")
    assert "| observe-database: ожидаемых строк подряд нет" in text
    assert "<значение>" in text and SERVER_VALUE not in text
    assert len(machine.scripts) == len(WANTED)


def test_k7_observe_takes_commands_from_memo_not_a_copy(
    machine: Machine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Порча «команда копией, а не из памятки»: правка наблюдения в памятке — правка шага."""
    edited(
        tmp_path,
        monkeypatch,
        "dc run --rm -T --no-deps migrate alembic check\n",
        "dc run --rm -T --no-deps migrate alembic check  # правка памятки\n",
    )
    with pytest.raises(compose_mod.StepError):
        step.observe([])
    assert any("alembic check  # правка памятки" in script for script in machine.scripts)


#: Прежняя пара роли сервиса после смены пароля — окружением маски, как у прочих красных строк
#: живого подъёма после смены: в файле сервера её уже нет (L339).
PRIOR_VALUE = "prior-pair-value-0987654321"
PRIOR = {"PRIOR_POSTGRES_APP_PASSWORD": PRIOR_VALUE}


@pytest.mark.parametrize("where", ["шаг рецепта", "up", "наблюдение"])
def test_k7_red_after_password_change_masks_the_prior_pair(machine: Machine, where: str) -> None:
    """Живой подъём восстанавливает базу и судит наблюдения после смены пароля роли сервиса:
    прежняя пара в выводе красного шага рецепта, `up` или наблюдения — под маской окружением
    `prior`; без него маска по файлу сервера её не прячет."""
    if where == "наблюдение":
        answer(machine, {"observe-database": (1, f"нет связи: {PRIOR_VALUE}\n")})
    elif where == "шаг рецепта":
        machine.answers["docker volume rm"] = (1, f"Error: volume in use {PRIOR_VALUE}\n")
    else:
        machine.up_answer = (1, f"10:00:00 итог: отказ — {PRIOR_VALUE}\n")
    with pytest.raises(compose_mod.StepError) as red:
        if where == "наблюдение":
            step.observe([], prior=PRIOR)
        else:
            step.restore(run_with(Db()), tool, LIVE, [], prior=PRIOR)
    assert "<значение>" in str(red.value) and PRIOR_VALUE not in str(red.value)
