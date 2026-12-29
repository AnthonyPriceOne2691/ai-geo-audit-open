"""№2725. Выгрузка Статистики на синтетических данных штатной тестовой базы."""

from __future__ import annotations

import asyncio
import json
import logging
import runpy
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import dbtools
import pytest
from checks_sample import registry
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import execute
from test_audits_listing import row, step
from test_audits_models import insert_committed
from test_audits_timeline import path
from test_checks_record import audit_a
from test_checks_rows import ready
from test_checks_stage import checks
from test_sets_create import ids_of, raw_set

from ai_geo_audit import monthly
from ai_geo_audit.checks.stage import Ending
from ai_geo_audit.reference.models import ReferenceRevision
from ai_geo_audit.storage import build_engine

START = datetime(2026, 12, 31, 21, tzinfo=UTC)
END = datetime(2027, 1, 31, 21, tzinfo=UTC)
NOW = datetime(2027, 2, 15, tzinfo=UTC)
TICK = timedelta(microseconds=1)
NAME = "Статистика образца"
Row = tuple[str, dict[str, Any]]


async def sample(engine: AsyncEngine) -> tuple[int, int]:
    """Два правила страниц Ф5 и метрика, у которой нет шага check."""
    await ready(engine)
    await raw_set(NAME, (1, "active", 0, ["92", "98", "visibility_score:metric"]))
    version = (await ids_of(NAME))[1][0]
    async with AsyncSession(engine) as session:
        revision = (await session.execute(select(ReferenceRevision.id))).scalar_one()
    return version, revision


def results(number: int, code: str, statuses: tuple[str, ...]) -> list[Row]:
    """Отдельные номера итогов, пути совпадают между проверками и аудитами."""
    result_id = number * 100 + int(code)
    result = {
        "id": result_id,
        "audit_id": number,
        "code": code,
        "status": "ok",
        "basis": "share",
        "pages_ok": statuses.count("ok"),
        "pages_attention": statuses.count("attention"),
        "pages_error": statuses.count("error"),
        "pages_no_data": statuses.count("no_data"),
    }
    rows: list[Row] = [("check_results", result)]
    for index, status in enumerate(statuses):
        page: dict[str, Any] = {"result_id": result_id, "page": f"/p{index}", "status": status}
        if status != "ok":
            page["basis"] = "empty" if status == "no_data" else "finding"
        rows.append(("check_result_pages", page))
    return rows


def audit_rows(
    number: int,
    setup: tuple[int, int],
    finish: datetime | None,
    *,
    status: str = "done",
    second: str = "done",
) -> list[Row]:
    """Шесть содержательных путей и один с двумя no_data. У второго кода есть повтор."""
    version, revision = setup
    audit = row(
        number,
        status,
        START - timedelta(days=40),
        check_set_version_id=version,
        reference_revision_id=revision,
        domain="monthly.example.org",
    )
    rows = [audit]
    if finish is not None:
        rows.extend(path(number, (status, finish), before="running"))
    first = ("ok", "attention", "error", "ok", "no_data", "no_data", "no_data")
    other = ("ok", "no_data", "no_data", "attention", "error", "ok", "no_data")
    rows.extend(results(number, "92", first))
    rows.append(step(number, "check", "92", 1, "done"))
    if second != "absent":
        rows.append(step(number, "check", "98", 1, "failed"))
        rows.append(step(number, "check", "98", 2, second))
        rows.extend(results(number, "98", other))
    return rows


async def seed_month(engine: AsyncEngine) -> None:
    setup = await sample(engine)
    await insert_committed(
        *audit_rows(1, setup, START),
        *audit_rows(2, setup, END - TICK),
        *audit_rows(3, setup, START - TICK),
        *audit_rows(4, setup, END),
        *audit_rows(5, setup, None),
        *audit_rows(6, setup, START, status="cancelled"),
        *audit_rows(7, setup, START, status="failed"),
        *audit_rows(8, setup, START, second="absent"),
        *audit_rows(9, setup, START, second="running"),
        *audit_rows(10, setup, START, second="failed"),
        journal=False,
    )


def test_calendar_boundaries_and_moscow_current_month() -> None:
    assert monthly.bounds("2027-01", START) == (START, END)
    assert monthly.bounds("2026-12", START) == (datetime(2026, 11, 30, 21, tzinfo=UTC), START)
    with pytest.raises(ValueError, match="Будущий месяц"):
        monthly.bounds("2027-01", START - TICK)


