"""Учётка в базе (Ч1.7г): таблица `users` на настоящем Postgres — ревизия `0010` и её откат
(A157), `schema.py` в чистом процессе (A158), умолчания и время транзакции (A159), ограничения
по имени (A160), пропуск по строке и перечитанная строка (A161), права по строке через
`User.actor()` (A162); колонки базы — ровно таблица спеки с двумя колонками Ч1.8а и двумя Ч1.8б,
NOT NULL — кроме срока разового пароля и последнего входа, путь личных прав `strict`, ревизия
счёта входа и её откат, умолчания и проверка неудач подряд (тесты без номера).

`P`, `H` и секрет подписи `S` — из Ч1.7а1 и Ч1.7б (`passtools`). Отказы ставят сырые вставки в
транзакции с откатом (`dbtools.refused_by`); строки моделью — в сессии фикстуры, во внешней
транзакции теста."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import dbtools
import passtools
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from dbtools import public_tables, refused_by, version
from passtools import PHRASES, P
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_migrations import constraint_names, diffs

from ai_geo_audit import schema
from ai_geo_audit.access import passwords
from ai_geo_audit.access.models import User
from ai_geo_audit.access.passes import PassRefused, check_pass, issue_pass, read_pass
from ai_geo_audit.access.rights import Role, rights_of

signing, password_hash = passtools.signing, passtools.password_hash

#: Ограничения `users` по соглашению имён — таблица спеки и проверка неудач подряд Ч1.8б.
USERS_CONSTRAINTS = {
    "pk_users",
    "uq_users_email",
    "ck_users_role",
    "ck_users_rights",
    "ck_users_password_hash",
    "ck_users_session_epoch",
    "ck_users_failed_in_row",
}
#: Колонки `users` — таблица спеки Ч1.7г, две колонки Ч1.8а — «сменить пароль» и срок разового
#: пароля — и две Ч1.8б: неудачи входа подряд и последний вход.
COLUMNS = (
    "id",
    "email",
    "role",
    "rights",
    "password_hash",
    "is_active",
    "session_epoch",
    "created_at",
    "must_change_password",
    "otp_expires_at",
    "failed_in_row",
    "last_login_at",
)
_COLUMNS = (
    "SELECT column_name, is_nullable FROM information_schema.columns "
    "WHERE table_schema = 'public' AND table_name = 'users'"
)


#: Ревизия `users` и ревизия до неё — литералами, как у A529: над `users` — другие ревизии, и
#: `downgrade -1` с головы снял бы последнюю, а не `users`.
USERS, BEFORE_USERS = "0010", "0009"
#: Ревизия счёта входа Ч1.8б и ревизия до неё — литералами, как у журнала: следующая ревизия
#: сервиса их не сдвигает. Номер — по голове main в день кода (L224).
LOGIN_COUNTS, BEFORE_LOGIN_COUNTS = "0014", "0013"

#: Правки строки в базе сырым SQL после выдачи пропуска (A161): `:new` — новый хеш.
CHANGES = {
    "epoch": "UPDATE users SET session_epoch = session_epoch + 1 WHERE id = :id",
    "hash": "UPDATE users SET password_hash = :new WHERE id = :id",
    "inactive": "UPDATE users SET is_active = false WHERE id = :id",
}


def row(good_hash: str, **change: object) -> dict[str, object]:
    """Годная строка `users` для сырой вставки: каждая проба A160 меняет в ней одно поле."""
    return {"email": "a@example.org", "password_hash": good_hash, **change}


@pytest.fixture(scope="module")
def new_hash() -> str:
    """Хеш другого пароля — новый хеш строки (A161), один раз на модуль."""
    return passwords.hash_password("липа-ручей-холм-облако")


async def account(session: AsyncSession, good_hash: str, **fields: object) -> User:
    """Строка `users` в сессии теста: почта, хеш и поля `fields`; значения — из базы."""
    user = User(email="a@example.org", password_hash=good_hash, **fields)
    session.add(user)
    await session.flush()
    await session.refresh(user)
    return user


async def reread(session: AsyncSession, user: User) -> User:
    """Строка заново из базы, а не из карты сессии: `populate_existing` (L246, L353)."""
    query = select(User).where(User.id == user.id).execution_options(populate_existing=True)
    return (await session.execute(query)).scalar_one()


async def test_a157_users_comes_with_0010_and_goes_with_its_downgrade(
    engine: AsyncEngine,
) -> None:
    """A157: `upgrade head` с пустой схемы — голова `dbtools.HEAD`, ревизия `users` —
    `0010_users.py`, таблица `users` с ограничениями по соглашению имён; сверка моделей с базой
    пуста; `alembic check` по настоящей цепочке — код 0; откат на ревизию до `users` убирает
    `users`, снова `upgrade head` — код 0 и таблица на месте. В `finally` база возвращается на
    голову."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        up = dbtools.alembic("upgrade", "head")
        made, current = await public_tables(), await version()
        names = await constraint_names({"users"})
        found = await diffs(engine, schema.metadata)
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", BEFORE_USERS)
        after_down = await public_tables()
        again = dbtools.alembic("upgrade", "head")
        after_again = await public_tables()
    finally:
        await dbtools.prepare()
    script = ScriptDirectory.from_config(Config(str(dbtools.BACKEND / "alembic.ini")))
    head = Path(script.get_revision(USERS).path).name
    runs = {"вверх": up, "check": check, "вниз": down, "снова вверх": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (current, head, "users" in made) == (dbtools.HEAD, f"{USERS}_users.py", True)
    assert (names, found) == (USERS_CONSTRAINTS, [])
    assert ("users" in after_down, "users" in after_again) == (False, True)


def test_a158_schema_brings_users_in_a_clean_process() -> None:
    """A158: `schema.py` в чистом процессе — `users` среди таблиц сервиса. В общем прогоне модуль
    моделей учётки уже импортировали тесты, и A15 видит `users` и без строки в `schema.py`;
    чистый процесс знает только `schema.py`, как `migrations/env.py`."""
    keep = {k: v for k, v in os.environ.items() if k.startswith("COVERAGE_") or k == "PYTHONPATH"}
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONUTF8": "1", **keep}
    code = "from ai_geo_audit import schema; print(*sorted(schema.metadata.tables))"
    run = subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert (run.returncode, "users" in run.stdout.split()) == (0, True), run.stderr[-800:]


async def test_a159_a_row_with_email_and_hash_gets_the_defaults(
    session: AsyncSession, password_hash: str
) -> None:
    """A159: строка `users` только с почтой и хешем — роль `user`, права `{}`, активна, счётчик 0:
    умолчания базы, модель их читает."""
    user = User(email="a@example.org", password_hash=password_hash)
    session.add(user)
    await session.flush()
    await session.refresh(user)
    assert (user.role, user.rights, user.is_active, user.session_epoch) == (Role.user, {}, True, 0)


async def test_a159_two_rows_in_one_transaction_share_created_at(
    session: AsyncSession, password_hash: str
) -> None:
    """A159: две строки `users` в одной транзакции, между вставками — пауза: `created_at` равны и
    в UTC — время транзакции (`now()`), а не время вставки."""
    first = User(email="a@example.org", password_hash=password_hash)
    session.add(first)
    await session.flush()
    await session.execute(text("SELECT pg_sleep(0.05)"))
    second = User(email="b@example.org", password_hash=password_hash)
    session.add(second)
    await session.flush()
    for user in (first, second):
        await session.refresh(user)
    a, b = first.created_at, second.created_at
    assert (a is not None, a == b, a and a.utcoffset()) == (True, True, timedelta(0))


async def test_a159_role_is_stored_as_its_value(session: AsyncSession, password_hash: str) -> None:
    """A159: `Role.manager` (строка спеки — `Role.MANAGER`) в базе, чтение сырым SQL — `manager`:
    хранится значение. У `Role` имя члена и значение совпадают; что помощник пишет значение, а не
    имя, держит A16 на `Status.DONE` (decisions 2026-12-09)."""
    user = User(email="m@example.org", password_hash=password_hash, role=Role.manager)
    session.add(user)
    await session.flush()
    stored = await session.scalar(text("SELECT role FROM users WHERE id = :id"), {"id": user.id})
    assert stored == "manager"


async def test_a160_the_base_row_is_accepted(password_hash: str) -> None:
    """A160: годная строка проб принята — отказы ниже идут от поля, а не от строки."""
    assert await refused_by(("users", row(password_hash))) is None


async def test_a160_a_second_account_with_the_same_email_is_refused(password_hash: str) -> None:
    """A160: вторая учётка с той же почтой — отказ базы `uq_users_email`."""
    same = row(password_hash)
    assert await refused_by(("users", same), ("users", same)) == "uq_users_email"


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("role", "engineer", "ck_users_role"),
        ("rights", '{"keys": "false"}', "ck_users_rights"),
        ("rights", '{"keys": 1}', "ck_users_rights"),
        ("rights", '{"keys": null}', "ck_users_rights"),
        ("rights", "[]", "ck_users_rights"),
        ("rights", '{"keys": {"a": true}}', "ck_users_rights"),
        ("password_hash", P, "ck_users_password_hash"),
        ("session_epoch", -1, "ck_users_session_epoch"),
    ],
    ids=[
        "role-engineer",
        "rights-false-as-text",
        "rights-one",
        "rights-null",
        "rights-array",
        "rights-nested",
        "hash-plain-text",
        "epoch-minus-one",
    ],
)
async def test_a160_a_bad_field_is_refused_by_its_constraint(
    field: str, value: object, constraint: str, password_hash: str
) -> None:
    """A160: роль `engineer` сырой вставкой; права `{"keys": "false"}`, `{"keys": 1}`,
    `{"keys": null}`, `[]` и `{"keys": {"a": true}}`; `password_hash` — `P` открытым текстом;
    счётчик сеансов −1 — отказ базы по имени ограничения."""
    assert await refused_by(("users", row(password_hash, **{field: value}))) == constraint


