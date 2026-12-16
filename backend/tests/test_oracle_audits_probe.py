"""Проба аудитов оракула `scripts/oracle_audits_probe.py` без Docker и без web (Ч3.9б): засев в
своей базе и запросы к живому серверу api подпроцессом — на его месте в стеке стоит web. Что web
пропускает ответ как есть, судит сам шаг на стеке."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

import dbtools
import params_sample
import passtools
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_api_audits_live import served

from ai_geo_audit.audits.ready import ready
from ai_geo_audit.config import startup_checks

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
probe = importlib.import_module("oracle_audits_probe")
step = importlib.import_module("stack_oracle_audits")


async def test_probe_answers_what_the_step_waits_for(
    committed: AsyncEngine,
    signing: None,  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Засев и запросы пробы у настоящего api дают ровно то, что ждёт шаг; N — умолчание этого
    сервера, а не стека. Пропуска в ответе пробы нет. Воркер за аудитом не придёт: ему не пора."""
    sample = params_sample.ONE
    needed = startup_checks.required("api")
    keys = {name: value for name, value in sample.env().items() if name in needed}
    given: list[str] = []
    issue = probe.issue_pass
    monkeypatch.setattr(probe, "issue_pass", lambda user: given.append(issue(user)) or given[0])
    async with served(keys | {"JWT_SECRET": passtools.S}, tmp_path) as base:
        monkeypatch.setattr(probe, "WEB", base)
        found = await probe.probe(dbtools.own_url())
    monkeypatch.setitem(step.AUDIT_PARAMS, "AUDIT_PARALLEL_DEFAULT", str(sample.parallel_default))
    wanted = step.wanted(found["audit"], step.at_once(found))
    assert found == {"audit": found["audit"]} | wanted
    async with AsyncSession(committed) as session:
        assert not (await session.execute(select(exists().where(ready())))).scalar_one()
    assert len(given) == 1 and given[0] not in str(found)


@pytest.mark.parametrize(
    ("shown", "expected"), [(None, None), (1, 1), (2, 2), (0, 2), (3, 2), ("1", 2)]
)
def test_the_step_accepts_only_a_possible_limit(
    monkeypatch: pytest.MonkeyPatch, shown: object, expected: object
) -> None:
    """Предел очереди при N = 2: `null`, 1 и 2 шаг принимает, иное сверяет с N и краснеет; ответа
    нет — сверять не с чем, тоже N."""
    monkeypatch.setitem(step.AUDIT_PARAMS, "AUDIT_PARALLEL_DEFAULT", "2")
    assert step.at_once({"list": [200, 1, [[1, 1]], shown, ["no-store"]]}) == expected
    assert step.at_once({}) == 2


def test_probe_imports_nothing_from_scripts() -> None:
    """Файл идёт на вход `python -` в контейнере: импортов из `scripts/` в нём нет (L87)."""
    tree = ast.parse((dbtools.ROOT / step.PROBE).read_text("utf-8"))
    names = {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    names |= {a.name for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
    own = {path.stem for path in (dbtools.ROOT / "scripts").glob("*.py")}
    assert {name.split(".")[0] for name in names} & own == set()