async def test_month_uses_only_complete_done_audits_and_distinct_paths(
    committed: AsyncEngine,
) -> None:
    await seed_month(committed)
    assert await monthly.count_pages(committed, START, END) == 12
    assert await monthly.count_pages(committed, *monthly.bounds("2026-12", NOW)) == 6
    assert await monthly.count_pages(committed, *monthly.bounds("2027-02", NOW)) == 6
    assert await monthly.count_pages(committed, *monthly.bounds("2026-11", NOW)) == 0


async def test_last_transition_number_wins_over_latest_timestamp(committed: AsyncEngine) -> None:
    setup = await sample(committed)
    await insert_committed(*audit_rows(1, setup, END), journal=False)
    await insert_committed(*path(1, ("running", START - TICK), ("done", START), before="done"))
    assert await monthly.count_pages(committed, START, END) == 6
    assert await monthly.count_pages(committed, *monthly.bounds("2027-02", NOW)) == 0


async def test_done_step_without_its_result_is_incomplete(committed: AsyncEngine) -> None:
    setup = await sample(committed)
    await insert_committed(
        *audit_rows(1, setup, START, second="absent"),
        step(1, "check", "98", 1, "done"),
        journal=False,
    )
    assert await monthly.count_pages(committed, START, END) == 0


async def test_real_checks_stage_with_different_page_scopes(committed: AsyncEngine) -> None:
    """Встроенный набор Ф5 включает сайт, все страницы, выборку и приоритетные страницы."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()
    assert await checks(committed, number, rules) is Ending.DONE
    await execute("UPDATE audits SET status = 'done' WHERE id = $1", number)
    await insert_committed(*path(number, ("running", START - TICK), ("done", START), before="done"))
    assert await monthly.count_pages(committed, START, END) == 3


async def test_export_is_one_read_only_snapshot(committed: AsyncEngine) -> None:
    await seed_month(committed)
    seen: list[tuple[object, object, str]] = []

    def observe(conn: Any, cursor: Any, statement: str, *_: Any) -> None:
        options = conn.get_execution_options()
        cursor.execute("SHOW transaction_read_only")
        readonly = cursor.fetchone()[0]
        seen.append((options.get("isolation_level"), readonly, statement.split(maxsplit=1)[0]))

    event.listen(committed.sync_engine, "before_cursor_execute", observe)
    try:
        assert await monthly.count_pages(committed, START, END) == 12
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", observe)
    assert seen == [("REPEATABLE READ", "on", "WITH")]


async def test_command_csv_empty_month_and_repeat(
    committed: AsyncEngine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await seed_month(committed)
    url = dbtools.own_url()
    monkeypatch.setattr(monthly, "build_engine", lambda name: build_engine(name, url=url))
    target = tmp_path / "monthly.csv"
    args = ["2027-01", "Аудит", str(target)]
    assert await asyncio.to_thread(monthly.main, args, now=NOW) == 0
    original = target.read_bytes()
    assert original == "Аудит,2027-01,12\n".encode()
    assert await asyncio.to_thread(monthly.main, args, now=NOW) == 0
    assert target.read_bytes() == original
    empty = ["2026-11", 'Аудит, "тест"', str(target)]
    assert await asyncio.to_thread(monthly.main, empty, now=NOW) == 0
    assert target.read_bytes() == '"Аудит, ""тест""",2026-11,0\n'.encode()

    def directory_files() -> list[Path]:
        return list(tmp_path.iterdir())

    assert await asyncio.to_thread(directory_files) == [target]