async def test_a161_a_pass_issued_by_the_row_is_accepted(
    session: AsyncSession, password_hash: str
) -> None:
    """A161: учётка в базе, пропуск по её строке — `check_pass` принимает. Номер учётки разведён с
    номером строки: счётчик `id` поставлен на 41 — учётка 42 (L250, L297)."""
    await session.execute(text("SELECT setval(pg_get_serial_sequence('users', 'id'), 41)"))
    user = await account(session, password_hash)
    claims = read_pass(issue_pass(user, now=datetime.now(UTC)))
    check_pass(claims, user)
    assert (user.id, claims.user_id) == (42, 42)


@pytest.mark.parametrize("change", ["epoch", "hash", "inactive"])
async def test_a161_a_change_in_the_database_revokes_the_pass(
    session: AsyncSession, password_hash: str, new_hash: str, change: str
) -> None:
    """A161: пропуск по строке, затем в базе сырым SQL `session_epoch = session_epoch + 1`, новый
    хеш или `is_active = false`, строка перечитана — «не действует»."""
    user = await account(session, password_hash)
    token = issue_pass(user, now=datetime.now(UTC))
    await session.execute(text(CHANGES[change]), {"id": user.id, "new": new_hash})
    again = await reread(session, user)
    with pytest.raises(PassRefused) as caught:
        check_pass(read_pass(token), again)
    assert (caught.value.reason, str(caught.value)) == ("revoked", PHRASES["revoked"])


