"""Маршруты сеанса: «кто я», продление и выход. «Кто я» отдаёт права той же функцией, что их
проверяет; продление не двигает конец входа; выход гасит пропуска всех устройств учётки, пишет
запись и проходит один раз — подряд и разом.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta

import api_probes as probes
import asyncpg
import authtools
import dbtools
import httpx
import passtools
import pytest
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_app import api_connections

from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import read_pass

ME = "/api/auth/me"
RENEW = "/api/auth/renew"
LOGOUT = "/api/auth/logout"
#: Время ответа — ISO 8601, UTC, секунды, `Z` (спека, «Договор»).
MOMENT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
#: Ключи «кто я» — спека, «Договор».
ME_KEYS = {"id", "email", "role", "rights", "must_change_password"}
#: Права «кто я» по таблице прав Ч1.7в, по алфавиту — копия спеки (L317).
ME_RIGHTS = {
    "a": ["costs", "journal", "keys", "settings", "users"],
    "m": ["costs", "settings"],
    "u": [],
}
ROLE_CODES = {"a": "admin", "m": "manager", "u": "user"}
#: Записи журнала: действие, автор, предмет, подробности.
ENTRIES = "SELECT action, author, subject, details FROM audit_log ORDER BY id"


def seconds(moment: datetime) -> datetime:
    """Момент в целых секундах: так его хранит пропуск."""
    return moment.replace(microsecond=0)


def moment_of(value: str) -> datetime:
    """Время ответа по форме договора — в `datetime` UTC."""
    assert MOMENT.fullmatch(value), value
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def renewed(user: User, *, entry: datetime, issued: datetime) -> dict[str, str]:
    """Пропуск после продления: вход в `entry`, выдан в `issued`, подпись `S`, конец — по правилам
    Ч1.7б. Продлением его не получить: прочтение прежнего пропуска идёт по настоящим часам."""
    iat, auth = int(issued.timestamp()), int(entry.timestamp())
    fields = {
        "sub": str(user.id),
        "iat": iat,
        "exp": min(iat + 3600, auth + 12 * 3600),
        "aud": "ai-geo-audit:api",
        "auth_time": auth,
        "purpose": "access",
        "stamp": passtools.stamp_of(passtools.S, user.session_epoch, user.password_hash),
    }
    return {"X-Access-Token": passtools.signed(fields)}


async def entries() -> list[tuple[object, ...]]:
    """Записи журнала сейчас; подробности — словарём."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        rows = await conn.fetch(ENTRIES)
    finally:
        await conn.close()
    return [(r["action"], r["author"], r["subject"], json.loads(r["details"])) for r in rows]


async def set_rights(engine: AsyncEngine, user: User, rights: dict[str, bool]) -> None:
    """Личные права учётки — фиксацией."""
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET rights = CAST(:rights AS jsonb) WHERE id = :id"),
            {"rights": json.dumps(rights), "id": user.id},
        )


