"""Сброс службы `browser` сервером после каждого аудита (Ч4.7а2, К8): единица systemd.

Worker кладёт запрос `REQUEST` в свой том `render-state`; path unit видит его и зовёт этот файл.
Единица снимает запрос (запросы во время сброса сливаются в один следующий) и прежнее «готово»,
берёт ID старых контейнеров службы `compose ps -a -q browser`, пересоздаёт `browser` с новым
ключом поколения в окружении процесса compose и ждёт, пока `docker inspect` не найдёт ни одного
старого ID; только тогда пишет «готово» `READY` с ключом — владелец worker, прав группы и прочих
нет. Ключ — только в окружении compose и в «готово»: ни в выводе, ни в аргументах команд.

Состав compose — тот же, что у выката: голова `compose_head` и строки образов файла сервера
берутся из модуля выката, чей `Context` пришёл, — без второй копии `deploy.py` и без круга
импортов. В томе — только через дескрипторы: каталог — `O_DIRECTORY|O_NOFOLLOW`, временный файл —
`O_EXCL|O_NOFOLLOW` со случайным именем, права и владелец — по дескриптору, «готово» — `rename` в
том же каталоге; запрос — только наличие, без чтения. Пишет в том worker, и на месте файла может
быть каталог: он уходит в сторону под случайное имя, а что не снять — отказ словами.

    python3 -I -B /srv/ai-geo-audit/deploy/render_reset.py

Выход: 0 — сброс сделан или запроса нет; 1 — отказ с причиной словами.
"""

from __future__ import annotations

import os
import secrets
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

#: Имена в томе `render-state`: запрос сброса от worker и «готово» с ключом от сервера.
REQUEST, READY = "reset-request", "ready"  # то же имя запроса — в `reset_units` выката
#: Переменная ключа поколения в окружении процесса compose — её ждёт служба (К3).
KEY_ENV = "RENDER_GENERATION_KEY"
#: Служба и метки compose, по которым живой контейнер службы виден и без ответа `ps`.
SERVICE = "browser"
PROJECT_LABEL, SERVICE_LABEL = "com.docker.compose.project", "com.docker.compose.service"
#: Пересоздание ждёт здоровья службы не дольше; старые контейнеры — не дольше `WAIT_LIMIT` секунд,
#: опрос `docker inspect` — раз в `POLL` секунд.
UP_WAIT, WAIT_LIMIT, POLL = 120, 60.0, 0.5
#: Временный файл «готово» и каталог, снятый с места файла, — в том же томе, со случайным именем.
TEMP_PREFIX, ASIDE_PREFIX = ".ready-", ".aside-"


class ResetError(Exception):
    """Отказ сброса: причина словами, без ключа."""


def temp_name() -> str:
    return TEMP_PREFIX + secrets.token_hex(8)


def tool_of(ctx: Any) -> ModuleType:
    """Модуль выката, чей `Context` пришёл: `deploy` у единицы, `__main__` у `deploy.py`, имя
    загрузки у тестов."""
    return sys.modules[type(ctx).__module__]


def say(ctx: Any, text: str) -> None:
    tool = tool_of(ctx)
    print(f"{tool.utc_stamp()} сброс {SERVICE}: {text}", file=ctx.out, flush=True)


def open_state(state: Path) -> int:
    """Каталог тома — дескриптором, ссылка на его месте — отказ до записи."""
    try:
        return os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as error:
        raise ResetError(f"том {state} не открыт как каталог — {error.strerror}") from None


def take(name: str, at: int) -> bool:
    """Снять имя в томе, не переходя по ссылке; было ли оно. Каталог на его месте файлом не
    снимается — переименован в том же томе в случайное имя, содержимое не читается."""
    try:
        os.unlink(name, dir_fd=at)
    except FileNotFoundError:
        return False
    except OSError:
        aside = ASIDE_PREFIX + secrets.token_hex(8)
        try:
            os.rename(name, aside, src_dir_fd=at, dst_dir_fd=at)
        except OSError as error:
            raise ResetError(f"{name} в томе не снят — {error.strerror}") from None
    return True


def images(ctx: Any) -> dict[str, str]:
    """Строки образов файла сервера — те же имена, что пишет выкат: compose подставляет их в боевое
    наложение при любой команде проекта."""
    tool = tool_of(ctx)
    env = tool.server_env(ctx)
    return {name: env.values.get(name, "") for name in tool.IMAGES}


def run(
    ctx: Any, argv: tuple[str, ...], env: Mapping[str, str], what: str, timeout: float = 30.0
) -> Any:
    done = ctx.runner.run(argv, env=dict(env), timeout=timeout)
    if done.code:
        raise ResetError(f"{what}: код {done.code}")
    return done


