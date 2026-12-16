"""Служба browser в выкате (Ч4.7а, К8, К9): единицы сброса сервера, профили службы из её образа и
подъём тем же путём, что сброс, — с новым ключом поколения.

Модуль лежит рядом с `deploy.py` и берёт модуль выката по классу `ctx` (`render_reset.tool_of`):
у `deploy.py` это `__main__`, у тестов — имя загрузки. Модуль сброса — при вызове: тесты
загружают его заново."""

from __future__ import annotations

import hashlib
import os
import shlex
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from seccomp_browser import APPARMOR_NAME, BUILT_SHA256
from worker_copies import RefusedError

#: Профили службы browser в её образе (К6, К9): выкат берёт их созданным, но не запущенным
#: контейнером, сверяет отпечаток и только тогда кладёт на сервер. Отпечаток seccomp — собранного
#: профиля `deploy/seccomp_browser.py`. Профиль AppArmor — если он нужен службе (проба первого
#: прогона CI Ч4.7а1): `None` — шага AppArmor нет.
SECCOMP_IN_IMAGE, SECCOMP_SHA256 = "/opt/render/seccomp.json", BUILT_SHA256
APPARMOR_IN_IMAGE, APPARMOR_PROFILE = "/opt/render/apparmor.profile", APPARMOR_NAME
APPARMOR_SHA256: str | None = None
#: Загруженные профили AppArmor ядра: строка «имя (режим)».
APPARMOR_LOADED = "/sys/kernel/security/apparmor/profiles"
#: Контейнер профилей — по имени с приставкой разовых контейнеров выката (`ONE_OFF`, тест сверяет).
PROFILES_NAME = "ai-geo-audit-up-profiles"
#: Владелец «готово» сброса — пользователь и группа процесса worker в образе backend (тот же UID
#: ждёт служба, `RENDER_WORKER_UID`).
WORKER_OWNER = (10001, 10001)
#: Единица сброса (К8): path unit следит за запросом worker, служба зовёт `deploy/render_reset.py`.
RESET_UNIT = "ai-geo-audit-render-reset"
#: Пауза единицы после неудачи, секунды: пределы запусков выключены, и запрос, который не снять,
#: поднимал бы её по кругу без остановки. Короче срока остановки systemd (90 с).
RESET_PAUSE = 30
#: Переменные, чьё значение задаёт процесс compose, а не файлы: ключ поколения выкат и сброс кладут
#: в окружение `up` (К8). В итоговом конфиге значения нет — сверка 6 его мимо; ключ сверяет
#: «готово» сброса. Имя — то же, что `render_reset.KEY_ENV` (тест сверяет).
FROM_COMPOSE_PROCESS = frozenset({"RENDER_GENERATION_KEY"})


def seccomp_path(paths: Any) -> Path:
    """Профиль seccomp службы — путь `security_opt` файла compose от каталога сервиса; кладёт
    выкат из образа службы (К9), в git его нет (`.gitignore`)."""
    return Path(paths.service, "deploy", "browser", "seccomp.json")


def tool_of(ctx: Any) -> Any:
    """Модуль выката, чей `Context` пришёл (как у `render_reset`)."""
    import render_reset

    return render_reset.tool_of(ctx)


def reset_units(paths: Any) -> dict[str, str]:
    """Файлы единицы сброса службы браузера (К8) по именам: path unit следит только за наличием
    запроса в томе `render-state` и зовёт службу; служба — `oneshot`, `render_reset.py` из каталога
    сервиса с `-I -B`. Пределы срабатываний и запусков выключены — всплеск запросов не уводит
    единицу в failed насовсем, а круг неудач держит пауза `ExecStopPost`; ключа поколения в файлах
    нет."""
    unit = RESET_UNIT
    request = paths.render_state / "reset-request"
    script = paths.service / "deploy" / "render_reset.py"
    watcher = (
        "[Unit]\n"
        "Description=ai-geo-audit: запрос сброса службы browser от worker\n\n"
        "[Path]\n"
        f"PathExists={request}\n"
        f"Unit={unit}.service\n"
        "TriggerLimitIntervalSec=0\n\n"
        "[Install]\n"
        "WantedBy=paths.target\n"
    )
    service = (
        "[Unit]\n"
        "Description=ai-geo-audit: сброс службы browser — новый контейнер и ключ поколения\n"
        "StartLimitIntervalSec=0\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"ExecStart=/usr/bin/python3 -I -B {shlex.quote(str(script))}\n"
        # `$$` — знак `$` для оболочки: исход запуска systemd даёт переменной окружения.
        "ExecStopPost=/bin/sh -c "
        f"'[ \"$$SERVICE_RESULT\" = success ] || sleep {RESET_PAUSE}'\n"
    )
    return {f"{unit}.path": watcher, f"{unit}.service": service}


def profiles(ctx: Any, ref: str) -> str:
    """К9: профили службы browser — из скачанного образа `ref` до подъёма службы: созданный, но
    не запущенный контейнер (`create`, `cp`, `rm`; ни `start`, ни `run`), отпечатки сверены;
    AppArmor, если нужен, загружен и виден ядру; seccomp — файлом на месте пути `security_opt`
    службы. Любой отказ — до подъёма службы, причина словами. Возвращает слова строки хода."""
    wanted = {"seccomp": (SECCOMP_IN_IMAGE, SECCOMP_SHA256)}
    if APPARMOR_SHA256 is not None:
        wanted["AppArmor"] = (APPARMOR_IN_IMAGE, APPARMOR_SHA256)
    got = from_image(ctx, ref, wanted)
    if "AppArmor" in got:
        load_apparmor(ctx, got["AppArmor"])
    ctx.files.write(seccomp_path(ctx.paths), got["seccomp"])
    loaded = f", AppArmor {APPARMOR_PROFILE} загружен" if "AppArmor" in got else ""
    return f"{', '.join(wanted)} из образа, отпечатки сверены{loaded}"


