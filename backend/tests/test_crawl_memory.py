"""Пик памяти обхода (Ч4.5; A1728) — проба отдельным запуском: обход в своём процессе копии worker
на наибольшем лимите аудита; число — строкой PR. Долгий тест — пометка `slow`: хук `slow_probe`
отбирает её прочь, проба идёт только по `-m slow`. Пробу строит стенд `crawl_seed`: до
зависимостей он падает с причиной «зависимость не в main»."""

from __future__ import annotations

import os
import subprocess
import sys

import crawl_seed as seed
import dbtools
import pytest
import test_ci_marks


@pytest.mark.slow
@pytest.mark.usefixtures("committed", "redis_url")
async def test_a1728_crawl_peak_stays_under_the_worker_copy_limit() -> None:
    """A1728: обход в отдельном процессе копии worker на наибольшем лимите аудита (верхний
    предел страниц ТЗ) — очередь со снимком, запись чтения карт у её границ, страница у потолка
    ответа и пачка: выдан весь лимит, пик памяти процесса — не выше трёх четвертей лимита памяти
    копии worker из боевого наложения (Р10, как К13 Ч4.1б). Выше — к ведущей с числами, порог
    молча не опускается."""
    peak = await seed.crawl_peak()
    assert peak.issued == peak.page_limit
    assert peak.peak_bytes > 0
    assert peak.peak_bytes * 4 <= peak.limit_bytes * 3, (peak.peak_bytes, peak.limit_bytes)


def collected(*args: str) -> str:
    """Сбор этого файла свежим pytest без conftest, хук отбора — плагином, как его берёт conftest;
    `-q` — из настроек pytest проекта: сбор печатает узлы и итог. Подпроцесс — без
    `MUTANT_UNDER_TEST`: под mutmut он судил бы чужую порчу."""
    env = {name: value for name, value in os.environ.items() if name != "MUTANT_UNDER_TEST"}
    env["PYTHONPATH"] = os.pathsep.join(path for path in sys.path if path)
    command = [sys.executable, "-m", "pytest", "--collect-only", "--noconftest"]
    command += ["-p", "no:cacheprovider", "-p", "slow_probe", *args, "tests/test_crawl_memory.py"]
    done = subprocess.run(
        command,
        check=False,
        cwd=dbtools.BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return done.stdout


def test_slow_probe_runs_only_when_asked() -> None:
    """Без номера (К18): проба памяти — отдельным запуском. Обычный сбор её не берёт — она в
    отобранных прочь, и с `-m` джобы `tests` и mutmut — тоже; `-m slow` берёт только её."""
    for plain in (collected(), collected("-m", test_ci_marks.TESTS_MARKEXPR)):
        assert "test_a1728" not in plain
        assert "1 deselected" in plain
    asked = collected("-m", "slow")
    assert "test_a1728" in asked
    assert "test_slow_probe_runs_only_when_asked" not in asked
