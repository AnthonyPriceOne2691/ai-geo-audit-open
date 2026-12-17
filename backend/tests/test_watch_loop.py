"""Цикл сторожа (Ч3.4; A1839) и страж чисел: сторож не замолкает молча, зависший проход обрывается
в предел, пять сорванных подряд — одна тревога; пороги согласованы между собой.

Старт воркера и пороги (A1819): настройки обхода, с которыми этап вправе молчать дольше порога,
— отказ старта в бою с именами, суммой и пределом; на пределе — старт."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime

import dbtools
import masterkeys
import params_sample
import pytest
import watchtools
from redis import Redis
from sqlalchemy.ext.asyncio import AsyncEngine
from test_startup_checks import full_env, prod
from watchtools import World

from ai_geo_audit import config
from ai_geo_audit.audits import reasons, returns
from ai_geo_audit.config import startup_checks as sc
from ai_geo_audit.config import watch_limits
from ai_geo_audit.config.watch_limits import ANSWER_MARGIN_SECONDS, LOST_SECONDS
from ai_geo_audit.queue import copies
from ai_geo_audit.queue.contract import LONGEST_STEP_SECONDS
from ai_geo_audit.storage import engine as storage_engine
from ai_geo_audit.watch import loop, notices, passage
from ai_geo_audit.worker import service

world = watchtools.world
on_stand = watchtools.on_stand

BROKEN = """\
[ai-geo-audit · dev] СБОЙ: разбор зависших аудитов не работает
Время: {at}
Пять проверок подряд сорвались; зависшие аудиты пока не возвращаются в очередь
Что делать: посмотрите журнал: journalctl -t ai-geo-audit-api --since "{since} UTC\""""
KINDS = re.compile(r"подряд (\d+): (.+)$")


def said(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str]]:
    """Сорванные проходы по журналу: который подряд и вид сбоя."""
    lines = [r.getMessage() for r in caplog.records if r.name == "ai_geo_audit.watch"]
    return [found.groups() for line in lines if (found := KINDS.search(line))]


class Passes:
    """Проходы теста вместо настоящего: сбой, удача или хвост по списку."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.fail: bool = True
        self.made = 0
        monkeypatch.setattr(loop, "passage", self._one)

    async def _one(self, *args: object) -> int:
        self.made += 1
        if self.fail:
            raise ValueError("текст сбоя")
        return 2


async def test_a1839_a_broken_pass_is_a_log_line_and_the_loop_goes_on(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1839: проход бросил исключение — строка журнала с классом сбоя, без текста, и цикл делает
    следующий."""
    passes = Passes(monkeypatch)
    monkeypatch.setattr(loop, "PASS_EVERY_SECONDS", 0.05)
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.watch"):
        running = asyncio.create_task(world.watcher.run())
        await watchtools.until(lambda: at_least(passes, 3))
        running.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await running
    assert said(caplog)[:3] == [("1", "ValueError"), ("2", "ValueError"), ("3", "ValueError")]
    assert "текст сбоя" not in caplog.text


async def at_least(passes: Passes, number: int) -> bool:
    return passes.made >= number


