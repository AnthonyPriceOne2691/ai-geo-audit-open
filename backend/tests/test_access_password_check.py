"""Сверка пароля вошедшего ядром (Ч1.12б): строки лога, по которым дежурный видит, чья сверка
упёрлась в предел или осталась без Redis, слова отказов, номер учётки у испорченного хеша и замок
строки учётки у допуска правки.

Виды отказов по HTTP — `test_api_keys_password.py` и `test_api_password.py`; слова строк —
литералами (L317). Номеров примеров у тестов нет: спека называет виды, а не строки лога.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import asyncpg
import authtools
import dbtools
import pytest
import redis.asyncio as aredis
import redis_fakes
import test_login
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import P
from sqlalchemy.ext.asyncio import AsyncEngine
from test_access_passwords import LOGGER as HASH_LOGGER
from test_access_passwords import B

from ai_geo_audit.access import attempts, password_check
from ai_geo_audit.access.models import User
from ai_geo_audit.access.refusals import LoginUnavailable, SignedOutError, TooManyAttempts
from ai_geo_audit.access.rights import Right
from ai_geo_audit.config.login import LoginSettings
from ai_geo_audit.storage import session_scope

client, quick, checks = test_login.client, test_login.quick, test_login.checks
Log = pytest.LogCaptureFixture

AD1 = authtools.AD1
NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
#: Предел короче умолчания (10): сверка берёт переданный, а не свой.
TWO = LoginSettings(
    attempts_limit=2, window_seconds=60, burst_threshold=30, burst_window_seconds=60
)
SIGNED_OUT = "Нужен вход — войдите заново"
ROW = "SELECT id FROM users WHERE id = $1 "


def lines(caplog: Log, level: int) -> list[str]:
    """Строки лога сверки уровня `level`."""
    ours = [r for r in caplog.records if r.name == password_check.__name__]
    return [r.getMessage() for r in ours if r.levelno == level]


async def test_the_limit_is_one_line_with_the_account_the_address_and_the_pause(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    client: aredis.Redis,
    quick: list[str | None],
    caplog: Log,
) -> None:
    """Предел 2: две неверные сверки — отказ своими словами, третья — упор в окно до сверки; строка
    одна — чья сверка, номер учётки, адрес и пауза."""
    user = accounts["a"].id
    for _ in range(2):
        with pytest.raises(password_check.WrongPasswordError) as wrong:
            await password_check.confirm(committed, client, user, P, AD1, now=NOW, limits=TWO)
        assert str(wrong.value) == "подтверждение паролем: пароль не принят"
    with pytest.raises(TooManyAttempts) as full:
        await password_check.confirm(committed, client, user, P, AD1, now=NOW, limits=TWO)
    said = f"учётка {user}, адрес 203.0.113.7, пауза {full.value.pause} с"
    assert lines(caplog, logging.WARNING) == [f"подтверждение паролем: предел попыток — {said}"]
    assert len(quick) == 2


PURPOSES = {
    "confirm": (
        password_check.CONFIRM,
        "подтверждение паролем: Redis не ответил — правка закрыта, пароль не сверялся",
    ),
    "change": (
        password_check.CHANGE,
        "смена пароля: Redis не ответил — смена закрыта, пароль не сверялся",
    ),
}


@pytest.mark.parametrize("case", list(PURPOSES))
async def test_without_redis_the_error_line_says_what_is_closed(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    checks: list[str | None],
    caplog: Log,
    case: str,
) -> None:
    """Redis не отвечает: одна строка ERROR — чья сверка и что закрыто; пароль не сверялся."""
    purpose, line = PURPOSES[case]
    dead = attempts.redis_client(redis_fakes.url(redis_fakes.closed_port()))
    try:
        with pytest.raises(LoginUnavailable):
            await password_check.check(
                committed, dead, accounts["a"], P, AD1, purpose=purpose, now=NOW
            )
    finally:
        await dead.aclose()
    assert (lines(caplog, logging.ERROR), checks) == ([line], [])


async def test_a_window_redis_did_not_clear_is_one_warning_and_the_password_stands(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    client: aredis.Redis,
    monkeypatch: pytest.MonkeyPatch,
    caplog: Log,
) -> None:
    """Redis пропал между сверкой и снятием окна: пароль принят, строка WARNING одна, в ней —
    чья сверка."""

    async def lost(*_: object) -> None:
        raise LoginUnavailable

    monkeypatch.setattr(attempts, "forget_email", lost)
    user = accounts["a"]
    verified = await password_check.confirm(committed, client, user.id, P, AD1, now=NOW)
    assert verified == user.password_hash
    said = "Redis не ответил на снятии окна учётки — окно сойдёт само"
    assert lines(caplog, logging.WARNING) == [f"подтверждение паролем: {said}"]


async def test_a_broken_hash_is_logged_with_the_account_number(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    client: aredis.Redis,
    caplog: Log,
) -> None:
    """Хеш учётки испорчен: отказ как у неверного пароля, а строка ERROR называет номер учётки —
    иначе по логу не найти, чей хеш чинить."""
    user = accounts["a"]
    await authtools.change(committed, user, password_hash=B)
    with pytest.raises(password_check.WrongPasswordError):
        await password_check.confirm(committed, client, user.id, P, AD1, now=NOW)
    broken = [r for r in caplog.records if r.name == HASH_LOGGER and r.levelno == logging.ERROR]
    assert [r.__dict__["user_id"] for r in broken] == [user.id]


async def test_an_account_that_is_gone_is_asked_to_sign_in(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """Строки учётки нет — отказ «Нужен вход», а не ошибка чтения."""
    with pytest.raises(SignedOutError) as gone:
        await password_check.account_of(committed, authtools.MISSING)
    assert str(gone.value) == SIGNED_OUT


async def test_the_guard_reads_the_account_from_the_base_not_from_the_session(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """Сессия правки уже держит учётку с прежним хешем, а другая транзакция его сменила: допуск
    видит строку базы — отказ «Нужен вход»."""
    user = accounts["a"]
    async with session_scope(committed) as session:
        held = await session.get(User, user.id)
        await authtools.change(committed, user, password_hash="$argon2id$сменён")
        with pytest.raises(SignedOutError) as stale:
            await password_check.hold(session, user.id, user.password_hash, Right.keys)
    assert held is not None
    assert str(stale.value) == SIGNED_OUT


async def test_the_guard_lets_journal_rows_of_the_account_pass(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """Допуск держит строку учётки `FOR NO KEY UPDATE`: записи со ссылкой на неё берут
    `FOR KEY SHARE` и правку не ждут, а вторая правка той же строки — ждёт."""
    user = accounts["a"]
    found: dict[str, str] = {}
    other = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with session_scope(committed) as session:
            await password_check.hold(session, user.id, user.password_hash, Right.keys)
            for mode in ("FOR KEY SHARE", "FOR NO KEY UPDATE"):
                try:
                    await other.fetch(f"{ROW}{mode} NOWAIT", user.id)
                    found[mode] = "прошло"
                except asyncpg.LockNotAvailableError:
                    found[mode] = "55P03"
    finally:
        await other.close()
    assert found == {"FOR KEY SHARE": "прошло", "FOR NO KEY UPDATE": "55P03"}
