"""Команда пересборки (A1023): `python -m ai_geo_audit.reports rebuild <номер>` над «готов».

Тесты команды синхронные: у `main` свой `asyncio.run` и свой движок; аудит готовит и строки читает
свой цикл теста. Две команды разом — двумя сборками одного цикла, что встречаются перед записью.
Вывод, отказы и коды — литералами спеки."""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
from collections.abc import Awaitable, Callable, Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import dbtools
import params_sample
import pytest
from filetools import (
    DAY,
    Work,
    at_file_stage,
    file_steps,
    files,
    finished,
    outbox,
    use_service,
    use_stoplist,
)
from hang_guard import no_hang, watch_of
from openpyxl import load_workbook
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_alerts_commands import process_env, run
from test_audits_create import execute
from test_audits_domain import CANON
from test_checks_record import JOB_A
from test_reports_stage import CLEAN, FOUND, PLANT, PLANTED, alert, raising

from ai_geo_audit.reports import __main__ as command
from ai_geo_audit.reports import assemble, rebuild
from ai_geo_audit.reports.stage import run_file
from ai_geo_audit.reports.state import FileState, State, file_state, read_xls
from ai_geo_audit.storage.engine import build_engine

NOT_SET = "стоп-лист не задан"
Call = Callable[..., tuple[int, str, str]]


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: порча, с которой пересборка не кончается, падает своей
    причиной."""
    with no_hang(watch_of(request.function)):
        yield


@pytest.fixture
def stoplist(
    committed: AsyncEngine, redis_url: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Path:
    """Настройки процесса команды; путь к годному стоп-листу."""
    return use_service(monkeypatch, redis_url, tmp_path)


@pytest.fixture
def cli(
    stoplist: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Call:
    """Команда в процессе теста: журналы, крючки и проверка старта — заглушками; итог — код, вывод
    и поток ошибок."""
    monkeypatch.setattr(command, "setup_logging", lambda: None)
    monkeypatch.setattr(command, "guard_process", lambda: None)
    monkeypatch.setattr(command, "check_startup", lambda process: None)

    def call(*argv: str) -> tuple[int, str, str]:
        return command.main(list(argv)), *capsys.readouterr()

    return call


def own[Found](act: Callable[[AsyncEngine], Awaitable[Found]]) -> Found:
    """Действие в своём цикле и своём движке — как у другого процесса."""

    async def acted() -> Found:
        engine = build_engine("prepare", url=dbtools.own_url())
        try:
            return await act(engine)
        finally:
            await engine.dispose()

    return asyncio.run(acted())


def name_of(number: int, version: int) -> str:
    """Ожидаемое имя пересобранной книги с номером аудита и версией файла."""
    return f"{CANON}_{DAY}_a{number}_v{version}.xlsx"


def versions() -> list[tuple[int, str, str | None]]:
    """Версии файла: номер, состояние, причина."""
    return [(row["version"], row["state"], row["reason"]) for row in asyncio.run(files())]


def in_book(body: bytes) -> object:
    """Версия файла на «Сводке» книги."""
    rows = load_workbook(io.BytesIO(body))["Сводка"].iter_rows(values_only=True)
    return next(row[1] for row in rows if row[0] == "Версия файла")


async def staged(engine: AsyncEngine) -> int:
    """Аудит после этапа «файл» в «готов»."""
    number = await at_file_stage(engine)
    await run_file(Work(engine, number, JOB_A), stopping=lambda: False)
    await execute("UPDATE audits SET status = 'done' WHERE id = $1", number)
    return number


def test_a1023_after_the_cause_is_gone_the_command_releases_version_2(
    cli: Call, stoplist: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1023: v1 `withheld` по A1022 → список задан → команда: v2 `ready`, код 0, вывод — версия,
    «готов», имя и размер; версия 1 цела, книга несёт версию 2; запись тревоги одна — у v1."""
    use_stoplist(monkeypatch, "")
    number = own(staged)
    use_stoplist(monkeypatch, stoplist)
    code, out, err = cli("rebuild", str(number))
    assert versions() == [(1, "withheld", NOT_SET), (2, "ready", None)]
    last = asyncio.run(files())[-1]
    assert (code, err) == (0, "")
    assert out == f"версия 2: готов — {name_of(number, 2)}, {last['size']} байт\n"
    assert (last["name"], in_book(last["body"])) == (name_of(number, 2), 2)
    assert outbox() == [alert(number, f"{NOT_SET}: путь не задан")]


def test_a1023_an_audit_finished_without_versions_gets_version_1(cli: Call) -> None:
    """A1023: у «готов» без версий — законченного до поставки — команда выпускает версию 1; шага
    «файл» команда не заводит."""
    number = own(finished)
    code, out, _ = cli("rebuild", str(number))
    assert (code, versions()) == (0, [(1, "ready", None)])
    assert out.startswith(f"версия 1: готов — {name_of(number, 1)}, ")
    assert asyncio.run(file_steps()) == []


