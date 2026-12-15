"""Смена пароля по HTTP (Ч1.9б): `POST /api/auth/password` под `signed_in` — свой и разовый
пароль; совпадение и правило — до окна и сверки; окно учётки своё, окно адреса — общее со
входом; одна сверка; неудачи подряд и закрытие на сотой — как у входа; удача — новый вход.
Строки A676–A684, A688.

Учётки, пропуска и приложение — `authtools`; приложение — в области `lifespan`. Сверку видит
шпион на `verify_password`. Ожидания — литералами спеки (L317).
"""

from __future__ import annotations

import asyncio
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any

import api_probes as probes
import authtools
import dbtools
import entrytools
import pytest
import redis_fakes
import redistools
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from entrytools import ME
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy.ext.asyncio import AsyncEngine
from test_access_password_rule import first_package_line
from test_api_session import entries, moment_of
from test_login import LOCKED_TODO, checks, outbox, quick  # noqa: F401 -- фикстуры по именам

from ai_geo_audit.access import password_change, passwords
from ai_geo_audit.access.models import User
from ai_geo_audit.access.rights import Right
from ai_geo_audit.logs import setup as log_setup

P, T = authtools.P, authtools.T
AD1 = authtools.AD1
#: Новые пароли примеров — по правилу Ч1.7б, без слов учёток.
P2 = "ольха-туман-берег-ключ"
P3 = "кедр-волна-утёс-рассвет"
WRONG = "wrong-guess-7f3a9c"
#: A679, второй случай: не пароль `u`; новый — тот же текст в форме NFD.
FIR = "ёлка-река-гора-ветер"
TERM = timedelta(hours=12)
#: Тревога «100 неудач подряд», если сотая — у смены; время — `<ts>`.
HEAD = ["[ai-geo-audit · dev] ВНИМАНИЕ: 100 неудач подряд", "Время: <ts>"]


def locked(user: User) -> list[str]:
    line = "Неудач подряд, последняя — смена пароля: 100"
    return [*HEAD, f"Учётка: user:{user.id}", line, f"Что делать: {LOCKED_TODO}"]


def field(response_json: dict[str, object], loc: str, code: str) -> bool:
    """422 `invalid` одной записью `errors`: `["body", loc]` и код."""
    return response_json.get("errors") == [{"loc": ["body", loc], "type": code}]


def mark(user: User) -> str:
    return f"user:{user.id}"


async def test_a676_a_change_is_a_new_sign_in_and_the_old_pass_dies(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
) -> None:
    """A676: `u` с `pu`; `{"current": P, "new": P2}`, клиент `Ад1` — 200: новый `pass` и `me`;
    `pass.session_ends_at` — сейчас + 12 ч; с `pu` — 403 `signed-out`; с новым — 200; вход с `P`
    — 400, с `P2` — 200; запись «смена пароля», автор и предмет `user:<id>`, адрес, паролей нет."""
    user = accounts["u"]
    old = authtools.pass_of(user)
    before = datetime.now(UTC).replace(microsecond=0)
    async with entrytools.running() as http:
        response = await entrytools.change(http, old, P, P2)
        after = datetime.now(UTC)
        new = {"X-Access-Token": response.json()["pass"]["token"]}
        with_old, with_new = await http.get(ME, headers=old), await http.get(ME, headers=new)
        records = await entries()
        by_old = await entrytools.sign_in(http, "u@example.test", P)
        by_new = await entrytools.sign_in(http, "u@example.test", P2)
    body = response.json()
    assert (response.status_code, set(body)) == (200, {"pass", "me"})
    assert before <= moment_of(body["pass"]["session_ends_at"]) - TERM <= after
    assert body["me"]["email"] == "u@example.test"
    assert authtools.refused(with_old, "signed-out") == []
    assert with_new.status_code == 200
    assert (by_old.status_code, by_new.status_code) == (400, 200)
    assert records == [("password_changed", mark(user), mark(user), {"address": AD1})]