@pytest.mark.parametrize(
    ("month", "name"),
    [
        ("2027-03", "Аудит"),
        ("2027-1", "Аудит"),
        ("2027-00", "Аудит"),
        ("2026-13", "Аудит"),
        ("0000-01", "Аудит"),
        ("2027-01", "  "),
        ("2027-01", "две\nстроки"),
        ("2027-01", "две\rстроки"),
    ],
)
def test_refusal_precedes_database_and_file(
    month: str, name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(_: str) -> AsyncEngine:
        pytest.fail("При отказе ввода база открыта")

    monkeypatch.setattr(monthly, "build_engine", forbidden)
    target = tmp_path / "monthly.csv"
    args = [month, name, str(target)]
    assert monthly.main(args, now=NOW) == 2
    assert not target.exists()
    target.write_bytes(b"previous")
    assert monthly.main(args, now=NOW) == 2
    assert target.read_bytes() == b"previous"


def test_database_failure_keeps_file_and_hides_detail(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    marker = "маркер внутренней ошибки"
    caplog.set_level(logging.ERROR, logger="ai_geo_audit.monthly")

    def broken(_: str) -> AsyncEngine:
        raise RuntimeError(marker)

    monkeypatch.setattr(monthly, "build_engine", broken)
    target = tmp_path / "monthly.csv"
    target.write_bytes(b"previous")
    assert monthly.main(["2027-01", "Аудит", str(target)], now=NOW) == 3
    assert target.read_bytes() == b"previous"
    assert capsys.readouterr().err == "Сбой выгрузки (RuntimeError)\n"
    [record] = [item for item in caplog.records if item.name == "ai_geo_audit.monthly"]
    assert record.levelno == logging.ERROR
    assert record.getMessage() == "RuntimeError"
    assert record.exc_info is None
    assert record.exc_text is None
    assert marker not in caplog.text


def test_database_failure_configures_project_log_in_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Без обработчиков вызывающего команда сама подключает штатный журнал."""
    marker = "monthly-in-process-marker"

    def broken(_: str) -> AsyncEngine:
        raise RuntimeError(marker)

    target = tmp_path / "monthly.csv"
    target.write_bytes(b"previous")
    root = logging.getLogger()
    project = logging.getLogger("ai_geo_audit")
    loggers = (root, project, monthly.log)
    levels = [(logger, logger.level) for logger in loggers]
    factory = logging.getLogRecordFactory()
    stderr = sys.stderr
    with monkeypatch.context() as patch:
        patch.setattr(monthly, "build_engine", broken)
        for logger in loggers:
            patch.setattr(logger, "handlers", [])
            patch.setattr(logger, "filters", [])
            patch.setattr(logger, "propagate", True)
            patch.setattr(logger, "disabled", False)
        try:
            assert not monthly.log.hasHandlers()
            assert monthly.main(["2027-01", "Аудит", str(target)], now=NOW) == 3
            assert monthly.log.hasHandlers()
            assert sys.stderr is stderr
            output = capsys.readouterr()
        finally:
            for logger, level in levels:
                for handler in logger.handlers[:]:
                    logger.removeHandler(handler)
                    handler.close()
                logger.setLevel(level)
            logging.setLogRecordFactory(factory)
    assert target.read_bytes() == b"previous"
    assert output.err == "Сбой выгрузки (RuntimeError)\n"
    [line] = output.out.splitlines()
    record = json.loads(line)
    assert "ERROR" in record.values()
    assert "RuntimeError" in record.values()
    assert marker not in line
    assert "Traceback" not in line


def test_standalone_database_failure_reaches_project_log(tmp_path: Path) -> None:
    """Самостоятельная команда пишет ошибку без обработчиков журнала pytest."""
    target = tmp_path / "monthly.csv"
    target.write_bytes(b"previous")
    script = """
import logging
import runpy
import sys

sys.path.insert(0, sys.argv.pop(1))
from ai_geo_audit import storage


def broken(name):
    raise RuntimeError("monthly-internal-marker")


storage.build_engine = broken
assert not logging.getLogger("ai_geo_audit.monthly").hasHandlers()
runpy.run_module("ai_geo_audit.monthly", run_name="__main__")
"""
    argv = [sys.executable, "-I", "-c", script, str(dbtools.BACKEND / "src")]
    done = subprocess.run(
        [*argv, "2020-01", "Аудит", str(target)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert done.returncode == 3
    assert target.read_bytes() == b"previous"
    assert done.stderr == "Сбой выгрузки (RuntimeError)\n"
    [line] = done.stdout.splitlines()
    record = json.loads(line)
    assert "ERROR" in record.values()
    assert "RuntimeError" in record.values()
    assert "monthly-internal-marker" not in line
    assert "Traceback" not in line


def test_command_usage_and_module_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    assert monthly.main([]) == 2
    monkeypatch.setattr(sys, "argv", ["monthly", "--help"])
    monkeypatch.delitem(sys.modules, "ai_geo_audit.monthly")
    with pytest.raises(SystemExit) as stopped:
        runpy.run_module("ai_geo_audit.monthly", run_name="__main__")
    assert stopped.value.code == 0