@pytest.mark.usefixtures("stoplist")
async def test_latest_withheld_hides_previous_ready(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """После удержания второй версии первая книга остаётся в истории, а текущая версия
    имеет состояние `withheld` и не возвращает тело книги."""
    number = await finished(committed)
    ready = await rebuild.rebuild(committed, number)
    assert (ready.version, ready.name, ready.reason) == (1, name_of(number, 1), None)
    [original] = await files()
    body = original["body"]
    assert isinstance(body, bytes) and body
    assert ready.body == body
    key = {"audit_id": number, "kind": "xls", "language": "ru"}
    assert original == {
        **key,
        "version": 1,
        "state": "ready",
        "name": name_of(number, 1),
        "body": body,
        "size": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "reason": None,
    }
    with io.BytesIO(body) as stream, closing(load_workbook(stream)) as book:
        summary = dict(book["Сводка"].iter_rows(max_col=2, values_only=True))
        assert (summary["Номер аудита"], summary["Версия файла"]) == (number, 1)
    async with AsyncSession(committed) as session:
        first = await file_state(session, number)
        assert await read_xls(session, number) == (name_of(number, 1), body)
    assert first == FileState(State.READY, None, 1, name_of(number, 1))

    with monkeypatch.context() as settings:
        use_stoplist(settings, "")
        withheld = await rebuild.rebuild(committed, number)
    assert (withheld.version, withheld.name, withheld.reason) == (2, name_of(number, 2), NOT_SET)
    assert withheld.body is None
    async with AsyncSession(committed) as session:
        current = await file_state(session, number)
        assert await read_xls(session, number) is None
    assert current == FileState(State.WITHHELD, NOT_SET, 2, name_of(number, 2))

    previous, latest = await files()
    assert previous == original
    assert latest == {
        **key,
        "version": 2,
        "state": "withheld",
        "name": name_of(number, 2),
        "body": None,
        "size": None,
        "sha256": None,
        "reason": NOT_SET,
    }
    assert (await file_steps(), outbox()) == ([], [])


def test_without_closed_check_steps_the_day_of_the_name_is_the_day_of_the_build(cli: Call) -> None:
    """Сверх примеров: закрытых шагов проверок у аудита нет — в имени день сборки по UTC."""
    number = own(lambda engine: finished(engine, closed=False))
    before = datetime.now(UTC).date()
    assert cli("rebuild", str(number))[0] == 0
    [row] = asyncio.run(files())
    days = {before, datetime.now(UTC).date()}
    assert row["name"] in {f"{CANON}_{day}_a{number}_v1.xlsx" for day in days}


def test_a1023_a_withheld_version_is_code_1_without_an_alert(cli: Call) -> None:
    """A1023: причина осталась — версия 2 `withheld`, вывод с причиной, код 1, тревоги нет."""
    number = own(finished)
    asyncio.run(execute(PLANT, PLANTED))
    said = f"версия {{}}: не выпущен — {FOUND}\n"
    assert cli("rebuild", str(number)) == (1, said.format(1), "")
    assert cli("rebuild", str(number)) == (1, said.format(2), "")
    asyncio.run(execute(CLEAN))
    assert cli("rebuild", str(number))[0] == 0
    assert versions() == [(1, "withheld", FOUND), (2, "withheld", FOUND), (3, "ready", None)]
    assert outbox() == []


@pytest.mark.parametrize(
    ("status", "words"),
    [("running", "в работе"), ("paused", "на паузе"), ("failed", "остановлен сбоем")],
)
def test_a1023_an_unfinished_audit_is_refused_in_words(cli: Call, status: str, words: str) -> None:
    """A1023: аудит «в работе» — отказ словами, код 2, строк нет; сверх примера — так же «на паузе»
    и «остановлен сбоем»."""
    number = own(at_file_stage)
    asyncio.run(execute("UPDATE audits SET status = $2 WHERE id = $1", number, status))
    said = f"аудит № {number}: {words} — файл пересобирается только у «готов»\n"
    assert cli("rebuild", str(number)) == (2, "", said)
    assert versions() == []


def test_a_missing_audit_is_refused_in_words(cli: Call) -> None:
    """Сверх примеров: аудита с номером нет — отказ словами, код 2."""
    assert cli("rebuild", "41") == (2, "", "аудита № 41 нет\n")


async def test_a1023_two_commands_at_once_give_two_versions_in_a_row(
    committed: AsyncEngine, stoplist: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1023: две команды разом, обе собрали версию 2 до записи любой — v2 и v3 подряд, без отказа
    и пропуска; в каждой книге — её версия."""
    number = await staged(committed)
    real, met = rebuild.assemble, asyncio.Barrier(2)
    ordered: list[int] = []

    async def together(engine: AsyncEngine, order: assemble.Order, halt: assemble.Halt) -> Any:
        file = await real(engine, order, halt)
        ordered.append(order.version)
        if len(ordered) <= 2:
            await met.wait()
        return file

    monkeypatch.setattr(rebuild, "assemble", together)
    async with asyncio.timeout(30):
        found = await asyncio.gather(*(rebuild.rebuild(committed, number) for _ in range(2)))
    assert (ordered, sorted(file.version for file in found)) == ([2, 2, 3], [2, 3])
    rows = await files()
    assert [(row["version"], row["state"]) for row in rows] == [
        (1, "ready"),
        (2, "ready"),
        (3, "ready"),
    ]
    assert [in_book(row["body"]) for row in rows] == [1, 2, 3]
    assert [row["name"] for row in rows] == [name_of(number, version) for version in (1, 2, 3)]


async def test_an_audit_taken_back_before_the_write_is_refused(
    committed: AsyncEngine, stoplist: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх примеров: пока книга собиралась, аудит ушёл из «готов» — отказ под замком строки,
    записи нет."""
    number = await finished(committed)
    real = rebuild.assemble

    async def then_failed(*args: Any) -> Any:
        file = await real(*args)
        await execute("UPDATE audits SET status = 'failed' WHERE id = $1", number)
        return file

    monkeypatch.setattr(rebuild, "assemble", then_failed)
    with pytest.raises(rebuild.RebuildRefusedError, match="остановлен сбоем"):
        await rebuild.rebuild(committed, number)
    assert await files() == []


def test_a1023_a_check_without_a_result_is_the_reason_of_the_version(cli: Call) -> None:
    """A1023: у «готов» нет итога одной проверки — «не выпущен» с этой причиной, код 1."""
    number = own(lambda engine: finished(engine, skip=("23",)))
    said = "проверок без итога — 1 из 13"
    assert cli("rebuild", str(number)) == (1, f"версия 1: не выпущен — {said}\n", "")
    assert versions() == [(1, "withheld", said)]


def test_the_markup_line_number_goes_to_the_log_and_not_to_the_reason(
    cli: Call, stoplist: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Сверх примеров: неизвестная разметка — в строке версии и в выводе короткая причина, номер
    строки — в журнале команды."""
    number = own(finished)
    stoplist.write_text("zz[секрет]\n", encoding="utf-8")
    with caplog.at_level(logging.ERROR):
        assert cli("rebuild", str(number)) == (1, f"версия 1: не выпущен — {NOT_SET}\n", "")
    assert "версия 1 — стоп-лист не задан: строка 1 — неизвестная разметка" in caplog.text
    assert "секрет" not in caplog.text


def test_a_failure_of_the_command_is_its_class_and_code_3(
    cli: Call, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх примеров: база не ответила — код 3 и класс сбоя без текста исключения, строк нет."""
    number = own(finished)
    error = OperationalError("SELECT", {}, Exception("адрес-и-пароль"))
    monkeypatch.setattr(rebuild, "assemble", raising(error))
    said = "сбой OperationalError — версия не записана, повторите команду\n"
    assert cli("rebuild", str(number)) == (3, "", said)
    assert versions() == []


@pytest.mark.parametrize("argv", [(), ("rebuild",), ("rebuild", "пять"), ("build", "5")])
def test_a_wrong_call_is_code_2_before_the_base(
    cli: Call, monkeypatch: pytest.MonkeyPatch, argv: tuple[str, ...]
) -> None:
    """Сверх примеров: негодный вызов — код 2 до базы."""
    monkeypatch.setattr(command, "build_engine", raising(AssertionError("база до разбора")))
    code, out, err = cli(*argv)
    assert (code, out) == (2, "")
    assert "usage: python -m ai_geo_audit.reports" in err


def test_the_command_runs_as_a_module(
    stoplist: Path, redis_url: str, audit_params: params_sample.Sample
) -> None:
    """Сверх примеров: `python -m` подпроцессом — версия 1 и код 0 настоящими журналами, крючками и
    проверкой старта; без базы — код 3 словами."""
    number = own(finished)
    env = process_env(
        DATABASE_URL=dbtools.own_url(),
        REDIS_URL=redis_url,
        REPORT_STOPLIST_FILE=str(stoplist),
        **audit_params.env(),
    )
    done = run(["-m", "ai_geo_audit.reports", "rebuild", str(number)], env)
    assert (done.returncode, versions()) == (0, [(1, "ready", None)]), done.stderr[-1500:]
    assert done.stdout.startswith(f"версия 1: готов — {name_of(number, 1)}, ")
    closed = make_url(dbtools.own_url()).set(port=1)
    gone = env | {"DATABASE_URL": closed.render_as_string(hide_password=False)}
    failed = run(["-m", "ai_geo_audit.reports", "rebuild", str(number)], gone)
    assert (failed.returncode, failed.stdout) == (3, "")
    assert failed.stderr.startswith("сбой "), failed.stderr[-1500:]
    assert "Traceback" not in failed.stderr