async def test_a162_the_own_right_of_the_row_is_added(
    session: AsyncSession, password_hash: str
) -> None:
    """A162: строка — роль `user`, `{"costs": true}`, активна: права по строке — `costs`; `Actor`
    несёт номер учётки этой строки."""
    user = await account(session, password_hash, rights={"costs": True})
    actor = user.actor()
    assert (rights_of(actor), actor.user_id) == ({"costs"}, user.id)


async def test_a162_an_inactive_admin_has_no_rights(
    session: AsyncSession, password_hash: str
) -> None:
    """A162: строка — роль `admin`, не активна: прав по строке нет."""
    user = await account(session, password_hash, role=Role.admin, is_active=False)
    assert rights_of(user.actor()) == set()


async def test_a162_an_unknown_own_right_is_an_error(
    session: AsyncSession, password_hash: str
) -> None:
    """A162: строка с `{"wings": true}` — `ValueError` «право «wings» неизвестно», а не «права
    нет»: имён прав база не проверяет, их проверяет `Actor`."""
    user = await account(session, password_hash, rights={"wings": True})
    with pytest.raises(ValueError, match="право «wings» неизвестно"):
        user.actor()


async def test_rights_path_is_strict_an_array_value_is_refused(password_hash: str) -> None:
    """Без номера (пробы T1, decisions 2026-12-09): права `{"keys": [true]}` — отказ
    `ck_users_rights`. Путь `strict`: в `lax` фильтр разворачивает массив, и строка прошла бы —
    строки A160 этого не различают."""
    refused = await refused_by(("users", row(password_hash, rights='{"keys": [true]}')))
    assert refused == "ck_users_rights"


