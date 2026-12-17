"""Шаг оракула «живой подъём» (6в-2б, срез 3; A401; A188; A194; A190) и живая сверка (6в-3б;
A191, A541, A545): четыре настоящих `deploy.py up --rehearsal` и семь `verify --rehearsal` от root
на машине джобы `stack`, пока образы прогона живы, — только на запросе на слияние (decisions);
канарейка, журналы и пересоздание api (6в-4) — модулем `stack_oracle_logs.py`.
Корни сервера, файл владельца, чтение файлов root, правку пары и уборку корней ведёт помощник
`deploy_check_live.py`; образы прогона — под метками `docker tag` `<путь>:<SHA>` (расхождение 10):
путь — ядром выката от `origin` клона джобы. Первый `up` — первый выкат на чистой машине, второй —
повтор того же SHA, третий — смена пароля роли сервиса, четвёртый — на ревизии, которой нет в
образе: после него `up` откажет на разовом migrate, пока базу не восстановят по рецепту памятки.
`verify` — после каждого `up` и до третьего. Проверочная строка, восстановление и наблюдения
памятки (6в-5) — модулем `stack_oracle_observe.py`, стенд прокси хоста (6б-2) — до четвёртого
`up`, `stack_oracle_proxy.py`. Значения — окружением; в строке шага — числа, коды и имена (A183).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any

from stack_oracle_browser import BROWSER, browser_image, hand_off, keep_labels, same, unhealthy
from stack_oracle_check import COPIES, DEPLOY, HELPER, INCOMING, OWNER, free_slot, must, root, sudo
from stack_oracle_compose import StepError, slot, tag, web_address
from stack_oracle_logs import (
    CANARY,
    Stub,
    clean_line,
    ids_line,
    listed,
    mismatched,
    no_values,
    record,
    recreate,
    removed,
    stored,
)
from stack_oracle_observe import observe, plant, restore
from stack_oracle_proxy import proxied

if TYPE_CHECKING:
    from stack_oracle import Run

#: Клон джобы: в копии прогона `.git` — канарейка (A61), в копии от root `git` откажет.
CLONE = Path(__file__).resolve().parents[1]
PROJECT, SERVICE = "ai-geo-audit", "/srv/ai-geo-audit"
#: `docker compose` стека шага от root: проект и оба файла корня сервиса — уборка, пересоздание api.
COMPOSE: tuple[str, ...] = ("docker", "compose", "--project-name", PROJECT)
COMPOSE += tuple(a for k in ("", ".prod") for a in ("--file", f"{SERVICE}/docker-compose{k}.yml"))
#: Копии worker — по ключу копий файла сервера репетиции (`COPIES`, наложение выката): «на
#: наложении» и «Id прежние» судят и их (A514 (7)).
WORKERS = tuple(f"{PROJECT}-worker-{copy}" for copy in range(1, COPIES + 1))
NAMES = (*(f"{PROJECT}-{service}-1" for service in ("api", "web", "db", "redis")), *WORKERS)
LIVE = (*NAMES, BROWSER)  # Id службы браузера у второго `up` — новый (К8): в `NAMES` её нет
FILES, OVERLAY = "com.docker.compose.project.config_files", "docker-compose.prod.yml"
REVISION = "SELECT version_num FROM alembic_version"
#: Строки контейнера, которого нет: Id, здоровья и файлов compose нет.
ABSENT = ("", "", "")
#: Контейнер — узлами целиком через `json`, как у ядра (`deploy.py`, INSPECT_FORMAT): docker
#: исполняет шаблон над картой, и `{{if .State.Health}}` у контейнера без проверки здоровья
#: (migrate) — отказ шаблона без строки (проба 2026-12-07, docker 29.9.3; прогон CI закрытого
#: репозитория).
STATE = '{"name":{{json .Name}},"id":{{json .Id}},"state":{{json .State}},'
STATE += '"labels":{{json .Config.Labels}}}'
#: Ревизия, которой нет в образе, и ответ alembic на неё (пробы A и Б, decisions 6в-2б).
FAKE = "ffffffffffff"
FAILED = f"FAILED: Can't locate revision identified by '{FAKE}'"
#: Ревизию ставит шаг, как в пробе Б, — суперпользователем через сокет db.
PLANT = "UPDATE alembic_version SET version_num = 'ffffffffffff'"
SQL = 'psql -X -At -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c'
#: Предел одного `up` — свой у помощника, а не 300 с `check` (план, «Пределы»).
UP_LIMIT = 1200
FIRST = "копия базы: базы нет — копии нет: первый выкат"
#: Итог сверки `up` (6в-3): девять строк, красных нет; живьём — в строке шага (verify-report, L34).
VERIFIED = "сверено строк: 9, красных: 0"
#: Сверок у шага (A548): у трёх `up` — четвёртый отказывает до неё — и у семи `verify`.
CHECKS = 3 + 7
DONE = ("разовый migrate: код 0", VERIFIED, "стек поднят, сверка — ок", "итог: ок")
#: Смена пароля роли сервиса (A194, вторая строка, с правкой п. 4): db, api и копии worker
#: пересоздаются (проба Ч3.2б 2026-12-08T10:36:30Z), у migrate стека своя роль — его Id прежний;
#: пара — пароль у db, адреса у api и worker. Порядок `SWAPPED` — как у сверки окружения ядра
#: (`env_check`): по имени, копия worker — с номером.
MIGRATE = f"{PROJECT}-migrate-1"
ALL, MOVED = (*NAMES, MIGRATE), (NAMES[0], NAMES[2], *WORKERS)
SWAPPED = (
    ("api", "API_DATABASE_URL"),
    ("db", "POSTGRES_APP_PASSWORD"),
    *((name.removeprefix(f"{PROJECT}-"), "WORKER_DATABASE_URL") for name in WORKERS),
)
#: После первого `up` (A191, вторая строка; A545): значения владельца дошли до api, чужие стеки
#: — те же.
OWNERS = ("WEB_ADDRESS", "ALERT_TELEGRAM_BOT_TOKEN", "ALERT_TELEGRAM_CHAT_ID")
REACHED = tuple(f"{name} дошёл до api" for name in OWNERS)
#: Общих — не 0: пустой снимок выката (сбой отбора чужих стеков) ничего не сверяет.
SNAPSHOT = re.compile(
    r"снимок соседа с выката: общих [1-9]\d*, перезапусков 0, коды прежние; пропало 0, новых 0"
)
NEED_UP = "итог: отказ — сверка красная: {} — нужен `up` или разбор"
PAIRS = "пары «пароль — адрес»: ок"
#: Строки образов файла сервера — по порядку `IMAGES` выката: backend, web и browser.
IMAGES = ("BACKEND_IMAGE", "WEB_IMAGE", "BROWSER_IMAGE")
#: `check` после `up --rehearsal`: в строках образов файла сервера — метки репетиции, а `check`
#: метку не пускает никогда (расхождение 10) — этот отказ шагу не красное; прочие — красное.
LABELLED = "образы: отказ — " + "; ".join(f"{name}: не <путь>@sha256:<64 знака>" for name in IMAGES)
#: Итог `check` с одним этим отказом: итог называет все темы отказа, и строки иного вида тоже.
ONLY_IMAGES = "итог: отказ — отказ в строках: образы — поправить и снова deploy.py check"
#: Вход прежним адресом движком сервиса из контейнера api (проба Б): печатает только код SQLSTATE,
#: имя сбоя или «вход есть»; адрес — окружением `docker exec`, в аргументах — имя (A183).
INVALID, PRIOR = "28P01", "PRIOR_API_DATABASE_URL"
LOGIN = f"""import asyncio, os
from sqlalchemy import text
from ai_geo_audit.storage.engine import build_engine
async def login():
    engine = build_engine("oracle", url=os.environ["{PRIOR}"])
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        return getattr(getattr(exc, "orig", None), "sqlstate", None) or type(exc).__name__
    finally:
        await engine.dispose()
    return "вход есть"