def from_image(ctx: Any, ref: str, wanted: Mapping[str, tuple[str, str]]) -> dict[str, bytes]:
    """Файлы `wanted` (вид → путь в образе и отпечаток) — `docker cp` из созданного контейнера в
    свой каталог `.deploy/profiles` (700), чтение — функцией файлов, не по ссылке; каталог и
    созданный контейнер снимаются и на отказе. Нет файла, на его месте ссылка или каталог, отпечаток
    чужой — отказ с видом профиля."""
    tool = tool_of(ctx)
    name = PROFILES_NAME
    create = ("docker", "create", "--pull", "never", "--network", "none", "--name", name)
    made = ctx.runner.run((*create, ref))
    if made.code:
        why = f"docker create — код {made.code}; остался прежний — docker rm {name}"
        raise RefusedError(f"профили {tool.BROWSER}: {why}")
    folder = ctx.paths.deploy_dir / "profiles"
    got: dict[str, bytes] = {}
    try:
        ctx.files.mkdir(folder)
        for kind, (inside, digest) in wanted.items():
            dest = folder / kind
            copied = ctx.runner.run(("docker", "cp", f"{name}:{inside}", str(dest)))
            try:
                data = None if copied.code else ctx.files.read_bytes(dest)
            except (OSError, RefusedError):
                data = None
            if data is None:
                raise RefusedError(f"профиль {kind}: файла нет в образе {tool.BROWSER} — {inside}")
            if hashlib.sha256(data).hexdigest() != digest:
                why = "образ не той сборки — выкат стоит"
                raise RefusedError(f"профиль {kind}: отпечаток не тот, что ждёт выкат, {why}")
            got[kind] = data
    finally:
        tidy = ctx.runner.run(("docker", "rm", name))
        ctx.files.remove_dir(folder)
        if tidy.code:
            raise tool.LeftoverError(f"контейнер профилей не снят — docker rm {name}", name)
    return got


def load_apparmor(ctx: Any, profile: bytes) -> None:
    """Профиль AppArmor службы — в ядро: `apparmor_parser --replace` со входа, затем его имя в
    списке загруженных ядра. Отказ парсера или ядро имени не видит — «не загружен»."""
    said = ctx.runner.run(("apparmor_parser", "--replace"), stdin=profile)
    if said.code:
        raise RefusedError(f"профиль AppArmor не загружен — apparmor_parser, код {said.code}")
    listed = ctx.runner.run(("cat", APPARMOR_LOADED))
    if listed.code or f"{APPARMOR_PROFILE} (enforce)" not in listed.out.splitlines():
        raise RefusedError(f"профиль AppArmor не загружен — ядро не видит {APPARMOR_PROFILE}")


def raise_browser(ctx: Any, rep: Any, done: list[str]) -> None:
    """К9: `browser` — тем же путём, что сброс сервера (`deploy/render_reset.py`): новый ключ
    поколения в окружении процесса compose, старые контейнеры службы ушли, «готово» с ключом — в
    томе worker. Сброс ключа не дал — отказ: служба без ключа не поднимается."""
    import render_reset

    browser = tool_of(ctx).BROWSER
    done.append(f"подъём {browser} с ключом поколения")
    try:
        at = render_reset.open_state(ctx.paths.render_state)
        try:
            gone = render_reset.reset(ctx, at)
        finally:
            os.close(at)
    except (render_reset.ResetError, RefusedError) as error:
        raise RefusedError(f"{browser} без ключа поколения не поднят — сброс: {error}") from None
    rep.line(f"{browser}: поднят с новым ключом поколения, старых снято {gone}, «готово» записано")


def install_units(ctx: Any, rep: Any, done: list[str]) -> None:
    """К8, К9: единица сброса — файлами в каталоге единиц systemd сервера (644, переименованием),
    systemd перечитан, path unit включена сразу и проверена ответом systemd: включена и запущена.
    Пишутся только свои файлы по имени — каталог единиц своим корнем не становится. Отказ —
    причина словами и команда разбора."""
    tool = tool_of(ctx)
    texts = reset_units(ctx.paths)
    watcher = f"{RESET_UNIT}.path"
    done.append(f"единица сброса {RESET_UNIT}")
    look = f"разбор — systemctl status {watcher}"
    units = tool.Files((ctx.paths.units,))
    for name, text in texts.items():
        units.write(ctx.paths.units / name, text.encode(), mode=0o644)
    for argv in (("systemctl", "daemon-reload"), ("systemctl", "enable", "--now", watcher)):
        said = ctx.runner.run(argv)
        if said.code:
            raise RefusedError(f"единица сброса: {' '.join(argv)} — код {said.code}; {look}")
    for verb, want, what in (
        ("is-enabled", "enabled", "включена"),
        ("is-active", "active", "запущена"),
    ):
        state = ctx.runner.run(("systemctl", verb, watcher)).out.strip()
        if state != want:
            raise RefusedError(f"единица сброса: path unit не {what} — {state or 'пусто'}; {look}")
    rep.line("единица сброса: файлы на месте, path unit включена и запущена")