@pytest.mark.parametrize("who", ["a", "m", "u"])
async def test_a650_me_is_the_role_and_its_rights_in_order(
    who: str,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A650: `GET /api/auth/me` с `pa`, `pm`, `pu` — 200; ключи — ровно `id`, `email`, `role`,
    `rights`, `must_change_password`. `role` — `admin`, `manager`, `user`, а `rights` — по таблице
    прав Ч1.7в, по алфавиту: у `a` — все пять, у `m` — `costs` и `settings`, у `u` — пусто;
    `must_change_password` — `false`; после запроса соединение пула — `idle`, не `idle in
    transaction`."""
    user = accounts[who]
    async with probes.client(authtools.app()) as http:
        response = await http.get(ME, headers=authtools.pass_of(user))
    states = await api_connections(lambda found: found == ["idle"])
    assert response.status_code == 200
    assert set(response.json()) == ME_KEYS
    assert response.json() == {
        "id": user.id,
        "email": authtools.EMAILS[who],
        "role": ROLE_CODES[who],
        "rights": ME_RIGHTS[who],
        "must_change_password": False,
    }
    assert states == ["idle"]


@pytest.mark.parametrize("who", ["u", "m"])
async def test_a651_me_and_the_routes_ask_one_function_with_own_rights(
    who: str,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A651: у `u` личное `{"keys": true}`, у `m` — `{"costs": false}`; `GET /api/auth/me` и
    пробы пяти прав с `pu` и с `pm`: `rights` у `u` — `keys`, у `m` — `settings`; проба отвечает
    200 ровно на права из `rights`, на прочие — 403 `permission`: «кто я» и маршрут спрашивают
    одну функцию."""
    own = {"u": {"keys": True}, "m": {"costs": False}}[who]
    await set_rights(committed, accounts[who], own)
    sent = authtools.pass_of(accounts[who])
    async with probes.client(authtools.app()) as http:
        me = await http.get(ME, headers=sent)
        probed = {r: await http.get(p, headers=sent) for r, p in probes.RIGHT_PATHS.items()}
    rights = me.json()["rights"]
    assert rights == {"u": ["keys"], "m": ["settings"]}[who]
    assert sorted(str(r) for r, answer in probed.items() if answer.status_code == 200) == rights
    refused = {str(r): authtools.refused(a, "permission") for r, a in probed.items()}
    assert {r: problems for r, problems in refused.items() if r not in rights and problems} == {}


async def test_a654_me_answers_with_the_must_change_password_flag(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A654: `n` с `pn` — `GET /api/auth/me` 200, `must_change_password: true`: маршруты входа
    признак не закрывает."""
    async with probes.client(authtools.app()) as http:
        response = await http.get(ME, headers=authtools.pass_of(accounts["n"]))
    assert response.status_code == 200
    assert response.json()["must_change_password"] is True


async def test_a660_renew_gives_a_new_pass_for_an_hour_and_keeps_the_entry_end(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A660: `pa` выдан 10 мин назад; `POST /api/auth/renew` с ним — 200, тело — ровно `pass`;
    `pass.token` — новый, `read_pass` его принимает; `pass.expires_at` — сейчас + 60 мин;
    `pass.session_ends_at` — как у `pa`: вход + 12 ч; `pa` годен до своего срока."""
    entry = seconds(datetime.now(UTC) - timedelta(minutes=10))
    sent = authtools.pass_of(accounts["a"], now=entry)
    async with probes.client(authtools.app()) as http:
        before = seconds(datetime.now(UTC))
        response = await http.post(RENEW, headers=sent)
        after = datetime.now(UTC)
        still = await http.get(ME, headers=sent)
    assert response.status_code == 200
    assert set(response.json()) == {"pass"}
    given = response.json()["pass"]
    assert set(given) == {"token", "expires_at", "session_ends_at"}
    assert given["token"] != sent["X-Access-Token"]
    assert read_pass(given["token"]).user_id == accounts["a"].id
    hour = timedelta(minutes=60)
    assert before + hour <= moment_of(given["expires_at"]) <= after + hour
    assert moment_of(given["session_ends_at"]) == entry + timedelta(hours=12)
    assert still.status_code == 200


async def test_a661_renew_does_not_move_the_end_of_the_entry(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A661: пропуск `a`: вход — 11 ч 30 мин назад, выдан продлением 10 мин назад;
    `POST /api/auth/renew` — 200; `pass.expires_at` — вход + 12 ч, через 30 мин, а не через 60:
    продление конец входа не двигает."""
    now = seconds(datetime.now(UTC))
    entry = now - timedelta(hours=11, minutes=30)
    sent = renewed(accounts["a"], entry=entry, issued=now - timedelta(minutes=10))
    async with probes.client(authtools.app()) as http:
        response = await http.post(RENEW, headers=sent)
    assert response.status_code == 200
    given = response.json()["pass"]
    end = entry + timedelta(hours=12)
    assert (moment_of(given["expires_at"]), moment_of(given["session_ends_at"])) == (end, end)


@pytest.mark.parametrize("case", ["no-pass", "expired", "after-logout"])
async def test_a662_renew_without_a_good_pass_is_signed_out(
    case: str,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A662: `POST /api/auth/renew` без пропуска, с просроченным, после выхода — 403
    `signed-out` по образцу; нового пропуска нет."""
    user = accounts["a"]
    stale = datetime.now(UTC) - timedelta(minutes=61)
    sent = {
        "no-pass": {},
        "expired": authtools.pass_of(user, now=stale),
        "after-logout": authtools.pass_of(user),
    }[case]
    async with probes.client(authtools.app()) as http:
        if case == "after-logout":
            assert (await http.post(LOGOUT, headers=sent)).status_code == 204
        response = await http.post(RENEW, headers=sent)
    assert authtools.refused(response, "signed-out") == []
    assert "pass" not in response.json()


async def test_a663_logout_ends_every_device_and_is_written_down(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A663: у `a` два пропуска — `issue_pass` дважды, `pa` и `pa2`; `POST /api/auth/logout` с
    `pa`, клиент `Ад1` — 204 без тела; `GET /api/auth/me` с `pa` и с `pa2` — 403 `signed-out`:
    выход — на всех устройствах; счётчик сеансов `a` — на 1 больше; запись «выход», автор и
    предмет `user:<id>`, адрес `Ад1`; пропуск, выданный после, годен."""
    user = accounts["a"]
    now = seconds(datetime.now(UTC))
    pa = authtools.pass_of(user, now=now - timedelta(seconds=1))
    pa2 = authtools.pass_of(user, now=now)
    epoch = await authtools.epoch_of(committed, user)
    async with probes.client(authtools.app(), address=(authtools.AD1, 50000)) as http:
        out = await http.post(LOGOUT, headers=pa)
        first = await http.get(ME, headers=pa)
        second = await http.get(ME, headers=pa2)
        user.session_epoch = await authtools.epoch_of(committed, user)
        fresh = await http.get(ME, headers=authtools.pass_of(user))
    assert (out.status_code, out.content) == (204, b"")
    assert authtools.refused(first, "signed-out") == []
    assert authtools.refused(second, "signed-out") == []
    assert user.session_epoch == epoch + 1
    mark = f"user:{user.id}"
    assert await entries() == [("logout", mark, mark, {"address": authtools.AD1})]
    assert fresh.status_code == 200


async def test_a664_a_second_logout_with_the_same_pass_is_signed_out(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A664: `POST /api/auth/logout` дважды подряд одним `pa` — второй 403 `signed-out`; счётчик
    поднят один раз, запись «выход» одна."""
    user = accounts["a"]
    sent = authtools.pass_of(user)
    epoch = await authtools.epoch_of(committed, user)
    async with probes.client(authtools.app()) as http:
        first = await http.post(LOGOUT, headers=sent)
        second = await http.post(LOGOUT, headers=sent)
    assert first.status_code == 204
    assert authtools.refused(second, "signed-out") == []
    assert await authtools.epoch_of(committed, user) == epoch + 1
    assert [e[0] for e in await entries()] == ["logout"]


async def test_a686_two_logouts_at_once_end_the_sessions_once(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A686: два выхода разом одним `pa`: строку `a` держит замок своей сессии теста (`SELECT …
    FOR UPDATE`); оба запроса ждут его в `pg_locks`, затем замок снят — один 204, другой 403
    `signed-out`: его `UPDATE` с прочитанным счётчиком строки не нашёл; счётчик сеансов `a` — на
    1 больше; запись «выход» одна."""
    user = accounts["a"]
    sent = authtools.pass_of(user)
    epoch = await authtools.epoch_of(committed, user)
    holder = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        lock = holder.transaction()
        await lock.start()
        await holder.execute("SELECT id FROM users WHERE id = $1 FOR UPDATE", user.id)
        async with probes.client(authtools.app()) as http:
            both = asyncio.gather(http.post(LOGOUT, headers=sent), http.post(LOGOUT, headers=sent))
            waiting = await dbtools.row_waiters(2, timeout=5)
            await lock.rollback()
            answers: list[httpx.Response] = await both
    finally:
        await holder.close()
    assert waiting == 2
    assert sorted(a.status_code for a in answers) == [204, 403]
    refused = next(a for a in answers if a.status_code == 403)
    assert authtools.refused(refused, "signed-out") == []
    assert await authtools.epoch_of(committed, user) == epoch + 1
    assert [e[0] for e in await entries()] == ["logout"]
