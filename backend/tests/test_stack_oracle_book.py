"""Шаг оракула «книга у предела размера» без Docker (Ч5.6б, A1012): суд ответа замера, команда
разового контейнера, сервис `book` и сам замер на маленькой книге.

Замер в контейнере с пределом памяти копии гоняет джоба `stack`; здесь cgroup — каталог с файлами.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import dbtools
import pytest
import yaml

from ai_geo_audit.reports import xls
from ai_geo_audit.storage import build_engine

SCRIPTS = dbtools.ROOT / "scripts"
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "oracle_book")]
step = importlib.import_module("stack_oracle_book")
book = importlib.import_module("oracle_book")
compose_mod = importlib.import_module("stack_oracle_compose")
docker_mod = importlib.import_module("stack_oracle_docker")

MIB = 2**20
COPY = Path("/stack/copy")
GOOD = {
    "target": 12 * MIB, "size": 12 * MIB - 9000, "stored": 12 * MIB - 9000, "peak": 131 * MIB,
    "limit": 256 * MIB, "cache": 3 * MIB, "reason": None,
}  # fmt: skip


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({}, ""),
        (
            {"peak": 131 * MIB + 1},
            "пик 128.0 МиБ без кэша файлов 3.0 МиБ выше половины предела копии 256 МиБ:"
            " книга 12.0 МиБ",
        ),
        ({"peak": None}, "memory.peak не прочитан — судить не по чему"),
        ({"limit": None}, "предел памяти контейнера — None, а не 268435456"),
        ({"limit": 512 * MIB}, "предел памяти контейнера — 536870912, а не 268435456"),
        (
            {"size": 11 * MIB, "stored": 11 * MIB},
            "книга 11.0 МиБ — не у предела 12.0 МиБ: судить не по чему",
        ),
        ({"stored": 0}, "в базу дошло 0 байт, а не 12573912"),
        ({"reason": "формула в файле"}, "книга не годна: формула в файле"),
    ],
    ids=["годен", "пик", "нет пика", "нет предела", "другой предел", "мала", "запись", "вердикт"],
)
def test_a1012_book_answer_is_judged(change: dict[str, object], problem: str) -> None:
    """A1012: пик без кэша файлов — не выше половины предела копии; без пика, предела, полной книги,
    записи или вердикта «годен» — красное своими словами, а не пропуск."""
    assert step.book_problems(GOOD | change, 256 * MIB) == ([problem] if problem else [])


class Docker(docker_mod.Docker):
    """Подставной исполнитель: ответ на `config` и на `run`, команды и их окружение — в списке."""

    def __init__(self, answer: str) -> None:
        super().__init__()
        self.answer, self.sent = answer, list[tuple[tuple[str, ...], dict[str, str]]]()

    def __call__(self, *args: str, limit: str = "run", check: bool = True, **kw: Any) -> str:
        self.sent.append((args, kw["env"]))
        if "config" in args:
            return json.dumps({"services": {"worker": {"mem_limit": "256m"}}})
        return self.answer


def _run(monkeypatch: pytest.MonkeyPatch, answer: str) -> SimpleNamespace:
    monkeypatch.setattr(step, "stack_env", lambda run: {"WORKER_DATABASE_URL": "секрет"})
    return SimpleNamespace(docker=Docker(answer), copy=COPY, name="стек")


def test_a1012_fresh_container_has_the_limit_of_a_worker_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1012: контейнер разовый и свежий, предел памяти — из боевого наложения; имя — в уборке
    прогона; адрес базы — окружением, а не в строке команды."""
    run = _run(monkeypatch, f"{json.dumps(GOOD)}\n")
    said = step.step_book(run)
    (config, _), (command, env) = run.docker.sent
    assert [config[at + 1] for at, word in enumerate(config) if word == "-f"] == [
        str(COPY / "docker-compose.yml"), str(COPY / "docker-compose.prod.yml")
    ]  # fmt: skip
    assert [command[at + 1] for at, word in enumerate(command) if word == "-f"] == [
        str(COPY / "docker-compose.yml"), str(COPY / "scripts/oracle_book/compose.yaml")
    ]  # fmt: skip
    assert command[-7:] == ("run", "--rm", "-T", "--no-deps", "--name", "стек-book", "book")
    assert env["BOOK_MEM_LIMIT"] == str(256 * MIB)
    assert run.docker.containers == ["стек-book"]
    assert "секрет" not in " ".join(command)
    assert said == "книга 12.0 МиБ: пик 128.0 МиБ без кэша файлов 3.0 МиБ, допустимо 128 МиБ"


