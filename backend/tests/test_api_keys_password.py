"""Пароль ещё раз перед записью и снятием ключа (A1871): неверный — отказ, окна попыток и счёт
неудач — общие со сменой пароля, сотая подряд гасит пропуска; без Redis — закрыто. Правку пускает
только та учётка, чей пароль сверен: после замка её строка перечитывается из базы.

Сверку видит шпион `checks`; тревоги — в исходящих Redis теста. Ожидания — литералами спеки.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import api_probes as probes
import authtools
import dbtools
import entrytools
import httpx
import masterkeys
import pytest
import redis_fakes
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import journal
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    KEYS,
    WRONG,
    Api,
    accounts,
    api,
    folk,
    hashes,
    held,
    people,
    resolved,
    seed_key,
    three,
)
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_password import HEAD, P2, field
from test_api_session import set_rights
from test_login import LOCKED_TODO, checks, outbox, quick  # noqa: F401 -- фикстуры по именам

from ai_geo_audit.access import accounts as account_actions
from ai_geo_audit.access import password_check
from ai_geo_audit.access.models import User
from ai_geo_audit.access.refusals import SignedOutError
from ai_geo_audit.storage import locks, session_scope

AD1 = authtools.AD1
NO_KEYS = "Действие «Ключи API» не выдано этой учётке — права выдаёт Админ"
FAILED = "password_confirm_failed"


def change_of(api: Api, what: str, seen: str, value: str, **how: str) -> Awaitable[httpx.Response]:  # noqa: F811
    """Запись (`set`) или снятие (`drop`) ключа OpenAI с отпечатком `seen`."""
    return api.set_key(seen, value, **how) if what == "set" else api.drop_key(seen, **how)


@pytest.mark.parametrize("what", ["set", "drop"])
async def test_a1871_a_wrong_password_is_422_journaled_and_counted(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    what: str,
) -> None:
    """A1871: неверный пароль у записи и у снятия — 422 `invalid`, `["body", "password"]`,
    `password_wrong`; ключ прежний; неудач подряд на одну больше; запись
    `password_confirm_failed`: автор и предмет — учётка, адрес и причина."""
    kept = masterkeys.marker()
    seen = await seed_key(committed, "openai", kept)
    response = await change_of(api, what, seen, masterkeys.marker(), password=WRONG)
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    assert field(response.json(), "password", "password_wrong")
    mark = f"user:{api.people['a'].id}"
    details = {"address": AD1, "reason": "неверный пароль"}
    assert await journal() == [(mark, FAILED, mark, details)]
    assert (await entrytools.row(api.people["a"].id))["failed_in_row"] == 1
    assert await resolved(committed) == kept


async def test_a1871_a_right_password_clears_the_window_and_keeps_the_count(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1871, «Устройство»: после неудачи верный пароль — запись проходит, окно учётки снято, а
    неудачи подряд остаются: их снимает вход."""
    user = api.people["a"]
    await api.set_key(None, masterkeys.marker(), password=WRONG)
    window = f"ai-geo-audit:login:password:{user.id}"
    before = entrytools.keys()
    response = await api.set_key(None, masterkeys.marker())
    after = entrytools.keys()
    assert response.status_code == 200, response.text
    assert (window in before, window in after) == (True, False)
    assert (await entrytools.row(user.id))["failed_in_row"] == 1


