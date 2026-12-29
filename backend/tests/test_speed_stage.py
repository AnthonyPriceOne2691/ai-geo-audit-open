"""Этап скорости по выборке (A1069–A1074): порядок замеров, запись после каждого, проходы, стоп с
тревогой, сверка задачи и предел этапа. Google — подделка Ч4.8а, база и Redis — настоящие; часы и
пауза этапа — подмены модуля, тест их не ждёт."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import dbtools
import pytest
import redis
import redistools
from hang_guard import no_hang, watch_of
from psi_fakes import Google, K, Reply, google_error, install_google, ok, psi_set, refused
from pydantic import SecretStr
from speed_sample import DOMAIN, JOB, OTHER_JOB, execute, fetch, rows, started, steps
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_alerts_queue import use

from ai_geo_audit import alerts
from ai_geo_audit.audits.closing import fail_step
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.steps import claim_step
from ai_geo_audit.speed import stage, store
from ai_geo_audit.speed.psi import psi_client
from ai_geo_audit.speed.stage import StageEnd, close_unmeasured, measure_sample

Pages = list[tuple[str, str]]


def listed(*paths: str) -> Pages:
    """Пары «путь — адрес» страниц сайта аудита."""
    return [(path, f"https://{DOMAIN}{path}") for path in paths]


PAGES = listed("/a", "/b", "/c")
WAYS = ("mobile", "desktop")
DONE = StageEnd("done", "кончен")
HALTED = StageEnd("released", "отпущен: воркер останавливается", reason="воркер останавливается")
#: Ответы Google: негодная форма, отказ ключа, суточная и минутная квота.
FORM = ok({})
BAD_KEY = refused(
    400, google_error(400, "INVALID_ARGUMENT", "API key not valid.", "API_KEY_INVALID")
)
DAY, MINUTE = (
    refused(
        429,
        google_error(429, "RESOURCE_EXHAUSTED", f"Quota exceeded: limit 'Queries per {span}' of x"),
    )
    for span in ("day", "minute")
)
KEY_WORDS = "ключ PageSpeed не принят Google"
DAY_WORDS = "квота PageSpeed на сутки исчерпана"
MINUTE_WORDS = "квота PageSpeed в минуту исчерпана"
FORM_WORDS = "ответ PageSpeed не той формы"
NO_KEY = "ключ PageSpeed Insights не задан: впишите его в настройках или в окружение сервера"
PAUSE = "UPDATE audits SET status = 'paused' WHERE id = 10"
RESUME = "UPDATE audits SET status = 'running' WHERE id = 10"
CANCEL = "UPDATE audits SET status = 'cancelled' WHERE id = 10"
#: Открытые попытки старше на столько секунд по часам базы; срок ответа теста — 120 с и запас 10.
AGE = (
    "UPDATE audit_steps SET created_at = created_at - make_interval(secs => $1)"
    " WHERE status = 'running'"
)
IDLE = (
    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
    " AND backend_type = 'client backend' AND state LIKE 'idle in transaction%'"
)


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: часы этапа стоят, и порча паузы или прохода, что не
    кончается, падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


@dataclass
class Bench:
    """Этап на настоящей базе: фабрика сессий, Google, исходящие тревог; паузы между проходами — с
    числом запросов до каждой, части одной паузы сложены; часы — стоят, пока их не двинет тест;
    `stopping` — просили ли воркер остановиться."""

    engine: AsyncEngine
    google: Google
    outbox: redis.Redis
    pauses: list[tuple[float, int]] = field(default_factory=list)
    now: float = 1000.0
    stopping: bool = False

    def session(self) -> AsyncSession:
        return AsyncSession(self.engine, expire_on_commit=False)

    async def sleep(self, seconds: float) -> None:
        before, asked = 0.0, len(self.google.requests)
        if self.pauses and self.pauses[-1][1] == asked:
            before, _ = self.pauses.pop()
        self.pauses.append((before + seconds, asked))
        self.now += seconds

    async def run(self, pages: Pages = PAGES, audit: object = 10, job: object = JOB) -> StageEnd:
        async with psi_client() as client:
            return await measure_sample(
                self.session, audit, job, pages, client=client, stopping=lambda: self.stopping
            )

    async def close(self, reason: str, job: str = JOB) -> StageEnd:
        return await close_unmeasured(
            self.session, 10, job, PAGES, reason, stopping=lambda: self.stopping
        )

    def alarms(self) -> list[str]:
        """Тексты тревог, старые — первыми."""
        found = self.outbox.lrange(alerts.OUTBOX, 0, -1)
        return [json.loads(raw)["text"] for raw in reversed(found)]

    def asked(self) -> list[str]:
        """Запросы по порядку: «стратегия:путь»."""
        return [line.replace(f"https://{DOMAIN}", "") for line in self.google.asked]


@pytest.fixture
def bench(
    committed: AsyncEngine, master_file: object, redis_url: str, monkeypatch: pytest.MonkeyPatch
) -> Bench:
    use(monkeypatch, redis_url)
    psi_set(monkeypatch, key=SecretStr(K))
    made = Bench(committed, install_google(monkeypatch), redistools.client(redistools.session_db()))
    monkeypatch.setattr(stage, "_clock", lambda: made.now)
    monkeypatch.setattr(stage, "_sleep", made.sleep)
    return made


def measured(*paths: str, strategy: str = "mobile") -> list[tuple[Any, ...]]:
    """Строки измеренных страниц."""
    return [(path, strategy, "measured", None, None, "env") for path in paths]


def unasked(kind: str, reason: str, *paths: str) -> list[tuple[Any, ...]]:
    """Строки страниц, которых Google не спрашивали: ключа у строки нет."""
    return [(p, "mobile", "failed", kind, f"не измерялась: {reason}", None) for p in paths]


def stops(caplog: pytest.LogCaptureFixture) -> list[tuple[Any, ...]]:
    """Записи `psi-stop`: уровень, аудит, вид, причина, замеров без строки."""
    return [
        (r.levelname, *(getattr(r, name) for name in ("audit", "kind", "reason", "left")))
        for r in caplog.records
        if r.message == "psi-stop"
    ]


NOT_ITS_PAGE = "страница № 2 выборки: путь — не путь её адреса на домене аудита или длиннее"
UNFIT: dict[str, tuple[object, object, tuple[object, str], str]] = {
    "other-host": (10, JOB, ("/a", "https://other.example/a"), NOT_ITS_PAGE),
    "other-path": (10, JOB, ("/a", f"https://{DOMAIN}/b"), NOT_ITS_PAGE),
    "path-2041": (10, JOB, *listed("/" + "a" * 2040), NOT_ITS_PAGE),
    "path-nul": (10, JOB, *listed("/a\x00"), NOT_ITS_PAGE),
    "path-none": (10, JOB, (None, f"https://{DOMAIN}/a"), NOT_ITS_PAGE),
    "url-2060": (
        10,
        JOB,
        *listed("/" + "a" * 2039),
        "страница № 2 выборки: адрес замера длиннее 2048 байт",
    ),
    "audit-text": ("1", JOB, PAGES[1], "номер аудита не целое число"),
    "job": (10, "job-1", PAGES[1], "номер задачи не по образцу"),
    "audit-absent": (99, JOB, PAGES[1], "аудита № 99 нет — перечитайте аудиты"),
}


@pytest.mark.parametrize(("audit", "job", "page", "words"), list(UNFIT.values()), ids=list(UNFIT))
async def test_a1069_unfit_input_is_refused_before_any_request(
    bench: Bench, audit: object, job: object, page: tuple[Any, str], words: str
) -> None:
    """A1069: чужой хост, не тот путь, длинный путь и адрес, NUL, номер аудита и задачи не по
    форме, аудита нет — отказ словами: ни запроса, ни шага, ни стратегий; транзакция вызывающего
    жива."""
    await started()
    async with dbtools.caller_session(bench.engine) as caller:
        await dbtools.write_z(caller)
        with pytest.raises(AuditRefusedError) as refusal:
            await bench.run([PAGES[0], page], audit, job)
        await caller.commit()
        kept = await dbtools.z_rows(caller)
    assert (str(refusal.value).startswith(words), kept, bench.asked()) == (True, 1, [])
    assert (await steps(10), await fetch("SELECT speed_strategies FROM audits")) == ([], [(None,)])


async def test_a1069_pages_then_strategies_and_a_second_run_asks_nothing(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1069: две стратегии, три страницы — шесть запросов по страницам, у страницы телефон, затем
    компьютер; шесть строк и шагов; этап снова — без запросов, строки прежние. Страница, названная
    дважды, меряется раз."""
    psi_set(monkeypatch, strategies_text="desktop,mobile")
    await started()
    first = await bench.run([*PAGES, PAGES[0]])
    made, order = await rows(10), [f"{way}:{p}" for p in ("/a", "/b", "/c") for way in WAYS]
    again = await bench.run()
    assert (first, again, bench.asked(), bench.pauses) == (DONE, DONE, order, [])
    assert [f"{row[1]}:{row[0]}" for row in made] == order
    assert ({row[2] for row in made}, await rows(10)) == ({"measured"}, made)
    assert await steps(10) == [(target, 1, "done", "") for target in order]


