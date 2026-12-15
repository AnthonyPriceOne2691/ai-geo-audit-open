"""Окна попыток входа и Redis (Ч1.8б): предел по почте и по адресу, пауза, адреса IPv6, вход без
Redis — строки A623–A626, A632, A633, A636, A638, A639; вход ядром — `test_login.py`.

Серии неудач идут без Argon2 (`quick`): хеш здесь не предмет теста, его зовы считает шпион. Окно
короче минуты — настройкой теста; его конец — сроком ключа, а не снятием."""

from __future__ import annotations

import asyncio
import logging
import math
import time
from typing import Any, NoReturn, cast

import passtools
import pytest
import redis.asyncio as aredis
import redis_fakes
import test_login
from passtools import P
from redis import exceptions
from sqlalchemy.ext.asyncio import AsyncEngine
from test_login import AD1, AD2, LIMITS, NOW, REFUSED, A, M, U, records, seed

from ai_geo_audit.access import attempts, login
from ai_geo_audit.access.models import User
from ai_geo_audit.access.refusals import LoginRefused, LoginUnavailable, TooManyAttempts
from ai_geo_audit.config.login import LoginSettings

password_hash, client, quick = passtools.password_hash, test_login.client, test_login.quick
Log = pytest.LogCaptureFixture

#: Отказ входа без Redis — быстрее этого, секунд: срок сокета клиента входа — 1 с.
UNAVAILABLE_WITHIN = 1.5
#: Дольше этого тест попытку не ждёт, секунд: клиент без срока сокета на молчащем Redis висел бы
#: без конца — тест отпускает его сам и видит «висит», а не ждёт сторожа прогона.
GIVE_UP_AFTER = 5.0


async def attempt(
    engine: AsyncEngine,
    client: aredis.Redis,
    email: str,
    address: str,
    password: str = P,
    limits: LoginSettings = LIMITS,
) -> str:
    """Попытка входа: «вход», «отказ», «предел N» с паузой или «недоступен»."""
    try:
        await login.login(engine, client, email, password, address, now=NOW, limits=limits)
    except TooManyAttempts as full:
        return f"предел {full.pause}"
    except LoginUnavailable:
        return "недоступен"
    except LoginRefused as refused:
        return "отказ" if str(refused) == REFUSED else f"отказ другими словами: {refused}"
    return "вход"


async def series(
    engine: AsyncEngine,
    client: aredis.Redis,
    pairs: list[tuple[str, str]],
    limits: LoginSettings = LIMITS,
) -> list[str]:
    """Попытки по парам «почта, адрес» по очереди."""
    return [await attempt(engine, client, e, a, limits=limits) for e, a in pairs]


def emails(count: int, start: int = 0) -> list[str]:
    return [f"e{n}@example.test" for n in range(start, start + count)]


def pause(outcome: str) -> int:
    assert outcome.startswith("предел "), outcome
    return int(outcome.removeprefix("предел "))


async def test_a623_the_eleventh_attempt_on_an_email_is_refused_without_a_check(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None], caplog: Log
) -> None:
    """A623: 10 неудач по `a` за минуту; 11-я с `Ад2` — `too-many-attempts`, пауза N > 0 с; хеш не
    считается; строка в лог процесса, записи в журнале нет."""
    assert await series(committed, client, [(A, AD1)] * 10) == ["отказ"] * 10
    quick.clear()
    outcome = await attempt(committed, client, A, AD2)
    assert (pause(outcome) > 0, quick, len(await records(committed))) == (True, [], 10)
    assert any("предел попыток" in r.getMessage() for r in caplog.records)


async def test_a_variant_of_the_email_counts_in_its_window(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None]
) -> None:
    """Без номера (правило почты Ч1.8: края срезаны, нижний регистр): 10 неудач по `a` с `Ад1`;
    11-я по « A@Example.TEST » с `Ад2` — `too-many-attempts`, сверок хеша 10: окно — одно на
    почту, а не на набранный текст."""
    assert await series(committed, client, [(A, AD1)] * 10) == ["отказ"] * 10
    outcome = await attempt(committed, client, " A@Example.TEST ", AD2)
    assert (pause(outcome) > 0, len(quick)) == (True, 10)


