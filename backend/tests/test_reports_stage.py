"""Этап «файл» (A1017–A1021): `run_file` на настоящих фиксациях, тревога — запись в исходящих Redis.

Аудит R взят задачей на этапе «файл», шаги проверок закрыты (`filetools`). Срок задачи — настоящий
сигнал в настоящем `asyncio.run`, как у rq: он застаёт поток книги между двумя пачками страниц.
Тексты исходов — литералами спеки."""

from __future__ import annotations

import asyncio
import gc
import hashlib
import io
import json
import logging
import os
import signal
import time
from collections.abc import Callable, Iterator
from contextlib import closing
from functools import partial
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock

import dbtools
import httpx
import pytest
import reports_sample as sample
import test_api_audits_card
import test_audits_actions
from filetools import (
    DAY,
    Work,
    at_file_stage,
    file_steps,
    files,
    outbox,
    use_service,
    use_stoplist,
)
from openpyxl import load_workbook
from rq.timeouts import JobTimeoutException
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import job
from test_audits_create import SHOWN, execute
from test_audits_domain import CANON
from test_audits_models import seed
from test_checks_record import JOB_A, PAUSE, fetch
from test_checks_stage import job_deadline
from test_reports_source import CODES, PAGES, RESULT
from test_sets_models import NAME

from ai_geo_audit.audits.actions import Action, act
from ai_geo_audit.audits.card import read_card
from ai_geo_audit.audits.claim import claim
from ai_geo_audit.audits.closing import Closed
from ai_geo_audit.audits.domain import display
from ai_geo_audit.audits.hold import Held
from ai_geo_audit.audits.models import MODE_WORDS, Audit, AuditStatus, AuditStep, StepKind
from ai_geo_audit.audits.steps import Claim, ClaimState
from ai_geo_audit.checks.stage import Ending
from ai_geo_audit.reports import assemble, source, stage
from ai_geo_audit.reports import xls as writer
from ai_geo_audit.reports.assemble import HaltedError
from ai_geo_audit.reports.data import ReportData
from ai_geo_audit.reports.models import ReportFile
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.source import SourceRefusedError
from ai_geo_audit.reports.stage import run_file
from ai_geo_audit.reports.state import FileState, State, file_state
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.sets.models import CheckSet, CheckSetVersion
from ai_geo_audit.storage.engine import build_engine, task_engine
from ai_geo_audit.worker import stages, stop
from ai_geo_audit.worker.stages import Ended, Outcome

# Клиент действующего маршрута карточки с тестовой базой из A962.
api = test_api_audits_card.api
password_hash = test_audits_actions.password_hash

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


