"""Разовые наблюдения памятки выката (A213; A195, вторая строка) без Docker: блоки памятки с
меткой `id=` разбираются в команду и ожидаемый вывод, суд — код, ожидаемые строки подряд, ни
`Traceback`, ни подменённого значения. `psql` в команде наблюдения — отказ разбора. Модули
`scripts/` лежат вне пакета."""

from __future__ import annotations

import importlib
import sys
from typing import Any

import dbtools
import pytest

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
)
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
    assert short == ["postgresql+asyncpg://audit_migrate:short-pw-11@db:5432/audit", "short-pw-11"]
    stub = memo.injected(found("observe-migrate-stub").command)
    assert stub == ["postgresql+asyncpg://audit_migrate:CHANGE_ME@db:5432/audit", "CHANGE_ME"]
    assert memo.injected(found("observe-database").command) == []


def test_a213_script_runs_command_after_compose_preamble() -> None:
    """Сценарий наблюдения — вступление памятки с `dc` и команда наблюдения, без `set -e`: отказ
    — ожидаемый код, а не обрыв сценария."""
    obs = found("observe-alembic-check")
    text = memo.script(real(), obs.command)
    assert text.startswith("set -u\ncd /srv/ai-geo-audit\ndc() {")
    assert text.endswith("dc run --rm -T --no-deps migrate alembic check\n")
    assert "set -e" not in text
