"""Проба аудитов оракула `scripts/oracle_audits_probe.py` без Docker и без web (Ч3.9б, Ч3.9в1):
засев в своей базе и запросы к живому серверу api подпроцессом — на его месте в стеке стоит web.
Воркера здесь нет: за него аудит из очереди выводит тест. Что web пропускает ответ как есть и
что воркер берёт аудит по звонку, судит сам шаг на стеке."""

from __future__ import annotations

import ast
import asyncio
import importlib
import sys
from pathlib import Path
from typing import Any

import dbtools
import params_sample
import passtools
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_audits_live import api_keys, served
from test_audits_create import count, execute

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
probe = importlib.import_module("oracle_audits_probe")
step = importlib.import_module("stack_oracle_audits")


async def answered(
    monkeypatch: pytest.MonkeyPatch, folder: Path, *, worker: bool
) -> dict[str, object]:
    """Ответ пробы у живого сервера api; `worker` — тест выводит созданный аудит из очереди, как
    воркер без этапов. Пароля и пропуска в ответе нет."""
    sample = params_sample.ONE
    secrets: list[str] = []
    real = probe.call

    def heard(path: str, headers: Any = None, body: Any = None) -> Any:
        code, cache, found = real(path, headers, body)
        if path == probe.LOGIN:
            secrets.extend([body["password"], found["pass"]["token"]])
        return code, cache, found

    async def take() -> None:
        while not await count():  # noqa: ASYNC110 -- опрос базы
            await asyncio.sleep(0.05)
        await execute("UPDATE audits SET status = 'failed'")

    monkeypatch.setattr(probe, "call", heard)
    monkeypatch.setattr(probe, "POLL_SECONDS", 0.05)
    monkeypatch.setitem(step.AUDIT_PARAMS, "AUDIT_PARALLEL_DEFAULT", str(sample.parallel_default))
    async with (
        asyncio.timeout(50),
        served(api_keys(sample) | {"JWT_SECRET": passtools.S}, folder) as base,
        asyncio.TaskGroup() as group,
    ):
        monkeypatch.setattr(probe, "WEB", base)
        if worker:
            group.create_task(take())
        found: dict[str, object] = await probe.probe(dbtools.own_url())
    assert len(secrets) == 2 and not any(secret in str(found) for secret in secrets)
    return found


async def test_probe_answers_what_the_step_waits_for(
    committed: AsyncEngine,
    signing: None,  # noqa: F811 -- фикстура
    redis_url: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A971, A972: вход, создание дважды одним ключом и чтения у настоящего api дают ровно то, что
    ждёт шаг; N — умолчание этого сервера, а не стека; предел очереди — N или `null`: живых копий
    воркера сторож не видит."""
    found = await answered(monkeypatch, tmp_path, worker=True)
    assert found == {"audit": found["audit"]} | step.wanted(found["audit"], step.at_once(found))
    assert (found["audit"], await count()) == (1, 1)


async def test_probe_says_when_nobody_took_the_audit(
    committed: AsyncEngine,
    signing: None,  # noqa: F811 -- фикстура
    redis_url: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Аудит остался «в очереди» до срока — в ответе только `taken` не то, что ждёт шаг."""
    monkeypatch.setattr(probe, "TAKEN_SECONDS", 0.2)
    found = await answered(monkeypatch, tmp_path, worker=False)
    assert found == {"audit": 1} | step.wanted(1, step.at_once(found)) | {"taken": False}


@pytest.mark.parametrize(
    ("shown", "expected"), [(None, None), (1, 1), (2, 2), (0, 2), (3, 2), ("1", 2)]
)
def test_the_step_accepts_only_a_possible_limit(
    monkeypatch: pytest.MonkeyPatch, shown: object, expected: object
) -> None:
    """Предел очереди при N = 2: `null`, 1 и 2 шаг принимает, иное сверяет с N и краснеет; ответа
    нет — сверять не с чем, тоже N."""
    monkeypatch.setitem(step.AUDIT_PARAMS, "AUDIT_PARALLEL_DEFAULT", "2")
    assert step.at_once({"limit": shown}) == expected
    assert step.at_once({}) == 2


def test_probe_imports_nothing_from_scripts() -> None:
    """Файл идёт на вход `python -` в контейнере: импортов из `scripts/` в нём нет (L87)."""
    tree = ast.parse((dbtools.ROOT / step.PROBE).read_text("utf-8"))
    names = {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    names |= {a.name for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
    own = {path.stem for path in (dbtools.ROOT / "scripts").glob("*.py")}
    assert {name.split(".")[0] for name in names} & own == set()
