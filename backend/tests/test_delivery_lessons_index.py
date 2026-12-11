"""Гейт уроков §2.2a (адаптация `scripts/delivery_diff.py` и `delivery_limits.py`, кандидат в
канон): уроки указателя — по всем путям диффа до фильтра мер §3.4, кроме `delivery/`. Имя файла
корня (токен без «/») сверяется с путём целиком, токен с «/» — префикс. Номер урока в
HTML-комментарии plan, tasks или STATUS — не упоминание. Скрипты Delivery — отдельным процессом."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import envguard
import pytest

SCRIPTS = envguard.ROOT / "scripts"
INDEX = envguard.ROOT / "delivery" / "archive" / "INDEX.md"
#: Свой указатель в форме настоящего; номера уроков — вне ряда настоящих.
TABLE = """| Дата | Поставка (каталог) | Пути | Урок |
|---|---|---|---|
| 2026-12-01 | `2026-12-01-one` | `docker-compose.yml` | **L9001:** урок о файле стека |
| 2026-12-02 | `2026-12-02-two` | `.pre-commit-config.yaml`, `scripts/lint/` | **L9002:** о хуках |
| 2026-12-03 | `2026-12-03-three` | `AGENTS.md`, `CLAUDE.md` | **L9003:** о правилах агента |
| 2026-12-04 | `2026-12-04-four` | `backend/src/pkg/` | **L9004:** урок о пакете |
| 2026-12-05 | `2026-12-05-five` | `.dependency-cruiser.cjs` | **L9005:** о направлении импортов |
"""
#: Имена корня без «/» в настоящем указателе на 08.12: сквозной страж требует их в своём разборе.
KNOWN_ROOT_NAMES = {".dependency-cruiser.cjs", ".pre-commit-config.yaml", ".secrets.baseline"}
KNOWN_ROOT_NAMES |= {"AGENTS.md", "CLAUDE.md", "README.md", "stryker.config.json"}
KNOWN_ROOT_NAMES |= {"docker-compose.dev.yml", "docker-compose.prod.yml", "docker-compose.yml"}
#: Под фильтром мер §3.4: пути с «/» из настоящего указателя и два конфига контура из корня.
FILTERED_PATHS = (
    "scripts/lint/mutation_py.sh",
    "scripts/delivery_metrics.py",
    ".github/workflows/quality.yml",
)
CONTOUR_ROOT_NAMES = (".pre-commit-config.yaml", ".dependency-cruiser.cjs")
DELIVERY_PATH = "delivery/active/verify-report.md"
CALL = """import json, sys; sys.path.insert(0, sys.argv[1]); import delivery_diff as d
index, paths = json.load(sys.stdin); print(json.dumps(d.applicable_lessons(index, paths)))"""
#: Окружение без `GIT_*`: под хуком git смотрел бы в репозиторий проекта.
GIT_ENV = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
STATUS = "# STATUS\n\n- **phase:** implement\n- **class:** M\n- **kind:** feature\n"
WARNED = re.compile(r"уроки по затронутым путям не упомянуты: (.+?) \(§2\.2a\)")
MEASURES = re.compile(r"breakers: files=(\d+) .*excluded=(\d+)")


def python(*args: str | Path, cwd: Path | None = None, stdin: str | None = None) -> str:
    """Вывод `python -I -B` в окружении без `GIT_*`: байткод в `scripts/` не пишется."""
    return subprocess.run(
        [sys.executable, "-I", "-B", *args],
        cwd=cwd,
        env=GIT_ENV,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    ).stdout


def lessons(index: str, *paths: str) -> list[str]:
    """Уроки указателя `index` для путей диффа `paths` по настоящей `applicable_lessons`."""
    found: list[str] = json.loads(python("-c", CALL, SCRIPTS, stdin=json.dumps([index, paths])))
    return found


def rows(index: str) -> list[tuple[list[str], list[str]]]:
    """(токены колонки путей, id уроков) строк указателя — своим разбором, без кода гейта."""
    lines = [s.strip().strip("|") for s in index.splitlines() if s.lstrip().startswith("|")]
    cells = [c for c in (s.split("|") for s in lines) if len(c) >= 4]
    found = [(re.findall(r"`([^`]+)`", c[2]), re.findall(r"\bL\d+\b", c[3])) for c in cells]
    return [(tokens, ids) for tokens, ids in found if tokens]


def own_rows(index: str, path: str) -> list[str]:
    """Уроки строк, чей токен совпадает с путём: без «/» — целиком, с «/» — префиксом."""
    found = []
    for tokens, ids in rows(index):
        if any(path.startswith(t) if "/" in t else path == t for t in tokens):
            found += ids
    return list(dict.fromkeys(found))


def git(repo: Path, *args: str) -> None:
    command = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    command += ["-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args]
    subprocess.run(command, env=GIT_ENV, capture_output=True, timeout=30, check=True)


def gate(repo: Path, paths: list[str], status: str, plan: str = "") -> tuple[list[str], str]:
    """(Уроки предупреждения §2.2a, вывод) настоящего гейта в репозитории `repo`: скрипты Delivery и
    указатель дерева, поставка и `paths`; второй коммит — строка в каждом из них, и только."""
    for part in [*SCRIPTS.glob("delivery_*.py"), INDEX]:
        (repo / part.relative_to(envguard.ROOT)).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(part, repo / part.relative_to(envguard.ROOT))
    docs = {"delivery/CONSTITUTION.md": "# CONSTITUTION\n", "delivery/active/STATUS.md": status}
    docs |= {"delivery/active/plan.md": plan} if plan else {}
    for name, text in (dict.fromkeys(paths, "база\n") | docs).items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        if not (repo / name).exists():
            (repo / name).write_text(text, encoding="utf-8")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "база")
    for name in paths:
        with (repo / name).open("a", encoding="utf-8") as tail:
            tail.write("# правка\n")
    git(repo, "commit", "-qam", "правка")
    out = python("scripts/delivery_check.py", "--diff-base", "HEAD~1", cwd=repo)
    warned = WARNED.search(out)
    return (warned.group(1).split(", ") if warned else []), out


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        pytest.param("docker-compose.yml", ["L9001"], id="root-name-alone"),
        pytest.param(".pre-commit-config.yaml", ["L9002"], id="root-name-next-to-prefix"),
        pytest.param("AGENTS.md", ["L9003"], id="root-name-one-of-two"),
        pytest.param(".dependency-cruiser.cjs", ["L9005"], id="root-name-contour-config"),
        pytest.param("backend/src/pkg/mod.py", ["L9004"], id="prefix-alone"),
        pytest.param("scripts/lint/check_x.sh", ["L9002"], id="prefix-next-to-root-name"),
        pytest.param("docker-compose.yml.bak", [], id="similar-with-suffix"),
        pytest.param("frontend/docker-compose.yml", [], id="similar-in-frontend"),
        pytest.param("docs/AGENTS.md", [], id="similar-in-docs"),
    ],
)
def test_changed_path_brings_lessons_of_its_rows(changed: str, expected: list[str]) -> None:
    """`applicable_lessons` на своём указателе: имя корня приносит уроки своей строки, и только их
    (канон такие токены отбрасывал); путь с «/» — префикс, и рядом с именем корня; путь, что
    начинается с имени корня, и то же имя в каталоге уроков этого имени не получают."""
    assert lessons(TABLE, changed) == expected


def test_real_index_prod_compose_brings_its_lesson() -> None:
    """Настоящий указатель: строка урока L188 называет `docker-compose.prod.yml` из корня без «/»,
    и правка этого файла стека выката приносит урок."""
    assert "L188" in lessons(INDEX.read_text(encoding="utf-8"), "docker-compose.prod.yml")


def test_gate_names_lessons_of_every_path_but_delivery(tmp_path: Path) -> None:
    """Сквозной путь от настоящего диффа: правка на каждое имя корня указателя, `FILTERED_PATHS` и
    `delivery/` — его трогает каждая поставка. Предупреждение §2.2a называет уроки строк каждого
    пути, кроме уроков одного `delivery/`; меры §3.4 прежние: снятые фильтром и код — весь дифф."""
    index = INDEX.read_text(encoding="utf-8")
    names = sorted({t for tokens, _ in rows(index) for t in tokens if "/" not in t})
    assert set(names) >= KNOWN_ROOT_NAMES
    paths = [*names, *FILTERED_PATHS, DELIVERY_PATH]
    named, out = gate(tmp_path / "repo", paths, STATUS)
    expected = {path: own_rows(index, path) for path in [*names, *FILTERED_PATHS]}
    assert all(expected.values()), expected
    missing = {path: [i for i in ids if i not in named] for path, ids in expected.items()}
    assert missing == {path: [] for path in expected}
    only_delivery = set(own_rows(index, DELIVERY_PATH)).difference(*expected.values())
    assert only_delivery
    assert sorted(only_delivery & set(named)) == []
    measures = MEASURES.search(out)
    assert measures, out
    files, excluded = map(int, measures.groups())
    assert files + excluded == len(paths), out
    assert excluded >= len(CONTOUR_ROOT_NAMES) + len(FILTERED_PATHS) + 1, out


@pytest.mark.parametrize("where", ["status", "plan"])
def test_lesson_number_in_comment_is_not_cited(tmp_path: Path, where: str) -> None:
    """Номер урока в HTML-комментарии STATUS или плана — не упоминание: гейт его называет."""
    lesson = own_rows(INDEX.read_text(encoding="utf-8"), "docker-compose.yml")[0]
    note = {where: f"<!-- {lesson} -->\n"}
    status, plan = STATUS + note.get("status", ""), note.get("plan", "")
    named, out = gate(tmp_path / "repo", ["docker-compose.yml"], status, plan)
    assert lesson in named, out
