"""Пропуск по базе: ворота признают пропуск, только если строка `users` есть и `check_pass` её
принял; любой негодный — один 403 `signed-out`, причина — в журнале процесса с номером учётки и без
пропуска; сбой базы на чтении учётки — 500 `internal`, маршрут не вызван. Входы — закрытая проба
Ч1.3 под `signed_in` (срез 1), проба `working_user` (срез 2) и «кто я» (срез 4).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import api_probes as probes
import authtools
import passtools
import pytest
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import issue_pass
from ai_geo_audit.logs import setup as log_setup

#: Входы под пропуском: закрытая проба Ч1.3, проба `working_user`, «кто я».
ENTRIES = [probes.CLOSED, probes.WORKING, "/api/auth/me"]

Make = Callable[[dict[str, User], AsyncEngine, pytest.MonkeyPatch], Awaitable[dict[str, str]]]


async def no_pass(_users: dict[str, User], _db: AsyncEngine, _mp: pytest.MonkeyPatch) -> dict:
    return {}


async def garbage(_users: dict[str, User], _db: AsyncEngine, _mp: pytest.MonkeyPatch) -> dict:
    return {"X-Access-Token": "not-a-pass-at-all"}


async def other_key(users: dict[str, User], _db: AsyncEngine, mp: pytest.MonkeyPatch) -> dict:
    passtools.use_secret(mp, passtools.OTHER)
    sent = authtools.pass_of(users["a"])
    passtools.use_secret(mp, passtools.S)
    return sent


async def expired(users: dict[str, User], _db: AsyncEngine, _mp: pytest.MonkeyPatch) -> dict:
    return authtools.pass_of(users["a"], now=datetime.now(UTC) - timedelta(minutes=61))


async def epoch_raised(users: dict[str, User], db: AsyncEngine, _mp: pytest.MonkeyPatch) -> dict:
    sent = authtools.pass_of(users["a"])
    await authtools.bump_epoch(db, users["a"])
    return sent


async def hash_changed(users: dict[str, User], db: AsyncEngine, _mp: pytest.MonkeyPatch) -> dict:
    sent = authtools.pass_of(users["a"])
    await authtools.change(db, users["a"], password_hash=users["n"].password_hash)
    return sent


async def disabled(users: dict[str, User], db: AsyncEngine, _mp: pytest.MonkeyPatch) -> dict:
    sent = authtools.pass_of(users["a"])
    await authtools.change(db, users["a"], is_active=False)
    return sent


async def no_account(users: dict[str, User], _db: AsyncEngine, _mp: pytest.MonkeyPatch) -> dict:
    ghost = passtools.Holder(
        id=authtools.MISSING,
        password_hash=users["a"].password_hash,
        session_epoch=0,
        is_active=True,
    )
    return {"X-Access-Token": issue_pass(ghost, now=datetime.now(UTC))}


#: Случаи A653: как получить пропуск, слово причины в журнале и номер, если он прочитан.
CASES: dict[str, tuple[Make, str | None, str | None]] = {
    "no-pass": (no_pass, None, None),
    "garbage": (garbage, "не принят", None),
    "other-key": (other_key, "не принят", None),
    "expired": (expired, "просрочен", None),
    "epoch-raised": (epoch_raised, "не действует", "a"),
    "hash-changed": (hash_changed, "не действует", "a"),
    "disabled": (disabled, "не действует", "a"),
    "no-account": (no_account, "учётки нет", "missing"),
}


@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("case", list(CASES))
async def test_a653_any_bad_pass_is_one_signed_out_with_the_reason_in_the_log(
    case: str,
    entry: str,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A653: без пропуска; мусор; под чужим секретом; просроченный; после подъёма счётчика
    сеансов `a`; после смены хеша `a`; после отключения `a`; учётки 999 нет — на закрытой пробе,
    пробе `working_user` и «кто я» всё 403 по образцу `signed-out`: одни слова «Нужен вход —
    войдите заново» на любую причину; в журнале процесса — запись с причиной и номером учётки,
    если он прочитан; текста пропуска нет ни в одной записи."""
    make, reason, whose = CASES[case]
    sent = await make(accounts, committed, monkeypatch)
    probes.CALLS.clear()
    app = authtools.app()
    log_setup.setup_logging(fmt="json")
    capsys.readouterr()
    async with probes.client(app) as http:
        response = await http.get(entry, headers=sent)
    err = capsys.readouterr().err
    assert authtools.refused(response, "signed-out") == []
    assert probes.CALLS == []
    for value in sent.values():
        assert value not in err
    if reason is None:
        return
    said = [r["message"] for r in authtools.json_records(err) if reason in r["message"]]
    assert said, err[-1500:]
    if whose is not None:
        number = authtools.MISSING if whose == "missing" else accounts[whose].id
        assert any(authtools.mentions(message, number) for message in said), said


@pytest.mark.parametrize("entry", ENTRIES)
async def test_a655_database_down_while_reading_the_account_is_internal(
    entry: str,
    hashes: dict[str, str],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A655: база недоступна, пока ворота читают учётку; годный по подписи пропуск учётки 42 — на
    закрытой пробе, пробе `working_user` и «кто я» 500 `internal` с номером запроса; в журнале —
    ERROR с трассировкой и тем же номером; маршрут не вызван: сбой не открывает вход."""
    probes.use_database(monkeypatch, probes.closed_port_url())
    holder = passtools.Holder(id=42, password_hash=hashes["P"], session_epoch=0, is_active=True)
    sent = {"X-Access-Token": issue_pass(holder, now=datetime.now(UTC))}
    probes.CALLS.clear()
    app = authtools.app()
    log_setup.setup_logging(fmt="json")
    capsys.readouterr()
    async with probes.client(app) as http:
        response = await http.get(entry, headers=sent)
    number = response.headers["x-request-id"]
    assert (response.status_code, response.json()["kind"]) == (500, "internal")
    assert number in response.json()["detail"]
    assert probes.CALLS == []
    records = authtools.json_records(capsys.readouterr().err)
    errors = [r for r in records if r["level"] == "ERROR"]
    assert [(r["request_id"], bool(r.get("exc"))) for r in errors] == [(number, True)]


async def test_a_good_pass_reaches_the_route_with_the_email_as_name(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """Контроль без номера примера: годный пропуск `a` — закрытая проба отвечает 200 и именем
    вошедшего, его почтой. Без контроля «после чтения строки — всегда отказ» прошёл бы оба
    примера отказов."""
    probes.CALLS.clear()
    async with probes.client(authtools.app()) as http:
        response = await http.get(probes.CLOSED, headers=authtools.pass_of(accounts["a"]))
    assert (response.status_code, response.json()) == (200, {"visitor": "a@example.test"})
    assert probes.CALLS == ["a@example.test"]