def name_of(number: int, version: int) -> str:
    """Ожидаемое имя книги с днём последней проверки по UTC и номером аудита."""
    return f"{CANON}_{DAY}_a{number}_v{version}.xlsx"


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
    последней проверки, номер аудита, версия; шаг — «сделан»; тревоги нет."""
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
        "name": name_of(number, 1),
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


async def _assert_concurrent_building(engine: AsyncEngine, number: int) -> None:
    """Новая сессия видит работающий аудит без признаков окончания и готового файла."""
    async with AsyncSession(engine) as session:
        card = await read_card(session, number)
        assert card is not None
        assert (card.item.id, card.item.status, card.item.stage) == (number, "running", "file")
        assert (card.item.finished_at, card.reason) == (None, None)
        assert await file_state(session, number) == FileState(State.BUILDING)
        audit = await session.get_one(Audit, number)
        assert (audit.status, audit.job_id) == (AuditStatus.RUNNING, JOB_A)


async def _wait_for_writer(engine: AsyncEngine, owner: int, waiter: int) -> None:
    """Подтверждение ожидания замка именно другой сессии записи. Срок задаёт вызывающий."""
    query = text("SELECT pg_blocking_pids(:pid)")
    async with AsyncSession(engine) as session:
        while True:
            blockers = (await session.execute(query, {"pid": waiter})).scalar_one()
            if owner in blockers:
                return
            await asyncio.sleep(0.01)


async def _overlap_file_stages(
    observer: AsyncEngine,
    first: stages.Work,
    second: stages.Work,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Обе сборки достигают записи. Первая держит замок до проверки видимости её изменений."""
    real_hold, real_claim, real_finish = stage.hold, stage.claim_step, stage.finish_step
    pids: dict[AsyncSession, int] = {}
    claims: list[Claim] = []
    meet = asyncio.Barrier(2)
    writer_pid: asyncio.Future[int] = asyncio.get_running_loop().create_future()
    release = asyncio.Event()
    claimed = time.monotonic()

    async def together(session: AsyncSession, audit_id: int, job_id: str) -> Held:
        assert (audit_id, job_id) == (first.audit, JOB_A)
        pids[session] = (await session.execute(text("SELECT pg_backend_pid()"))).scalar_one()
        await meet.wait()
        return await real_hold(session, audit_id, job_id)

    async def observed_claim(*args: Any) -> Claim:
        observed = await real_claim(*args)
        claims.append(observed)
        return observed

    async def before_commit(session: AsyncSession, step_id: int, result: object) -> Closed:
        closed = await real_finish(session, step_id, result)
        assert closed.written
        writer_pid.set_result(pids[session])
        await release.wait()
        return closed

    async def run(work: stages.Work) -> None:
        outcome = await stages._stage(work, stages.FILE, claimed)
        assert outcome is Outcome.GOING

    with monkeypatch.context() as patch:
        patch.setattr(stage, "hold", together)
        patch.setattr(stage, "claim_step", observed_claim)
        patch.setattr(stage, "finish_step", before_commit)
        async with asyncio.TaskGroup() as group:
            group.create_task(run(first))
            group.create_task(run(second))
            owner = await writer_pid
            assert len(pids) == len(set(pids.values())) == 2
            [waiter] = set(pids.values()) - {owner}
            await _wait_for_writer(observer, owner, waiter)
            assert (await files(), await file_steps(), outbox()) == ([], [], [])
            await _assert_concurrent_building(observer, first.audit)
            release.set()
    taken, repeated = claims
    assert (taken.state, repeated.state) == (ClaimState.TAKEN, ClaimState.DONE)
    assert (taken.written, repeated.written) == (True, False)
    assert taken.number == repeated.number
    [saved] = await files()
    assert repeated.result == {"state": saved["state"], "version": 1}


async def _only_file(engine: AsyncEngine, number: int) -> dict[str, Any]:
    """Единственная версия и результат единственной попытки FILE из независимого чтения."""
    [saved] = await files()
    assert (saved["audit_id"], saved["kind"], saved["language"]) == (number, "xls", "ru")
    assert (saved["version"], saved["name"]) == (1, name_of(number, 1))
    async with AsyncSession(engine) as session:
        query = select(AuditStep).where(AuditStep.kind == StepKind.FILE)
        step = (await session.scalars(query)).one()
        assert (step.audit_id, step.attempt) == (number, 1)
        assert (step.target, step.status.value) == STEP
        assert step.finished_at is not None
        assert step.result == {"state": saved["state"], "version": saved["version"]}
    return saved


