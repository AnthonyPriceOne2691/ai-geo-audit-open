"""Файлы systemd единицы сброса службы `browser` (К8): path unit следит за запросом в томе
`render-state` и зовёт oneshot-службу `deploy/render_reset.py`; пределы срабатываний path unit и
запусков службы выключены — всплеск запросов не уводит единицу в failed насовсем; ключа поколения в
файлах нет.

Тексты даёт `reset_units` модуля `deploy/browser_up.py` из корней `Paths` — умолчания сервера и
других, как у `make_ctx`. Разбор INI systemd — свой малый: ключи повторяются, `configparser` на этом
ломается. Без systemd, без Docker и без сети.
"""

from __future__ import annotations

import dataclasses
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
from deploy_fakes import tool
from test_render_reset import reset_tool

#: Имя единицы сброса — общее у path unit и службы.
RESET_UNIT = "ai-geo-audit-render-reset"
PATH_UNIT, SERVICE_UNIT = f"{RESET_UNIT}.path", f"{RESET_UNIT}.service"
#: Имя ключа поколения в окружении службы `browser` — то же держит `test_render_service`.
KEY_NAME = "RENDER_GENERATION_KEY"
#: Ключи `[Path]`, что запускают единицу: следить можно только за наличием запроса.
WATCHES = ("PathExists", "PathExistsGlob", "PathChanged", "PathModified", "DirectoryNotEmpty")
#: Интерпретатор службы — `python3` с минором или без, путём или именем.
PYTHON = re.compile(r"python3(?:\.\d+)?")

Unit = dict[str, dict[str, list[str]]]


def parsed(text: str) -> Unit:
    """Файл единицы systemd: секция → ключ → значения по порядку, ключи повторяются; строки `#` и
    `;` — комментарии, `\\` в конце строки — продолжение; строка не «ключ=значение» в секции —
    красное словами."""
    sections: Unit = {}
    current: dict[str, list[str]] | None = None
    for raw in text.replace("\\\n", " ").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1], {})
            continue
        key, sep, value = line.partition("=")
        assert sep and current is not None, f"строка единицы не «ключ=значение» в секции: {raw!r}"
        current.setdefault(key.strip(), []).append(value.strip())
    return sections


@pytest.fixture(params=["default", "other-root"])
def paths(request: pytest.FixtureRequest, tmp_path: Path) -> Any:
    """Корни выката: умолчание сервера и другие — как у `make_ctx`, том `render-state` — во
    временном каталоге, как у `browser_ctx`."""
    if request.param == "default":
        return tool.Paths()
    srv, etc = tmp_path / "srv", tmp_path / "etc"
    other = tool.Paths(srv / "ai-geo-audit", srv / "ai-geo-audit-backups", etc / "ai-geo-audit")
    return dataclasses.replace(other, render_state=tmp_path / "render-state")


def units(paths: Any) -> dict[str, Unit]:
    """Разобранные файлы единиц по именам."""
    return {name: parsed(text) for name, text in tool.browser_up.reset_units(paths).items()}


def short_flags(words: list[str]) -> set[str]:
    """Буквы коротких флагов интерпретатора: `-I -B` и `-IB` — одно и то же."""
    return {letter for word in words if re.fullmatch(r"-[A-Za-z]+", word) for letter in word[1:]}


def test_reset_units_are_one_path_unit_and_its_service(paths: Any) -> None:
    """Единица сброса — ровно два файла: `ai-geo-audit-render-reset.path` и `.service`, тексты —
    строками."""
    assert tool.browser_up.RESET_UNIT == RESET_UNIT
    texts = tool.browser_up.reset_units(paths)
    assert sorted(texts) == [PATH_UNIT, SERVICE_UNIT]
    assert all(isinstance(text, str) and text for text in texts.values())


def test_the_path_unit_watches_the_request_without_a_trigger_limit(paths: Any) -> None:
    """Path unit следит только за наличием запроса — абсолютный путь `render_state` из `paths` и
    имя `REQUEST` единицы сброса, — зовёт `.service`, предел срабатываний выключен
    (`TriggerLimitIntervalSec=0`): иначе после всплеска запросов он уходит в failed насовсем;
    включается через `[Install]`."""
    watcher = units(paths)[PATH_UNIT]
    section = watcher.get("Path", {})
    watched = paths.render_state / reset_tool().REQUEST
    assert watched.is_absolute()
    assert {key: section[key] for key in WATCHES if key in section} == {
        "PathExists": [str(watched)]
    }
    assert section.get("Unit") == [SERVICE_UNIT]
    assert section.get("TriggerLimitIntervalSec") == ["0"]
    assert all(watcher.get("Install", {}).get("WantedBy", [""])), "у path unit нет WantedBy"


def test_the_service_runs_the_reset_once_without_a_start_limit(paths: Any) -> None:
    """Служба — `oneshot` без `Restart=`: повтор даёт сам path unit, пока лежит запрос; предел
    запусков выключен (`StartLimitIntervalSec=0`): иначе start-limit-hit останавливает сброс
    насовсем; `ExecStart=` — `render_reset.py` из каталога сервиса `paths` интерпретатором с `-I` и
    `-B`."""
    service = units(paths)[SERVICE_UNIT]
    section = service.get("Service", {})
    assert service.get("Unit", {}).get("StartLimitIntervalSec") == ["0"]
    assert section.get("Type") == ["oneshot"]
    assert "Restart" not in section
    starts = section.get("ExecStart", [])
    assert len(starts) == 1, f"ExecStart не один: {starts}"
    argv = shlex.split(starts[0])
    script = str(paths.service / "deploy" / "render_reset.py")
    assert script in argv, f"ExecStart не запускает {script}: {argv}"
    assert PYTHON.fullmatch(Path(argv[0]).name), f"ExecStart не python3: {argv}"
    assert {"I", "B"} <= short_flags(argv[1 : argv.index(script)]), f"нет -I и -B: {argv}"


@pytest.mark.parametrize(
    ("result", "slept"), [("success", ""), ("exit-code", "30"), ("timeout", "30")]
)
def test_a_failed_reset_pauses_before_the_next_start(paths: Any, result: str, slept: str) -> None:
    """Пределы запусков выключены, поэтому круг неудач держит пауза: `ExecStopPost=` после неудачи
    — и когда сам скрипт не запустился — ждёт 30 с, после успеха не ждёт; пауза короче срока
    остановки systemd (90 с). `$$` файла единицы systemd отдаёт оболочке знаком `$`."""
    posts = units(paths)[SERVICE_UNIT]["Service"].get("ExecStopPost", [])
    assert len(posts) == 1, f"ExecStopPost не один: {posts}"
    shell, flag, body = shlex.split(posts[0])
    assert (shell, flag) == ("/bin/sh", "-c")
    assert "$SERVICE_RESULT" not in body.replace("$$", ""), "$ без пары — подстановка systemd"
    done = subprocess.run(
        [shell, flag, 'sleep() { printf "%s" "$1"; }; ' + body.replace("$$", "$")],
        env={"SERVICE_RESULT": result},
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert (done.returncode, done.stdout, done.stderr) == (0, slept, "")


def test_no_generation_key_in_the_unit_files(paths: Any) -> None:
    """Ключа поколения в файлах единицы нет: ни имени `RENDER_GENERATION_KEY`, ни `Environment=` с
    ним, ни `EnvironmentFile=` — ключ живёт только в окружении нового контейнера и в томе
    worker."""
    for name, text in tool.browser_up.reset_units(paths).items():
        assert KEY_NAME not in text, name
        keys = {key for section in parsed(text).values() for key in section}
        assert "EnvironmentFile" not in keys, name