async def test_a1070_without_a_key_every_page_is_not_measured(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1070: ключа нет — ни одного запроса, у каждой страницы строка с причиной, шаги «сделан»,
    этап кончен; это не стоп: ни записи `psi-stop`, ни тревоги."""
    psi_set(monkeypatch, key=SecretStr(""))
    await started()
    assert (await bench.run(), bench.asked()) == (DONE, [])
    assert await rows(10) == unasked("key_missing", NO_KEY, "/a", "/b", "/c")
    assert [step[1:3] for step in await steps(10)] == [(1, "done")] * 3
    assert (stops(caplog), bench.alarms()) == ([], [])


async def test_a1070_one_bad_form_does_not_stop(bench: Bench) -> None:
    """A1070: ответы не той формы через один — строки «не измерена», прочие измерены, запросов
    столько, сколько страниц: счёт подряд сбрасывает измеренная."""
    bench.google.serve(FORM, ok(), FORM, ok())
    await started()
    assert await bench.run(listed("/a", "/b", "/c", "/d")) == DONE
    found = await rows(10)
    assert [(row[0], row[2], row[3]) for row in found] == [
        ("/a", "failed", "form"),
        ("/b", "measured", None),
        ("/c", "failed", "form"),
        ("/d", "measured", None),
    ]
    assert found[0][4].startswith(f"не измерена: {FORM_WORDS}: lighthouseResult; пришло: ")
    assert (len(bench.google.requests), bench.alarms()) == (4, [])


async def test_a1070_two_bad_forms_in_a_row_close_the_rest(
    bench: Bench, caplog: pytest.LogCaptureFixture
) -> None:
    """A1070: два ответа не той формы подряд — запросов больше нет, остальные закрыты строками, одна
    запись ERROR и одна тревога «СБОЙ»; паузы нет — этап кончен."""
    bench.google.serve(FORM)
    await started()
    assert (await bench.run(), len(bench.google.requests)) == (DONE, 2)
    found = await rows(10)
    assert [row[3] for row in found] == ["form"] * 3
    assert found[2:] == unasked("form", FORM_WORDS, "/c")
    assert stops(caplog) == [("ERROR", 10, "form", FORM_WORDS, 1)]
    ((alarm),) = bench.alarms()
    assert alarm.startswith("[ai-geo-audit · dev] СБОЙ: замер скорости остановлен\n")
    assert "Что делать: поправить разбор ответа PageSpeed" in alarm


STOPS: dict[str, tuple[Reply, str, str, str, str]] = {
    "key": (BAD_KEY, "key", KEY_WORDS, "СБОЙ", "поправить ключ PageSpeed Insights"),
    "quota-day": (DAY, "quota_day", DAY_WORDS, "ВНИМАНИЕ", "дождаться сброса суточной квоты"),
}


@pytest.mark.parametrize(
    ("reply", "kind", "reason", "level", "todo"), list(STOPS.values()), ids=list(STOPS)
)
async def test_a1071_a_stop_leaves_the_rest_for_the_next_run(
    bench: Bench,
    caplog: pytest.LogCaptureFixture,
    reply: Reply,
    kind: str,
    reason: str,
    level: str,
    todo: str,
) -> None:
    """A1071: отказ ключа и суточная квота на второй странице — запросов больше нет: у неё «не
    удался (повтор поможет)» без строки, у третьей — ни шага, ни строки; запись ERROR и одна
    тревога с номером аудита, видом, причиной и счётом, без ключа и домена. Этап снова меряет
    оставшееся."""
    bench.google.serve(ok(), reply, ok())
    await started()
    end = await bench.run()
    assert end == StageEnd("stopped", f"стоп: {reason}", kind, reason, 2)
    assert (await rows(10), bench.asked()) == (measured("/a"), ["mobile:/a", "mobile:/b"])
    assert await steps(10) == [("mobile:/a", 1, "done", ""), ("mobile:/b", 1, "failed", reason)]
    assert stops(caplog) == [("ERROR", 10, kind, reason, 2)]
    ((alarm),) = bench.alarms()
    assert alarm.startswith(f"[ai-geo-audit · dev] {level}: замер скорости остановлен\n")
    for line in ("аудит № 10", f"вид: {kind}", f"причина: {reason}", "замеров без строки: 2"):
        assert f"\n{line}\n" in alarm
    assert f"Что делать: {todo}" in alarm
    assert (K in alarm, DOMAIN in alarm) == (False, False)
    assert await bench.run() == DONE
    assert (bench.asked()[2:], await rows(10)) == (
        ["mobile:/b", "mobile:/c"],
        measured("/a", "/b", "/c"),
    )


async def test_a1071_close_unmeasured_closes_the_rest_with_the_reason(bench: Bench) -> None:
    """A1071: после стопа остаток закрыт его причиной — строки и шаги «сделан» у обеих страниц;
    этап снова — без запросов."""
    bench.google.serve(ok(), DAY)
    await started()
    end = await bench.run()
    assert (await bench.close(end.reason), await bench.run()) == (DONE, DONE)
    assert await rows(10) == measured("/a") + unasked("quota_day", DAY_WORDS, "/b", "/c")
    assert [step[:3] for step in await steps(10)] == [
        ("mobile:/a", 1, "done"),
        ("mobile:/b", 1, "failed"),
        ("mobile:/b", 2, "done"),
        ("mobile:/c", 1, "done"),
    ]
    assert len(bench.google.requests) == 2


async def test_a1071_close_unmeasured_of_another_job_writes_nothing(bench: Bench) -> None:
    """A1071: закрытие остатка с номером другого захвата — «отпущен», записи нет. Причина не из
    причин стопа — отказ."""
    bench.google.serve(ok(), DAY)
    await started()
    await bench.run()
    before = (await rows(10), await steps(10))
    words = "аудит № 10 держит другая задача"
    assert await bench.close(DAY_WORDS, OTHER_JOB) == StageEnd(
        "released", f"отпущен: {words}", reason=words
    )
    with pytest.raises(AuditRefusedError, match="причина закрытия — причина стопа"):
        await bench.close("просто так")
    assert (await rows(10), await steps(10)) == before


async def test_a1071_a_stop_on_the_last_attempt_writes_the_row(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1071: попытка одна — у страницы с отказом строка «не измерена», шаг «сделан»; этап снова —
    один запрос, оставшаяся страница."""
    psi_set(monkeypatch, attempts=1)
    bench.google.serve(ok(), DAY, ok())
    await started()
    end = await bench.run()
    failed = ("/b", "mobile", "failed", "quota_day", f"не измерена: {DAY_WORDS}", "env")
    assert (end.state, end.left, await rows(10)) == ("stopped", 1, [*measured("/a"), failed])
    assert await steps(10) == [(f"mobile:{path}", 1, "done", "") for path in ("/a", "/b")]
    assert (await bench.run(), bench.asked()[2:]) == (DONE, ["mobile:/c"])


async def test_a1071_an_alarm_that_did_not_go_changes_nothing(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1071: ключ не принят на первой странице, тревога не поставилась — итог тот же, исключения
    наружу нет; запрос один, строк нет, шаг — только у первой."""
    monkeypatch.setattr(alerts, "queue_alert", lambda *args: False)
    bench.google.serve(BAD_KEY)
    await started()
    assert await bench.run() == StageEnd("stopped", f"стоп: {KEY_WORDS}", "key", KEY_WORDS, 3)
    assert (bench.asked(), await rows(10)) == (["mobile:/a"], [])
    assert await steps(10) == [("mobile:/a", 1, "failed", KEY_WORDS)]


async def test_a1072_passes_with_a_pause_between_them(bench: Bench) -> None:
    """A1072: минутная квота дважды, затем ответ — измерена с третьей попытки; пауза — между
    проходами, не между страницами; запросов пять."""
    bench.google.serve(ok(), MINUTE, ok(), MINUTE, ok())
    await started()
    assert await bench.run() == DONE
    assert await rows(10) == measured("/a", "/c", "/b")
    assert bench.pauses == [(60, 3), (60, 4)]
    assert bench.asked() == [f"mobile:{path}" for path in ("/a", "/b", "/c", "/b", "/b")]
    assert [step[1:] for step in await steps(10) if step[0] == "mobile:/b"] == [
        (1, "failed", MINUTE_WORDS),
        (2, "failed", MINUTE_WORDS),
        (3, "done", ""),
    ]


async def test_a1072_attempts_end_with_a_row(bench: Bench) -> None:
    """A1072: минутная квота три раза — строка «попытки кончились», паузы после последней нет."""
    bench.google.serve(ok(), MINUTE, ok(), MINUTE, MINUTE)
    await started()
    assert await bench.run() == DONE
    ended = f"попытки кончились: {MINUTE_WORDS}"
    assert (await rows(10))[-1] == ("/b", "mobile", "failed", "quota", ended, "env")
    assert (len(bench.google.requests), len(bench.pauses)) == (5, 2)


async def test_a1073_a_crash_keeps_what_was_measured(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1073: процесс упал после фиксации второй страницы — второй этап меряет только третью."""
    calls = iter([bench.now] * 3)
    monkeypatch.setattr(stage, "_clock", lambda: next(calls))
    await started()
    with pytest.raises(RuntimeError):
        await bench.run()
    assert await rows(10) == measured("/a", "/b")
    monkeypatch.setattr(stage, "_clock", lambda: bench.now)
    assert (await bench.run(), bench.asked()[2:]) == (DONE, ["mobile:/c"])
    assert await rows(10) == measured("/a", "/b", "/c")


async def abandoned(bench: Bench, *, closed: bool) -> None:
    """Попытка первой страницы, брошенная убитым воркером; закрыта ли она «повтор поможет»."""
    async with bench.session() as session, session.begin():
        claim = await claim_step(session, 10, "speed", "mobile:/a")
        if closed:
            await fail_step(session, claim.number, "исполнитель пропал", failure="retry")


async def test_a1073_an_abandoned_attempt_is_measured_by_the_next_one(bench: Bench) -> None:
    """A1073: брошенная попытка закрыта «повтор поможет» — меряет попытка 2, строка одна."""
    await started()
    await abandoned(bench, closed=True)
    assert (await bench.run(), await rows(10)) == (DONE, measured("/a", "/b", "/c"))
    assert [step[1:3] for step in await steps(10)][:2] == [(1, "failed"), (2, "done")]


async def test_a1073_an_open_attempt_past_its_limit_is_taken_again(bench: Bench) -> None:
    """A1073: попытка убитого воркера старше срока ответа с запасом — закрыта «ответа нет», меряет
    попытка 2, ожидания нет."""
    await started()
    await abandoned(bench, closed=False)
    await execute(AGE, 131)
    assert (await bench.run(), await rows(10)) == (DONE, measured("/a", "/b", "/c"))
    assert (await steps(10))[:2] == [
        ("mobile:/a", 1, "failed", "ответа нет за 130 с"),
        ("mobile:/a", 2, "done", ""),
    ]
    assert bench.pauses == []


async def test_a1073_a_fresh_open_attempt_is_waited_for(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1073: открытая попытка моложе срока с запасом — не запрашивается и не пропускается: этап
    меряет остальное, ждёт и берёт её снова, когда срок вышел."""

    async def older(seconds: float) -> None:
        await bench.sleep(seconds)
        await execute(AGE, seconds)

    monkeypatch.setattr(stage, "_sleep", older)
    await started()
    await abandoned(bench, closed=False)
    await execute(AGE, 120)
    assert (await bench.run(), await rows(10)) == (DONE, measured("/b", "/c", "/a"))
    assert (bench.asked(), bench.pauses) == (["mobile:/b", "mobile:/c", "mobile:/a"], [(60, 2)])


async def test_a1073_an_answer_of_the_open_attempt_is_not_asked_again(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1073: пока этап ждал, ответ открытой попытки записан — второго запроса за него нет."""
    await started()
    async with bench.session() as session, session.begin():
        claim = await claim_step(session, 10, "speed", "mobile:/a")

    async def answered(seconds: float) -> None:
        await bench.sleep(seconds)
        if bench.pauses == [(5, 0)]:
            await execute(
                "UPDATE audit_steps SET status = 'done', result = '{}',"
                " finished_at = now() WHERE id = $1",
                claim.number,
            )

    monkeypatch.setattr(stage, "_sleep", answered)
    assert (await bench.run(listed("/a")), bench.asked()) == (DONE, [])


async def test_a1073_the_rest_waits_for_an_open_attempt(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1073: закрытие остатка открытую попытку не трогает, пока срок ответа не вышел, — взгляд раз
    в 5 с; вышел — строка «не измерялась». Остановка воркера ожидание кончает."""

    async def older(seconds: float) -> None:
        await bench.sleep(seconds)
        await execute(AGE, seconds)

    monkeypatch.setattr(stage, "_sleep", older)
    await started()
    await abandoned(bench, closed=False)
    await execute(AGE, 121)
    bench.stopping = True
    assert (await bench.close(DAY_WORDS), bench.pauses) == (HALTED, [])
    assert await rows(10) == unasked("quota_day", DAY_WORDS, "/b", "/c")
    bench.stopping = False
    assert (await bench.close(DAY_WORDS), bench.pauses) == (DONE, [(10, 0)])
    assert await rows(10) == unasked("quota_day", DAY_WORDS, "/b", "/c", "/a")
    assert bench.asked() == []


async def test_attempts_eaten_by_crashes_end_with_a_row(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Попытки кончились обрывами — строка «не измерялась» без запроса: иначе страница осталась бы
    без строки навсегда."""
    psi_set(monkeypatch, attempts=1)
    await started()
    await abandoned(bench, closed=True)
    assert await bench.run() == DONE
    lost = "попытки кончились, ответ PageSpeed до записи не дошёл"
    assert await rows(10) == unasked("network", lost, "/a") + measured("/b", "/c")
    assert bench.asked() == ["mobile:/b", "mobile:/c"]


PAUSED = "аудит № 10 сейчас «на паузе»"


async def test_a1073_a_pause_between_pages_releases_the_stage(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1073: после первой страницы аудит «на паузе» — запросов больше нет, у остальных ни шага, ни
    строки, итог «отпущен» со словами сверки."""
    original: Callable[..., Awaitable[None]] = stage._close

    async def then_pause(*args: Any, **kwargs: Any) -> None:
        await original(*args, **kwargs)
        await execute(PAUSE)

    monkeypatch.setattr(stage, "_close", then_pause)
    await started()
    assert await bench.run() == StageEnd("released", f"отпущен: {PAUSED}", reason=PAUSED)
    assert (bench.asked(), await rows(10)) == (["mobile:/a"], measured("/a"))
    assert await steps(10) == [("mobile:/a", 1, "done", "")]


async def test_a1073_another_job_holds_the_audit(bench: Bench) -> None:
    """A1073: номер другого захвата — ни запроса, ни шага, ни стратегий аудита."""
    await started()
    words = "аудит № 10 держит другая задача"
    assert await bench.run(job=OTHER_JOB) == StageEnd("released", f"отпущен: {words}", reason=words)
    assert (bench.asked(), await steps(10)) == ([], [])
    assert await fetch("SELECT speed_strategies FROM audits") == [(None,)]


def at_second(query: str) -> Callable[[int], Awaitable[None]]:
    """Команда базы, пока Google отвечает за вторую страницу."""

    async def meanwhile(number: int) -> None:
        if number == 2:
            await execute(query)

    return meanwhile


async def test_a1073_a_pause_during_a_request_keeps_its_answer(bench: Bench) -> None:
    """A1073: аудит ушёл на паузу, пока Google отвечал за вторую страницу, — ответ записан, шаг
    «сделан», третьего запроса, шага и строки нет, итог «отпущен». После снятия паузы этап меряет
    только третью."""
    bench.google.meanwhile = at_second(PAUSE)
    await started()
    assert (await bench.run()).words == f"отпущен: {PAUSED}"
    assert (bench.asked(), await rows(10)) == (["mobile:/a", "mobile:/b"], measured("/a", "/b"))
    assert await steps(10) == [("mobile:/a", 1, "done", ""), ("mobile:/b", 1, "done", "")]
    await execute(RESUME)
    assert (await bench.run(), bench.asked()[2:]) == (DONE, ["mobile:/c"])


async def test_a1073_a_cancel_during_a_request_drops_its_answer(bench: Bench) -> None:
    """A1073: аудит отменён, пока Google отвечал, — ответ не записан: отменённый не продолжится."""
    bench.google.meanwhile = at_second(CANCEL)
    await started()
    assert (await bench.run()).words == "отпущен: аудит № 10 сейчас «отменён»"
    assert (bench.asked(), await rows(10)) == (["mobile:/a", "mobile:/b"], measured("/a"))
    assert await steps(10) == [("mobile:/a", 1, "done", ""), ("mobile:/b", 1, "running", "")]


async def test_a1073_an_answer_after_its_attempt_was_closed_leaves_no_row(bench: Bench) -> None:
    """A1073: попытку закрыли по сроку раньше, чем пришёл ответ, — строки нет: она осталась бы без
    своей попытки; этап отпускает аудит."""
    bench.google.meanwhile = at_second(
        "UPDATE audit_steps SET status = 'failed', failure = 'retry', error = 'ответа нет',"
        " finished_at = now() WHERE status = 'running'"
    )
    await started()
    end = await bench.run()
    assert (end.state, end.reason[-32:]) == ("released", "уже «не удался» — не перезаписан")
    assert (bench.asked(), await rows(10)) == (["mobile:/a", "mobile:/b"], measured("/a"))


async def test_a1073_worker_stop_during_a_request_keeps_its_answer(bench: Bench) -> None:
    """A1073: воркер попросили остановиться, пока Google отвечал за вторую страницу, — её ответ
    записан, третьего запроса нет, у третьей страницы ни шага, ни строки, итог «отпущен». Этап
    снова меряет только её."""

    async def stop_at_second(number: int) -> None:
        bench.stopping = number == 2

    bench.google.meanwhile = stop_at_second
    await started()
    assert (await bench.run(), bench.asked()) == (HALTED, ["mobile:/a", "mobile:/b"])
    assert (await rows(10), len(await steps(10))) == (measured("/a", "/b"), 2)
    bench.stopping = False
    assert (await bench.run(), bench.asked()[2:]) == (DONE, ["mobile:/c"])


async def test_a1073_worker_stop_does_not_wait_for_the_pause(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1073: остановка посреди паузы между проходами — этап уходит через часть паузы, а не после
    неё: попытка страницы закрыта «повтор поможет», строки нет."""
    psi_set(monkeypatch, retry_seconds=600)

    async def stop_in_pause(seconds: float) -> None:
        await bench.sleep(seconds)
        bench.stopping = True

    monkeypatch.setattr(stage, "_sleep", stop_in_pause)
    bench.google.serve(MINUTE)
    await started()
    assert (await bench.run(listed("/a")), bench.pauses) == (HALTED, [(5, 1)])
    assert (await rows(10), await steps(10)) == ([], [("mobile:/a", 1, "failed", MINUTE_WORDS)])


async def test_worker_stop_after_the_last_page_is_the_end(bench: Bench) -> None:
    """Остановка во время последнего запроса — мерить больше нечего, этап кончен."""

    async def stop_now(number: int) -> None:
        bench.stopping = True

    bench.google.meanwhile = stop_now
    await started()
    assert (await bench.run(listed("/a")), await rows(10)) == (DONE, measured("/a"))


async def test_a1074_no_transaction_is_open_while_google_answers(bench: Bench) -> None:
    """A1074: пока ответа нет, открытых транзакций у базы теста нет, попытка «в работе» видна всем;
    после ответа — строка и «сделан»."""
    asked, answer = asyncio.Event(), asyncio.Event()

    async def hold(number: int) -> None:
        asked.set()
        await answer.wait()

    bench.google.meanwhile = hold
    await started()
    running = asyncio.create_task(bench.run(listed("/a")))
    await asyncio.wait_for(asked.wait(), timeout=15)
    during = (await fetch(IDLE), await rows(10), await steps(10))
    answer.set()
    assert await asyncio.wait_for(running, timeout=15) == DONE
    assert during == ([(0,)], [], [("mobile:/a", 1, "running", "")])
    assert (await rows(10), await steps(10)) == (measured("/a"), [("mobile:/a", 1, "done", "")])


async def test_a1074_the_row_and_the_step_are_one_commit(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1074: сбой между строкой и закрытием шага — ни строки, ни «сделан»: фиксация у них одна."""

    async def broken(*args: object) -> None:
        raise RuntimeError("обрыв")

    monkeypatch.setattr(store, "finish_step", broken)
    await started()
    with pytest.raises(RuntimeError, match="обрыв"):
        await bench.run(listed("/a"))
    assert (await rows(10), await steps(10)) == ([], [("mobile:/a", 1, "running", "")])


LIMITS: dict[str, tuple[str, float, int]] = {
    "urgent": ("urgent", 120, 3),
    "urgent-to-the-second": ("urgent", 100, 3),
    "economy": ("economy", 120, 4),
}


@pytest.mark.parametrize(("mode", "takes", "asked"), list(LIMITS.values()), ids=list(LIMITS))
async def test_a1074_the_stage_keeps_within_its_mode(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, mode: str, takes: float, asked: int
) -> None:
    """A1074: срочный аудит с пределом 300 с и ответами по 120 с — три запроса, четвёртая страница
    закрыта пределом; ровно на пределе запроса тоже нет; экономный с пределом 3600 с меряет все
    четыре."""
    psi_set(monkeypatch, stage_seconds_urgent=300, stage_seconds_economy=3600)

    async def slow(number: int) -> None:
        bench.now += takes

    bench.google.meanwhile = slow
    await started(mode=mode)
    paths = ("/a", "/b", "/c", "/d")
    assert await bench.run(listed(*paths)) == DONE
    late = unasked("deadline", "этап скорости дольше 300 с", *paths[asked:])
    assert (len(bench.google.requests), await rows(10)) == (asked, measured(*paths[:asked]) + late)


async def test_a_pause_past_the_limit_is_not_waited(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Пауза прохода вышла бы за предел этапа — этап не ждёт: страница закрыта пределом."""
    psi_set(monkeypatch, stage_seconds_economy=60, retry_seconds=60)
    bench.google.serve(MINUTE)
    await started()
    assert (await bench.run(listed("/a")), bench.pauses) == (DONE, [])
    assert await rows(10) == unasked("deadline", "этап скорости дольше 60 с", "/a")


async def test_a_key_the_header_would_not_take_is_refused_before_the_claim(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Ключ с пробелом — отказ словами до захвата: попытка не остаётся «в работе», значения ключа
    нет ни в отказе, ни в журнале."""
    caplog.set_level(logging.DEBUG)
    psi_set(monkeypatch, key=SecretStr("speed label with space"))
    await started()
    with pytest.raises(AuditRefusedError, match="ключ PageSpeed с пробелом") as refusal:
        await bench.run()
    assert (await steps(10), bench.asked()) == ([], [])
    assert "speed label" not in str(refusal.value) + caplog.text


async def test_restart_after_second_bad_form_stops_before_another_request(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Обрыв после фиксации второго ответа. Два запуска завершают остаток с одной тревогой."""
    original = stage._close

    async def crash_after_commit(*args: Any, **kwargs: Any) -> None:
        await original(*args, **kwargs)
        if len(bench.google.requests) == 2:
            raise RuntimeError("обрыв после второго ответа")

    bench.google.serve(FORM, FORM, ok())
    await started()
    with monkeypatch.context() as patch:
        patch.setattr(stage, "_close", crash_after_commit)
        with pytest.raises(RuntimeError, match="обрыв после второго ответа"):
            await bench.run()
    before = await rows(10)
    assert [(row[0], row[3], row[5]) for row in before] == [
        ("/a", "form", "env"),
        ("/b", "form", "env"),
    ]
    assert (stops(caplog), bench.alarms()) == ([], [])
    assert await bench.run() == DONE
    assert await bench.run() == DONE
    assert bench.asked() == ["mobile:/a", "mobile:/b"]
    assert await rows(10) == before + unasked("form", FORM_WORDS, "/c")
    assert await steps(10) == [(f"mobile:/{name}", 1, "done", "") for name in "abc"]
    assert stops(caplog) == [("ERROR", 10, "form", FORM_WORDS, 1)]
    assert len(bench.alarms()) == 1
    assert "поправить разбор ответа PageSpeed" in bench.alarms()[0]


async def test_one_bad_form_survives_restart_and_unasked_rows(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Строка без запроса между двумя неверными ответами не сбрасывает серию."""
    await started()
    bench.google.serve(FORM, FORM, ok())
    assert await bench.run(listed("/a")) == DONE
    with monkeypatch.context() as patch:
        psi_set(patch, key=SecretStr(""))
        assert await bench.run(listed("/b")) == DONE
    assert await bench.run(listed("/c", "/d")) == DONE
    assert bench.asked() == ["mobile:/a", "mobile:/c"]
    found = await rows(10)
    assert found[1:2] == unasked("key_missing", NO_KEY, "/b")
    assert found[3:] == unasked("form", FORM_WORDS, "/d")
    assert len(bench.alarms()) == 1


async def test_retry_without_a_speed_row_breaks_the_form_sequence(bench: Bench) -> None:
    """Минутная квота разрывает серию, хотя у первой попытки нет строки замера."""
    await started()
    bench.google.serve(FORM, MINUTE, FORM, ok(), ok())
    assert await bench.run(listed("/a", "/b", "/c", "/d")) == DONE
    assert bench.asked() == [f"mobile:/{name}" for name in "abcdb"]
    assert bench.pauses == [(60, 4)]
    assert bench.alarms() == []
    assert (await rows(10))[-2:] == measured("/d", "/b")


async def test_deadline_crossed_while_taking_the_attempt(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Захват занял 301 с при пределе 300 с. Взятая попытка закрывается без отправки."""
    psi_set(monkeypatch, stage_seconds_urgent=300)
    original = stage._taken

    async def slow_claim(*args: Any, **kwargs: Any) -> Any:
        claim = await original(*args, **kwargs)
        bench.now += 301
        return claim

    monkeypatch.setattr(stage, "_taken", slow_claim)
    await started(mode="urgent")
    assert await bench.run() == DONE
    assert (bench.asked(), bench.pauses, bench.alarms()) == ([], [], [])
    expected = unasked("deadline", "этап скорости дольше 300 с", "/a", "/b", "/c")
    assert await rows(10) == expected
    assert await steps(10) == [(f"mobile:/{name}", 1, "done", "") for name in "abc"]
    assert await bench.run() == DONE
    assert (bench.asked(), await rows(10)) == ([], expected)


async def test_deadline_does_not_overwrite_an_attempt_closed_by_another_session(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Конкурирующее закрытие до проверки срока откатывает строку замера без запроса."""
    psi_set(monkeypatch, stage_seconds_urgent=300)
    original = stage._taken

    async def closed_claim(*args: Any, **kwargs: Any) -> Any:
        claim = await original(*args, **kwargs)
        async with bench.session() as session, session.begin():
            await fail_step(session, claim.number, "попытка закрыта", failure="retry")
        bench.now += 301
        return claim

    monkeypatch.setattr(stage, "_taken", closed_claim)
    await started(mode="urgent")
    end = await bench.run()
    assert end.state == "released"
    assert (bench.asked(), await rows(10)) == ([], [])
    assert await steps(10) == [("mobile:/a", 1, "failed", "попытка закрыта")]


async def test_clock_failure_before_request_keeps_the_bad_form_sequence(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Обрыв часов после захвата второй страницы сохраняет серию фактических ответов."""
    await started()
    bench.google.serve(FORM, FORM, ok())
    original = stage._taken

    def broken_clock() -> float:
        raise RuntimeError("обрыв часов перед отправкой")

    async def break_after_claim(*args: Any, **kwargs: Any) -> Any:
        claim = await original(*args, **kwargs)
        if len(bench.google.requests) == 1:
            patch.setattr(stage, "_clock", broken_clock)
        return claim

    with monkeypatch.context() as patch:
        patch.setattr(stage, "_taken", break_after_claim)
        with pytest.raises(RuntimeError, match="обрыв часов перед отправкой"):
            await bench.run()
    assert bench.asked() == ["mobile:/a"]
    assert await steps(10) == [
        ("mobile:/a", 1, "done", ""),
        ("mobile:/b", 1, "failed", "обрыв до запроса PageSpeed"),
    ]
    assert (stops(caplog), bench.alarms()) == ([], [])
    assert await bench.run() == DONE
    found = await rows(10)
    assert [(row[0], row[3], row[5]) for row in found[:2]] == [
        ("/a", "form", "env"),
        ("/b", "form", "env"),
    ]
    assert found[2:] == unasked("form", FORM_WORDS, "/c")
    finished = await steps(10)
    assert finished == [
        ("mobile:/a", 1, "done", ""),
        ("mobile:/b", 1, "failed", "обрыв до запроса PageSpeed"),
        ("mobile:/b", 2, "done", ""),
        ("mobile:/c", 1, "done", ""),
    ]
    assert await bench.run() == DONE
    assert (await rows(10), await steps(10)) == (found, finished)
    assert bench.asked() == ["mobile:/a", "mobile:/b"]
    assert stops(caplog) == [("ERROR", 10, "form", FORM_WORDS, 1)]
    assert len(bench.alarms()) == 1
    assert "поправить разбор ответа PageSpeed" in bench.alarms()[0]


@pytest.mark.parametrize("elapsed", [300, 301], ids=["at-limit", "past-limit"])
async def test_deadline_precedes_worker_stop_and_prevents_requests_after_restart(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, elapsed: int
) -> None:
    """Во время первого ответа истёк срок и поступила команда остановки воркера.
    Первый ответ сохраняется, остаток закрывается по сроку до перезапуска.
    """
    psi_set(monkeypatch, stage_seconds_urgent=300)

    async def stop_at_deadline(number: int) -> None:
        if number == 1:
            bench.now += elapsed
            bench.stopping = True

    bench.google.meanwhile = stop_at_deadline
    await started(mode="urgent")
    assert await bench.run() == DONE
    expected = measured("/a") + unasked("deadline", "этап скорости дольше 300 с", "/b", "/c")
    finished = [(f"mobile:/{name}", 1, "done", "") for name in "abc"]
    assert bench.stopping is True
    assert (await rows(10), await steps(10)) == (expected, finished)
    assert (bench.asked(), bench.pauses, bench.alarms()) == (["mobile:/a"], [], [])
    bench.stopping = False
    assert await bench.run() == DONE
    assert (await rows(10), await steps(10)) == (expected, finished)
    assert (bench.asked(), bench.pauses, bench.alarms()) == (["mobile:/a"], [], [])