async def test_a1871_the_window_is_one_with_the_password_change(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A1871: десять неудач `a` за минуту — половина у смены пароля, половина у записи ключа, каждая
    со своего адреса; 11-я — запись ключа с верным паролем и с нового адреса — 429
    `too-many-attempts` с `Retry-After`: окно учётки одно, хеш не сверялся, ключа нет."""
    token = authtools.pass_of(api.people["a"])
    body = {"expected": None, "value": masterkeys.marker(), "password": WRONG}
    app = authtools.app()
    codes = []
    async with app.router.lifespan_context(app):
        for n in range(11):
            sent = body | {"password": authtools.P} if n == 10 else body
            async with probes.client(app, (f"192.0.2.{10 + n}", 40000)) as http:
                if n % 2:
                    answer = await entrytools.change(http, token, WRONG, P2)
                else:
                    answer = await http.post(f"{KEYS}/openai", json=sent, headers=token)
                codes.append(answer.status_code)
    assert codes == [422] * 10 + [429]
    assert authtools.refused(answer, "too-many-attempts") == []
    assert 1 <= int(answer.headers["retry-after"]) <= 60
    assert (len(checks), await resolved(committed)) == (10, None)


async def test_a1871_the_address_window_is_shared_with_the_sign_in(
    api: Api,  # noqa: F811 -- фикстура
    quick: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A1871: 10 неверных входов с `Ад1` по разным почтам, затем запись ключа оттуда же — 429: окно
    адреса одно на вход, смену пароля и ключи."""
    for n in range(10):
        await entrytools.sign_in(api.http, f"x{n}@example.test", WRONG)
    response = await api.set_key(None, masterkeys.marker())
    assert authtools.refused(response, "too-many-attempts") == []
    assert len(quick) == 10


async def test_a1871_without_redis_the_key_is_closed(
    folk: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    master_file: masterkeys.MasterFile,
    monkeypatch: pytest.MonkeyPatch,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A1871: Redis не отвечает — запись с верным паролем — 503 `unavailable`, пароль не сверялся,
    ключ прежний, журнал пуст."""
    kept = masterkeys.marker()
    seen = await seed_key(committed, "openai", kept)
    dead = redis_fakes.url(redis_fakes.closed_port())
    probes.use_database(monkeypatch, dbtools.own_url(), redis=dead)
    async with entrytools.running() as http:
        response = await Api(http, folk).set_key(seen, masterkeys.marker())
    assert authtools.refused(response, "unavailable") == []
    assert (checks, await resolved(committed), await journal()) == ([], kept, [])


async def test_a1871_the_hundredth_failure_ends_the_passes_with_one_alert(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1871: у `a` 99 неудач подряд; неверный пароль у записи ключа — 422, неудач 100, счётчик
    сеансов на 1 больше: пропуск `a` — 403 `signed-out`; тревога одна — «100 неудач подряд»."""
    user = api.people["a"]
    await authtools.change(committed, user, failed_in_row=99)
    token = authtools.pass_of(user)
    response = await api.set_key(None, masterkeys.marker(), password=WRONG)
    found = await entrytools.row(user.id)
    gone = await api.http.get(KEYS, headers=token)
    assert field(response.json(), "password", "password_wrong")
    assert (found["failed_in_row"], found["session_epoch"]) == (100, user.session_epoch + 1)
    assert authtools.refused(gone, "signed-out") == []
    line = "Неудач подряд, последняя — подтверждение паролем: 100"
    alert = [*HEAD, f"Учётка: user:{user.id}", line, f"Что делать: {LOCKED_TODO}"]
    assert outbox() == [alert]


async def test_a1871_an_unparsed_address_is_refused_before_the_window(
    folk: dict[str, User],  # noqa: F811 -- фикстура
    master_file: masterkeys.MasterFile,
    redis_url: str,
    checks: list[str | None],  # noqa: F811 -- фикстура
) -> None:
    """A1871, соседний случай: адрес клиента не разобран — 500 `internal` до места в окне, как у
    входа и смены пароля: одно общее окно закрыло бы правку ключей всем."""
    async with entrytools.running(address="not-an-ip") as http:
        response = await Api(http, folk).set_key(None, masterkeys.marker())
    assert authtools.refused(response, "internal") == []
    assert (entrytools.keys(), checks) == ([], [])


async def test_an_account_gone_before_the_check_is_signed_out(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Учётки не стало между пропуском и сверкой пароля: 403 `signed-out`, ключ прежний."""

    async def gone(*_: object) -> User:
        raise SignedOutError("нет учётки")

    monkeypatch.setattr(password_check, "account_of", gone)
    response = await api.set_key(None, masterkeys.marker())
    assert authtools.refused(response, "signed-out") == []
    assert await resolved(committed) is None


async def reset(engine: AsyncEngine, user: User) -> None:
    """Сброс пароля командой сервера: новый разовый пароль."""
    async with session_scope(engine) as session:
        now = datetime.now(UTC)
        await account_actions.reset_password(session, user.email, now=now, author="консоль")


async def unright(engine: AsyncEngine, user: User) -> None:
    await set_rights(engine, user, {})


async def disable(engine: AsyncEngine, user: User) -> None:
    await authtools.change(engine, user, is_active=False)


async def lock_out(engine: AsyncEngine, user: User) -> None:
    await authtools.change(engine, user, failed_in_row=100)


#: Что сделали с учёткой, пока правка ждала замка: шаг и вид отказа.
MEANWHILE: dict[str, tuple[Callable[[AsyncEngine, User], Awaitable[None]], str]] = {
    "reset": (reset, "signed-out"),
    "disabled": (disable, "signed-out"),
    "locked": (lock_out, "signed-out"),
    "right-removed": (unright, "permission"),
}


@pytest.mark.parametrize("what", ["set", "drop"])
@pytest.mark.parametrize("case", list(MEANWHILE))
async def test_a1871_an_account_changed_while_waiting_changes_no_key(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    case: str,
    what: str,
) -> None:
    """A1871: пароль верный, но пока правка ждёт замка, учётку `uk` сбросили, отключили или закрыли
    сотой неудачей — 403 `signed-out`; сняли личное право — 403 `permission` словами «Ключи API».
    У записи и у снятия ключ прежний, строк `key_set` и `key_dropped` нет."""
    step, kind = MEANWHILE[case]
    kept = masterkeys.marker()
    seen = await seed_key(committed, "openai", kept)
    async with held(locks.SETTINGS):
        sent = asyncio.ensure_future(change_of(api, what, seen, masterkeys.marker(), who="uk"))
        waiting = await dbtools.lock_waiters(locks.SETTINGS, 1, timeout=4)
        await step(committed, api.people["uk"])
    response = await sent
    assert waiting == 1
    assert authtools.refused(response, kind) == []
    if kind == "permission":
        assert response.json()["detail"] == NO_KEYS
    assert await resolved(committed) == kept
    assert await journal("key_set", "key_dropped") == []