async def test_a677_the_one_time_chain_opens_the_work_after_the_change(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
) -> None:
    """A677: вход `n` с `T`; проба `needs(costs)`; смена `{"current": T, "new": P2}`; проба новым
    пропуском — до смены 403 `change-password`, после — 200; у `n` «сменить пароль» — нет, срок
    разового — пусто."""
    user = accounts["n"]
    async with entrytools.running() as http:
        entered = await entrytools.sign_in(http, "n@example.test", T)
        first = {"X-Access-Token": entered.json()["pass"]["token"]}
        before = await http.get(probes.RIGHT_PATHS[Right.costs], headers=first)
        changed = await entrytools.change(http, first, T, P2)
        second = {"X-Access-Token": changed.json()["pass"]["token"]}
        after = await http.get(probes.RIGHT_PATHS[Right.costs], headers=second)
    found = await entrytools.row(user.id)
    assert authtools.refused(before, "change-password") == []
    assert (changed.status_code, after.status_code) == (200, 200)
    assert (found["must_change_password"], found["otp_expires_at"]) == (False, None)


async def test_a678_a_wrong_current_is_422_journaled_and_counted(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
) -> None:
    """A678: смена с неверным `current` — 422 `invalid`, `errors` — `[{"loc": ["body",
    "current"], "type": "password_wrong"}]`; запись «неудачная смена пароля»: автор и предмет
    `user:<id>`, адрес, причина, без значений; неудач подряд `u` — на 1 больше; хеш прежний; `pu`
    годен."""
    user, token = accounts["u"], authtools.pass_of(accounts["u"])
    async with entrytools.running() as http:
        response = await entrytools.change(http, token, WRONG, P2)
        still = await http.get(ME, headers=token)
    found = await entrytools.row(user.id)
    details = {"address": AD1, "reason": "неверный пароль"}
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    assert field(response.json(), "current", "password_wrong")
    assert await entries() == [("password_change_failed", mark(user), mark(user), details)]
    assert (found["failed_in_row"], found["password_hash"]) == (1, user.password_hash)
    assert still.status_code == 200


@pytest.mark.parametrize(
    ("current", "new"),
    [(P, P), (FIR, unicodedata.normalize("NFD", FIR))],
    ids=["same-as-current", "nfd-of-the-sent-current"],
)
async def test_a679_new_equal_to_current_is_refused_before_window_and_check(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    checks: list[str | None],  # noqa: F811 -- фикстура
    current: str,
    new: str,
) -> None:
    """A679: `new` равен `current`; второй случай — `current` «ёлка-река-гора-ветер» (не пароль
    `u`), `new` — тот же текст в форме NFD: оба 422, `["body", "new"]`, `password_same` — до
    места в окне и сверки: ключей Redis нет, сверки не было, хеш прежний, записи нет."""
    user = accounts["u"]
    async with entrytools.running() as http:
        response = await entrytools.change(http, authtools.pass_of(user), current, new)
    found = await entrytools.row(user.id)
    assert response.status_code == 422
    assert field(response.json(), "new", "password_same")
    assert (entrytools.keys(), checks, await entries()) == ([], [], [])
    assert found["password_hash"] == user.password_hash


#: A680: новый пароль не по правилу — причина и код.
WEAK = {
    "14-chars": ("берёза-клён-14", "password_short"),
    "common": (None, "password_common"),
    "account-word": ("veter-берег-туман-ключ", "password_context"),
    "257-chars": ("я" * 257, "password_long"),
}