async def test_a624_an_address_window_spans_emails(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None]
) -> None:
    """A624: 10 неудач с `Ад1` по разным почтам; 11-я с `Ад1` по `m` — `too-many-attempts`;
    попытка с `Ад2` по `m` — сверка идёт."""
    assert await series(committed, client, [(e, AD1) for e in emails(10)]) == ["отказ"] * 10
    assert pause(await attempt(committed, client, M, AD1)) > 0
    quick.clear()
    assert (await attempt(committed, client, M, AD2), len(quick)) == ("отказ", 1)


async def test_a625_the_window_leaves_with_the_key_term(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str
) -> None:
    """A625: окно — короткое; 10 неудач по `a` с `Ад1`; после конца окна, считая от первой, —
    `login(a, P, Ад1)` — вход удачен: окно ушло со сроком ключа. Коротким окно делает срок обоих
    ключей, а не настройка: после первой неудачи — до половины, и девять следующих его не
    продлевают; после десятой — до 200 мс. Окно в 2 с серия настоящих сверок под нагрузкой
    пережила бы."""
    await seed(committed, A, password_hash)
    keys = attempts.email_key(A), attempts.address_key(AD1)
    half = LIMITS.window_seconds * attempts.MS // 2
    wrong = [await attempt(committed, client, A, AD1, "неверный")]
    assert [await client.pexpire(key, half) for key in keys] == [True, True]
    wrong += [await attempt(committed, client, A, AD1, "неверный") for _ in range(9)]
    assert wrong == ["отказ"] * 10
    assert [0 < await client.pttl(key) <= half for key in keys] == [True, True]
    assert [await client.pexpire(key, 200) for key in keys] == [True, True]
    await asyncio.sleep(0.3)
    assert await attempt(committed, client, A, AD1) == "вход"


async def test_a626_a_success_clears_its_email_window_but_not_the_address_one(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str
) -> None:
    """A626: 9 неудач по `a` с `Ад1`, удачный вход с `Ад1`; затем 10 неудач по `a` с `Ад2` и
    попытка с `Ад1` по `m` — счёт почты после входа — с нуля: 10-я неудача с `Ад2` — «отказ
    входа»; попытка с `Ад1` — `too-many-attempts`: вход место адреса не вернул."""
    await seed(committed, A, password_hash)
    wrong = [await attempt(committed, client, A, AD1, "неверный") for _ in range(9)]
    assert (wrong, await attempt(committed, client, A, AD1)) == (["отказ"] * 9, "вход")
    again = [await attempt(committed, client, A, AD2, "неверный") for _ in range(10)]
    assert again == ["отказ"] * 10
    assert pause(await attempt(committed, client, M, AD1)) > 0


async def test_a633_concurrent_attempts_check_no_more_hashes_than_the_limit(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None]
) -> None:
    """A633: 20 одновременных `login(a, "неверный", Ад1)`; затем 20 одновременных с `Ад2` по 20
    разным почтам — в каждой серии хеш считают не больше раз, чем предел окна, прочие —
    `too-many-attempts`."""
    for pairs in ([(A, AD1)] * 20, [(e, AD2) for e in emails(20)]):
        quick.clear()
        outcomes = await asyncio.gather(*(attempt(committed, client, e, a) for e, a in pairs))
        refused = [o for o in outcomes if o == "отказ"]
        assert (len(refused), len(quick)) == (10, 10)
        assert all(o.startswith("предел ") for o in outcomes if o != "отказ")