@pytest.mark.parametrize("raw", ["256m", "256MB", "262144k", "268435456", 256 * MIB, "268435456b"])
def test_a1012_limit_is_read_in_every_form_of_compose(raw: object) -> None:
    """Без подстановки `compose config` отдаёт предел, как в файле; с подстановкой — байты."""
    assert step.limit_bytes(raw) == 256 * MIB


def test_a1012_red_book_step_names_the_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    run = _run(monkeypatch, json.dumps(GOOD | {"peak": 133 * MIB}))
    with pytest.raises(compose_mod.StepError, match=r"^пик 130\.0 МиБ без кэша файлов 3\.0 МиБ "):
        step.step_book(run)


def test_a1012_silent_container_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Контейнер кончился молча — красное словами, а не ошибка разбора."""
    with pytest.raises(compose_mod.StepError, match="замер книги не ответил"):
        step.step_book(_run(monkeypatch, "\n"))


def test_a1012_book_service_is_the_worker_with_a_memory_limit() -> None:
    """A1012: сервис `book` — worker с пределом памяти и без подкачки; каталог — только чтение."""
    path = SCRIPTS / "oracle_book" / "compose.yaml"
    service = yaml.safe_load(path.read_text(encoding="utf-8"))["services"]
    assert list(service) == ["book"]
    found = service["book"]
    assert found["extends"] == {"file": "docker-compose.yml", "service": "worker"}
    assert found["mem_limit"] == found["memswap_limit"] == "${BOOK_MEM_LIMIT:?предел копии worker}"
    assert found["volumes"] == ["./scripts/oracle_book:/oracle_book:ro"]
    assert found["command"] == ["python", "/oracle_book/oracle_book.py"]


def _cgroup(root: Path, **files: str) -> Path:
    for name, text in files.items():
        (root / name.replace("_", ".", 1)).write_text(text, encoding="ascii")
    return root


def test_a1012_book_is_built_near_the_target_and_is_good() -> None:
    """A1012: книга у заданного размера — не больше него и не меньше 95 % его, проверки — годен."""
    body, reason = book.built(MIB)
    assert (reason, 0.95 * MIB <= len(body) <= MIB) == (None, True)


def test_a1012_a_book_with_an_entry_gives_the_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    """A1012: книга с записью стоп-листа — причина проверки собранного, её и назовёт шаг."""
    monkeypatch.setattr(book, "STOPLIST", "example\n")
    _, reason = book.built(MIB)
    assert (reason or "").startswith("в файле запись стоп-листа — лист книги «Сводка»")


def test_a1012_cgroup_files_unread_are_none(tmp_path: Path) -> None:
    """Нет файла cgroup или в нём слово `max` — `None`: суд назовёт это красным."""
    root = _cgroup(tmp_path, memory_max="max\n", memory_stat="anon 5\nfile 7\n")
    assert book.memory(root) == {"peak": None, "limit": None, "cache": 7}
    _cgroup(tmp_path, memory_max="268435456\n", memory_peak="1048576\n")
    assert book.memory(root) == {"peak": MIB, "limit": 256 * MIB, "cache": 7}


def test_a1012_measure_stores_the_body_and_answers_in_one_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A1012: тело уходит в базу одним значением; ответ — одна строка JSON, её судит оракул."""
    root = _cgroup(
        tmp_path, memory_max="268435456\n", memory_peak="1048576\n", memory_stat="file 0\n"
    )
    own = build_engine("test", url=dbtools.own_url())
    monkeypatch.setattr(book, "build_engine", lambda name: own)
    book.main([str(MIB)], root)
    found = json.loads(capsys.readouterr().out)
    assert found["size"] == found["stored"]
    assert step.book_problems(found, 256 * MIB) == []


def test_a1012_the_target_is_the_size_limit_of_the_book(monkeypatch: pytest.MonkeyPatch) -> None:
    """A1012: без аргумента — предел размера книги из писателя, второго числа в замере нет."""
    asked: list[int] = []
    monkeypatch.setattr(book, "answer", lambda target, cgroup: asked.append(target) or {})
    book.main([])
    assert asked == [xls.SIZE_LIMIT]