async def test_users_columns_are_the_spec_table_and_only_the_two_times_are_null() -> None:
    """Без номера (L290; чтение второй 2026-12-08): колонки `users` в базе — ровно колонки
    таблицы спеки, две колонки Ч1.8а и две Ч1.8б, и у каждой NOT NULL, кроме срока разового пароля
    — NULL «срока нет» — и последнего входа — NULL «входа не было». Сверка моделей с базой молчит,
    если NULL разом в модели и ревизии, CHECK на NULL молчит, правила A15 NULL не смотрят."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        rows = await conn.fetch(_COLUMNS)
    finally:
        await conn.close()
    nulls = dict.fromkeys(COLUMNS, "NO") | {"otp_expires_at": "YES", "last_login_at": "YES"}
    assert {r["column_name"]: r["is_nullable"] for r in rows} == nulls


async def commit_account(email: str, good_hash: str) -> None:
    """Учётка сырой вставкой с фиксацией: строка, что была до ревизии счёта входа."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        sql = "INSERT INTO users (email, password_hash) VALUES ($1, $2)"
        await conn.execute(sql, email, good_hash)
    finally:
        await conn.close()


#: Колонки счёта входа Ч1.8б.
LOGIN_COLUMNS = {"failed_in_row", "last_login_at"}


async def login_counts_shape() -> tuple[bool, set[str], list[tuple[object, ...]]]:
    """Есть ли проверка неудач подряд, какие из двух колонок счёта входа есть и строки `users`:
    почта и — если обе колонки есть — неудачи подряд и последний вход. Откат, что забыл одну
    колонку, виден во втором члене."""
    checks = await constraint_names({"users"})
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        present = {r["column_name"] for r in await conn.fetch(_COLUMNS)} & LOGIN_COLUMNS
        query = (
            "SELECT email, failed_in_row, last_login_at FROM users ORDER BY email"
            if present == LOGIN_COLUMNS
            else "SELECT email FROM users ORDER BY email"
        )
        rows = await conn.fetch(query)
    finally:
        await conn.close()
    return "ck_users_failed_in_row" in checks, present, [tuple(r) for r in rows]


async def test_login_counts_revision_comes_over_old_users_and_goes_with_its_downgrade(
    engine: AsyncEngine, password_hash: str
) -> None:
    """Без номера (Ч1.8б; L19): с пустой схемы — подъём до ревизии перед счётом входа и
    учётка `a` фиксацией; `upgrade head` — ревизия счёта своим файлом, у `a` неудач подряд 0,
    последнего входа нет, проверка неудач подряд на месте; сверка моделей с базой пуста, `alembic
    check` — код 0; откат на ревизию до счёта — ни двух колонок, ни проверки, `a` на месте; снова
    `upgrade head` — всё на месте. Голова — в `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        below = dbtools.alembic("upgrade", BEFORE_LOGIN_COUNTS)
        await commit_account("a@example.test", password_hash)
        up = dbtools.alembic("upgrade", "head")
        made = await login_counts_shape()
        found = await diffs(engine, schema.metadata)
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", BEFORE_LOGIN_COUNTS)
        left = await login_counts_shape()
        again = dbtools.alembic("upgrade", "head")
        made_again = await login_counts_shape()
    finally:
        await dbtools.prepare()
    script = ScriptDirectory.from_config(Config(str(dbtools.BACKEND / "alembic.ini")))
    files = {r.revision: Path(r.path).name for r in script.walk_revisions()}
    runs = {"до счёта": below, "вверх": up, "check": check, "вниз": down, "снова": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (files.get(LOGIN_COUNTS), found) == (f"{LOGIN_COUNTS}_login_counts.py", [])
    full = (True, LOGIN_COLUMNS, [("a@example.test", 0, None)])
    gone = (False, set(), [("a@example.test",)])
    assert (made, made_again, left) == (full, full, gone)


async def test_failed_in_row_below_zero_is_refused_by_its_check(password_hash: str) -> None:
    """Без номера (Ч1.8б; L182): неудачи подряд −1 при годных прочих колонках — отказ
    базы `ck_users_failed_in_row`: случай ломает только эту проверку."""
    refused = await refused_by(("users", row(password_hash, failed_in_row=-1)))
    assert refused == "ck_users_failed_in_row"


async def test_new_row_has_no_failures_in_row_and_no_last_login(
    session: AsyncSession, password_hash: str
) -> None:
    """Без номера (Ч1.8б): строка только с почтой и хешем — неудач подряд 0 умолчанием
    базы, последнего входа нет; модель их читает."""
    user = await account(session, password_hash)
    assert (user.failed_in_row, user.last_login_at) == (0, None)