@pytest.mark.parametrize("case", list(WEAK))
async def test_a680_the_rule_refuses_before_the_counter_and_the_hash(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    redis_url: str,
    checks: list[str | None],  # noqa: F811 -- фикстура
    case: str,
) -> None:
    """A680: верный `current`, а `new`: из 14 знаков; из списка частых; со словом учётки (учётка
    `veter@example.test`, в пароле «veter»); из 257 знаков — 422, `["body", "new"]`:
    `password_short`, `password_common`, `password_context`, `password_long`, а хеш прежний; мест в
    окнах не взято, записи нет: правило — до счётчика и хеша."""
    user = accounts["u"]
    new, code = WEAK[case]
    if case == "account-word":
        await authtools.change(committed, user, email="veter@example.test")
    async with entrytools.running() as http:
        sent = first_package_line() if new is None else new
        response = await entrytools.change(http, authtools.pass_of(user), P, sent)
    found = await entrytools.row(user.id)
    assert len("берёза-клён-14") == 14
    assert response.status_code == 422
    assert field(response.json(), "new", code)
    assert (entrytools.keys(), checks, await entries()) == ([], [], [])
    assert found["password_hash"] == user.password_hash


async def test_a681_ten_wrong_changes_close_the_account_window(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A681: 10 смен у `u` с неверным `current` за минуту, каждая со своего адреса; 11-я — с
    верным `current` и с нового адреса — 429 `too-many-attempts`, хеш не считался; после окна
    верная смена — 200. Конец окна — сроком ключа учётки в 1 мс."""
    user, token = accounts["u"], authtools.pass_of(accounts["u"])
    app = authtools.app()
    async with app.router.lifespan_context(app):
        codes = []
        for n in range(11):
            current = P if n == 10 else WRONG
            async with probes.client(app, (f"192.0.2.{10 + n}", 40000)) as http:
                codes.append((await entrytools.change(http, token, current, P2)).status_code)
        eleventh_checks = len(checks)
        window = f"ai-geo-audit:login:password:{user.id}"
        redistools.client(redistools.session_db()).pexpire(window, 1)
        await asyncio.sleep(0.05)
        async with probes.client(app, ("192.0.2.30", 40000)) as http:
            after = await entrytools.change(http, token, P, P2)
    assert codes == [422] * 10 + [429]
    assert eleventh_checks == 10
    assert after.status_code == 200


async def test_a681_the_address_window_is_shared_with_the_sign_in(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    quick: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A681, второй случай: 10 неверных входов с `Ад1` по разным почтам, затем смена `u` с `Ад1`
    — 429: окно адреса общее со входом."""
    async with entrytools.running() as http:
        tries = [
            (await entrytools.sign_in(http, f"x{n}@example.test", WRONG)).status_code
            for n in range(10)
        ]
        response = await entrytools.change(http, authtools.pass_of(accounts["u"]), P, P2)
    assert tries == [400] * 10
    assert authtools.refused(response, "too-many-attempts") == []
    assert len(quick) == 10


async def test_a682_an_expired_one_time_password_is_not_a_password(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    redis_url: str,
) -> None:
    """A682: `n` вошла с `T`; срок разового прошёл, пропуск ещё годен; смена `{"current": T,
    "new": P2}` — 422 `password_wrong`; причина в записи — «разовый пароль истёк»; неудач подряд
    — на 1 больше; хеш прежний."""
    user = accounts["n"]
    async with entrytools.running() as http:
        entered = await entrytools.sign_in(http, "n@example.test", T)
        token = {"X-Access-Token": entered.json()["pass"]["token"]}
        past = datetime.now(UTC) - timedelta(minutes=1)
        await authtools.change(committed, user, otp_expires_at=past)
        response = await entrytools.change(http, token, T, P2)
    found = await entrytools.row(user.id)
    details = {"address": AD1, "reason": "разовый пароль истёк"}
    assert field(response.json(), "current", "password_wrong")
    assert (await entries())[-1] == ("password_change_failed", mark(user), mark(user), details)
    assert (found["failed_in_row"], found["password_hash"]) == (1, user.password_hash)


async def test_a683_two_changes_at_once_one_wins(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A683: две смены разом с верным `current` `P`: на `P2` и на `P3` — одна 200, другая 422
    `password_wrong`: второй `UPDATE` с прежним хешем строки не нашёл; хеш в базе — победившей;
    записи — «смена пароля» и «неудачная смена пароля» с причиной «пароль уже сменён»; неудач
    подряд — 0: проигравшая в счёт не идёт. «Разом» держит барьер: к записи обе приходят со
    сверенным `P`, под любой нагрузкой."""
    user, token = accounts["u"], authtools.pass_of(accounts["u"])
    both_checked, write = asyncio.Barrier(2), password_change._change

    async def together(*args: Any, **kwargs: Any) -> User | None:
        await asyncio.wait_for(both_checked.wait(), 10)
        return await write(*args, **kwargs)

    monkeypatch.setattr(password_change, "_change", together)
    async with entrytools.running() as http:
        both = await asyncio.gather(
            entrytools.change(http, token, P, P2), entrytools.change(http, token, P, P3)
        )
    found = await entrytools.row(user.id)
    codes = sorted(r.status_code for r in both)
    winner = P2 if both[0].status_code == 200 else P3
    loser = both[1] if both[0].status_code == 200 else both[0]
    lost = {"address": AD1, "reason": "пароль уже сменён"}
    assert codes == [200, 422]
    assert field(loser.json(), "current", "password_wrong")
    assert passwords.verify_password(winner, found["password_hash"])
    assert sorted(await entries(), key=lambda e: e[0]) == [
        ("password_change_failed", mark(user), mark(user), lost),
        ("password_changed", mark(user), mark(user), {"address": AD1}),
    ]
    assert found["failed_in_row"] == 0


async def test_a_change_leaves_no_password_and_no_pass_in_the_log_or_the_journal(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Смена с неверным `current`, затем удачная; логгеры процесса — под перехватом: ни `current`,
    ни `new`, ни присланного, ни выданного пропуска нет ни в логе, ни в журнале действий. То же,
    что A673 держит у входа."""
    sent = authtools.pass_of(accounts["u"])
    app = authtools.app()
    log_setup.setup_logging(fmt="json")
    capsys.readouterr()
    async with entrytools.running(app) as http:
        wrong = await entrytools.change(http, sent, WRONG, P3)
        changed = await entrytools.change(http, sent, P, P2)
    given = changed.json()["pass"]["token"]
    said, kept = capsys.readouterr().err, repr(await entries())
    assert (wrong.status_code, changed.status_code) == (422, 200)
    secrets = [P, P2, P3, WRONG, given, *sent.values()]
    assert [s for s in secrets if s in said or s in kept] == []


@pytest.mark.parametrize("closed", [{"failed_in_row": 100}, {"is_active": False}])
async def test_an_account_closed_during_the_check_keeps_its_password(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    redis_url: str,
    monkeypatch: pytest.MonkeyPatch,
    closed: dict[str, Any],
) -> None:
    """Между сверкой и записью смены учётку закрыли — сотой неудачей подряд или выключением: смена
    с верным `current` — 422 `password_wrong`, хеш прежний; запись одна — «неудачная смена пароля»
    с причиной «учётку изменили во время сверки»; в счёт неудач она не идёт."""
    user, write = accounts["u"], password_change._change

    async def close_first(*args: Any, **kwargs: Any) -> User | None:
        await authtools.change(committed, user, **closed)
        return await write(*args, **kwargs)

    monkeypatch.setattr(password_change, "_change", close_first)
    async with entrytools.running() as http:
        response = await entrytools.change(http, authtools.pass_of(user), P, P2)
    found = await entrytools.row(user.id)
    details = {"address": AD1, "reason": "учётку изменили во время сверки"}
    assert field(response.json(), "current", "password_wrong")
    assert await entries() == [("password_change_failed", mark(user), mark(user), details)]
    assert found["password_hash"] == user.password_hash
    assert found["failed_in_row"] == closed.get("failed_in_row", 0)


async def test_a684_without_redis_the_change_is_503_and_nothing_changes(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A684: Redis недоступен; смена с верным `current` — 503 `unavailable`; хеш прежний; записи
    нет."""
    user = accounts["u"]
    dead = redis_fakes.url(redis_fakes.closed_port())
    probes.use_database(monkeypatch, dbtools.own_url(), redis=dead)
    async with entrytools.running() as http:
        response = await entrytools.change(http, authtools.pass_of(user), P, P2)
    found = await entrytools.row(user.id)
    assert authtools.refused(response, "unavailable") == []
    assert (found["password_hash"], await entries(), checks) == (user.password_hash, [], [])


async def test_a_change_from_an_unparsed_address_is_refused_before_the_window(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """Без номера (критерий 5 спеки): адрес клиента не разобран — смена отклонена, как вход в A689:
    500 `internal` до места в окне; ключей Redis нет, сверки нет, записи нет, хеш прежний."""
    user = accounts["u"]
    async with entrytools.running(address="not-an-ip") as http:
        response = await entrytools.change(http, authtools.pass_of(user), P, P2)
    found = await entrytools.row(user.id)
    assert authtools.refused(response, "internal") == []
    assert (entrytools.keys(), checks, await entries()) == ([], [], [])
    assert found["password_hash"] == user.password_hash


async def test_a688_the_hundredth_failure_of_a_change_locks_and_ends_the_passes(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    redis_url: str,
) -> None:
    """A688: у `u` 99 неудач подряд; смена с `pu` и неверным `current` — 422 `password_wrong`;
    неудач подряд — 100: учётка закрыта до сброса; пропуска гаснут — счётчик сеансов на 1 больше,
    `pu` — 403 `signed-out`; в исходящих одна тревога «100 неудач подряд», предмет `user:<id>`;
    вход `u` с `P` — 400 `bad-credentials`."""
    user = accounts["u"]
    await authtools.change(committed, user, failed_in_row=99)
    token = authtools.pass_of(user)
    async with entrytools.running() as http:
        response = await entrytools.change(http, token, WRONG, P2)
        found = await entrytools.row(user.id)
        gone = await http.get(ME, headers=token)
        entered = await entrytools.sign_in(http, "u@example.test", P)
    assert field(response.json(), "current", "password_wrong")
    assert (found["failed_in_row"], found["session_epoch"]) == (100, user.session_epoch + 1)
    assert authtools.refused(gone, "signed-out") == []
    assert outbox() == [locked(user)]
    assert authtools.refused(entered, "bad-credentials") == []


async def test_a688_a_locked_account_does_not_change_and_its_passes_die(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    redis_url: str,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A688, второй случай: у `a` 100 неудач подряд — закрыта входами, `pa` годен; смена с `pa`
    и верным `current` `P` — 422 `password_wrong` после одной сверки, причина в записи —
    «закрыта до сброса»; неудач подряд — 101; `pa` — 403 `signed-out`; новой тревоги нет; хеш
    прежний."""
    user = accounts["a"]
    await authtools.change(committed, user, failed_in_row=100)
    token = authtools.pass_of(user)
    async with entrytools.running() as http:
        before = await http.get(ME, headers=token)
        response = await entrytools.change(http, token, P, P2)
        gone = await http.get(ME, headers=token)
    found = await entrytools.row(user.id)
    details = {"address": AD1, "reason": "закрыта до сброса"}
    assert before.status_code == 200
    assert field(response.json(), "current", "password_wrong")
    assert len(checks) == 1
    assert await entries() == [("password_change_failed", mark(user), mark(user), details)]
    assert (found["failed_in_row"], found["password_hash"]) == (101, user.password_hash)
    assert authtools.refused(gone, "signed-out") == []
    assert outbox() == []


async def test_a688_a_successful_change_zeroes_the_failures(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    redis_url: str,
) -> None:
    """A688, третий случай: у `m` 5 неудач подряд, смена с верным `current` — 200, неудач подряд
    у `m` — 0."""
    user = accounts["m"]
    await authtools.change(committed, user, failed_in_row=5)
    async with entrytools.running() as http:
        response = await entrytools.change(http, authtools.pass_of(user), P, P2)
    assert response.status_code == 200
    assert (await entrytools.row(user.id))["failed_in_row"] == 0
