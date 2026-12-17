"""Сообщения сторожа инженеру (Ч3.4; A1830, A1832, A1833): тексты — вопроса владельца 3, знак в
знак; одно на событие; после фиксации; «уже сказано» — только после принятой тревоги."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import UTC, datetime

import pytest
import redis_fakes
import watchtools
from test_audits_claim import audit, job, take
from test_worker_stages import listed
from watchtools import GONE, World, age, execute, hanging, put_copy, row, rows, seed

from ai_geo_audit.config.watch_limits import LOST_SECONDS
from ai_geo_audit.queue import copies
from ai_geo_audit.watch import loop, notices, passage
from ai_geo_audit.watch.loop import Watcher
from ai_geo_audit.worker import stage_list, stages
from ai_geo_audit.worker.stages import Ended, Outcome, Work

world = watchtools.world
on_stand = watchtools.on_stand
titles = watchtools.titles

LOG = 'journalctl -t ai-geo-audit-worker --since "{} UTC"'
LOST = f"обработчик пропал — вестей от него нет больше {LOST_SECONDS // 60} минут"
STUCK = "обработчик застрял — работает, но 15 минут не продвигается; сервис его останавливает"
RETURNED = """\
[ai-geo-audit · dev] ВНИМАНИЕ: аудит № {number} прервался и вернулся в очередь
Время: {at}
Этап: Обход сайта
Причина: {why}
Продолжение {n} из 2: аудит сам пойдёт дальше с этого этапа, сделанное не переделывается
Что делать: {todo}"""
NOTHING = "сейчас ничего. Журнал, если нужен: {log}"
LAST = "посмотрите журнал: {log}. Прервётся ещё раз — аудит остановится и будет ждать «Продолжить»"
STOPPED = """\
[ai-geo-audit · dev] СБОЙ: аудит № {number} остановлен
Время: {at}
Этап «Обход сайта»: обработка прервалась три раза — аудит остановлен
Сам он больше не продолжится
Что делать: найдите причину: {log}. Затем нажмите «Продолжить» в карточке аудита — он пойдёт с \
того же этапа"""
NO_WORKER = """\
[ai-geo-audit · dev] СБОЙ: аудиты ждут, а брать их некому
Время: {at}
Ждут в очереди: 2
Ни одной живой копии воркера нет больше 5 минут
Что делать: на сервере посмотрите копии: docker ps -a --filter name=ai-geo-audit-worker. \
Перезапустите каждую: docker restart <имя>. Аудиты начнутся сами"""
#: Время постановки — из самого сообщения: его сверяют видом, а не значением.
AT = re.compile(r"^Время: (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)$", re.MULTILINE)


def minute(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M")


def stamped(text: str) -> str:
    found = AT.search(text)
    assert found is not None, text
    return found[1]


EVENTS = {
    "умер, счёт 1": (0, GONE, None, LOST, NOTHING),
    "умер, счёт 2": (1, GONE, None, LOST, LAST),
    "застрял, счёт 1": (0, 901, "w1", STUCK, NOTHING),
    "застрял, счёт 2": (1, 901, "w1", STUCK, LAST),
}


@pytest.mark.usefixtures("titles")
@pytest.mark.parametrize("event", EVENTS)
async def test_a1830_the_return_is_told_word_for_word(world: World, event: str) -> None:
    """A1830: «умер» и «застрял» при счёте 1 и 2 — текст знак в знак, время в команде журнала —
    последняя отметка аудита; домена в тексте нет."""
    returns, seconds, copy, why, todo = EVENTS[event]
    if copy is not None:
        put_copy(world.client, copy, job(1))
    await seed(hanging(returns=returns))
    beat = await age(seconds)
    await world.turn()
    [text] = world.alerts()
    expected = RETURNED.format(
        number=(await row())["id"],
        at=stamped(text),
        why=why,
        n=returns + 1,
        todo=todo.format(log=LOG.format(minute(beat))),
    )
    assert text == expected
    assert "example" not in text


@pytest.mark.usefixtures("titles")
async def test_a1830_the_stop_is_told_word_for_word(world: World) -> None:
    """A1830: «остановлен» — причина теми же словами, что в карточке."""
    await seed(hanging(returns=2, hung=True))
    beat = await age(GONE)
    await world.turn()
    [text] = world.alerts()
    log = LOG.format(minute(beat))
    assert text == STOPPED.format(number=(await row())["id"], at=stamped(text), log=log)


@pytest.mark.usefixtures("titles")
async def test_a1830_the_hang_after_a_stage_failure_is_the_second_of_two(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1830: счёт 1 дал сбой этапа, без сообщения; затем аудит завис — «Продолжение 2 из 2»."""

    async def fails(work: Work) -> Ended:
        raise ValueError

    listed(monkeypatch, b=fails)
    await seed(audit("a"))
    claimed = await take(world.engine, job(1), "b")
    assert claimed.number is not None
    work = Work(world.engine, claimed.number, job(1))
    assert await stages.execute(work, time.monotonic(), stage_list.STAGES) is Outcome.LATER
    assert world.alerts() == []
    await execute("UPDATE audits SET resume_at = NULL")
    await take(world.engine, job(2), "b")
    await age(GONE)
    await world.turn()
    [text] = world.alerts()
    assert "Продолжение 2 из 2:" in text