async def _save_twice(
    engine: AsyncEngine,
    number: int,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    """Два обработчика FILE и штатное завершение аудита без изменения списка STAGES."""
    async with asyncio.timeout(30), task_engine() as left, task_engine() as right:
        first = stages.Work(left, number, JOB_A)
        second = stages.Work(right, number, JOB_A)
        await _overlap_file_stages(engine, first, second, monkeypatch)
        before = await _only_file(engine, number)
        await _assert_concurrent_building(engine, number)
        assert await stages._write(first, None, AuditStatus.DONE, None) is Outcome.DONE
        assert await stages._write(second, None, AuditStatus.DONE, None) is Outcome.LOST
        saved = await _only_file(engine, number)
        assert saved == before
        return saved


@pytest.mark.usefixtures("audit_params")
async def test_concurrent_file_saves_keep_one_xls_and_consistent_card(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    api: httpx.AsyncClient,
) -> None:
    """Два обработчика одного захвата оставляют одну книгу и согласованную карточку."""
    number = await at_file_stage(committed)
    saved = await _save_twice(committed, number, monkeypatch)
    assert (saved["state"], saved["reason"], outbox()) == ("ready", None, [])
    body = saved["body"]
    assert isinstance(body, bytes)
    assert saved["size"] == len(body) > 0
    assert saved["sha256"] == hashlib.sha256(body).hexdigest()
    assert inspect(body, parse(sample.STOPLIST)).ok
    response = await api.get(f"/api/audits/{number}")
    assert response.status_code == 200
    card = response.json()
    async with AsyncSession(committed) as session:
        audit = await session.get_one(Audit, number)
        version = await session.get_one(CheckSetVersion, audit.check_set_version_id)
        check_set = await session.get_one(CheckSet, version.set_id)
        expected = FileState(State.READY, None, 1, name_of(number, 1))
        assert await file_state(session, number) == expected
        assert card["id"] == audit.id == saved["audit_id"] == number
        assert card["status"] == audit.status.value == "done"
        assert (card["progress"], card["reason"], card["ready_at"]) == (100, None, None)
        assert card["finished_at"] is not None
        assert card["domain"] == display(audit.domain)
        assert card["language"] == audit.language
        assert card["country"] == audit.country
        assert card["mode"] == audit.mode.value
        mode = MODE_WORDS[audit.mode]
        assert card["set"] == {
            "id": check_set.id,
            "name": check_set.name,
            "version": version.number,
        }
    with io.BytesIO(body) as stream, closing(load_workbook(stream)) as book:
        assert book.sheetnames == ["Сводка", "Проверки", "Страницы"]
        passport = dict(book["Сводка"].iter_rows(max_row=10, max_col=2, values_only=True))
        assert passport["Номер аудита"] == card["id"]
        assert passport["Сайт"] == card["domain"]
        assert passport["Язык"] == card["language"]
        assert passport["Страна"] == card["country"]
        assert passport["Режим"] == mode
        assert passport["Набор проверок"] == card["set"]["name"]
        assert passport["Версия набора"] == card["set"]["version"]
        assert passport["Версия файла"] == saved["version"]


@pytest.mark.usefixtures("audit_params")
async def test_concurrent_withheld_file_alerts_once(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Оба обработчика нашли причину отказа, тревогу ставит только записавший версию."""
    number = await at_file_stage(committed)
    await execute(PLANT, PLANTED)
    saved = await _save_twice(committed, number, monkeypatch)
    assert (saved["state"], saved["reason"]) == ("withheld", FOUND)
    assert (saved["body"], saved["size"], saved["sha256"]) == (None, None, None)
    assert outbox() == [alert(number, FOUND)]
    errors = [record.getMessage() for record in caplog.records if record.levelno == logging.ERROR]
    assert errors == [f"файл отчёта не выпущен: аудит № {number}, версия 1 — {FOUND}"]
    async with AsyncSession(committed) as session:
        expected = FileState(State.WITHHELD, FOUND, 1, name_of(number, 1))
        assert await file_state(session, number) == expected


async def test_file_commit_without_acknowledgement_is_not_retried(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """После настоящего COMMIT теряется подтверждение. Исполнитель фиксирует сбой без повтора."""
    number = await at_file_stage(committed)
    commits: list[AsyncSession] = []

    class LostReplySession(AsyncSession):
        async def commit(self) -> None:
            commits.append(self)
            await super().commit()
            raise OperationalError("COMMIT", {}, Exception("подтверждение потеряно"))

    built = spied(monkeypatch, assemble, "build")
    writes = spied(monkeypatch, stage, "_write")
    monkeypatch.setattr(stage, "AsyncSession", LostReplySession)
    work = stages.Work(committed, number, JOB_A)
    async with asyncio.timeout(30):
        assert await stages._stage(work, stages.FILE, time.monotonic()) is Outcome.FAILED
    assert (len(writes), len(commits)) == (1, 1)
    [audit] = await fetch("SELECT id, status, reason FROM audits")
    assert tuple(audit) == (number, "failed", "этап file: сбой OperationalError")
    saved = await _only_file(committed, number)
    assert saved["state"] == "ready"
    assert [saved["body"]] == built
    assert outbox() == []
    async with AsyncSession(committed) as session:
        assert await file_state(session, number) == FileState(State.NONE)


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
        expected = FileState(State.READY, None, 1, name_of(number, 1))
        assert await file_state(session, number) == expected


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


async def _saved_checks() -> tuple[list[Any], list[Any]]:
    """Зафиксированные итоги и выводы страниц со всеми полями в устойчивом порядке."""
    return (
        await fetch("SELECT * FROM check_results ORDER BY code"),
        await fetch("SELECT * FROM check_result_pages ORDER BY result_id, page"),
    )


async def _pending_xls(session: AsyncSession, number: int) -> str:
    """Читает вставку непосредственно с соединения записи без дополнительного flush."""
    connection = await session.connection()
    query = text(
        "SELECT CAST(pg_current_xact_id() AS text) AS xid, f.audit_id, f.kind, f.language,"
        " f.version, f.state, octet_length(f.body) AS bytes, s.target, s.status, s.finished_at"
        " FROM report_files AS f JOIN audit_steps AS s ON s.audit_id = f.audit_id"
        " WHERE f.audit_id = :number AND s.kind = 'file'"
    )
    row = (await connection.execute(query, {"number": number})).one()
    assert tuple(row[1:6]) == (number, "xls", "ru", 1, "ready")
    assert row.bytes > 0
    assert (row.target, row.status, row.finished_at) == ("xls:ru", "running", None)
    # files и file_steps читают каждое через новое соединение asyncpg.
    assert (await files(), await file_steps()) == ([], [])
    return str(row.xid)


async def _assert_rolled_back(
    engine: AsyncEngine, number: int, xid: str, http: httpx.AsyncClient
) -> None:
    """Разрешает продолжение только при подтверждённом откате транзакции записи."""
    async with AsyncSession(engine) as session:
        transaction = text("SELECT pg_xact_status(CAST(CAST(:xid AS text) AS xid8))")
        assert await session.scalar(transaction, {"xid": xid}) == "aborted"
        assert await file_state(session, number) == FileState(State.NONE)
    assert (await files(), await file_steps(), outbox()) == ([], [], [])
    [audit] = await fetch("SELECT id, status, stage, job_id, reason FROM audits")
    assert tuple(audit) == (number, "failed", "file", JOB_A, "этап file: сбой OperationalError")
    response = await http.get(f"/api/audits/{number}")
    assert response.status_code == 200
    card = response.json()
    assert (card["id"], card["status"], card["stage"]["name"]) == (number, "failed", "file")
    assert card["finished_at"] is None
    assert card["stage"]["title"] == "Файл отчёта"
    assert card["reason"] == "Этап «Файл отчёта»: сбой — подробности в журнале сервиса"
    public = json.dumps(card, ensure_ascii=False)
    assert "OperationalError" not in public
    assert "управляемый сбой" not in public
    assert "после flush книги" not in public


async def _reclaim_file(engine: AsyncEngine, number: int) -> stages.Work:
    """Повтор от тестовой учётки с фиксацией и захват этого же аудита новой задачей."""
    actor = test_audits_actions.ACTORS["u"]
    async with AsyncSession(engine) as session:
        acted = await act(session, actor, number, Action.RETRY, at=test_audits_actions.AT)
        assert (acted.number, acted.status, acted.ring) == (number, AuditStatus.QUEUED, True)
        await session.commit()
    [queued] = await fetch("SELECT id, status, stage, job_id, started_at, reason FROM audits")
    assert tuple(queued) == (number, "queued", "file", JOB_A, None, None)
    new_job = job(11)
    assert new_job != JOB_A
    async with AsyncSession(engine, expire_on_commit=False) as session:
        claimed = await claim(session, new_job, stages.FILE.name)
        assert claimed.number == number
        assert not session.in_transaction()
    return stages.Work(engine, number, new_job)


async def _assert_building(work: stages.Work, http: httpx.AsyncClient) -> None:
    """После захвата аудит в работе на этапе файла, готовой книги ещё нет."""
    number = work.audit
    async with AsyncSession(work.engine) as session:
        assert await file_state(session, number) == FileState(State.BUILDING)
    assert (await files(), await file_steps(), outbox()) == ([], [], [])
    [audit] = await fetch("SELECT id, status, stage, job_id, started_at, reason FROM audits")
    assert tuple(audit[:4]) == (number, "running", "file", work.job)
    assert audit["started_at"] is not None
    assert audit["reason"] is None
    response = await http.get(f"/api/audits/{number}")
    assert response.status_code == 200
    card = response.json()
    assert (card["id"], card["status"], card["stage"]["name"]) == (number, "running", "file")
    assert (card["finished_at"], card["reason"]) == (None, None)


async def _assert_retried_xls(engine: AsyncEngine, number: int, http: httpx.AsyncClient) -> None:
    """Сверяет единственную зафиксированную книгу и закрытый шаг с карточкой и базой."""
    [saved] = await files()
    body = saved["body"]
    assert isinstance(body, bytes) and body
    assert (saved["audit_id"], saved["kind"], saved["language"]) == (number, "xls", "ru")
    assert (saved["state"], saved["version"], saved["reason"]) == ("ready", 1, None)
    assert saved["name"] == name_of(number, 1)
    assert (saved["size"], saved["sha256"]) == (len(body), hashlib.sha256(body).hexdigest())
    [step] = await fetch(
        "SELECT audit_id, target, status, result::text AS payload, finished_at"
        " FROM audit_steps WHERE kind = 'file'"
    )
    assert (step["audit_id"], step["target"], step["status"]) == (number, *STEP)
    assert step["finished_at"] is not None
    assert json.loads(step["payload"]) == {"state": saved["state"], "version": saved["version"]}
    assert outbox() == []
    response = await http.get(f"/api/audits/{number}")
    assert response.status_code == 200
    card = response.json()
    async with AsyncSession(engine) as session:
        expected = FileState(State.READY, None, 1, name_of(number, 1))
        assert await file_state(session, number) == expected
        audit = await session.get_one(Audit, number)
        version = await session.get_one(CheckSetVersion, audit.check_set_version_id)
        check_set = await session.get_one(CheckSet, version.set_id)
        assert audit.status is AuditStatus.DONE
        assert (card["id"], card["status"], card["reason"]) == (audit.id, "done", None)
        assert card["finished_at"] is not None
        assert card["domain"] == display(audit.domain) == SHOWN
        assert card["set"] == {
            "id": check_set.id,
            "name": check_set.name,
            "version": version.number,
        }
        assert (check_set.name, version.number) == (NAME, 1)
        assert (card["mode"], card["language"], card["country"]) == (
            audit.mode.value,
            audit.language,
            audit.country,
        )
        mode = MODE_WORDS[audit.mode]
    with io.BytesIO(body) as stream, closing(load_workbook(stream)) as book:
        assert book.sheetnames == ["Сводка", "Проверки", "Страницы"]
        rows = list(book["Сводка"].iter_rows(max_row=10, max_col=2, values_only=True))
        assert rows[:4] == [
            ("Сайт", card["domain"]),
            ("Номер аудита", card["id"]),
            ("Набор проверок", card["set"]["name"]),
            ("Версия набора", card["set"]["version"]),
        ]
        assert rows[5:8] == [
            ("Режим", mode),
            ("Язык", card["language"]),
            ("Страна", card["country"]),
        ]
        assert rows[9] == ("Версия файла", saved["version"])


@pytest.mark.usefixtures("audit_params")
async def test_xls_rollback_before_step_completion_and_retry_matches_card(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    api: httpx.AsyncClient,
    password_hash: str,
) -> None:
    """Сбой FILE после вставки XLS. Только после отката — RETRY и захват новой задачей."""
    await seed(*test_audits_actions.users(password_hash))
    number = await at_file_stage(committed)
    claimed_at = time.monotonic()
    monkeypatch.setattr(stages, "STAGES", (stages.FILE,))
    first = stages.Work(committed, number, JOB_A)
    before = await _saved_checks()
    found = [(r["audit_id"], r["code"], r["status"], r["basis"]) for r in before[0]]
    expected = [(number, code, RESULT[code]["status"], RESULT[code]["basis"]) for code in CODES]
    assert found == expected
    assert len(before[1]) == len(PAGES) > 0
    await _assert_building(first, api)
    failure = OperationalError("после flush книги", {}, RuntimeError("управляемый сбой"))
    transactions: list[str] = []

    class InterruptedSession(AsyncSession):
        async def flush(self, *args: Any, **kwargs: Any) -> None:
            pending = [item for item in self.new if isinstance(item, ReportFile)]
            await super().flush(*args, **kwargs)
            if pending:
                [row] = pending
                assert row.audit_id == number
                assert not transactions
                transactions.append(await _pending_xls(self, number))
                raise failure

    with monkeypatch.context() as patch:
        finish = AsyncMock(wraps=stage.finish_step)
        frames = Mock(wraps=stages._frames)
        patch.setattr(stage, "finish_step", finish)
        patch.setattr(stage, "AsyncSession", InterruptedSession)
        patch.setattr(stages, "_frames", frames)
        assert await stages.execute(first, claimed_at) is Outcome.FAILED
        frames.assert_called_once()
        assert frames.call_args.args[0] is failure
        finish.assert_not_called()
        [xid] = transactions
        await _assert_rolled_back(committed, number, xid, api)
        assert await _saved_checks() == before

    # Подмены сняты. До подтверждения отката и проверки итогов сюда не доходим.
    retry = await _reclaim_file(committed, number)
    claimed_at = time.monotonic()
    await _assert_building(retry, api)
    assert await stages.execute(retry, claimed_at) is Outcome.DONE
    await _assert_retried_xls(committed, number, api)
    assert await _saved_checks() == before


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
    expected = ("withheld", FOUND, name_of(number, 1))
    assert (found["state"], found["reason"], found["name"]) == expected
    assert (found["body"], found["size"], found["sha256"]) == (None, None, None)
    assert (await file_steps(), outbox()) == ([STEP], [alert(number, FOUND)])
    async with AsyncSession(committed) as session:
        found_state = await file_state(session, number)
    assert found_state == FileState(State.WITHHELD, FOUND, 1, name_of(number, 1))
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
    """A1019: у одной проверки набора нет итога — отказ выходит к исполнителю, аудит «остановлен
    сбоем», строк и шагов нет; незаданный стоп-лист этого не заслоняет."""
    number = await at_file_stage(committed, skip=("23",))
    if not listed:
        use_stoplist(monkeypatch, "")
    with pytest.raises(SourceRefusedError, match="проверок без итога — 1 из 13"):
        await staged(committed, number)
    monkeypatch.setattr(stages, "STAGES", (stages.FILE,))
    work = stages.Work(committed, number, JOB_A)
    assert await stages.execute(work, time.monotonic()) is Outcome.FAILED
    [audit] = await fetch("SELECT status, reason FROM audits")
    assert tuple(audit) == ("failed", "этап file: сбой SourceRefusedError")
    assert (await files(), await file_steps(), outbox()) == ([], [], [])
