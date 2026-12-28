"""Задача аудита (Ч3.3б; A515 (2), A525–A528 через `SimpleWorker`): воркер rq без форка в процессе
теста (L323), задача — по имени строкой; этапы — подмена `stages.STAGES`. Тесты синхронные: у
задачи свой `asyncio.run`; аудиты — сырые вставки с фиксацией, чтения — новыми соединениями
(`test_audits_claim`). Звонок задачи — шпион поверх настоящего `ring`: в миг звонка читает аудиты
другим соединением."""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import logging
import re
import secrets
import signal
import zlib
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import dbtools
import params_sample
import pytest
import redistools
import rq
from redis import Redis
from rq.job import Job
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncSession
from test_audits_claim import audit, job, reason, state, take
from test_audits_models import BASE, insert_committed
from test_storage import _left
from test_worker_stages import Run, done, everything, listed

from ai_geo_audit import config
from ai_geo_audit.audits.models import Audit
from ai_geo_audit.audits.status import change_status
from ai_geo_audit.queue.contract import FAILED_TTL_SECONDS, RUN_AUDIT, SERIALIZER, audit_queue
from ai_geo_audit.queue.ring import ring
from ai_geo_audit.storage.engine import build_engine
from ai_geo_audit.worker import jobs, stages, stop
from ai_geo_audit.worker.stages import Ended, Work

pytestmark = pytest.mark.usefixtures("hang_dump", "committed", "redis_url")

TASK = "ai-geo-audit:task"
#: N — умолчание аудитов одновременно первого набора условных значений (автоприменение).
N = params_sample.ONE.parallel_default
#: Сигналы, обработчики которых ставит rq: SIGINT и SIGTERM — `work()`, SIGALRM — срок задачи
#: (`rq/timeouts.py:76–77`).
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGALRM)
#: Значения ключа Redis по его типу — для поиска метки во всём содержимом базы.
READERS: dict[bytes, Callable[[Redis, bytes], list[Any]]] = {
    b"string": lambda r, k: [r.get(k)],
    b"hash": lambda r, k: [x for pair in r.hgetall(k).items() for x in pair],
    b"list": lambda r, k: r.lrange(k, 0, -1),
    b"set": lambda r, k: list(r.smembers(k)),
    b"zset": lambda r, k: r.zrange(k, 0, -1),
    b"stream": lambda r, k: [x for _, f in r.xrange(k) for pair in f.items() for x in pair],
}