def old_containers(ctx: Any, head: tuple[str, ...], env: Mapping[str, str]) -> list[str]:
    """ID старых контейнеров службы, и остановленных. Пустой ответ при живом контейнере службы по
    меткам compose — отказ: пересоздание его бы не дождалось."""
    ps = (*head, "ps", "-a", "-q", SERVICE)
    found: list[str] = run(ctx, ps, env, f"compose ps {SERVICE}").out.split()
    if found:
        return found
    labels = (f"label={PROJECT_LABEL}={tool_of(ctx).PROJECT}", f"label={SERVICE_LABEL}={SERVICE}")
    argv = ("docker", "ps", "--quiet", "--no-trunc", "--filter", labels[0], "--filter", labels[1])
    if run(ctx, argv, {}, f"docker ps {SERVICE}").out.split():
        raise ResetError(f"compose ps {SERVICE} пуст, а живой контейнер службы есть")
    return []


def recreate(ctx: Any, head: tuple[str, ...], env: Mapping[str, str], key: bytes) -> None:
    """Новый контейнер службы с ключом в окружении процесса compose; `--wait` — до здоровья;
    `--no-build` — как у всех `up` выката: образ только по дайджесту."""
    up: tuple[str, ...] = ("up", "-d", "--no-build", "--no-deps", "--force-recreate", "--wait")
    up += ("--wait-timeout", str(UP_WAIT))
    what, limit = f"пересоздание {SERVICE}", UP_WAIT + 30
    run(ctx, (*head, *up, SERVICE), {**env, KEY_ENV: key.hex()}, what, limit)


def wait_gone(ctx: Any, old: list[str]) -> None:
    """Ни одного старого ID: `docker inspect` о каждом сказал «нет такого». Код и пустой вывод
    ухода не доказывают — те же у отказа самого docker."""
    if not old:
        return
    deadline = time.monotonic() + WAIT_LIMIT
    while True:
        done = ctx.runner.run(("docker", "inspect", "--format", "{{.Id}}", *old), env={})
        said = done.err.lower().splitlines()
        if all(any(line.endswith(f"no such object: {gone}") for line in said) for gone in old):
            return
        if time.monotonic() >= deadline:
            why = f"не подтверждён за {WAIT_LIMIT:g} с: docker inspect — код {done.code}"
            raise ResetError(f"уход старого контейнера {SERVICE} {why}")
        time.sleep(POLL)


def write_ready(ctx: Any, at: int, key: bytes) -> None:
    """«Готово» с ключом: временный файл `O_EXCL|O_NOFOLLOW`, права и владелец по дескриптору,
    `rename` в том же каталоге — ссылку на месте «готово» он заменяет, не переходя по ней."""
    name = temp_name()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    try:
        fd = os.open(name, flags, 0o600, dir_fd=at)
    except OSError as error:
        raise ResetError(f"временный файл «готово» не создан — {error.strerror}") from None
    try:
        with os.fdopen(fd, "w", encoding="ascii") as out:
            os.fchmod(out.fileno(), 0o600)
            os.fchown(out.fileno(), *ctx.worker_owner)
            out.write(key.hex() + "\n")
            out.flush()
            os.fsync(out.fileno())
        os.rename(name, READY, src_dir_fd=at, dst_dir_fd=at)
    except OSError as error:
        take(name, at)
        raise ResetError(f"«готово» не записано — {error.strerror}") from None
    except BaseException:
        take(name, at)
        raise


def reset(ctx: Any, at: int) -> int:
    """Сброс в открытом томе `at`: прежнее «готово» снято, старые контейнеры службы взяты, новый —
    с новым ключом, старых нет — «готово» с ключом. Тот же путь — у выката (К9): первый ключ при
    каждом `up`. Отказ — `ResetError` или отказ модуля выката. Возвращает, сколько старых снято."""
    take(READY, at)
    head, env = tool_of(ctx).compose_head(ctx), images(ctx)
    old = old_containers(ctx, head, env)
    key = secrets.token_bytes(16)
    recreate(ctx, head, env, key)
    wait_gone(ctx, old)
    write_ready(ctx, at, key)
    return len(old)


def serve(ctx: Any, state: Path) -> int:
    """Один запуск единицы: запроса нет — 0; сброс сделан — 0 и «готово»; отказ — 1 и причина."""
    try:
        at = open_state(state)
    except ResetError as error:
        say(ctx, f"отказ — {error}")
        return 1
    try:
        if not take(REQUEST, at):
            return 0
        gone = reset(ctx, at)
    except (ResetError, tool_of(ctx).RefusedError) as error:
        say(ctx, f"отказ — {error}")
        return 1
    finally:
        os.close(at)
    say(ctx, f"ок — старых контейнеров снято {gone}, «готово» записано")
    return 0


def main() -> int:
    sys.path.append(str(Path(__file__).resolve().parent))
    import deploy

    ctx = deploy.Context()
    return serve(ctx, ctx.paths.render_state)


if __name__ == "__main__":
    sys.exit(main())