async def test_a1830_the_message_goes_after_the_commit(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1830: в миг постановки другое соединение видит новый статус."""
    seen: list[str] = []
    real = notices.returned

    def noted(*args: object, **kwargs: object) -> bool:
        seen.append(asyncio.run(row())["status"])
        return real(*args, **kwargs)

    monkeypatch.setattr(notices, "returned", noted)
    await seed(hanging())
    await age(GONE)
    await world.turn()
    assert (seen, len(world.alerts())) == (["queued"], 1)


def missing_since(world: World, seconds: int) -> None:
    """Копий нет столько секунд: начало — в Redis, часы — его же. Проход обязан попасть в ту же
    секунду: возраст считается целыми, и на границе 299 стали бы 300."""
    while world.client.time()[1] > 500_000:
        time.sleep(0.01)
    moment = world.client.time()[0] - seconds
    world.client.hset(copies.ABSENCE_KEY, copies.SINCE, str(moment))


async def test_a1832_no_worker_is_told_once_per_absence(world: World) -> None:
    """A1832: ждущие есть, живых копий нет: 299 с — нет; 301 с — одна, слово в слово; ещё три
    прохода и новый процесс сторожа — больше нет; копия появилась и пропала на 301 с — вторая."""
    await seed(audit("a"), audit("b"))
    await world.turn()
    missing_since(world, 299)
    await world.turn()
    early = world.alerts()
    missing_since(world, 301)
    await world.turn()
    told = world.alerts()
    await world.turn(3)
    world.restart()
    await world.turn()
    later = len(world.alerts())
    put_copy(world.client, "w1")
    await world.turn()
    watchtools.drop_copy(world.client, "w1")
    await world.turn()
    missing_since(world, 301)
    await world.turn()
    assert (early, later, len(world.alerts())) == ([], 1, 2)
    assert told == [NO_WORKER.format(at=stamped(told[0]))]


async def test_a1832_nobody_waits_nobody_is_told(world: World) -> None:
    """A1832: ждущих нет, копий нет — тревоги нет, сколько бы ни прошло."""
    missing_since(world, 3600)
    await world.turn(2)
    assert world.alerts() == []


async def test_a1832_a_copy_gone_for_a_moment_starts_the_count_again(world: World) -> None:
    """Копия появилась — прежнее начало снято: отсутствие считается заново."""
    await seed(audit("a"))
    missing_since(world, 301)
    put_copy(world.client, "w1")
    await world.turn()
    watchtools.drop_copy(world.client, "w1")
    await world.turn()
    assert world.alerts() == []


async def test_a1833_a_refused_outbox_is_tried_again_by_the_next_pass(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1833: исходящие не приняли запись — «уже сказано» не стоит, следующий проход ставит её
    заново."""
    await seed(audit("a"))
    missing_since(world, 301)
    with monkeypatch.context() as patched:
        patched.setattr(notices, "no_worker", lambda waiting: False)
        await world.turn()
    refused = world.client.hexists(copies.ABSENCE_KEY, copies.TOLD)
    await world.turn()
    assert (refused, len(world.alerts())) == (False, 1)


@pytest.mark.parametrize("kind", ["TimeoutError", "ConnectionError"])
async def test_a1833_a_redis_that_does_not_answer_skips_the_pass(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, kind: str
) -> None:
    """A1833: Redis молчит; отдельно — не открывает соединения: проход сорван, аудит прежний;
    строка журнала — класс сбоя, без адреса и пароля."""
    monkeypatch.setattr(loop, "REDIS_SECONDS", 1)
    await seed(hanging())
    await age(GONE)
    with redis_fakes.running(silent=True) as fake:
        port = fake.port if kind == "TimeoutError" else redis_fakes.closed_port()
        dead = Watcher(lambda: world.engine, redis_fakes.url(port))
        with caplog.at_level(logging.INFO, logger="ai_geo_audit.watch"):
            await dead.turn()
    assert (await row())["status"] == "running"
    said = [r.getMessage() for r in caplog.records if r.name == "ai_geo_audit.watch"]
    assert said == [f"сторож: проход сорван, подряд 1: {kind}"]
    assert redis_fakes.PASSWORD not in caplog.text


async def test_a1833_a_pass_cut_after_the_first_return_loses_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1833: предел оборвал проход после первого возврата из двух: у первого — и возврат, и
    тревога; второй — следующим проходом."""
    real = passage.judge_hung
    first = 0

    async def second_hangs(session: object, hung: object) -> object:
        if hung.audit != first:
            await asyncio.sleep(60)
        return await real(session, hung)

    await seed(hanging("a"), hanging("b", job_id=job(2)))
    first = (await row("a"))["id"]
    await age(GONE, "a")
    await age(GONE, "b")
    monkeypatch.setattr(passage, "judge_hung", second_hangs)
    monkeypatch.setattr(loop, "PASS_LIMIT_SECONDS", 3)
    await world.turn()
    cut = {name: found["status"] for name, found in (await rows()).items()}
    texts = world.alerts()
    monkeypatch.setattr(passage, "judge_hung", real)
    await world.turn()
    after = {name: found["status"] for name, found in (await rows()).items()}
    assert (cut, len(texts)) == ({"a": "queued", "b": "running"}, 1)
    assert (after, len(world.alerts())) == ({"a": "queued", "b": "queued"}, 2)


async def test_one_broken_audit_does_not_keep_the_others(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Сбой записи на одном аудите: второй разобран этим же проходом, а проход — сорванный."""
    real = passage.judge_hung
    first = 0

    async def broken(session: object, hung: object) -> object:
        if hung.audit == first:
            raise ValueError("текст сбоя")
        return await real(session, hung)

    await seed(hanging("a"), hanging("b", job_id=job(2)))
    first = (await row("a"))["id"]
    await age(GONE, "a")
    await age(GONE, "b")
    monkeypatch.setattr(passage, "judge_hung", broken)
    with caplog.at_level(logging.INFO, logger="ai_geo_audit.watch"):
        await world.turn()
    assert {name: found["status"] for name, found in (await rows()).items()} == {
        "a": "running",
        "b": "queued",
    }
    said = [r.getMessage() for r in caplog.records if r.name == "ai_geo_audit.watch"]
    assert said[0] == f"сторож: аудит № {first} не разобран: ValueError"
    assert said[-1] == "сторож: проход сорван, подряд 1: ValueError"
    assert "текст сбоя" not in caplog.text