@pytest.fixture(autouse=True)
def task_on_test_db(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Движок задачи — в тестовую базу; флаг остановки чистый до и после теста."""
    monkeypatch.setattr(config, "storage", config.StorageSettings(database_url=dbtools.own_url()))
    stop._requested.clear()
    yield
    stop._requested.clear()


def client() -> Redis:
    return redistools.client(redistools.session_db())


#: Предел задач одного `burst()`, если тест не дал свой: цепь звонков (задача без ждущих или со
#: сбоем звонит, следующая — так же) кончается им, и тест краснеет своей проверкой, а не висит до
#: срока mutmut (CI №94; decisions, «Предел burst()»). Тестам файла хватает двух задач.
STEPS = 10


def burst(**options: int) -> None:
    """Воркер rq без форка с классом задачи продукта: исполнить очередь договора и выйти — не
    больше `STEPS` задач, если тест не дал свой предел; обработчики сигналов, что ставит rq, —
    назад процессу тестов."""
    saved = {number: signal.getsignal(number) for number in SIGNALS}
    redis = client()
    worker = rq.SimpleWorker(
        [audit_queue(redis)], connection=redis, job_class=jobs.AuditJob, serializer=SERIALIZER
    )
    try:
        worker.work(burst=True, **({"max_jobs": STEPS} | options))
    finally:
        for number, handler in saved.items():
            signal.signal(number, handler)


def seed(*rows: tuple[str, dict[str, Any]]) -> None:
    asyncio.run(insert_committed(*BASE, *rows))


def statuses() -> dict[str, tuple[Any, ...]]:
    """Аудиты по имени: статус и этап — новым соединением."""
    return {name: (row[1], row[3]) for name, row in asyncio.run(state()).items()}


async def by_number(number: int) -> tuple[Any, ...]:
    """Имя аудита, статус и этап — по номеру, новым соединением."""
    [found] = [(name, row[1], row[3]) for name, row in (await state()).items() if row[0] == number]
    return found


def noted(seen: list[tuple[Any, ...]], name: str) -> Run:
    """Этап `name`: в миг начала пишет в `seen` своё имя, имя аудита, статус и этап строки."""

    async def run(work: Work) -> Ended:
        seen.append((name, *await by_number(work.audit)))
        return Ended.DONE

    return run


def spy(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, tuple[Any, ...]]]:
    """Звонки задачи: в миг звонка — статусы и этапы аудитов другим соединением; звонок —
    настоящий."""
    seen: list[dict[str, tuple[Any, ...]]] = []

    def spied(connection: Redis) -> Job:
        seen.append(statuses())
        return ring(connection)

    monkeypatch.setattr(jobs, "ring", spied)
    return seen


def failed_jobs() -> int:
    return audit_queue(client()).failed_job_registry.count


def refusal(number: str) -> str:
    """Текст сбоя задачи rq — последний результат; сбоя нет — пусто."""
    found = Job.fetch(number, connection=client(), serializer=SERIALIZER).latest_result()
    return (found.exc_string or "").strip() if found else ""


def unpacked(raw: bytes) -> bytes:
    """Поле задачи — zlib, текст сбоя в `rq:results:*` — base64 от zlib (проба 4); иначе пусто."""
    with contextlib.suppress(zlib.error):
        return zlib.decompress(raw)
    with contextlib.suppress(binascii.Error, ValueError, zlib.error):
        return zlib.decompress(base64.b64decode(raw, validate=True))
    return b""


def redis_text() -> bytes:
    """Всё содержимое базы Redis сессии байтами — как есть и распакованное."""
    redis, found = client(), []
    for key in redis.scan_iter():
        values = READERS.get(redis.type(key), lambda r, k: [])(redis, key)
        found += [key, *(value for value in values if isinstance(value, bytes))]
    return b" ".join(found + [unpacked(value) for value in found])


def log_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "ai_geo_audit.worker"]


def test_a515_a_job_with_arguments_or_a_foreign_number_is_refused_before_the_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A515 (2): `RUN_AUDIT` с аргументом — позиционным, отдельно именованным — отказ «у задачи
    аудита нет аргументов»; без аргументов с номером `job-1`, отдельно — с номером по образцу и
    хвостом — «номер задачи не по образцу»; все — до запроса к базе: аудит ждёт. Текст отказа rq
    держит в `rq:results:*` — чтение Redis его находит (проверка чтения для A526)."""
    touched: list[object] = []

    def no_base(*args: object, **kwargs: object) -> None:
        touched.append(args)
        raise AssertionError("база до отказа")

    seed(audit("first"))
    monkeypatch.setattr(jobs, "task_engine", no_base)
    queue = audit_queue(client())
    with_argument = queue.enqueue(RUN_AUDIT, 7, job_id=job(1))
    named = queue.enqueue(RUN_AUDIT, audit=7, job_id=job(2))
    foreign = queue.enqueue(RUN_AUDIT, job_id="job-1")
    tailed = queue.enqueue(RUN_AUDIT, job_id=job(3) + "0")
    burst()
    assert refusal(with_argument.id).endswith("JobRefusedError: у задачи аудита нет аргументов")
    assert refusal(named.id).endswith("JobRefusedError: у задачи аудита нет аргументов")
    assert refusal(foreign.id).endswith("JobRefusedError: номер задачи не по образцу")
    assert refusal(tailed.id).endswith("JobRefusedError: номер задачи не по образцу")
    assert (failed_jobs(), touched) == (4, [])
    assert statuses() == {"first": ("queued", None)}
    assert "у задачи аудита нет аргументов".encode() in redis_text()


def test_a525_a_ring_runs_the_stages_and_rings_after_the_commit_while_others_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A525 (1)–(3): первый — «a», затем «b», перед каждым — имя этапа в строке; итог — «готов»;
    звонок в конце — после фиксации: в миг звонка другое соединение видит «готов»; второй взят;
    после него ждущих нет — звонка нет; соединений задачи после конца — 0."""
    ran: list[tuple[Any, ...]] = []
    seed(audit("first"), audit("second", minute=1))
    listed(monkeypatch, a=noted(ran, "a"), b=noted(ran, "b"))
    seen = spy(monkeypatch)
    ring(client())
    burst()
    assert ran == [
        ("a", "first", "running", "a"),
        ("b", "first", "running", "b"),
        ("a", "second", "running", "a"),
        ("b", "second", "running", "b"),
    ]
    assert seen == [{"first": ("done", "b"), "second": ("queued", None)}]
    assert statuses() == {"first": ("done", "b"), "second": ("done", "b")}
    assert (failed_jobs(), asyncio.run(_left(TASK))) == (0, 0)


def test_a525_a_job_that_lost_its_audit_rings_and_the_second_is_taken(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A525 (4): пока идёт «a» первого, второе соединение — «в работе → на паузе»: на границе записи
    нет, первый «на паузе», этап «a»; после конца задачи — звонок, второй взят."""
    paused: list[int] = []

    async def pause_first(work: Work) -> Ended:
        if not paused:
            paused.append(work.audit)
            other = build_engine("pause", url=dbtools.own_url())
            try:
                async with AsyncSession(other, expire_on_commit=False) as session:
                    found = await session.get_one(Audit, work.audit)
                    await change_status(session, found, "paused")
                    await session.commit()
            finally:
                await other.dispose()
        return Ended.DONE

    seed(audit("first"), audit("second", minute=1))
    listed(monkeypatch, a=pause_first, b=done)
    seen = spy(monkeypatch)
    ring(client())
    burst()
    assert seen == [{"first": ("paused", "a"), "second": ("queued", None)}]
    assert statuses() == {"first": ("paused", "a"), "second": ("done", "b")}


def test_a526_a_stage_failure_leaves_no_text_in_the_base_redis_or_log(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A526 (1): «b» бросает исключение с меткой — «остановлен сбоем», причина «этап b: сбой
    ValueError»; метки нет в базе, Redis (с распаковкой `rq:results:*`) и журнале; задача rq — без
    сбоя; ждущий взят следующим звонком."""
    mark = secrets.token_hex(16)
    failed: list[int] = []

    async def fails_once(work: Work) -> Ended:
        if not failed:
            failed.append(work.audit)
            raise ValueError(mark)
        return Ended.DONE

    seed(audit("first"), audit("second", minute=1))
    listed(monkeypatch, a=done, b=fails_once)
    ring(client())
    with caplog.at_level(logging.INFO):
        burst()
    assert statuses() == {"first": ("failed", "b"), "second": ("done", "b")}
    assert asyncio.run(reason(failed[0])) == "этап b: сбой ValueError"
    assert any(line.startswith("этап b: сбой ValueError") for line in log_lines(caplog))
    assert mark not in asyncio.run(everything())
    assert mark.encode() not in redis_text()
    assert mark not in caplog.text
    assert failed_jobs() == 0


def test_a526_a_task_engine_that_cannot_log_in_is_a_log_line_by_class(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A526 (3): движок задачи — с неверным паролем и меткой в имени пользователя; звонок — в
    журнале имя класса, метки нет нигде; задача rq — без сбоя; аудит «в очереди», звонка в конце
    нет."""
    mark = "u" + secrets.token_hex(12)
    url = make_url(dbtools.own_url()).set(username=mark, password=secrets.token_hex(12))
    seed(audit("first"))
    address = url.render_as_string(hide_password=False)
    monkeypatch.setattr(config, "storage", config.StorageSettings(database_url=address))
    seen = spy(monkeypatch)
    ring(client())
    with caplog.at_level(logging.INFO):
        burst()
    [said] = log_lines(caplog)
    assert re.fullmatch(r"задача аудита: сбой \w+", said), said
    assert mark not in caplog.text
    assert mark not in asyncio.run(everything())
    assert mark.encode() not in redis_text()
    assert (statuses(), seen, failed_jobs()) == ({"first": ("queued", None)}, [], 0)


async def waits(work: Work) -> Ended:
    await asyncio.sleep(3600)
    return Ended.DONE


async def counts(work: Work) -> Ended:
    while True:
        pass


async def queries(work: Work) -> Ended:
    """Запрос к базе движком задачи дольше срока задачи: потолок застаёт его в полёте. Срок запроса
    конечный — сервер кончит его сам, и «соединений задачи 0» сверяется в окне `_left`."""
    async with AsyncSession(work.engine) as session:
        await session.execute(text("SELECT pg_sleep(3.5)"))
    return Ended.DONE


@pytest.mark.parametrize("endless", [waits, counts, queries], ids=["waits", "counts", "queries"])
def test_a526_the_task_ceiling_stops_the_audit_with_its_stage_in_a_new_loop(
    monkeypatch: pytest.MonkeyPatch, endless: Run
) -> None:
    """A526 (4): вместо звонка — `RUN_AUDIT` со сроком задачи 2 с; «b» ждёт без конца (отдельно —
    ответа базы на запрос в полёте), отдельно — считает без конца: «остановлен сбоем», этап «b»,
    причина «этап b: срок задачи вышел»; задача rq — без сбоя, реестр упавших пуст; соединений
    задачи после её конца — 0. Второй ждёт — после исхода звонок (Р9): в миг звонка другое
    соединение видит «остановлен сбоем»."""
    seed(audit("first"), audit("second", minute=1))
    listed(monkeypatch, a=done, b=endless)
    seen = spy(monkeypatch)
    audit_queue(client()).enqueue(
        RUN_AUDIT, job_id=job(1), job_timeout=2, result_ttl=0, failure_ttl=FAILED_TTL_SECONDS
    )
    burst(max_jobs=1)
    number = asyncio.run(state())["first"][0]
    assert statuses() == {"first": ("failed", "b"), "second": ("queued", None)}
    assert seen == [{"first": ("failed", "b"), "second": ("queued", None)}]
    assert asyncio.run(reason(number)) == "этап b: срок задачи вышел"
    assert (failed_jobs(), asyncio.run(_left(TASK))) == (0, 0)


def test_a_ceiling_outcome_that_cannot_be_written_is_a_log_line_by_class(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Исход потолка не записан (Р6): запись подменена отказом с меткой — строка журнала «задача
    аудита: исход потолка не записан: RuntimeError», метки нет; аудит «в работе», этап «b»; задача
    rq — без сбоя; соединений задачи после её конца — 0."""
    mark = secrets.token_hex(16)

    async def broken(*args: object) -> None:
        raise RuntimeError(mark)

    seed(audit("first"))
    listed(monkeypatch, a=done, b=waits)
    monkeypatch.setattr(jobs, "_write_ceiling", broken)
    audit_queue(client()).enqueue(
        RUN_AUDIT, job_id=job(1), job_timeout=2, result_ttl=0, failure_ttl=FAILED_TTL_SECONDS
    )
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.worker"):
        burst(max_jobs=1)
    assert log_lines(caplog)[-1] == "задача аудита: исход потолка не записан: RuntimeError"
    assert mark not in caplog.text
    assert statuses() == {"first": ("running", "b")}
    assert (failed_jobs(), asyncio.run(_left(TASK))) == (0, 0)


def test_the_task_ceiling_writes_nothing_when_another_job_holds_the_audit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Охрана `hold` у исхода потолка (план, L332: «держит ли»): в «b» другим соединением — «в
    работе → на паузе → в очереди» и захват номером `job(2)`, затем «b» ждёт без конца; срок задачи
    2 с — записи нет: аудит «в работе» за `job(2)`, этап «b», причины нет; задача rq — без сбоя,
    реестр упавших пуст; соединений задачи после её конца — 0."""
    taken_by_other: list[int | None] = []

    async def taken_away(work: Work) -> Ended:
        other = build_engine("steal", url=dbtools.own_url())
        try:
            for status in ("paused", "queued"):
                async with AsyncSession(other, expire_on_commit=False) as session:
                    found = await session.get_one(Audit, work.audit)
                    await change_status(session, found, status)
                    await session.commit()
            taken_by_other.append((await take(other, job(2))).number)
        finally:
            await other.dispose()
        await asyncio.sleep(3600)
        return Ended.DONE

    seed(audit("first"))
    listed(monkeypatch, a=done, b=taken_away)
    audit_queue(client()).enqueue(
        RUN_AUDIT, job_id=job(1), job_timeout=2, result_ttl=0, failure_ttl=FAILED_TTL_SECONDS
    )
    burst(max_jobs=1)
    number, status, holder, stage, _ = asyncio.run(state())["first"]
    assert (taken_by_other, status, holder, stage) == ([number], "running", job(2), "b")
    assert asyncio.run(reason(number)) is None
    assert (failed_jobs(), asyncio.run(_left(TASK))) == (0, 0)


def test_a526_the_soft_deadline_out_during_a_stops_the_job_audit_before_b(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A526 (2) через `SimpleWorker`: мягкий срок подставлен 0,2 с, «a» идёт 0,3 с — на границе
    «остановлен сбоем», этап «b», причина «этап b: мягкий срок вышел», «b» не начат; задача rq —
    без сбоя; соединений задачи после её конца — 0."""
    ran: list[tuple[Any, ...]] = []

    async def slow(work: Work) -> Ended:
        await asyncio.sleep(0.3)
        return Ended.DONE

    seed(audit("first"))
    listed(monkeypatch, a=slow, b=noted(ran, "b"))
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 0.2)
    ring(client())
    burst()
    number = asyncio.run(state())["first"][0]
    assert (statuses(), ran) == ({"first": ("failed", "b")}, [])
    assert asyncio.run(reason(number)) == "этап b: мягкий срок вышел"
    assert (failed_jobs(), asyncio.run(_left(TASK))) == (0, 0)


def test_a526_the_soft_deadline_in_a_job_counts_from_this_claim_not_from_the_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A526 (2), продолженный, через `SimpleWorker`: время первого захвата — сутки назад, этап «a»,
    срок — минута: «готов»."""
    day_ago = datetime.now(UTC) - timedelta(days=1)
    seed(audit("first", started_at=day_ago, stage="a", job_id=job(9)))
    listed(monkeypatch, a=done, b=done)
    monkeypatch.setattr(stages, "SOFT_DEADLINE_SECONDS", 60.0)
    ring(client())
    burst()
    assert statuses() == {"first": ("done", "b")}


def test_a527_a_stopped_stage_returns_the_audit_and_the_next_claim_starts_with_a(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A527 (1): «a» видит флаг остановки и возвращает «остановлен» — «в работе → в очереди», этап
    «a» и время первого захвата прежние; звонок после фиксации: в миг звонка другое соединение
    видит «в очереди»; следующий захват начинает с «a»."""
    ran: list[tuple[Any, ...]] = []

    async def stops(work: Work) -> Ended:
        stop._requested.set()
        return Ended.STOPPED

    seed(audit("first"))
    listed(monkeypatch, a=stops, b=done)
    seen = spy(monkeypatch)
    ring(client())
    burst(max_jobs=1)
    first_claim = asyncio.run(state())["first"][4]
    assert seen == [{"first": ("queued", "a")}]
    assert first_claim is not None
    stop._requested.clear()
    listed(monkeypatch, a=noted(ran, "a"), b=noted(ran, "b"))
    burst(max_jobs=1)
    assert ran == [("a", "first", "running", "a"), ("b", "first", "running", "b")]
    assert statuses() == {"first": ("done", "b")}
    assert asyncio.run(state())["first"][4] == first_claim


def test_a527_a_stop_after_a_returns_the_audit_at_the_boundary_with_b(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A527 (2): флаг остановки ставится, когда «a» кончен, — на границе этап «b», «в очереди»,
    звонок; следующий захват начинает с «b»."""
    ran: list[tuple[Any, ...]] = []

    async def then_stop(work: Work) -> Ended:
        stop._requested.set()
        return Ended.DONE

    seed(audit("first"))
    listed(monkeypatch, a=then_stop, b=noted(ran, "b"))
    seen = spy(monkeypatch)
    ring(client())
    burst(max_jobs=1)
    assert (seen, ran) == ([{"first": ("queued", "b")}], [])
    stop._requested.clear()
    burst(max_jobs=1)
    assert ran == [("b", "first", "running", "b")]
    assert statuses() == {"first": ("done", "b")}


def test_a528_the_empty_battle_list_fails_the_audit_in_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A528 (1). При явно пустом списке звонок завершает аудит с полной причиной отказа."""
    listed(monkeypatch)
    assert stages.STAGES == ()
    seed(audit("first"))
    ring(client())
    burst()
    number = asyncio.run(state())["first"][0]
    assert statuses() == {"first": ("failed", None)}
    assert asyncio.run(reason(number)) == "этапов аудита ещё нет"


def test_a528_empty_list_fails_a_continued_audit_through_simple_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A528. Продолженный аудит сохраняет этап и время начала при отказе через очередь."""
    started = datetime.now(UTC) - timedelta(days=1)
    listed(monkeypatch)
    assert stages.STAGES == ()
    seed(audit("first", started_at=started, stage="verify", job_id=job(9)))
    before = asyncio.run(state())["first"]
    number = before[0]
    assert before == (number, "queued", job(9), "verify", started)

    task = ring(client())
    burst()

    assert asyncio.run(state()) == {"first": (number, "failed", task.id, "verify", started)}
    assert asyncio.run(reason(number)) == "этапов аудита ещё нет"
    assert failed_jobs() == 0


def test_a528_a_stage_not_in_the_list_fails_the_audit_in_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A528 (2): этапы «a» и «b», в строке аудита — этап «z»; звонок — «остановлен сбоем»,
    причина «этап z: нет в списке этапов»."""
    day_ago = datetime.now(UTC) - timedelta(days=1)
    seed(audit("first", started_at=day_ago, stage="z", job_id=job(9)))
    listed(monkeypatch, a=done, b=done)
    ring(client())
    burst()
    number = asyncio.run(state())["first"][0]
    assert statuses() == {"first": ("failed", "z")}
    assert asyncio.run(reason(number)) == "этап z: нет в списке этапов"


def test_a_ring_without_waiting_audits_is_a_log_line_and_rings_nothing(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Звонок без ждущих: строка журнала словами захвата, звонка в конце нет, задача rq — без
    сбоя, соединений задачи после конца — 0."""
    seen = spy(monkeypatch)
    ring(client())
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.worker"):
        burst()
    assert log_lines(caplog) == ["задача аудита: в очереди нет ждущих аудитов"]
    assert (seen, failed_jobs(), asyncio.run(_left(TASK))) == ([], 0, 0)


def test_an_empty_claim_with_busy_slots_rings_nothing_and_the_waiting_one_waits(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Пустой захват при ждущих (Р9; спека, «Двойное действие»: лишний звонок — пустой исход): все
    N слотов (умолчание набора) заняты аудитами чужих задач, один ждёт; звонок — строка журнала
    «слотов нет: в работе N из N», звонка в конце нет, ждущий «в очереди», задача rq — без сбоя."""
    now = datetime.now(UTC)
    busy = [
        audit(f"b{n}", status="running", job_id=job(10 + n), started_at=now)
        for n in range(1, N + 1)
    ]
    seed(*busy, audit("waiting", minute=1))
    seen = spy(monkeypatch)
    ring(client())
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.worker"):
        burst()
    assert log_lines(caplog) == [f"задача аудита: слотов нет: в работе {N} из {N}"]
    assert (seen, statuses()["waiting"], failed_jobs()) == ([], ("queued", None), 0)


def test_a_failed_ring_at_the_end_is_a_log_line_and_the_job_ends_without_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Звонок в конце упал — строка журнала с именем класса, без текста ошибки; задача rq — без
    сбоя; второй аудит ждёт следующего события."""
    mark = secrets.token_hex(16)

    def broken(connection: Redis) -> Job:
        raise ConnectionError(mark)

    seed(audit("first"), audit("second", minute=1))
    listed(monkeypatch, a=done, b=done)
    monkeypatch.setattr(jobs, "ring", broken)
    ring(client())
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.worker"):
        burst()
    assert log_lines(caplog)[-1] == "задача аудита: звонок не прошёл: ConnectionError"
    assert mark not in caplog.text
    assert statuses() == {"first": ("done", "b"), "second": ("queued", None)}
    assert failed_jobs() == 0
