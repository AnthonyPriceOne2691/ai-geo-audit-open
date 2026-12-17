"""Этап «файл» (A1017–A1021): `run_file` на настоящих фиксациях, тревога — запись в исходящих Redis.

Аудит R взят задачей на этапе «файл», шаги проверок закрыты (`filetools`). Срок задачи — настоящий
сигнал в настоящем `asyncio.run`, как у rq: он застаёт поток книги между двумя пачками страниц.
Тексты исходов — литералами спеки."""

from __future__ import annotations

import asyncio
import gc
import hashlib
import io
import logging
import os
import signal
import time
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path
from typing import Any

import dbtools
import pytest
import reports_sample as sample
from filetools import (
    Work,
    at_file_stage,
    file_steps,
    files,
    name_of,
    outbox,
    use_service,
    use_stoplist,
)
from openpyxl import load_workbook
from rq.timeouts import JobTimeoutException
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import execute
from test_checks_record import JOB_A, PAUSE, fetch
from test_checks_stage import job_deadline

from ai_geo_audit.audits import returns
from ai_geo_audit.checks.stage import Ending
from ai_geo_audit.reports import assemble, source, stage
from ai_geo_audit.reports import xls as writer
from ai_geo_audit.reports.assemble import HaltedError
from ai_geo_audit.reports.data import ReportData
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.source import SourceRefusedError
from ai_geo_audit.reports.stage import run_file
from ai_geo_audit.reports.state import FileState, State, file_state
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.storage.engine import build_engine
from ai_geo_audit.worker import stages, stop
from ai_geo_audit.worker.stages import Ended, Outcome

STEP = ("xls:ru", "done")
#: Запись стоп-листа образца в нашем тексте — рекомендации проверки `12`.
PLANTED = "есть zzканарейка тут"
PLANT = "UPDATE check_results SET recommendation = $1 WHERE code = '12'"
CLEAN = "UPDATE check_results SET recommendation = 'чисто' WHERE code = '12'"
FOUND = "в файле запись стоп-листа — лист книги «Проверки», ячейка P3"
TODO = (
    "Что делать: устраните причину и пересоберите файл — docker compose exec worker"
    " python -m ai_geo_audit.reports rebuild {}"
)
MARKER = "маркер-сбоя-сборки"


