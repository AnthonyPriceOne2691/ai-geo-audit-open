"""Вход ядром (Ч1.8б): удача, отказ одними словами, одна сверка хеша, хеш в потоке, сто неудач
подряд и всплеск — строки A617–A622, A627–A631, A634; окна попыток и Redis —
`test_login_attempts.py`.

`P` и его хеш — из `passtools`; `Ад1` и `Ад2` — адреса из документации (RFC 5737). Сверку видит
шпион на `verify_password`: её зовёт рабочий поток. Тревоги — в исходящих тестового Redis, время —
`<ts>`. Ожидания — литералами спеки (L317)."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import passtools
import pytest
import redis.asyncio as aredis
import redistools
from argon2 import PasswordHasher
from passtools import P
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_accounts import NOT_EMAILS
from test_accounts_command import use

from ai_geo_audit import alerts
from ai_geo_audit.access import accounts, attempts, journal, login, passwords
from ai_geo_audit.access.models import AuditRecord, User
from ai_geo_audit.access.refusals import LoginRefused, TooManyAttempts
from ai_geo_audit.config.login import LoginSettings
from ai_geo_audit.storage import session_scope

password_hash = passtools.password_hash
MP = pytest.MonkeyPatch

A, M, U, X = "a@example.test", "m@example.test", "u@example.test", "x@example.test"
AD1, AD2 = "203.0.113.7", "198.51.100.2"
#: Часы входа — явным `now`.
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
#: Умолчания спеки Ч1.8: 10 попыток за 60 с, всплеск — выше 30 за 60 с.
LIMITS = LoginSettings(
    attempts_limit=10, window_seconds=60, burst_threshold=30, burst_window_seconds=60
)
REFUSED = "Неверная почта или пароль"
LOCKED_TODO = "закрыта до сброса: не вы — узнайте, кто подбирает пароль; открыть — user-reset"
BURST_TODO = "узнайте, кто подбирает пароли; предел попыток держит окно, вход идёт"
SEED = text(
    "INSERT INTO users (email, password_hash, is_active, must_change_password, otp_expires_at,"
    " failed_in_row) VALUES (:email, :hash, :active, :change, :term, :failed) RETURNING id"
)


def locked(user: int) -> list[str]:
    """Строки тревоги «100 неудач подряд» об учётке `user`; время — `<ts>`."""
    head = ["[ai-geo-audit · dev] ВНИМАНИЕ: 100 неудач подряд", "Время: <ts>"]
    return [*head, f"Учётка: user:{user}", "Неудач входа подряд: 100", f"Что делать: {LOCKED_TODO}"]


BURST = [
    "[ai-geo-audit · dev] ВНИМАНИЕ: отказы входа",
    "Время: <ts>",
    "Окно: 60 с",
    "Неудач входа за окно: больше 30",
    f"Что делать: {BURST_TODO}",
]


def outbox() -> list[list[str]]:
    """Тревоги исходящих тестового Redis по строкам; время — `<ts>`."""
    raw = redistools.client(redistools.session_db()).lrange(alerts.OUTBOX, 0, -1)
    return [r["text"].replace(r["ts"], "<ts>").split("\n") for r in map(json.loads, raw)]


@pytest.fixture
async def client(redis_url: str, monkeypatch: MP) -> AsyncIterator[aredis.Redis]:
    """Клиент входа к Redis теста; исходящие — тот же Redis."""
    use(monkeypatch, redis_url)
    made = attempts.redis_client(redis_url)
    yield made
    await made.aclose()


@pytest.fixture
def checks(monkeypatch: MP) -> list[str | None]:
    """Хеши, с которыми сверялся пароль, по порядку: шпион на `verify_password`."""
    seen: list[str | None] = []
    real = passwords.verify_password

    def spy(p: str, h: str | None, *, user_id: int | None = None) -> bool:
        seen.append(h)
        return real(p, h, user_id=user_id)

    monkeypatch.setattr(passwords, "verify_password", spy)
    return seen


@pytest.fixture
def quick(monkeypatch: MP) -> list[str | None]:
    """Сверка без Argon2 — всегда «неверный»: для серий неудач, где хеш не предмет теста."""
    seen: list[str | None] = []

    def fake(p: str, h: str | None, *, user_id: int | None = None) -> bool:
        seen.append(h)
        return False

    monkeypatch.setattr(passwords, "verify_password", fake)
    return seen


async def seed(engine: AsyncEngine, email: str, hashed: str, **cols: Any) -> int:
    """Учётка с хешем `hashed`; прочие поля — по умолчанию активной учётки без разового пароля."""
    row = {"active": True, "change": False, "term": None, "failed": 0} | cols
    async with engine.begin() as conn:
        return int((await conn.execute(SEED, {"email": email, "hash": hashed, **row})).scalar_one())


async def enter(
    engine: AsyncEngine, client: aredis.Redis, email: str, password: str, address: str = AD1
) -> User:
    return await login.login(engine, client, email, password, address, now=NOW, limits=LIMITS)


async def refused(
    engine: AsyncEngine, client: aredis.Redis, email: str, password: str, address: str = AD1
) -> str:
    """Отказ входа: его слова."""
    with pytest.raises(LoginRefused) as caught:
        await enter(engine, client, email, password, address)
    return str(caught.value)


async def records(engine: AsyncEngine) -> list[tuple[Any, ...]]:
    """Записи журнала новой сессией: автор, действие, предмет, подробности."""
    async with AsyncSession(engine) as session:
        found = await session.scalars(select(AuditRecord).order_by(AuditRecord.id))
        return [(r.author, str(r.action), r.subject, r.details) for r in found]


async def account(engine: AsyncEngine, user: int) -> User:
    """Учётка новой сессией."""
    async with AsyncSession(engine) as session:
        found = await session.get(User, user)
        assert found is not None
        return found


def failed(email: str, address: str, reason: str) -> dict[str, str]:
    return {"email": email, "address": address, "reason": reason}


async def test_a617_a_right_password_signs_in_and_journals_it(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str
) -> None:
    """A617: `a` с паролем `P`; `login(a, P, Ад1)` — учётка `a`; запись «вход», автор
    `user:<id>`; последний вход — `now`."""
    user = await seed(committed, A, password_hash)
    entered = await enter(committed, client, A, P)
    after = await account(committed, user)
    assert (entered.id, entered.must_change_password, after.last_login_at) == (user, False, NOW)
    assert await records(committed) == [(f"user:{user}", "login", f"user:{user}", {"address": AD1})]


async def test_a_success_zeroes_the_failures_in_a_row(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str
) -> None:
    """Удачный вход обнуляет неудачи подряд."""
    user = await seed(committed, A, password_hash, failed=5)
    await enter(committed, client, A, P)
    assert (await account(committed, user)).failed_in_row == 0


async def test_the_dummy_hash_is_ready_after_the_first_sign_in_of_a_known_email(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str, monkeypatch: MP
) -> None:
    """Подставной хеш готовится при первом входе процесса и знакомой почтой: первый запрос
    незнакомой почты не стоит двух хешей."""
    monkeypatch.setattr(login, "_dummy", [])
    await seed(committed, A, password_hash)
    await enter(committed, client, A, P)
    assert len(login._dummy) == 1 and not passwords.needs_rehash(login._dummy[0])


async def test_a618_a_wrong_password_is_refused_in_words_and_journaled(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str, checks: list[str | None]
) -> None:
    """A618: `login(a, "неверный", Ад1)`; вызывающий после отказа откатывает свою сессию — «отказ
    входа»; запись «неудачный вход» без автора: предмет `user:<id>`, почта `a`, адрес `Ад1`,
    причина; пароля нет; запись и неудачи подряд видны новой сессией."""
    user = await seed(committed, A, password_hash)
    async with AsyncSession(committed) as caller:
        await caller.execute(text("SELECT 1"))
        words = await refused(committed, client, A, "неверный")
        await caller.rollback()
    found = await records(committed)
    assert (words, checks, found) == (
        REFUSED,
        [password_hash],
        [(None, "login_failed", f"user:{user}", failed(A, AD1, "неверный пароль"))],
    )
    assert (await account(committed, user)).failed_in_row == 1


async def test_a619_an_unknown_email_checks_a_dummy_hash_of_the_same_cost(
    committed: AsyncEngine, client: aredis.Redis, checks: list[str | None]
) -> None:
    """A619: `login(x, P, Ад1)` — тот же «отказ входа»; одна сверка с подставным хешем тех же
    параметров; запись без автора и предмета, почта `x`."""
    words = await refused(committed, client, X, P)
    assert (words, len(checks)) == (REFUSED, 1)
    dummy = checks[0]
    assert dummy is not None and dummy.startswith(passwords.PREFIX)
    assert not passwords.needs_rehash(dummy)
    assert await records(committed) == [(None, "login_failed", None, failed(X, AD1, "нет учётки"))]


@pytest.mark.parametrize("typed", [P, NOT_EMAILS["255-in-all"]])
async def test_a620_a_typed_text_that_is_no_email_is_not_written_anywhere(
    committed: AsyncEngine,
    client: aredis.Redis,
    caplog: pytest.LogCaptureFixture,
    quick: list[str | None],
    typed: str,
) -> None:
    """A620: 11 раз `login("сосна-река-гора-ветер", P, Ад1)` — пароль в поле почты; почта из 255
    знаков — «отказ входа»; в записях почта — «‹не почта›»; строка лога упора (11-я) — тоже,
    набранного текста в логе нет."""
    for _ in range(10):
        assert await refused(committed, client, typed, P) == REFUSED
    with pytest.raises(TooManyAttempts):
        await enter(committed, client, typed, P)
    found = await records(committed)
    assert {r[3]["email"] for r in found} == {"‹не почта›"}
    assert len(found) == 10
    logged = [r.getMessage() for r in caplog.records]
    assert any("предел попыток" in line and "‹не почта›" in line for line in logged)
    assert not any(typed in line for line in logged)


async def test_a621_a_disabled_account_is_refused_after_one_check(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str, checks: list[str | None]
) -> None:
    """A621: `u` отключена; `login(u, P, Ад1)` — «отказ входа»; одна сверка хеша; причина в
    записи — «отключена»."""
    user = await seed(committed, U, password_hash, active=False)
    assert (await refused(committed, client, U, P), checks) == (REFUSED, [password_hash])
    assert await records(committed) == [
        (None, "login_failed", f"user:{user}", failed(U, AD1, "отключена"))
    ]


async def test_a622_a_password_of_300_cyrillic_letters_is_refused_in_words(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str
) -> None:
    """A622: `login(a, пароль из 300 кириллических букв, Ад1)` — «отказ входа» словами, без ошибки
    сервера."""
    await seed(committed, A, password_hash)
    assert await refused(committed, client, A, "ж" * 300) == REFUSED


async def test_a627_an_expired_one_time_password_is_refused_after_the_check(
    committed: AsyncEngine, client: aredis.Redis, checks: list[str | None]
) -> None:
    """A627: `a` с разовым `T`, срок прошёл; `login(a, T, Ад1)` — «отказ входа»; одна сверка хеша:
    срок проверен не до хеша; причина в записи — «разовый пароль истёк»; войти можно только после
    `user-reset`."""
    one_time = "K7mPq2xRt9WbHn4D"
    hashed = passwords.hash_password(one_time)
    past = NOW - timedelta(seconds=1)
    user = await seed(committed, A, hashed, change=True, term=past)
    assert (await refused(committed, client, A, one_time), checks) == (REFUSED, [hashed])
    assert (await records(committed))[-1] == (
        None,
        "login_failed",
        f"user:{user}",
        failed(A, AD1, "разовый пароль истёк"),
    )
    async with session_scope(committed) as session:
        _, renewed = await accounts.reset_password(session, A, now=NOW, author=journal.CONSOLE)
    assert (await enter(committed, client, A, renewed)).id == user


async def test_a629_a_one_time_password_in_term_signs_in_with_the_change_flag(
    committed: AsyncEngine, client: aredis.Redis
) -> None:
    """A629: `a` с разовым `T` в сроке; `login(a, T, Ад1)` — учётка `a` и признак «сменить
    пароль»."""
    one_time = "Hn4DbW9tRx2qPm7K"
    term = NOW + timedelta(hours=72)
    user = await seed(committed, A, passwords.hash_password(one_time), change=True, term=term)
    entered = await enter(committed, client, A, one_time)
    assert (entered.id, entered.must_change_password) == (user, True)


async def test_a630_an_old_hash_is_renewed_on_sign_in(
    committed: AsyncEngine, client: aredis.Redis, monkeypatch: MP
) -> None:
    """A630: хеш `a` — с прежним t, длины хеша и соли — нынешние; `login(a, P, Ад1)` — вход
    удачен; хеш в базе — нынешних параметров."""
    current = passwords.HASHER
    old = PasswordHasher(
        time_cost=current.time_cost - 1,
        memory_cost=current.memory_cost,
        parallelism=current.parallelism,
        hash_len=current.hash_len,
        salt_len=current.salt_len,
    )
    with monkeypatch.context() as patch:
        patch.setattr(passwords, "HASHER", old)
        hashed = passwords.hash_password(P)
    assert passwords.needs_rehash(hashed)
    user = await seed(committed, A, hashed)
    await enter(committed, client, A, P)
    renewed = (await account(committed, user)).password_hash
    assert (passwords.needs_rehash(renewed), passwords.verify_password(P, renewed)) == (False, True)


async def test_a_reset_during_the_check_refuses_and_keeps_the_one_time_hash(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str, monkeypatch: MP
) -> None:
    """Сброс между сверкой и записью входа — отказ: `UPDATE` по сверенному хешу не нашёл строки;
    причина — «учётку изменили во время сверки»; хеш в базе — разового пароля сброса."""
    user = await seed(committed, A, password_hash)
    shown: list[str] = []
    real = login._enter

    async def reset_first(*args: Any, **kwargs: Any) -> User | None:
        async with session_scope(committed) as session:
            _, one_time = await accounts.reset_password(session, A, now=NOW, author=journal.CONSOLE)
        shown.append(one_time)
        return await real(*args, **kwargs)

    monkeypatch.setattr(login, "_enter", reset_first)
    assert await refused(committed, client, A, P) == REFUSED
    after = await account(committed, user)
    assert passwords.verify_password(shown[0], after.password_hash)
    assert (await records(committed))[-1][3] == failed(A, AD1, "учётку изменили во время сверки")


@pytest.mark.parametrize("closed", [{"failed_in_row": login.LOCK_AFTER}, {"is_active": False}])
async def test_an_account_closed_during_the_check_is_not_signed_in(
    committed: AsyncEngine,
    client: aredis.Redis,
    password_hash: str,
    monkeypatch: MP,
    closed: dict[str, Any],
) -> None:
    """Между сверкой и записью входа учётку закрыли — сотой неудачей подряд или выключением:
    вход — отказ, записи «вход» нет, последний вход пуст; причина — «учётку изменили во время
    сверки»."""
    user = await seed(committed, A, password_hash)
    real = login._enter

    async def close_first(*args: Any, **kwargs: Any) -> User | None:
        async with session_scope(committed) as session:
            await session.execute(update(User).where(User.id == user).values(**closed))
        return await real(*args, **kwargs)

    monkeypatch.setattr(login, "_enter", close_first)
    assert await refused(committed, client, A, P) == REFUSED
    details = failed(A, AD1, "учётку изменили во время сверки")
    assert await records(committed) == [(None, "login_failed", f"user:{user}", details)]
    assert (await account(committed, user)).last_login_at is None


async def test_a634_the_hash_is_checked_off_the_event_loop(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str, monkeypatch: MP
) -> None:
    """A634: `login(a, P, Ад1)` и параллельная задача цикла событий — задача делает шаги, пока
    идёт сверка: хеш — в потоке."""
    await seed(committed, A, password_hash)
    ticks, during = [0], []
    real = passwords.verify_password

    def slow(p: str, h: str | None, *, user_id: int | None = None) -> bool:
        before = ticks[0]
        time.sleep(0.05)
        verdict = real(p, h, user_id=user_id)
        during.append((ticks[0] - before, threading.current_thread() is threading.main_thread()))
        return verdict

    async def tick() -> None:
        while True:
            ticks[0] += 1
            await asyncio.sleep(0)

    monkeypatch.setattr(passwords, "verify_password", slow)
    ticker = asyncio.create_task(tick())
    try:
        await enter(committed, client, A, P)
    finally:
        ticker.cancel()
    assert len(during) == 1
    assert during[0][0] > 0 and not during[0][1]


async def test_a628_the_hundredth_failure_in_a_row_locks_and_alerts_once(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str, checks: list[str | None]
) -> None:
    """A628: 100 неудач подряд по `u` — 99 до теста, сотая — входом; `login(u, P, Ад1)` — «отказ
    входа»; одна сверка хеша; причина — «закрыта до сброса»; в исходящих одна тревога «100 неудач
    подряд»; после `user-reset u` — вход с `T2`."""
    user = await seed(committed, U, password_hash, failed=99)
    assert await refused(committed, client, U, "неверный") == REFUSED
    checks.clear()
    assert (await refused(committed, client, U, P), checks) == (REFUSED, [password_hash])
    assert (await records(committed))[-1][3] == failed(U, AD1, "закрыта до сброса")
    assert outbox() == [locked(user)]
    async with session_scope(committed) as session:
        _, renewed = await accounts.reset_password(session, U, now=NOW, author=journal.CONSOLE)
    assert (await enter(committed, client, U, renewed, AD2)).id == user


async def test_a628_two_failures_at_once_on_the_hundredth_alert_once(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str
) -> None:
    """A628: сотая и сто первая неудачи пришли одновременно — тревога одна."""
    user = await seed(committed, U, password_hash, failed=99)
    both = [refused(committed, client, U, "неверный"), refused(committed, client, U, "неверный2")]
    assert await asyncio.gather(*both) == [REFUSED, REFUSED]
    assert ((await account(committed, user)).failed_in_row, outbox()) == (101, [locked(user)])


async def test_99_failures_in_a_row_raise_no_alert_and_keep_the_account_open(
    committed: AsyncEngine, client: aredis.Redis, password_hash: str
) -> None:
    """99 неудач подряд — тревоги нет, учётка открыта."""
    user = await seed(committed, U, password_hash, failed=98)
    assert await refused(committed, client, U, "неверный") == REFUSED
    assert outbox() == []
    assert (await enter(committed, client, U, P)).id == user


async def failures(engine: AsyncEngine, client: aredis.Redis, count: int, start: int = 0) -> None:
    """`count` неудач по разным почтам с разных адресов."""
    for n in range(start, start + count):
        address = f"192.0.2.{n % 250 + 1}"
        assert await refused(engine, client, f"e{n}@example.test", P, address) == REFUSED


async def test_a631_a_burst_raises_one_alert_and_another_after_quiet(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None]
) -> None:
    """A631: порог — 30; за окно 31 неудача по разным почтам с разных адресов, ещё два окна выше
    порога — одна тревога «отказы входа»; два окна без перехода — метка тишины сошла; снова окно
    выше — вторая. Конец окна — снятием ключа всплеска, конец тишины — снятием её метки: сроки
    ключей проверены по `PTTL`."""
    await failures(committed, client, 31)
    burst, quiet = await client.pttl(attempts.BURST), await client.pttl(attempts.QUIET)
    assert 0 < burst <= 60_000 and 60_000 < quiet <= 120_000
    for window in (1, 2):
        await client.delete(attempts.BURST)
        await failures(committed, client, 31, start=31 * window)
    assert outbox() == [BURST]
    await client.delete(attempts.BURST, attempts.QUIET)
    await failures(committed, client, 31, start=93)
    assert outbox() == [BURST, BURST]


async def test_the_burst_alert_comes_above_the_threshold_not_on_it(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None]
) -> None:
    """На пороге — тревоги нет, на пороге + 1 — есть."""
    await failures(committed, client, 30)
    assert outbox() == []
    await failures(committed, client, 1, start=30)
    assert outbox() == [BURST]


async def test_a631_refusals_by_the_limit_do_not_count_in_the_burst(
    committed: AsyncEngine, client: aredis.Redis, quick: list[str | None]
) -> None:
    """A631: в окне всплеска отказы по пределу счёт всплеска не меняют."""
    for _ in range(10):
        assert await refused(committed, client, M, P) == REFUSED
    with pytest.raises(TooManyAttempts):
        await enter(committed, client, M, P)
    assert await client.get(attempts.BURST) == b"10"