async def test_a636_mapped_ipv4_and_ipv6_networks_share_a_window(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None], caplog: Log
) -> None:
    """A636: 10 неудач с `::ffff:203.0.113.7` по разным почтам, 11-я — с `Ад1`; 10 неудач с
    `2001:db8:1:2::1`, 11-я — с `2001:db8:1:2::ffff` и попытка с `2001:db8:1:3::1`; попытка с
    адресом «не-адрес» — с `Ад1` и с `2001:db8:1:2::ffff` — `too-many-attempts`: окно одно; с
    `2001:db8:1:3::1` — сверка идёт; «не-адрес» — общий ключ и строка лога."""
    mapped = [(e, "::ffff:203.0.113.7") for e in emails(10)]
    assert await series(committed, client, mapped) == ["отказ"] * 10
    assert pause(await attempt(committed, client, M, AD1)) > 0
    network = [(e, "2001:db8:1:2::1") for e in emails(10, start=10)]
    assert await series(committed, client, network) == ["отказ"] * 10
    assert pause(await attempt(committed, client, M, "2001:db8:1:2::ffff")) > 0
    assert await attempt(committed, client, M, "2001:db8:1:3::1") == "отказ"
    assert attempts.address_key("не-адрес") == attempts.UNPARSED
    assert await attempt(committed, client, U, "не-адрес") == "отказ"
    assert await client.get(attempts.UNPARSED) == b"1"
    assert any("адрес клиента не разобран" in r.getMessage() for r in caplog.records)
    assert (await records(committed))[-1][3]["address"] == "‹не адрес›"


async def test_the_far_end_of_a_64_network_is_in_the_same_window(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None]
) -> None:
    """`2001:db8:1:2:8000::1` — в окне `2001:db8:1:2::1`: край сети /64."""
    network = [(e, "2001:db8:1:2::1") for e in emails(10)]
    assert await series(committed, client, network) == ["отказ"] * 10
    assert pause(await attempt(committed, client, M, "2001:db8:1:2:8000::1")) > 0