@pytest.fixture(autouse=True)
def folder(redis_url: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """Настройки процесса этапа; флаг остановки чистый до и после; папка временных файлов — после
    теста пуста: книга до фиксации живёт только в памяти."""
    use_service(monkeypatch, redis_url, tmp_path)
    stop._requested.clear()
    yield tmp_path / "tmp"
    stop._requested.clear()
    assert list((tmp_path / "tmp").iterdir()) == []


def alert(number: int, reason: str) -> list[str]:
    """Тревога о невыпущенном файле — строками, без времени."""
    return [
        "[ai-geo-audit · dev] СБОЙ: файл отчёта не выпущен",
        f"Аудит: № {number}",
        f"Причина: {reason}",
        TODO.format(number),
    ]


async def staged(
    engine: AsyncEngine, number: int, stopping: Callable[[], bool] = stop.stop_requested
) -> Ending:
    return await run_file(Work(engine, number, JOB_A), stopping=stopping)


def spied(monkeypatch: pytest.MonkeyPatch, module: object, name: str) -> list[Any]:
    """Итоги вызовов `module.name` по порядку; сам вызов — настоящий."""
    real, results = getattr(module, name), []

    def call(*args: Any, **more: Any) -> Any:
        results.append(real(*args, **more))
        return results[-1]

    monkeypatch.setattr(module, name, call)
    return results


def batches(
    monkeypatch: pytest.MonkeyPatch, after: Callable[[int], None] = lambda _: None
) -> list[int]:
    """Пачки страниц по два вывода: размеры запрошенных; `after` — после пачки, её номер с 1."""
    real, sizes = source._batch, []

    async def batch(*args: Any) -> list[Any]:
        found = await real(*args)
        sizes.append(len(found))
        after(len(sizes))
        return found

    monkeypatch.setattr(source, "BATCH", 2)
    monkeypatch.setattr(source, "_batch", batch)
    return sizes


async def test_a1017_the_stage_releases_version_1(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1017: «кончен»; версия 1 `ready` — единственная: тело — собранное побайтно, размер и sha256
    сходятся, книгу открывает `openpyxl`, проверка собранного — «годен»; имя — домен, день
    последней проверки, версия; шаг — «сделан»; тревоги нет."""
    number = await at_file_stage(committed)
    built = spied(monkeypatch, assemble, "build")
    assert await staged(committed, number) is Ending.DONE
    [found] = await files()
    body = found.pop("body")
    assert [body] == built
    assert found == {
        "audit_id": number,
        "kind": "xls",
        "language": "ru",
        "version": 1,
        "state": "ready",
        "name": name_of(1),
        "size": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "reason": None,
    }
    assert load_workbook(io.BytesIO(body)).sheetnames == ["Сводка", "Проверки", "Страницы"]
    assert inspect(body, parse(sample.STOPLIST)).ok
    assert (await file_steps(), outbox()) == ([STEP], [])


async def test_a1017_a_repeat_neither_builds_nor_writes(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1017: повтор этапа — «кончен» без сборки и записи, даже когда просят остановиться."""
    number = await at_file_stage(committed)
    assert await staged(committed, number) is Ending.DONE
    before = await files()
    built = spied(monkeypatch, assemble, "build")
    assert await staged(committed, number, lambda: True) is Ending.DONE
    assert (built, await files(), await file_steps()) == ([], before, [STEP])


def out_of_order(names: list[str]) -> bool:
    """«Файл» в списке этапов без проверок сайта перед ним."""
    return "file" in names and "checks" not in names[: names.index("file")]


def test_a1017_the_file_stage_never_stands_without_checks_before_it() -> None:
    """A1017: в боевом списке «файла» нет без проверок сайта перед ним; сама сверка ловит список
    из одного «файла» и «файл» раньше проверок."""
    assert not out_of_order([item.name for item in stages.STAGES])
    assert [out_of_order(names) for names in (["file"], ["file", "checks"])] == [True, True]
    assert not out_of_order(["crawl", "checks", "file"])


async def test_a1017_the_executor_runs_the_ready_stage_to_the_end(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1017: готовый этап исполнителя — имя «file», название «Файл отчёта»; им аудит идёт к
    «готов», состояние файла — `ready`."""
    number = await at_file_stage(committed)
    monkeypatch.setattr(stages, "STAGES", (stages.FILE,))
    assert (stages.FILE.name, stages.FILE.title) == ("file", "Файл отчёта")
    work = stages.Work(committed, number, JOB_A)
    assert await stages.execute(work, time.monotonic()) is Outcome.DONE
    async with AsyncSession(committed) as session:
        assert await file_state(session, number) == FileState(State.READY, None, 1, name_of(1))


async def test_the_ready_stage_asks_the_process_flag(committed: AsyncEngine) -> None:
    """Сверх примеров: этап исполнителя видит флаг остановки своего процесса."""
    number = await at_file_stage(committed)
    stop._requested.set()
    assert await stages.FILE.run(stages.Work(committed, number, JOB_A)) is Ended.STOPPED
    assert (await files(), await file_steps()) == ([], [])


async def test_a1018_a_failure_before_the_commit_leaves_nothing(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1018: сбой перед фиксацией — ни строки, ни сделанного шага; продолжение собирает заново —
    версия 1, и только она."""
    number = await at_file_stage(committed)
    real = stage.finish_step

    async def failed(*args: Any) -> Any:
        await real(*args)
        raise OperationalError("COMMIT", {}, Exception("обрыв"))

    monkeypatch.setattr(stage, "finish_step", failed)
    with pytest.raises(OperationalError):
        await staged(committed, number)
    assert (await files(), await file_steps()) == ([], [])
    monkeypatch.setattr(stage, "finish_step", real)
    built = spied(monkeypatch, assemble, "build")
    assert await staged(committed, number) is Ending.DONE
    assert ([row["version"] for row in await files()], len(built)) == ([1], 1)


async def test_a1019_a_stop_asked_before_the_build(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1019: остановка запрошена до сборки — «остановлен», сборки, строк и шагов нет; и без
    стоп-листа это остановка, а не версия «не выпущен»."""
    use_stoplist(monkeypatch, "")
    number = await at_file_stage(committed)
    built = spied(monkeypatch, assemble, "build")
    assert await staged(committed, number, lambda: True) is Ending.STOPPED
    assert (built, await files(), await file_steps()) == ([], [], [])


@pytest.mark.parametrize("planted", [False, True], ids=["ready", "withheld"])
async def test_a1019_a_job_that_lost_the_audit_writes_nothing(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, planted: bool
) -> None:
    """A1019: аудит сняли с работы, пока книга собиралась, — `hold` не держит: «остановлен», строк
    и шагов нет; у невыпущенного файла нет и тревоги."""
    number = await at_file_stage(committed)
    if planted:
        await execute(PLANT, PLANTED)
    real = stage.hold

    async def paused(*args: Any) -> Any:
        await execute(PAUSE, number)
        return await real(*args)

    monkeypatch.setattr(stage, "hold", paused)
    assert await staged(committed, number) is Ending.STOPPED
    assert (await files(), await file_steps(), outbox()) == ([], [], [])


async def test_a1019_a_stop_between_two_batches(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1019: остановка между двумя пачками страниц — «остановлен»: третьей пачки поток книги не
    просит; строк и шагов нет."""
    number = await at_file_stage(committed)
    asked: list[int] = []
    sizes = batches(monkeypatch, lambda count: asked.append(count) if count == 2 else None)
    assert await staged(committed, number, lambda: bool(asked)) is Ending.STOPPED
    assert (sizes, await files(), await file_steps()) == ([2, 2], [], [])


def chunks(
    monkeypatch: pytest.MonkeyPatch, name: str, after: Callable[[], None] = lambda: None
) -> list[str]:
    """Куски архива, что просит шаг проверки `assemble.name`; `after` — между просьбой куска и
    вопросом об остановке."""
    real, asked = getattr(assemble, name), []

    def call(*args: Any, before_read: Callable[[], None], **more: Any) -> Any:
        def counted() -> None:
            asked.append(name)
            after()
            before_read()

        return real(*args, before_read=counted, **more)

    monkeypatch.setattr(assemble, name, call)
    return asked


@pytest.mark.parametrize("count", [1, 3])
@pytest.mark.parametrize("name", ["inspect", "verify"])
async def test_a_stop_inside_a_check_of_the_book_ends_the_stage(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, name: str, count: int
) -> None:
    """Сверх примеров: остановку просят на первом или третьем куске архива каждой из двух проверок
    собранного — этот кусок не читается, «остановлен»; строк и шагов нет."""
    number = await at_file_stage(committed)
    asked = chunks(monkeypatch, name)
    assert await staged(committed, number, lambda: len(asked) >= count) is Ending.STOPPED
    assert (len(asked), await files(), await file_steps()) == (count, [], [])


@pytest.mark.parametrize("name", ["inspect", "verify"])
def test_the_job_deadline_inside_a_check_of_the_book(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Сверх примеров: срок задачи застал проверку собранного — к исполнителю, следующий кусок
    архива не читается; строк и шагов нет. Сигнал один: второй пришёл бы уже без обработчика."""

    def late() -> None:
        if len(asked) == 1:
            os.kill(os.getpid(), signal.SIGALRM)
            time.sleep(0.3)

    asked = chunks(monkeypatch, name, late)
    with job_deadline(), pytest.raises(JobTimeoutException):
        asyncio.run(on_own_engine())
    assert (len(asked), asyncio.run(files()), asyncio.run(file_steps())) == (1, [], [])


async def on_own_engine() -> None:
    """Этап на движке своего цикла событий: срок задачи закрывает цикл вместе с ним."""
    engine = build_engine("stage", url=dbtools.own_url(), pool_size=1)
    try:
        await staged(engine, await at_file_stage(engine))
    finally:
        await engine.dispose()


def test_a1019_the_job_deadline_between_two_batches(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1019: срок задачи приходит главному потоку, пока книга пишет строки первой пачки, — к
    исполнителю, поток книги кончился на признаке, второй пачки нет; строк и шагов нет, цикл
    закрыт без чужих сбоев в журнале."""
    sizes, ended = batches(monkeypatch), []

    def slow(data: ReportData, **more: Any) -> bytes:
        next(data.pages)
        os.kill(os.getpid(), signal.SIGALRM)
        time.sleep(0.3)
        try:
            return writer.build(data, **more)
        except BaseException as error:
            ended.append(type(error))
            raise

    monkeypatch.setattr(assemble, "build", slow)
    with job_deadline(), pytest.raises(JobTimeoutException):
        asyncio.run(on_own_engine())
    assert (sizes, ended) == ([2], [HaltedError])
    assert asyncio.run(files()) == asyncio.run(file_steps()) == []
    gc.collect()  # о непрочитанном исходе потока asyncio пишет, когда его убирает сборщик
    assert [record for record in caplog.records if record.levelno >= logging.ERROR] == []


async def test_a1020_a_stoplist_entry_withholds_the_file_and_alerts_once(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1020: запись в рекомендации — `withheld` с листом и ячейкой, тела нет; аудит идёт к
    «готов»; в исходящих после фиксации — одна тревога: номер аудита, место, совет, без текста
    сайта и записи; повтор этапа второй не ставит, причина — и строкой ERROR журнала."""
    number = await at_file_stage(committed)
    await execute(PLANT, PLANTED)
    monkeypatch.setattr(stages, "STAGES", (stages.FILE,))
    work = stages.Work(committed, number, JOB_A)
    assert await stages.execute(work, time.monotonic()) is Outcome.DONE
    [found] = await files()
    assert (found["state"], found["reason"], found["name"]) == ("withheld", FOUND, name_of(1))
    assert (found["body"], found["size"], found["sha256"]) == (None, None, None)
    assert (await file_steps(), outbox()) == ([STEP], [alert(number, FOUND)])
    async with AsyncSession(committed) as session:
        found_state = await file_state(session, number)
    assert found_state == FileState(State.WITHHELD, FOUND, 1, name_of(1))
    assert "zzканарейк" not in caplog.text
    errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert errors == [f"файл отчёта не выпущен: аудит № {number}, версия 1 — {FOUND}"]


async def test_a1020_a_repeat_of_the_stage_does_not_alert_again(committed: AsyncEngine) -> None:
    """A1020: повтор этапа у невыпущенного файла — «кончен», тревога по-прежнему одна."""
    number = await at_file_stage(committed)
    await execute(PLANT, PLANTED)
    assert await staged(committed, number) is Ending.DONE
    assert await staged(committed, number) is Ending.DONE
    assert (len(await files()), len(outbox())) == (1, 1)


async def test_the_alert_goes_after_the_commit(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх примеров: в миг постановки тревоги другое соединение уже видит версию и шаг."""
    number = await at_file_stage(committed)
    await execute(PLANT, PLANTED)
    seen: list[object] = []

    def queued(*_: object) -> bool:
        async def both() -> tuple[int, list[tuple[str, str]]]:
            return len(await files()), await file_steps()

        seen.append(asyncio.run(both()))
        return True

    monkeypatch.setattr(stage, "queue_alert", queued)
    assert await staged(committed, number) is Ending.DONE
    assert seen == [(1, [STEP])]


TOO_LARGE = "размер больше допустимого — слишком много строк о страницах сайта"


async def test_a1021_a_book_over_the_size_limit_is_withheld_once(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1021: книга больше предела — `withheld` с причиной о размере и одна тревога; повтор этапа
    не собирает заново."""
    number = await at_file_stage(committed)
    monkeypatch.setattr(assemble, "build", partial(writer.build, size_limit=1024))
    assert await staged(committed, number) is Ending.DONE
    [found] = await files()
    assert (found["state"], found["reason"]) == ("withheld", TOO_LARGE)
    built = spied(monkeypatch, assemble, "build")
    assert await staged(committed, number) is Ending.DONE
    assert (built, outbox()) == ([], [alert(number, TOO_LARGE)])


def raising(error: BaseException) -> Callable[..., Any]:
    def call(*_: Any, **__: Any) -> Any:
        raise error

    return call


@pytest.mark.parametrize("name", ["report_data", "hide", "recount", "build", "inspect", "verify"])
async def test_a1021_an_exception_of_our_code_withholds_without_its_text(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    name: str,
) -> None:
    """A1021: исключение нашего кода на любом шаге сборки и проверки — `withheld` «сбой сборки
    файла»; текста исключения нет ни в строке, ни в тревоге, ни в журнале — там класс и место."""
    number = await at_file_stage(committed)
    monkeypatch.setattr(assemble, name, raising(ValueError(MARKER)))
    assert await staged(committed, number) is Ending.DONE
    [found] = await files()
    assert (found["state"], found["reason"]) == ("withheld", "сбой сборки файла")
    assert outbox() == [alert(number, "сбой сборки файла")]
    assert MARKER not in caplog.text
    assert "сбой сборки файла: ValueError; кадры: " in caplog.text


@pytest.mark.parametrize("name", ["report_data", "build", "verify"])
@pytest.mark.parametrize(
    "error",
    [
        OSError("нет места"),
        MemoryError(),
        OperationalError("SELECT", {}, Exception("обрыв")),
        JobTimeoutException("срок"),
    ],
    ids=["os", "memory", "database", "deadline"],
)
async def test_a1021_failures_around_our_code_go_out_to_the_executor(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, name: str, error: Exception
) -> None:
    """A1021: сбой среды, ошибка базы и срок задачи выходят из этапа; строк и сделанного шага
    нет, тревоги нет."""
    number = await at_file_stage(committed)
    monkeypatch.setattr(assemble, name, raising(error))
    with pytest.raises(type(error)):
        await staged(committed, number)
    assert (await files(), await file_steps(), outbox()) == ([], [], [])


@pytest.mark.parametrize("listed", [True, False], ids=["stoplist", "no-stoplist"])
async def test_a1019_a_check_without_a_result_stops_the_audit(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch, listed: bool
) -> None:
    """A1019: у одной проверки набора нет итога — отказ выходит к исполнителю; возвраты исчерпаны —
    аудит «остановлен сбоем», строк и шагов нет; незаданный стоп-лист этого не заслоняет. Тревога
    одна — об остановке аудита (Ч3.4), не о файле."""
    number = await at_file_stage(committed, skip=("23",))
    if not listed:
        use_stoplist(monkeypatch, "")
    with pytest.raises(SourceRefusedError, match="проверок без итога — 1 из 13"):
        await staged(committed, number)
    await execute("UPDATE audits SET returns = $1", returns.LIMIT)
    monkeypatch.setattr(stages, "STAGES", (stages.FILE,))
    work = stages.Work(committed, number, JOB_A)
    assert await stages.execute(work, time.monotonic()) is Outcome.FAILED
    [audit] = await fetch("SELECT status, reason FROM audits")
    assert tuple(audit) == ("failed", "этап file: сбой SourceRefusedError")
    heads = [lines[0] for lines in outbox()]
    stopped = f"[ai-geo-audit · dev] СБОЙ: аудит № {number} остановлен"
    assert (await files(), await file_steps(), heads) == ([], [], [stopped])