async def test_a1839_five_in_a_row_are_told_once_until_a_good_one(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1839: пять сорванных подряд — одна тревога, слово в слово, ещё два — той же нет; удачный,
    затем снова пять — вторая. Сколько копий, сторож с пятого сорванного не знает."""
    passes = Passes(monkeypatch)
    begun = datetime.now(UTC)
    world.watcher.copies = 2
    await world.turn(4)
    four = (world.alerts(), world.watcher.copies)
    await world.turn()
    five = world.alerts()
    unknown = world.watcher.copies
    await world.turn(2)
    seven = len(world.alerts())
    passes.fail = False
    await world.turn()
    known = world.watcher.copies
    passes.fail = True
    await world.turn(4)
    again = len(world.alerts())
    await world.turn()
    assert (four, unknown, known) == (([], 2), None, 2)
    assert (len(five), seven, again, len(world.alerts())) == (1, 1, 1, 2)
    at = five[0].splitlines()[1].removeprefix("Время: ")
    assert five[0] == BROKEN.format(at=at, since=begun.strftime("%Y-%m-%d %H:%M"))


async def test_a1839_a_refused_alert_is_tried_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Исходящие не приняли тревогу о стороже — шестой сорванный ставит её снова."""
    Passes(monkeypatch)
    answers = [False, True]
    asked: list[datetime] = []

    def told(first: datetime) -> bool:
        asked.append(first)
        return answers.pop(0)

    monkeypatch.setattr(notices, "watch_broken", told)
    await world.turn(8)
    assert (len(asked), len(set(asked))) == (2, 1)


async def test_a1839_a_hung_pass_is_cut_and_the_next_waits_for_its_tail(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1839: поток прохода держит Redis дольше предела: проход оборван в предел и сорван; пока
    хвост жив, следующие не начинаются и тоже сорванные — на пятом одна тревога; хвост кончился —
    проход идёт."""
    let_go = threading.Event()
    started = []

    def stuck(client: Redis) -> list[copies.Copy]:
        started.append(1)
        let_go.wait(60)
        return []

    monkeypatch.setattr(passage, "live_copies", stuck)
    monkeypatch.setattr(loop, "PASS_LIMIT_SECONDS", 0.3)
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.watch"):
        at = time.monotonic()
        # Свой срок — чтобы проход без предела краснел, а не висел.
        await asyncio.wait_for(world.turn(), 10)
        took = time.monotonic() - at
        await world.turn(4)
        told = len(world.alerts())
        monkeypatch.setattr(loop, "PASS_LIMIT_SECONDS", 30)
        let_go.set()
        await watchtools.until(lambda: tail_gone(world))
        await world.turn()
    assert took < 5
    assert (len(started), told) == (2, 1)
    assert said(caplog) == [("1", "TimeoutError"), *((str(n), loop.TAIL) for n in range(2, 6))]
    assert world.watcher.copies == 0


async def tail_gone(world: World) -> bool:
    tail = world.watcher._tail
    return tail is None or tail.done()


async def test_a1839_the_stop_does_not_wait_for_a_hung_thread(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1839: остановка посреди прохода, поток которого держит Redis, — цикл снят сразу; клиента
    Redis закрывает этот поток, когда кончит, а не остановка."""
    let_go = threading.Event()
    entered = threading.Event()

    def stuck(client: Redis) -> list[copies.Copy]:
        entered.set()
        let_go.wait(60)
        return []

    closed: list[bool] = []
    monkeypatch.setattr(passage, "live_copies", stuck)
    monkeypatch.setattr(world.watcher._client, "close", lambda: closed.append(let_go.is_set()))
    running = asyncio.create_task(world.watcher.run())
    await asyncio.to_thread(entered.wait, 10)
    at = time.monotonic()
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running
    took = time.monotonic() - at
    daemons = [t.daemon for t in threading.enumerate() if t.name == "watch"]
    before = list(closed)
    let_go.set()
    await watchtools.until(lambda: tail_gone(world))
    assert took < 1
    assert daemons == [True]
    assert (before, closed) == ([], [True])


async def test_a_watcher_that_never_reached_redis_closes_its_client(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх примеров: движка базы нет, до Redis проход не дошёл — остановка закрывает клиента."""
    asked = asyncio.Event()
    closed: list[bool] = []

    def no_engine() -> AsyncEngine:
        asked.set()
        raise ValueError

    watcher = loop.Watcher(no_engine, world.url)
    monkeypatch.setattr(watcher._client, "close", lambda: closed.append(True))
    running = asyncio.create_task(watcher.run())
    await asyncio.wait_for(asked.wait(), 10)
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running
    assert closed == [True]


def test_the_numbers_agree_with_each_other() -> None:
    """Страж чисел: пороги сторожа, отметка, признак жизни и слова текстов — между собой."""
    assert watch_limits.LOST_SECONDS >= 2 * (LONGEST_STEP_SECONDS + watch_limits.BEAT_SECONDS)
    signs = (service.JOB_MONITORING_INTERVAL_SECONDS, service.WORKER_TTL_SECONDS - 15)
    assert 2 * max(signs) <= copies.FRESHNESS_SECONDS
    assert storage_engine.TASK_IDLE_IN_TRANSACTION_SECONDS < watch_limits.STUCK_SECONDS
    assert passage.NO_WORKER_SECONDS > 2 * copies.FRESHNESS_SECONDS
    assert loop.PASS_LIMIT_SECONDS < watch_limits.PASS_EVERY_SECONDS
    assert len(returns.RESUME_AFTER_SECONDS) == returns.LIMIT


def test_the_words_agree_with_the_limits() -> None:
    """Слова текстов — те же числа: «три раза» — предел и ещё один, «3 минут», «15 минут»,
    «5 минут», «Пять проверок»."""
    assert returns.LIMIT + 1 == 3
    assert "три раза" in reasons.HUNG_OUT
    assert "три раза" in reasons.WORDS[reasons.HUNG_OUT]
    assert f"больше {watch_limits.LOST_SECONDS // 60} минут" in notices.LOST
    assert f"{watch_limits.STUCK_SECONDS // 60} минут" in notices.STUCK
    assert f"больше {passage.NO_WORKER_SECONDS // 60} минут" in notices.NO_COPIES
    assert (loop.FAILED_IN_ROW, notices.FIVE_FAILED.split()[0]) == (5, "Пять")


START = (
    "CRAWL_ROBOTS_ATTEMPTS, CRAWL_PAGE_SECONDS, CRAWL_ROBOTS_RETRY_SECONDS, CRAWL_SITEMAP_SECONDS"
    " — старт обхода молчит до 841 с, предел — 840 с: сторож счёл бы его застрявшим"
)
PAGE = (
    "CRAWL_PAGE_SECONDS — адрес с запасом на запись ответа молчит до"
    f" {LOST_SECONDS + 1} с, предел — {LOST_SECONDS} с:"
    " сторож счёл бы его умершим"
)
#: Адрес целиком, что с запасом на запись ответа молчит ровно предел.
PAGE_MOST = LOST_SECONDS - ANSWER_MARGIN_SECONDS
#: Старт обхода: три попытки robots.txt по 60 с, паузы 2 и 4 с и чтение карт.
CASES = {
    "умолчания": ({}, []),
    "старт — 840 с": ({"CRAWL_SITEMAP_SECONDS": "654"}, []),
    "старт — 841 с": ({"CRAWL_SITEMAP_SECONDS": "655"}, [START]),
    "адрес — на пределе": ({"CRAWL_PAGE_SECONDS": str(PAGE_MOST)}, []),
    "адрес — сверх предела": ({"CRAWL_PAGE_SECONDS": str(PAGE_MOST + 1)}, [PAGE]),
}


@pytest.fixture
def worker_env(master_file: masterkeys.MasterFile) -> dict[str, str]:
    """Годный бой воркера: адреса, мастер-ключ и ключи без умолчания — условным набором."""
    params = params_sample.ONE.env()
    needed = {name: value for name, value in params.items() if name in sc.required("worker")}
    return full_env(str(master_file.path)) | needed


@pytest.mark.parametrize("case", CASES)
def test_a1819_the_worker_start_judges_the_crawl_settings(
    monkeypatch: pytest.MonkeyPatch, worker_env: dict[str, str], case: str
) -> None:
    """A1819: на пределе и при умолчаниях воркер стартует, сверх предела — отказ; процессу api те
    же настройки не мешают."""
    changes, expected = CASES[case]
    for name, value in changes.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(config, "crawl", config.CrawlSettings())
    monkeypatch.setattr(config, "audit", config.AuditSettings())
    found = prod(monkeypatch, "worker", **worker_env)
    assert [f"{problem.env_name} — {problem.why}" for problem in found] == expected
    others = prod(monkeypatch, "api", **worker_env)
    assert [problem for problem in others if problem.env_name.startswith("CRAWL_")] == []


def test_a1819_the_check_command_refuses_the_same_way(worker_env: dict[str, str]) -> None:
    """A1819: `ops.config_check worker` с теми же значениями — тот же отказ, код 1: выкат откажет
    до остановки прежних копий."""
    env = {"PATH": os.environ.get("PATH", ""), "ENV_FILE": os.devnull, "APP_ENV": "prod"}
    env |= worker_env | {"CRAWL_SITEMAP_SECONDS": "655"}
    env |= {name: os.environ[name] for name in ("PYTHONPATH",) if name in os.environ}
    done = subprocess.run(
        [sys.executable, "-B", "-m", "ai_geo_audit.ops.config_check", "worker"],
        cwd=dbtools.BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (done.returncode, START in done.stderr) == (1, True), done.stderr
