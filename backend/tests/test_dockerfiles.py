"""Разбор `Dockerfile` без Docker (A60, вторая строка; A77, третья): правила — по файлу. Внешние
образы — по дайджесту с линии из списка файла; пакеты — только командой файла: `uv sync` с
`--locked` и `--no-dev` у образа сервиса, `npm ci` у образа web; uv — одна версия в образе и в CI.
Нарушение называет файл и номер строки.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Any

import dbtools
import pytest

from ai_geo_audit.ops import stack_rules

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
_spec = importlib.util.spec_from_file_location(
    "stack_oracle", dbtools.ROOT / "scripts/stack_oracle.py"
)
oracle = importlib.util.module_from_spec(_spec)
sys.modules["stack_oracle"] = oracle
_spec.loader.exec_module(oracle)

BACKEND_IMAGE = dbtools.ROOT / "deploy" / "backend" / "Dockerfile"
WEB_IMAGE = dbtools.ROOT / "deploy" / "web" / "Dockerfile"
UV_IMAGE = "ghcr.io/astral-sh/uv"
#: Правила файла: имя образа и тег линии, команда установки пакетов. Линии — слово владельца
#: 2026-11-19T10:40Z; uv 0.11.26 — решение проверяющего.
RULES = {
    BACKEND_IMAGE: ({"python": "3.12-slim", UV_IMAGE: "0.11.26"}, "uv sync"),
    WEB_IMAGE: ({"node": "24-alpine", "nginx": "1.30-alpine"}, "npm ci"),
}
_PINNED = re.compile(r"(?P<name>[^:@\s]+):(?P<tag>[^@\s]+)@sha256:[0-9a-f]{64}")


def instructions(path: Path) -> list[tuple[int, str, str]]:
    """A60: инструкции — номер первой строки, слово, аргументы; продолжения `\\` склеены."""
    found, start, parts = [], 0, []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        start = start if parts else number
        parts.append(text.removesuffix("\\").strip())
        if not text.endswith("\\"):
            word, _, args = " ".join(parts).partition(" ")
            found.append((start, word.upper(), args.strip()))
            parts = []
    return found


def from_problems(path: Path, lines: dict[str, str]) -> list[str]:
    """A60, A77: внешний образ — в `FROM`, `COPY --from=` и `from=` у `RUN --mount` — только
    `имя:тег линии@sha256:…` из списка файла, иначе источник — стадия выше; `ADD` нет."""
    stages: list[str] = []
    problems = []
    for number, word, args in instructions(path):
        where = f"{path.name}:{number}:"
        if word == "ADD":
            problems.append(f"{where} ADD — файл мимо белого списка или из сети; только COPY")
        sources = re.findall(r"--from=([^\s,]+)", args) if word == "COPY" else []
        mounts = re.findall(r"--mount=(\S+)", args) if word == "RUN" else []
        sources += [m[5:] for mount in mounts for m in mount.split(",") if m.startswith("from=")]
        for source in sources:
            known = source.lower() in stages or (source.isdigit() and int(source) < len(stages))
            pinned = _PINNED.fullmatch(source)
            if not known and not (pinned and lines.get(pinned["name"]) == pinned["tag"]):
                problems.append(f"{where} {word} из {source} — не стадия выше и не образ из списка")
        if word != "FROM":
            continue
        image, *rest = [arg for arg in args.split() if not arg.startswith("--")]
        pinned = _PINNED.fullmatch(image)
        if image.lower() in stages:
            pass
        elif not pinned:
            problems.append(f"{where} FROM {image} — не «имя:тег линии@sha256:…»")
        elif lines.get(pinned["name"]) != pinned["tag"]:
            problems.append(f"{where} FROM {image} — образ не из списка")
        stages.append(rest[1].lower() if len(rest) == 2 and rest[0].upper() == "AS" else "")
    return problems


def install_problems(path: Path, command: str) -> list[str]:
    """A60, A77: пакеты ставит только команда файла; у `uv sync` — `--locked` и `--no-dev`."""
    problems = []
    for number, word, args in instructions(path):
        if word != "RUN":
            continue
        if re.search(r"\bpip\b.*\binstall\b|\buv\s+(pip|add)\b|\bnpm\s+(install|i|add)\b", args):
            problems.append(f"{path.name}:{number}: установка не через {command}")
        for sync in re.findall(r"\buv\s+sync\b[^&;|]*", args):
            missing = [flag for flag in ("--locked", "--no-dev") if flag not in sync.split()]
            if missing:
                problems.append(f"{path.name}:{number}: uv sync без {', '.join(missing)}")
    return problems


def stage_workdir(path: Path) -> str:
    """A60, A71: рабочий каталог итоговой стадии."""
    return [args for _, word, args in instructions(path) if word == "WORKDIR"][-1]


@pytest.mark.parametrize("path", RULES, ids=lambda path: str(path.relative_to(dbtools.ROOT)))
def test_a60_a77_dockerfile_pins_bases_and_installs_by_lock(path: Path) -> None:
    """A60, A77: базы — по дайджесту с линии из списка файла; пакеты — его командой по замку:
    `uv sync --locked --no-dev` у образа сервиса, `npm ci` у образа web."""
    lines, command = RULES[path]
    assert from_problems(path, lines) == []
    assert install_problems(path, command) == []
    assert any(word == "RUN" and command in args for _, word, args in instructions(path))


def test_a60_uv_is_one_version_in_the_image_the_project_and_ci(tmp_path: Path) -> None:
    """A60: uv — одна версия в `Dockerfile`, в файле проекта и в CI. Файлов CI нет — сказано
    словами; CI есть, а версии uv в нём нет, — красное; разные версии — красное со строкой."""
    versions, problems, note = oracle.uv_versions(dbtools.ROOT)
    print(f"A60: uv по местам {versions}; {note or 'CI сверен'}")
    assert problems == []
    assert versions["Dockerfile"] == RULES[BACKEND_IMAGE][0][UV_IMAGE]
    assert any(place.startswith("pyproject.toml:") for place in versions)
    root = tmp_path
    (root / "deploy" / "backend").mkdir(parents=True)
    shutil.copy(BACKEND_IMAGE, root / "deploy" / "backend" / "Dockerfile")
    (root / "backend").mkdir()
    shutil.copy(dbtools.BACKEND / "pyproject.toml", root / "backend" / "pyproject.toml")
    assert oracle.uv_versions(root)[1:] == ([], "файлов CI нет — сверять uv с CI не с чем")
    (root / ".github" / "workflows").mkdir(parents=True)
    ci = root / ".github" / "workflows" / "quality.yml"
    ci.write_text("steps:\n  - run: python -m pip install uv==0.11.26\n", encoding="utf-8")
    assert oracle.uv_versions(root)[1:] == ([], "")
    ci.write_text("steps:\n  - run: python -m pip install uv==0.11.25\n", encoding="utf-8")
    [mismatch] = oracle.uv_versions(root)[1]
    assert "quality.yml:2" in mismatch and "0.11.25" in mismatch
    ci.write_text("steps:\n  - run: python -m pip install ruff\n", encoding="utf-8")
    assert oracle.uv_versions(root)[1] == ["CI есть, а версии uv в нём нет"]


def test_a60_a71_image_workdir_is_the_one_the_compose_rules_guard() -> None:
    """A60, A71: рабочий каталог образа — тот, где правило `workdir-volume` запрещает том."""
    assert stage_workdir(BACKEND_IMAGE) == stack_rules.IMAGE_WORKDIR


SPOILS = [
    ("web: тег без дайджеста", r"(FROM nginx:[\w.-]+)@sha256:\w{64}", r"\1", "не «имя:тег"),
    ("web: npm install", r"RUN npm ci\b", "RUN npm install", "не через npm ci"),
    ("тег без дайджеста", r"(FROM python:3\.12-slim)@sha256:[0-9a-f]{64}", r"\1", "не «имя:тег"),
    ("образ не из списка", r"FROM python:3\.12-slim@", "FROM python:3.13-slim@", "не из списка"),
    ("снят --locked", r"uv sync --locked --no-dev --no-editable", "uv sync --no-dev", "--locked"),
    ("снят --no-dev", r"uv sync --locked --no-dev --no-editable", "uv sync --locked", "--no-dev"),
    ("pip вместо uv", r"uv sync --locked --no-dev --no-editable", "pip install .", "не через uv"),
    (
        "COPY --from образа без дайджеста",
        r"COPY --from=install /opt/venv /opt/venv",
        "COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv",
        "не стадия выше",
    ),
    (
        "RUN --mount from образа без дайджеста",
        r"--mount=from=uv,",
        "--mount=from=ghcr.io/astral-sh/uv:latest,",
        "не стадия выше",
    ),
    (
        "ADD из сети",
        r"(?=COPY backend/alembic\.ini)",
        "ADD https://example.invalid/tool.tar.gz /opt/tool/\n",
        "ADD",
    ),
]


@pytest.mark.parametrize(("spoil", "pattern", "repl", "why"), SPOILS, ids=[s[0] for s in SPOILS])
def test_a60_a77_spoiled_dockerfile_is_red_with_the_line_number(
    tmp_path: Path, spoil: str, pattern: str, repl: str, why: str
) -> None:
    """A60, A77: порча `Dockerfile` — красное с номером первой строки той инструкции, где она
    стоит; порчи web — тег nginx без дайджеста и `npm install` вместо `npm ci`."""
    source = WEB_IMAGE if spoil.startswith("web:") else BACKEND_IMAGE
    (lines, command), text = RULES[source], source.read_text(encoding="utf-8")
    line = text[: re.search(pattern, text).start()].count("\n") + 1
    path = tmp_path / "Dockerfile"
    path.write_text(re.sub(pattern, repl, text, count=1), encoding="utf-8")
    start = max(number for number, _, _ in instructions(path) if number <= line)
    problems = from_problems(path, lines) + install_problems(path, command)
    assert len(problems) == 1
    assert problems[0].startswith(f"Dockerfile:{start}:")
    assert why in problems[0]


scan = importlib.import_module("image_scan")

BROWSER_IMAGE = dbtools.ROOT / "deploy" / "browser" / "Dockerfile"
LOCK = dbtools.BACKEND / "uv.lock"
PROJECT = "ai-geo-audit"
#: Базы образа browser — линии образа сервиса: Debian с Python и uv той же версии.
BROWSER_LINES = RULES[BACKEND_IMAGE][0]
#: Что из `backend/` едет в образ browser: замок и код службы. Прочее из `backend/` — код сверх
#: службы, в том числе код базы и миграции.
SERVICE_SOURCES = (
    "backend/pyproject.toml",
    "backend/uv.lock",
    "backend/src/ai_geo_audit/__init__.py",
    "backend/src/ai_geo_audit/render",
)
#: Пакеты ОС образа browser без версии в файле: chromium — текущей версии Debian trixie-security
#: при сборке, версия — в журнале сборки (слово владельца 2026-12-14). Закреп ломал бы сборку: в
#: индексе trixie-security одна версия chromium, новая выходит примерно раз в неделю.
CURRENT_AT_BUILD = frozenset({"chromium"})
#: Корни, которые в образ browser не едут ни сами, ни каталогом, что их содержит.
CLOSED_ROOTS = ("backend", "deploy/db")
#: Флаги `uv sync`, которые берут группы и extras сверх основных зависимостей.
UV_SELECT = ("--group", "--only-group", "--all-groups", "--extra", "--all-extras")
#: Последний `USER` файла и место перед ним — для порч и вставок в итоговую стадию.
LAST_USER = r"(?m)^USER \S+(?![\s\S]*^USER )"
BEFORE_LAST_USER = r"(?m)^(?=USER \S+(?![\s\S]*^USER ))"


def locked(lock: Path = LOCK) -> dict[str, dict[str, Any]]:
    """Пакеты замка uv по имени."""
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["package"]
    return {package["name"]: package for package in packages}


def main_closure(lock: Path = LOCK) -> set[str]:
    """Что ставит `uv sync --locked --no-dev` без групп и extras: основные зависимости проекта и
    их зависимости с названными extras. Условия платформ набор не сужают — он не меньше
    настоящего."""
    packages = locked(lock)

    def edges(deps: list[dict[str, Any]]) -> list[tuple[str, str | None]]:
        return [(dep["name"], extra) for dep in deps for extra in (None, *dep.get("extra", ()))]

    seen: set[tuple[str, str | None]] = set()
    todo = edges(packages[PROJECT].get("dependencies", []))
    while todo:
        name, extra = todo.pop()
        if (name, extra) in seen:
            continue
        seen.add((name, extra))
        package = packages.get(name, {})
        extras = package.get("optional-dependencies", {})
        todo += edges(package.get("dependencies", []) if extra is None else extras.get(extra, []))
    return {name for name, _ in seen}


def apt_names(args: str) -> list[str]:
    """Пакеты ОС команды `RUN` — имена после `apt-get install` (`apt install`) с `=версия`, если
    она есть."""
    names = []
    for part in re.split(r"&&|;|\|", args):
        words = part.split()
        if not {"apt-get", "apt"} & set(words) or "install" not in words:
            continue
        names += [w for w in words[words.index("install") + 1 :] if not w.startswith("-")]
    return names


def unpinned_problems(path: Path, current: frozenset[str] = frozenset()) -> list[str]:
    """Пакет ОС — только с версией: у `apt-get install` каждое имя — `имя=версия`, кроме имён
    `current` — их версия текущая при сборке; зависимости Playwright его командой (`install-deps`,
    `--with-deps`) ставятся без версий."""
    problems = []
    for number, word, args in instructions(path):
        if word != "RUN":
            continue
        if re.search(r"\binstall-deps\b|--with-deps\b", args):
            problems.append(f"{path.name}:{number}: пакеты без версий — install-deps Playwright")
        bare = [name for name in apt_names(args) if "=" not in name and name not in current]
        problems += [f"{path.name}:{number}: пакет без версии — {name}" for name in bare]
    return problems


def final_stage(path: Path) -> list[tuple[int, str, str]]:
    """Инструкции итоговой стадии — от последнего `FROM`."""
    found = instructions(path)
    last = max(index for index, (_, word, _) in enumerate(found) if word == "FROM")
    return found[last:]


def stage_pins(path: Path) -> dict[str, str]:
    """Пакеты ОС итоговой стадии, что ставятся точной версией, — имя → версия."""
    pinned = (
        name for _, word, args in final_stage(path) if word == "RUN" for name in apt_names(args)
    )
    return dict(name.split("=", 1) for name in pinned if "=" in name)


def base_fix_problems(path: Path, service: Path = BACKEND_IMAGE) -> list[str]:
    """Исправления базы: что итоговая стадия образа сервиса ставит точной версией поверх общей
    базы — исправления находок скана CI из Debian, — итоговая стадия образа browser ставит той же
    версией: база одна, находки у неё те же. Нет или другая версия — красное с номером строки
    первого `apt-get install` итоговой стадии, а без него — строки `FROM`."""
    stage = final_stage(path)
    installs = [number for number, word, args in stage if word == "RUN" and apt_names(args)]
    at = installs[0] if installs else stage[0][0]
    ours = stage_pins(path)
    return [
        f"{path.name}:{at}: нет {name}={version} — исправление базы образа backend"
        for name, version in stage_pins(service).items()
        if ours.get(name) != version
    ]


def last_user(path: Path) -> tuple[int, str | None]:
    """Последний `USER` итоговой стадии — номер строки и пользователь без группы; `USER` нет —
    номер строки последнего `FROM` и `None`."""
    stage = final_stage(path)
    users = [(number, args) for number, word, args in stage if word == "USER"]
    if not users:
        return stage[0][0], None
    number, args = users[-1]
    return number, args.split(":")[0].strip()


def user_problems(path: Path) -> list[str]:
    """Процессы итоговой стадии — не от root: последний `USER` после последнего `FROM` — не имя
    `root` и не номер 0; `USER` нет — процессы от root."""
    number, user = last_user(path)
    if user is None:
        return [f"{path.name}:{number}: в итоговой стадии USER нет — процессы от root"]
    if user in ("root", "0"):
        return [f"{path.name}:{number}: последний USER — root"]
    return []


def uid_problems(path: Path, worker: Path = BACKEND_IMAGE) -> list[str]:
    """UID службы и worker разные (К2): последний `USER` образа browser — номер, и не тот, что у
    образа backend, где worker; у backend — тоже номер, иначе совпадение не сверить. Имя вместо
    номера — UID не сверить; root и `USER` без строки у browser судит `user_problems`."""
    theirs_at, theirs = last_user(worker)
    if theirs is None or not theirs.isdigit():
        why = f"USER {theirs} — не номер: UID worker не сверить"
        return [f"{worker.parent.name}/{worker.name}:{theirs_at}: {why}"]
    number, user = last_user(path)
    if user is None or user in ("root", "0"):
        return []
    if not user.isdigit():
        return [f"{path.name}:{number}: USER {user} — не номер: UID службы с worker не сверить"]
    if user == theirs:
        return [f"{path.name}:{number}: USER {user} — UID worker"]
    return []


def cdn_problems(path: Path) -> list[str]:
    """Chromium — пакет Debian trixie-security по версии (слово владельца 2026-12-14): сборок с CDN
    Playwright в образе нет — ни `playwright install`, ни своего хоста загрузки. Это ещё один
    источник поставки, и скан образа такой Chromium не видит."""
    problems = []
    for number, _, args in instructions(path):
        if re.search(r"\bplaywright\s+install\b(?!-deps)", args):
            problems.append(f"{path.name}:{number}: playwright install — Chromium с CDN Playwright")
        if "PLAYWRIGHT_DOWNLOAD_HOST" in args:
            why = "PLAYWRIGHT_DOWNLOAD_HOST — Chromium с CDN Playwright"
            problems.append(f"{path.name}:{number}: {why}")
    return problems


def playwright_problems(path: Path, lock: Path = LOCK) -> list[str]:
    """Playwright — версии замка проекта: в замке он есть, а версия, названная в файле образа
    (`playwright==…`, `playwright@…`, `PLAYWRIGHT_VERSION=…`), — та же."""
    version = locked(lock).get("playwright", {}).get("version")
    problems = [] if version else [f"{lock.name}: Playwright нет в замке проекта"]
    for number, _, args in instructions(path):
        for named in re.findall(r"(?i)playwright(?:==|@|_VERSION=)v?([\w.+-]+)", args):
            if named != version:
                why = f"Playwright {named} — не версия замка {version}"
                problems.append(f"{path.name}:{number}: {why}")
    return problems


def _within(path: str, root: str) -> bool:
    return root in (".", path) or path.startswith(root + "/")


def copy_problems(path: Path) -> list[str]:
    """В образ browser из исходников едут только код службы и замок (`SERVICE_SOURCES`): кода
    базы, миграций, скрипта ролей и файлов `.env` нет — ни самих, ни каталогом, что их содержит.
    `COPY --from=` берёт из стадии или образа — его судит `from_problems`."""
    problems = []
    for number, word, args in instructions(path):
        if word != "COPY" or "--from=" in args:
            continue
        *sources, _ = [part for part in args.split() if not part.startswith("--")]
        for source in sources:
            name = source.removeprefix("./").rstrip("/") or "."
            service = any(_within(name, allowed) for allowed in SERVICE_SOURCES)
            closed = any(_within(name, root) or _within(root, name) for root in CLOSED_ROOTS)
            if Path(name).name.startswith(".env"):
                problems.append(f"{path.name}:{number}: COPY {source} — файл .env в образе")
            elif closed and not service:
                why = "в образе browser только код службы"
                problems.append(f"{path.name}:{number}: COPY {source} — {why}")
    return problems


def browser_problems(path: Path = BROWSER_IMAGE, lock: Path = LOCK) -> list[str]:
    """A1431: правила образа browser — базы по дайджесту с линий образа сервиса, пакеты Python —
    `uv sync` по замку, пакеты ОС — с версиями, кроме chromium (`CURRENT_AT_BUILD`), не root и не
    UID worker, Playwright замка, Chromium не с CDN Playwright, только код службы. Сверх A1431 —
    исправления базы образа сервиса."""
    return [
        *from_problems(path, BROWSER_LINES),
        *install_problems(path, "uv sync"),
        *unpinned_problems(path, CURRENT_AT_BUILD),
        *base_fix_problems(path),
        *user_problems(path),
        *uid_problems(path),
        *playwright_problems(path, lock),
        *cdn_problems(path),
        *copy_problems(path),
    ]


def backend_problems(path: Path = BACKEND_IMAGE, lock: Path = LOCK) -> list[str]:
    """Playwright и Node в образе backend нет: Playwright — не в основных зависимостях замка,
    `uv sync` образа не берёт групп и extras, Node образ не ставит."""
    problems = []
    if "playwright" in main_closure(lock):
        problems.append(f"{lock.name}: Playwright в основных зависимостях — он в образе backend")
    for number, word, args in instructions(path):
        if word != "RUN":
            continue
        for sync in re.findall(r"\buv\s+sync\b[^&;|]*", args):
            chosen = [flag for flag in sync.split() if flag.split("=")[0] in UV_SELECT]
            if chosen:
                problems.append(f"{path.name}:{number}: uv sync берёт {' '.join(chosen)}")
        if re.search(r"(?<![\w./-])(?:nodejs|npm|node)(?:=|\s|$)", args):
            problems.append(f"{path.name}:{number}: Node в образе backend")
    return problems


def spoiled(tmp_path: Path, source: Path, pattern: str, repl: str) -> tuple[Path, int]:
    """Копия файла с порчей и номер первой строки той инструкции, где порча стоит."""
    text = source.read_text(encoding="utf-8")
    place = re.search(pattern, text)
    assert place, f"в {source.name} нет места порчи {pattern!r}"
    line = text[: place.start()].count("\n") + 1
    path = tmp_path / "Dockerfile"
    path.write_text(re.sub(pattern, repl, text, count=1), encoding="utf-8")
    return path, max(number for number, _, _ in instructions(path) if number <= line)


A1431 = [
    (
        "пакет без версии",
        r"(apt-get install\b(?:[^\n]|\\\n)*?\s)([a-z0-9][\w.+-]*)=\S+",
        r"\1\2",
        "пакет без версии",
    ),
    ("последний USER — root", LAST_USER, "USER root", "последний USER — root"),
    (
        "версия Playwright не из замка",
        BEFORE_LAST_USER,
        "RUN pip install playwright==0.0.1\n",
        "не версия замка",
    ),
    (
        "код базы в образе",
        BEFORE_LAST_USER,
        "COPY backend/src/ai_geo_audit/storage /opt/render/storage\n",
        "только код службы",
    ),
]


@pytest.mark.parametrize(("spoil", "pattern", "repl", "why"), A1431, ids=[s[0] for s in A1431])
def test_a1431_each_spoiled_browser_dockerfile_is_red(
    tmp_path: Path, spoil: str, pattern: str, repl: str, why: str
) -> None:
    """A1431: порча файла образа browser — пакет ОС без версии, последний `USER` — root, версия
    Playwright не из замка проекта, код базы в образе — красное с причиной и номером первой
    строки той инструкции, где порча стоит; других находок нет."""
    path, start = spoiled(tmp_path, BROWSER_IMAGE, pattern, repl)
    problems = browser_problems(path)
    assert problems, spoil
    assert all(problem.startswith(f"Dockerfile:{start}:") for problem in problems)
    assert any(why in problem for problem in problems)


def test_a1431_a_sound_browser_dockerfile_is_green() -> None:
    """A1431, годный файл: базы — по дайджесту с линий образа сервиса, пакеты Python — `uv sync`
    по замку, пакеты ОС — с версиями, кроме chromium: он текущий при сборке, и сборка печатает его
    версию; последний `USER` — не root, Playwright — версии замка, из
    исходников — только код службы и замок. Образ — в списке скана CI рядом с backend и web (порог
    — общий для образов стека). Playwright и Node в образе backend нет."""
    assert browser_problems() == []
    found = instructions(BROWSER_IMAGE)
    assert any(word == "RUN" and "uv sync" in args for _, word, args in found)
    # chromium без версии в файле — сборка печатает поставленную версию в журнал (строка PR).
    assert any(word == "RUN" and "dpkg-query -W chromium" in args for _, word, args in found)
    assert backend_problems() == []
    images = {(i.dockerfile, i.target, i.os, i.python) for i in scan.IMAGES}
    assert ("deploy/browser/Dockerfile", "browser", "debian", True) in images
    assert scan.guard_problems(dbtools.ROOT) == []


FURTHER = [
    (
        "зависимости Playwright без версий",
        BEFORE_LAST_USER,
        "RUN playwright install-deps chromium\n",
        "install-deps",
    ),
    ("весь контекст", BEFORE_LAST_USER, "COPY . /opt/render/\n", "только код службы"),
    ("миграции", BEFORE_LAST_USER, "COPY backend/migrations /opt/m/\n", "только код службы"),
    ("файл .env", BEFORE_LAST_USER, "COPY deploy/browser/.env /opt/render/\n", "файл .env"),
    ("USER — UID worker", LAST_USER, "USER 10001", "UID worker"),
    ("USER именем", LAST_USER, "USER render", "не номер"),
    (
        "Chromium с CDN Playwright",
        BEFORE_LAST_USER,
        "RUN python -m playwright install chromium\n",
        "CDN Playwright",
    ),
    (
        "хост загрузки Playwright",
        BEFORE_LAST_USER,
        "ENV PLAYWRIGHT_DOWNLOAD_HOST=https://mirror.example\n",
        "CDN Playwright",
    ),
    ("исправление базы снято", r"libc6=\S+\s+", "", "исправление базы"),
    ("исправление базы другой версии", r"(?<=openssl=)\S+", "3.5.7-1~deb13u3", "исправление базы"),
]


def test_a_backend_user_by_name_leaves_the_uid_unchecked_and_is_red(tmp_path: Path) -> None:
    """Последний `USER` образа backend — имя: UID worker не сверить, совпадение с UID службы
    прошло бы молча — красное с путём и строкой файла backend."""
    spoiled_backend, start = spoiled(tmp_path, BACKEND_IMAGE, LAST_USER, "USER app")
    expected = f"{tmp_path.name}/Dockerfile:{start}: USER app — не номер: UID worker не сверить"
    assert uid_problems(BROWSER_IMAGE, worker=spoiled_backend) == [expected]


@pytest.mark.parametrize(("spoil", "pattern", "repl", "why"), FURTHER, ids=[s[0] for s in FURTHER])
def test_further_spoiled_browser_dockerfile_is_red(
    tmp_path: Path, spoil: str, pattern: str, repl: str, why: str
) -> None:
    """Сверх порч A1431: зависимости Playwright его командой — без версий; в образе весь
    контекст, миграции или файл `.env`; последний `USER` — UID worker или имя; Chromium с CDN
    Playwright — `playwright install` или свой хост загрузки; исправление базы образа сервиса
    снято или другой версии — красное с причиной и номером строки."""
    path, start = spoiled(tmp_path, BROWSER_IMAGE, pattern, repl)
    problems = browser_problems(path)
    assert problems, spoil
    assert all(problem.startswith(f"Dockerfile:{start}:") for problem in problems)
    assert any(why in problem for problem in problems)


def test_the_browser_image_takes_the_base_fixes_of_the_backend_image() -> None:
    """База образов browser и backend одна. Что образ backend ставит точной версией поверх неё
    (исправления находок скана CI из Debian), образ browser ставит той же версией. Без этого скан
    CI красный по browser на находках, что в backend уже закрыты (прогон CI 2026-12-15)."""
    fixes = stage_pins(BACKEND_IMAGE)
    assert fixes
    assert fixes.items() <= stage_pins(BROWSER_IMAGE).items()


def test_a_new_base_fix_of_the_backend_image_is_red_for_the_browser_image(tmp_path: Path) -> None:
    """Новое исправление базы в образе backend — красное для образа browser, пока он его не
    ставит: с именем, версией и строкой `apt-get install` файла browser."""
    backend, _ = spoiled(
        tmp_path, BACKEND_IMAGE, r"(libc-bin=\S+)", r"\1 libexpat1=2.7.1-2+deb13u9"
    )
    lines = BROWSER_IMAGE.read_text(encoding="utf-8").splitlines()
    at = next(n for n, line in enumerate(lines, 1) if line.startswith("RUN apt-get update"))
    expected = f"Dockerfile:{at}: нет libexpat1=2.7.1-2+deb13u9 — исправление базы образа backend"
    assert base_fix_problems(BROWSER_IMAGE, service=backend) == [expected]


def test_base_fixes_count_only_in_the_final_stage(tmp_path: Path) -> None:
    """Исправления базы в ранней стадии в образ не едут. Итоговая стадия без `apt-get install` —
    каждое исправление красное со строкой её `FROM`."""
    base = f"python:3.12-slim@sha256:{'0' * 64}"
    pins = " ".join(f"{name}={version}" for name, version in stage_pins(BACKEND_IMAGE).items())
    path = tmp_path / "Dockerfile"
    path.write_text(
        f"FROM {base} AS early\nRUN apt-get install --yes {pins}\nFROM {base} AS browser\n"
        "USER 10002\n",
        encoding="utf-8",
    )
    problems = base_fix_problems(path)
    assert len(problems) == len(stage_pins(BACKEND_IMAGE))
    assert all(problem.startswith("Dockerfile:3: нет ") for problem in problems)


def test_a_browser_image_outside_the_scan_list_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    """Образ browser выпал из списка скана CI — страж списка называет его файл."""
    kept = tuple(image for image in scan.IMAGES if image.target != "browser")
    monkeypatch.setattr(scan, "IMAGES", kept)
    expected = ["deploy/browser/Dockerfile — Dockerfile вне списка скана"]
    assert scan.guard_problems(dbtools.ROOT) == expected


BACKEND_SPOILS = [
    (
        "uv sync с группой",
        r"uv sync --locked --no-dev --no-editable",
        "uv sync --locked --no-dev --no-editable --group browser",
        "uv sync берёт --group",
    ),
    (
        "Node пакетом ОС",
        BEFORE_LAST_USER,
        "RUN apt-get install --yes nodejs=20.19.2+dfsg-1\n",
        "Node в образе backend",
    ),
]


@pytest.mark.parametrize(
    ("spoil", "pattern", "repl", "why"), BACKEND_SPOILS, ids=[s[0] for s in BACKEND_SPOILS]
)
def test_playwright_or_node_in_the_backend_image_is_red(
    tmp_path: Path, spoil: str, pattern: str, repl: str, why: str
) -> None:
    """Образ backend берёт группу или extra сверх основных зависимостей или ставит Node — красное
    с причиной и номером строки."""
    path, start = spoiled(tmp_path, BACKEND_IMAGE, pattern, repl)
    assert backend_problems(path) == [f"Dockerfile:{start}: {why}"], spoil


def test_playwright_in_the_main_dependencies_reaches_the_backend_image(tmp_path: Path) -> None:
    """Playwright в основных зависимостях проекта — его, а с ним и Node драйвера, поставит
    `uv sync` образа backend: красное с именем замка."""
    text = LOCK.read_text(encoding="utf-8")
    head = text.index(f'name = "{PROJECT}"\n')
    deps = text.index("dependencies = [\n", head) + len("dependencies = [\n")
    lock = tmp_path / "uv.lock"
    lock.write_text(text[:deps] + '    { name = "playwright" },\n' + text[deps:], encoding="utf-8")
    assert "playwright" in main_closure(lock)
    assert "playwright" not in main_closure()
    expected = "uv.lock: Playwright в основных зависимостях — он в образе backend"
    assert backend_problems(lock=lock) == [expected]
