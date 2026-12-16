"""Общие фикстуры не зовут код сервиса из каждого теста.

mutmut судит порчу функции всеми тестами, что её позвали. Функцию, которую зовёт фикстура каждого
теста, судит весь набор: одна выжившая порча — это 12–18 минут доли, и доля кончается по бюджету.
Так было с настройками (`params_sample.start`) и с движком базы (`conftest.engine`)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import conftest
import dbtools
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncEngine

PROBE = dbtools.BACKEND / "tests" / "env_probe" / "probe_hot.py"
COMMAND = [sys.executable, "-m", "pytest", "-s", "-p", "no:cacheprovider", str(PROBE)]
#: Что фикстурам звать можно: функция, как в выводе пробы, и причина. Пусто — и пусть так и будет.
ALLOWED: dict[str, str] = {}


def test_common_fixtures_do_not_call_the_service() -> None:
    """Без номера: после первого теста с базой пустой тест, тест с сессией и тест с настоящими
    фиксациями не зовут ни одной функции сервиса. Новая горячая фикстура — красное с именем
    функции."""
    run = subprocess.run(
        COMMAND,
        cwd=dbtools.BACKEND,
        env={name: value for name, value in os.environ.items() if name != "MUTANT_UNDER_TEST"},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    out = run.stdout + run.stderr
    assert run.returncode == 0, out[-1500:]
    found = re.search(r"HOT-PROBE (\[.*\])", run.stdout)
    assert found, out[-1500:]
    assert [name for name in json.loads(found.group(1)) if name not in ALLOWED] == []


async def test_a_listener_of_one_test_does_not_reach_the_next(engine: AsyncEngine) -> None:
    """Без номера: движок базы у тестов общий, а обработчик события, который тест повесил и не снял,
    соседняя копия не зовёт."""
    neighbour, sent = conftest._engine_of(dbtools.own_url()).execution_options(), []
    event.listen(engine.sync_engine, "before_cursor_execute", lambda *a: sent.append(a[2]))
    async with neighbour.connect() as conn:
        await conn.execute(select(1))
    assert sent == []
    async with engine.connect() as conn:
        await conn.execute(select(1))
    assert len(sent) == 1