async def test_a638_the_pause_follows_the_longest_full_window(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None]
) -> None:
    """A638: окна — короткие; 10 неудач с `Ад1` по разным почтам; через полокна — 10 неудач по `m`
    с `Ад2`; попытка `m` с `Ад1` — `too-many-attempts`; пауза — по окну почты `m`, самому долгому
    из двух переполненных, вверх до целых секунд. «Через полокна» — срок ключа окна `Ад1` урезан
    до половины окна, а не сном: со сном окно `Ад1` под нагрузкой сходило до последней попытки и
    открывалось заново (доля порч CI, 2026-12-15)."""
    short = LIMITS.model_copy(update={"window_seconds": 120})
    assert await series(committed, client, [(e, AD1) for e in emails(10)], short) == ["отказ"] * 10
    assert await client.pexpire(attempts.address_key(AD1), short.window_seconds * attempts.MS // 2)
    assert await series(committed, client, [(M, AD2)] * 10, short) == ["отказ"] * 10
    before = await client.pttl(attempts.email_key(M))
    outcome = await attempt(committed, client, M, AD1, limits=short)
    after = await client.pttl(attempts.email_key(M))
    address = await client.pttl(attempts.address_key(AD1))
    seconds = [math.ceil(ms / attempts.MS) for ms in (after, before, address)]
    assert seconds[0] <= pause(outcome) <= seconds[1]
    assert pause(outcome) > seconds[2]


async def unavailable(engine: AsyncEngine, client: aredis.Redis) -> tuple[str, float]:
    """Попытка входа и её время, секунд; дольше `GIVE_UP_AFTER` — исход «висит»."""
    start = time.monotonic()
    try:
        outcome = await asyncio.wait_for(attempt(engine, client, A, AD1), GIVE_UP_AFTER)
    except TimeoutError:
        outcome = "висит"
    return outcome, time.monotonic() - start


@pytest.mark.parametrize("case", ["stopped", "silent", "oom"])
async def test_a632_without_redis_sign_in_is_closed_before_the_check(
    committed: AsyncEngine, password_hash: str, quick: list[str | None], caplog: Log, case: str
) -> None:
    """A632: Redis недоступен — остановлен, молчит или полон (`OOM`); `login(a, P, Ад1)` — отказ
    «вход временно недоступен» меньше чем за 1,5 с, без ошибки сервера и без сверки пароля;
    строка ERROR."""
    await seed(committed, A, password_hash)
    if case == "stopped":
        made = attempts.redis_client(redis_fakes.url(redis_fakes.closed_port()))
        outcome, took = await unavailable(committed, made)
        await made.aclose()
    else:
        options: dict[str, Any] = {"silent": True} if case == "silent" else {}
        with redis_fakes.running(**options) as server:
            made = attempts.redis_client(server.url)
            outcome, took = await unavailable(committed, made)
            await made.aclose()
    assert (outcome, quick, took < UNAVAILABLE_WITHIN) == ("недоступен", [], True)
    ours = [r for r in caplog.records if r.name == login.__name__]
    errors = [r.getMessage() for r in ours if r.levelno == logging.ERROR]
    assert errors == ["вход: Redis не ответил — вход закрыт, пароль не сверялся"]


async def test_a_redis_that_takes_no_connection_closes_sign_in_within_the_connect_term(
    committed: AsyncEngine,
    password_hash: str,
    quick: list[str | None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без номера (критерий 6 спеки: без Redis — отказ меньше чем за 1,5 с): соединение с Redis не
    устанавливается — `asyncio.open_connection` ждёт без конца; `login(a, P, Ад1)` — «вход временно
    недоступен» быстрее 1,5 с, сверки нет. Без своего срока соединения клиент входа ждал бы срок
    redis-py по умолчанию — 5 с."""
    await seed(committed, A, password_hash)

    async def never(**_: object) -> NoReturn:
        await asyncio.Event().wait()
        raise AssertionError("соединение не должно было открыться")

    monkeypatch.setattr(asyncio, "open_connection", never)
    made = attempts.redis_client(redis_fakes.url(redis_fakes.closed_port()))
    outcome, took = await unavailable(committed, made)
    await made.aclose()
    assert (outcome, quick, took < UNAVAILABLE_WITHIN) == ("недоступен", [], True)


class Breaks:
    """Клиент Redis, что отказывает после `MULTI` места в окне: первая `MULTI` — настоящая, прочие
    команды — сбой соединения."""

    def __init__(self, real: aredis.Redis) -> None:
        self.real, self.multis = real, 0

    def pipeline(self, transaction: bool = True) -> Any:
        self.multis += 1
        if self.multis > 1:
            raise exceptions.ConnectionError("подмена: Redis отказал после места в окне")
        return self.real.pipeline(transaction=transaction)

    async def delete(self, *names: str) -> int:
        raise exceptions.ConnectionError("подмена: Redis отказал после места в окне")


async def test_a639_redis_failing_after_the_place_keeps_the_outcome(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str, caplog: Log
) -> None:
    """A639: Redis отказывает после `MULTI` места в окне; `login(a, "неверный", Ад1)` — «отказ
    входа», запись «неудачный вход» зафиксирована, строка ERROR, всплеск её не посчитал; второй
    случай — `login(a, P, Ад1)` — вход удачен, запись «вход», строка лога, ключ почты не снят —
    окно сойдёт само; ошибки сервера нет ни в одном."""
    user = await seed(committed, A, password_hash)
    first = cast(aredis.Redis, Breaks(client))
    assert await attempt(committed, first, A, AD1, "неверный") == "отказ"
    assert (await records(committed))[-1][1] == "login_failed"
    assert any(r.levelno == logging.ERROR and "всплеска" in r.getMessage() for r in caplog.records)
    assert await client.get(attempts.BURST) is None
    second = cast(aredis.Redis, Breaks(client))
    entered = await login.login(committed, second, A, P, AD1, now=NOW, limits=LIMITS)
    assert isinstance(entered, User) and entered.id == user
    assert (await records(committed))[-1][:3] == (f"user:{user}", "login", f"user:{user}")
    assert any("окно попыток сойдёт само" in r.getMessage() for r in caplog.records)
    assert await client.get(attempts.email_key(A)) == b"2"