print(asyncio.run(login()))
"""
#: Ответ входа печатается, только если это слово, код или имя сбоя — не адрес (A183).
WORD = re.compile(r"[\w ]{1,40}")


def git(*argv: str) -> str:
    """`git` клона джобы только читает."""
    try:
        done = subprocess.run(  # noqa: S603 — список без оболочки
            ["git", "-C", str(CLONE), *argv],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as failure:
        raise StepError(f"git {argv[0]}: {type(failure).__name__}") from None
    if done.returncode:
        raise StepError(f"git {argv[0]}: код {done.returncode}")
    return done.stdout.strip()


def run_labels(run: Run, core: ModuleType) -> tuple[str, dict[str, str]]:
    """SHA клона джобы и метки образов прогона `<путь>:<SHA>`; образ browser собирается после
    сверки `origin`; метки — в образах прогона: их снимет уборка оракула."""
    sha = git("rev-parse", "HEAD")
    try:
        paths = core.image_paths(git("remote", "get-url", "origin"))
    except core.RefusedError as refused:
        raise StepError(f"адрес origin клона: {refused}") from None
    browser = browser_image(run)
    images = {name: f"{path}:{sha}" for name, path in zip(IMAGES, paths, strict=True)}
    for source, label in zip((run.image, tag(run, "web"), browser), images.values(), strict=True):
        run.docker.images.append(label)
        run.docker("image", "tag", source, label, limit="docker")
    return sha, images


def stack(run: Run, names: tuple[str, ...] = NAMES) -> dict[str, tuple[str, str, str]]:
    """Контейнеры `names` (api, web, db, redis и копии worker; у смены пароля — и migrate): Id,
    здоровье (нет проверки здоровья — «-») и файлы compose — метка `config_files`. Контейнера нет —
    нет и строки: `docker inspect` отвечает кодом 1, найденные — в выводе."""
    found = {}
    out = run.docker("inspect", "--format", STATE, *names, limit="docker", check=False)
    for row in out.splitlines():
        item = json.loads(row)
        health = (item["state"].get("Health") or {}).get("Status", "-")
        files = str(item["labels"].get(FILES, ""))
        found[item["name"].lstrip("/")] = (item["id"], health, files)
    return found


def database(run: Run, query: str) -> str:
    """Запрос суперпользователем через сокет db — как `up` читает ревизию рядом с копией."""
    command = ("exec", f"{PROJECT}-db-1", "sh", "-c", f'{SQL} "{query}"')
    return run.docker(*command, limit="docker").strip()


def files() -> tuple[list[dict[str, Any]], list[list[Any]]]:
    """Строки истории и копии — файлы 600 root, их читает помощник."""
    done = sudo(HELPER, "read")
    must(done, "чтение истории и копий")
    found = json.loads(done.stdout)
    return [json.loads(row) for row in found["history"]], found["copies"]


def deploy(
    said: list[str], *argv: str, limit: float = 300, env: dict[str, str] | None = None
) -> tuple[int, list[str], str]:
    """Команда скрипта выката от root: код, строки без времени и строка итога (нет её — последняя
    строка stderr); вывод — в `said`; `env` — окружением команды."""
    done = sudo(DEPLOY, *argv, limit=limit, env=env)
    said.append(done.stdout + done.stderr)
    rows = [line.split(" ", 1)[-1] for line in done.stdout.splitlines()]
    last = next((row for row in reversed(rows) if row.startswith("итог: ")), "")
    return done.returncode, rows, last or (done.stderr.strip().splitlines() or ["вывода нет"])[-1]


def up(
    sha: str, said: list[str], canary: dict[str, str] | None = None
) -> tuple[int, list[str], str]:
    """`deploy.py up --rehearsal` того же SHA — под пределом одного `up`; `canary` — адрес
    заглушки канарейки окружением процесса (A550)."""
    return deploy(said, "up", "--rehearsal", sha, limit=UP_LIMIT, env=canary)


def shown(line: str, env: dict[str, str] | None = None) -> str:
    """Строка вывода `up` для красного — значения файла сервера под маской помощника (A183);
    после смены пары — и прежняя пара окружением `env`: в файле её уже нет."""
    done = sudo(HELPER, "mask", data=line, env=env)
    return (
        done.stdout.strip() if not done.returncode else f"строка не показана: код {done.returncode}"
    )


def ran(label: str, code: int, last: str, env: dict[str, str] | None = None) -> None:
    """Код `up` не 0 — красное сразу, его строкой итога: контейнеры сверяются только после кода 0
    (разбор третьей к прогону CI закрытого репозитория 2026-12-03)."""
    if code:
        raise StepError(f"{label}: код {code}; {shown(last, env)}")


def gone(state: dict[str, tuple[str, str, str]], names: tuple[str, ...] = NAMES) -> list[str]:
    return [f"{name}: нет контейнера" for name in names if name not in state]


def verdict(label: str, wrong: list[str]) -> None:
    if wrong:
        raise StepError(f"{label}: {'; '.join(wrong)}")


def refusals(rows: list[str]) -> list[str]:
    """Строки отказа `check`: у темы — «отказ — …», у снимка чужих стеков — «— красное:»; итог —
    не тема (как суд шага A185)."""
    return [
        row
        for row in rows
        if not row.startswith("итог: ")
        and (row.partition(": ")[2].startswith("отказ — ") or " — красное: " in row)
    ]


def green(
    label: str,
    said: list[str],
    *needed: str,
    env: dict[str, str] | None = None,
    flags: tuple[str, ...] = (),
) -> list[str]:
    """`verify --rehearsal` после удачного `up` — «ок» (A190, первая строка; A193, первая; A183,
    вторая; A186, первая — девять строк сверки): код 0, «сверено строк: 9, красных: 0» и строки
    `needed`; `flags` — `--logs` или `--journal` (6в-4); возвращает строки — для своих проверок."""
    code, rows, last = deploy(said, "verify", *flags, "--rehearsal")
    if code:
        raise StepError(f"{label}: verify — код {code}; {shown(last, env)}")
    verdict(
        f"{label}: verify", [f"нет «{text}»" for text in (VERIFIED, *needed) if text not in rows]
    )
    return rows


def first_up(
    run: Run, sha: str, images: dict[str, str], said: list[str], canary: dict[str, str]
) -> dict[str, Any]:
    """A401; A188, вторая строка: первый выкат — копии нет, стек на боевом наложении, api и
    browser здоровы (вход ролью сервиса по паролям `env-init`), migrate — код 0; одна строка
    «выкат» с ревизией базы (A541); канарейка на заглушку — «доставлено» (A550). `verify` — «ок»,
    значения владельца дошли до api (A191, вторая строка — живьём), снимок выката чужих стеков —
    те же стеки (A545), строка по записи канарейки — «доставлено — выкат …» (A549)."""
    code, rows, last = up(sha, said, canary)
    ran("первый up", code, last)
    wrong = [f"нет «{text}»" for text in (FIRST, *DONE, CANARY[0]) if text not in rows]
    state = stack(run, LIVE)
    wrong += gone(state, LIVE)
    wrong += [f"{n}: не на наложении" for n in LIVE if n in state and OVERLAY not in state[n][2]]
    wrong += [] if state.get(NAMES[0], ABSENT)[1] == "healthy" else ["api не здоров"]
    wrong += unhealthy(state)
    revision = database(run, REVISION)
    history, copies = files()
    want = {"outcome": "выкат", "copy": None, "backend": images["BACKEND_IMAGE"]}
    want |= {"web": images["WEB_IMAGE"], "revision": revision}
    if [{key: row.get(key) for key in want} for row in history] != [want] or copies:
        many = f"строк {len(history)}"
        wrong.append(f"история — не одна строка «выкат» с метками и ревизией, без копии: {many}")
    verdict("первый up", wrong)
    rows = green("первый up", said, *REACHED)
    if not any(SNAPSHOT.fullmatch(row) for row in rows):
        verdict("первый up: verify", ["нет «снимок соседа с выката: … пропало 0, новых 0»"])
    verdict("первый up: verify", record(rows, sha))
    return {"state": state, "revision": revision}


def second_up(
    run: Run, sha: str, before: dict[str, Any], said: list[str], canary: dict[str, str]
) -> None:
    """A194, первая строка; A188, первая: повтор того же SHA — Id прежние, у browser — новый (К8),
    ревизия прежняя, копия новая, 600 и начало `PGDMP`; вторая строка «выкат» — с её каталогом и той
    же ревизией (A541); канарейка — «токен не принят» (A550); `verify` — «ок»."""
    code, rows, last = up(sha, said, canary)
    ran("второй up", code, last)
    wrong = [f"нет «{text}»" for text in (*DONE, CANARY[1]) if text not in rows]
    state, ids = stack(run, LIVE), before["state"]
    wrong += gone(state, LIVE)
    wrong += [f"{n}: Id сменился" for n in NAMES if n in state and state[n][0] != ids[n][0]]
    wrong += same(state, ids)
    wrong += [] if database(run, REVISION) == before["revision"] else ["ревизия сменилась"]
    history, copies = files()
    if len(copies) != 1 or copies[0][1:] != ["600", True]:
        wrong.append(f"копия — не одна, 600 и PGDMP: копий {len(copies)}")
    elif len(history) != 2 or history[-1].get("copy") != copies[0][0]:
        wrong.append(f"история — у второй строки не каталог копии: строк {len(history)}")
    elif history[-1].get("revision") != before["revision"]:
        wrong.append("ревизия строки «выкат» — не та же")
    verdict("второй up", wrong)
    green("второй up", said)


def password_up(
    run: Run, core: ModuleType, sha: str, said: list[str], canary: dict[str, str]
) -> tuple[dict[str, str], dict[str, tuple[str, str, str]]]:
    """A194, вторая строка (с правкой п. 4 «Решает владелец»); A191, первая — живьём: помощник
    правит пароль роли сервиса и адреса api и worker; `verify` до `up` — красное окружение у api,
    db и каждой копии worker с именами файла сервера, у migrate — нет; `check` — пары сходятся,
    отказ — только у меток образов репетиции, иной — красное строками отказа под маской; `up` того
    же SHA — Id db, api и копий worker новые, Id redis, web и migrate стека прежние, api здоров;
    прежний адрес движком сервиса из api — `28P01`; канарейка — «не доставлено — нет связи»:
    заглушка снята (A550); `verify` — «ок». Прежняя пара — шагу в память, дальше — окружением."""
    done = sudo(HELPER, "pair")
    must(done, "правка пары роли сервиса")
    prior = {f"PRIOR_{name}": value for name, value in json.loads(done.stdout).items()}
    code, rows, last = deploy(said, "verify", "--rehearsal")
    unequal = "; ".join(f"у {service} значение {name} {core.UNEQUAL}" for service, name in SWAPPED)
    wrong = (
        []
        if f"окружение: отказ — {unequal}" in rows
        else ["verify до up — нет красной у api, db и worker"]
    )
    if code != 1 or last != NEED_UP.format("окружение"):
        wrong.append(f"verify до up — код {code}; {shown(last, prior)}")
    code, rows, last = deploy(said, "check")
    other = [row for row in refusals(rows) if row != LABELLED]
    if other or (code and last != ONLY_IMAGES):
        wrong.append(f"check — код {code}; {shown('; '.join(other) or last, prior)}")
    wrong += [] if PAIRS in rows else [f"check — нет «{PAIRS}»"]
    verdict("третий up", wrong)
    start = stack(run, ALL)
    code, rows, last = up(sha, said, canary)
    ran("третий up", code, last, prior)
    wrong = [f"нет «{text}»" for text in (*DONE, CANARY[2]) if text not in rows]
    state = stack(run, ALL)
    wrong += gone(state, ALL)
    for name in (name for name in ALL if name in state):
        if (state[name][0] == start.get(name, ABSENT)[0]) == (name in MOVED):
            wrong.append(f"{name}: Id {'прежний' if name in MOVED else 'сменился'}")
    wrong += [] if state.get(NAMES[0], ABSENT)[1] == "healthy" else ["api не здоров"]
    login = ("exec", "--env", PRIOR, NAMES[0], "python", "-c", LOGIN)
    answer = run.docker(*login, limit="docker", check=False, env=os.environ | prior).strip()
    if answer != INVALID:
        wrong.append(
            f"прежним адресом — {answer if WORD.fullmatch(answer) else 'ответ не разобран'}"
        )
    verdict("третий up", wrong)
    green("третий up", said, env=prior)
    return prior, state


def fourth_up(run: Run, sha: str, api_id: str, said: list[str], prior: dict[str, str]) -> str:
    """A190, вторая строка: на ревизии, которой нет в образе, — отказ разового migrate с кодом;
    Id api прежний (после смены пароля), api здоров, ревизия прежняя выдуманная, копия новая —
    третья, строка «отказ» — четвёртая, в выводе — прежний выкат; журнал migrate читается
    (`journalctl`, подсказка 6в-2а); `verify` — красная ревизия (A190: сверка ревизии живьём)."""
    database(run, PLANT)
    since = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    code, rows, last = up(sha, said)
    refusal = last if last.startswith("итог: отказ — разовый migrate: код ") else ""
    if code != 1 or not refusal:
        raise StepError(f"четвёртый up: код {code}, отказа migrate нет; {shown(last, prior)}")
    back = f"прежний выкат — {sha[:12]}; вернуть дерево — git checkout --detach {sha}"
    wrong = [] if back in rows else ["нет «прежний выкат» первых up"]
    state = stack(run)
    api = state.get(NAMES[0], ABSENT)
    if absent := gone(state, NAMES[:1]):
        wrong += absent
    else:
        wrong += [] if api[0] == api_id else ["Id api сменился"]
        wrong += [] if api[1] == "healthy" else ["api не здоров"]
    wrong += [] if database(run, REVISION) == FAKE else ["ревизия — не выдуманная"]
    history, copies = files()
    wrong += [] if len(copies) == 3 else [f"новой копии нет: копий {len(copies)}"]
    outcome = history[-1].get("outcome") if history else None
    if outcome != "отказ" or len(history) != 4:
        wrong.append(f"строк истории {len(history)}, последняя — {outcome}")
    tail = ("journalctl", "-o", "cat", "--no-pager", "-t", f"{PROJECT}-migrate", "--since", since)
    journal = root(*tail)
    if FAILED not in journal.stdout:
        wrong.append(f"journalctl: код {journal.returncode}, строки ошибки migrate нет")
    code, rows, last = deploy(said, "verify", "--rehearsal")
    if code != 1 or last != NEED_UP.format("ревизия"):
        wrong.append(f"verify — код {code}, не красная ревизия; {shown(last, prior)}")
    verdict("четвёртый up", wrong + record(rows, sha, prior=True))
    return refusal.removeprefix("итог: отказ — ").split(" — ", 1)[0]


def teardown(run: Run, images: dict[str, str], start: set[str]) -> list[str]:
    """Уборка и на красном: стек — `down -v` от root с образами окружением (после упавшего
    первого `up` файл сервера их не знает); тома — по разнице с началом шага: безымянный том
    redis после пересоздания — без метки проекта, `down -v` его не снимает (проба В); список томов
    не прочитан — словами; корни — помощником; чего не снято — имена; зовёт и стенд."""
    down = root(*COMPOSE, "down", "-v", "--remove-orphans", env=images)
    left = ["стек"] if down.returncode else []
    try:
        for volume in sorted(listed(run, "volume", "тома") - start):
            run.docker("volume", "rm", volume, limit="docker", check=False)
        left += ["тома"] if listed(run, "volume", "тома") - start else []
    except StepError as failure:
        left.append(str(failure))
    return left + (["корни"] if sudo(HELPER, "clean").returncode else [])


def step_live_up(run: Run, core: ModuleType) -> str:
    """Живой подъём: образ browser, корни, `env-init`, файл владельца, четыре `up` и семь `verify`
    репетиции: канарейка трёх `up` — на заглушку на петле, она снята до третьего; после третьего —
    `verify --logs`, пересоздание api и `verify --journal`; строка о хранилище journald — у всех
    сверок (6в-4, `stack_oracle_logs.py`); проверочная строка — после первого `up`; восстановление
    по рецепту памятки и её наблюдения — после четвёртого и счёта сверок: сверка `up`
    восстановления в счёт не идёт, его судит строка итога; маска их красного — и с прежней парой
    (A213, L339); поиск значений — и их вывода, обеих пар роли сервиса и имени чужого стека (A183,
    A545). Снятие заглушки — всегда, уборка — на красном: причина красного и запросы к заглушке не
    того вида не теряются; на зелёном стек, корни и метки — стенду службы browser (К7)."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return "пропуск: не машина CI — шаг пишет в /srv и /etc от root"
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        return "пропуск: не запрос на слияние — живой подъём только на запросе (decisions)"
    neighbor, (port, subnet) = slot(run)[0], free_slot(run, "up")
    sha, images = run_labels(run, core)
    start = listed(run, "volume", "тома до шага")  # машина джобы — одноразовая: новые тома — его
    must(sudo(HELPER, "roots", env={"NB_DECLARED_PORT": str(neighbor)}), "корни сервера")
    red, said, aside, told, left_up = "", list[str](), list[str](), False, False
    stub = Stub(OWNER["ALERT_TELEGRAM_BOT_TOKEN"], OWNER["ALERT_TELEGRAM_CHAT_ID"], sha)
    try:
        must(sudo(DEPLOY, "env-init"), "env-init")
        values = OWNER | {"WEB_PORT": str(port), "FRONT_SUBNET": subnet}
        values |= {"WEB_ADDRESS": web_address(subnet)}
        values |= {"NEIGHBOR_HEALTH_URLS": f"http://127.0.0.1:{neighbor}/"}
        must(sudo(HELPER, "owner", env=values), "файл владельца")
        must(sudo(DEPLOY, "put-secret", INCOMING), "put-secret")
        canary = stub.start()
        before = first_up(run, sha, images, said, canary)
        plant(run)
        second_up(run, sha, before, said, canary)
        told = True  # запросы не того вида дальше называет `removed`
        verdict("заглушка канарейки", removed(stub))
        prior, after = password_up(run, core, sha, said, canary)
        clean = clean_line(green("verify --logs", said, env=prior, flags=("--logs",)))
        api = recreate(run, COMPOSE, images, (NAMES[0], after[NAMES[0]][0]))
        ids = ids_line(green("verify --journal", said, env=prior, flags=("--journal",)))
        proxy = proxied(run, aside, prior)  # свой список: его `verify` в счёт сверок не идут
        refusal = fourth_up(run, sha, api, said, prior)
        storage = stored(said, CHECKS)
        restored = restore(run, core, ("--rehearsal", sha), said, prior)
        observed = observe(said, prior)
        searched = prior | {"NEIGHBOR_NAME": run.name}
        no_values(sudo(HELPER, "leaks", data="\n".join(said + aside), env=searched))
        hand_off(images, start)
        left_up = True
    except StepError as failure:
        red = f"{failure}; "
        raise
    finally:
        left = [f"заглушка — {what}" for what in stub.close()]
        left += teardown(run, images, start) if left or not left_up else []
        unlike = [] if told else [f"заглушка канарейки: {what}" for what in mismatched(stub)]
        tail = unlike + ([f"уборка: не снято — {', '.join(left)}"] if left else [])
        if tail:
            raise StepError(red + "; ".join(tail))
    keep_labels(run, images)
    return (
        "образ browser — с профилем seccomp клона; четыре up и семь verify репетиции: первый — "
        f"копии нет, стек на наложении, api и browser здоровы, {VERIFIED}, канарейка — доставлено, "
        f"verify — ок, дошли до api {len(REACHED)}, снимок соседа с выката — пропало 0, новых 0, "
        f"канарейка по записи — доставлено; второй — Id {len(NAMES)} прежние, Id browser новый — "
        "ключ поколения, ревизия прежняя и в строке «выкат», копия 600 и PGDMP, канарейка — токен "
        "не принят, verify — ок; заглушка: запросов 2 того вида, снята; третий — смена пароля роли "
        "сервиса: verify до up — красное окружение у api, db и копий worker, check — пары "
        "сходятся, отказ только у меток образов репетиции, Id db, api и копий worker новые, "
        f"Id redis, web и migrate прежние, прежним адресом — {INVALID}, канарейка — нет связи, "
        f"verify — ок; verify --logs — {clean}; api пересоздан, verify --journal — {ids}; "
        f"{proxy}; четвёртый — {refusal}, Id api прежний, ревизия {FAKE}, копий 3, строка «отказ», "
        "журнал migrate — строка ошибки, verify — красная ревизия, канарейка — запись прежнего "
        f"выката; {storage} — у всех {CHECKS} сверок; восстановление по рецепту памятки — "
        f"{restored}; {observed}; значений файла сервера, прежней пары и имени соседа в выводе, "
        "истории и .deploy — 0; стек оставлен стенду службы browser"
    )
