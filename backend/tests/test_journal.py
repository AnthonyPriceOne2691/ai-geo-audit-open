"""Журнал действий в базе (Ч1.8а, срез 0): ревизия журнала над прежними учётками и её откат,
колонки журнала, форма автора, чистка тестовой базы с журналом — тесты без номера; замок журнала
триггерами (A610); пустой автор только у неудачного входа (A614).

Роли A610 — без входа, заводятся и снимаются в одной транзакции с откатом: «миграции» — владелец
таблицы, как роль миграций в бою, «приложение» — с правами `deploy/db/roles.sql:64–69` (проба 1
T1, decisions 2026-12-09T21:28Z). Номер — только у случаев строк спеки A610 и A614; прочие
случаи тех же проб — тестами без номера. Отказы CHECK ставят сырые вставки в транзакции с
откатом (`dbtools.refused_by`)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import asyncpg
import dbtools
import passtools
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from dbtools import refused_by, version
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from test_migrations import constraint_names, diffs

from ai_geo_audit import schema
from ai_geo_audit.storage.engine import build_engine

password_hash = passtools.password_hash

#: Ревизия журнала и ревизия до неё — литералами, как у A529: следующая ревизия сервиса их не
#: сдвигает (`downgrade -1` сдвинула бы). Номер журнала — по голове main в день кода (L224).
JOURNAL, BEFORE_JOURNAL = "0012", "0011"
#: Ограничения журнала по соглашению имён — план, срез 0, и форма автора (ведущая 2026-12-10).
CONSTRAINTS = {"pk_audit_log", "ck_audit_log_action", "ck_audit_log_author"}
CONSTRAINTS |= {"ck_audit_log_author_form"}
#: Функция и триггеры замка: в метаданных моделей их нет, их несёт только ревизия.
LOCK_OBJECTS = (
    "SELECT 'функция ' || proname FROM pg_proc WHERE proname = 'audit_log_append_only'"
    " UNION ALL SELECT 'триггер ' || tgname FROM pg_trigger WHERE NOT tgisinternal"
    " AND tgname LIKE 'audit_log%'"
)
LOCK = ["триггер audit_log_no_change", "триггер audit_log_no_truncate"]
LOCK += ["функция audit_log_append_only"]
#: Колонки `users` от ревизии журнала: «сменить пароль» и срок разового пароля.
NEW_COLUMNS = (
    "SELECT column_name, is_nullable FROM information_schema.columns"
    " WHERE table_schema = 'public' AND table_name = 'users'"
    " AND column_name IN ('must_change_password', 'otp_expires_at')"
)
NULLS = {"must_change_password": "NO", "otp_expires_at": "YES"}
#: Колонки журнала (план, срез 0): NULL и умолчание базы по колонке; номер — автонумерацией.
JOURNAL_COLUMNS = (
    "SELECT column_name, is_nullable, column_default, is_identity"
    " FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'audit_log'"
)
SHAPE = {
    "id": ("NO", None, "YES"),
    "at": ("NO", None, "NO"),
    "author": ("YES", None, "NO"),
    "action": ("NO", None, "NO"),
    "subject": ("YES", None, "NO"),
    "details": ("NO", "'{}'::jsonb", "NO"),
}

#: Отказы — литералами (L317): замок — текст триггера, права — слова Postgres (проба 1 T1).
LOCKED = ("42501", "журнал только дописывается")
NO_TRUNCATE = ("42501", "permission denied for table audit_log")
NO_SET = ("42501", 'permission denied to set parameter "session_replication_role"')
UPDATE, DELETE = "UPDATE audit_log SET subject = 'user:0'", "DELETE FROM audit_log"
TRUNCATE, SET = "TRUNCATE audit_log", "SET session_replication_role = replica"
#: Случаи A610 — строка спеки: «роль, оператор» → отказ.
A610 = {
    ("приложение", UPDATE): LOCKED,
    ("приложение", DELETE): LOCKED,
    ("приложение", SET): NO_SET,
    ("миграции", UPDATE): LOCKED,
    ("миграции", DELETE): LOCKED,
    ("миграции", TRUNCATE): LOCKED,
}
#: Те же роли сверх строки A610 (проба 1 T1): отказ прав, до триггера.
BY_RIGHTS = {("приложение", TRUNCATE): NO_TRUNCATE, ("миграции", SET): NO_SET}
#: Права роли приложения — выдачи скрипта ролей деплоя как есть, без своих GRANT: что выдаст
#: скрипт, то увидит и A610 (сверка T6).
ROLES_SCRIPT = dbtools.ROOT / "deploy" / "db" / "roles.sql"
#: Схема public тестовой базы создана заново (`dbtools`), без умолчания initdb: USAGE у PUBLIC —
#: как в базе образа на бою, где роли видят схему через PUBLIC, а не своей выдачей.
PUBLIC_USAGE = "GRANT USAGE ON SCHEMA public TO PUBLIC"
#: Две записи до попыток: «записи целы» — те же строки после.
ENTRIES = (
    "INSERT INTO audit_log (at, author, action, subject) VALUES"
    " (now(), 'user:1', 'account_created', 'user:2'), (now(), NULL, 'login_failed', NULL)"
)
ONE_ENTRY = "INSERT INTO audit_log (at, author, action) VALUES (now(), 'user:1', 'account_created')"
READ = "SELECT id, at, author, action, subject, details FROM audit_log ORDER BY id"
ROLES_LEFT = "SELECT count(*) FROM pg_roles WHERE rolname = ANY($1::text[])"

Shape = tuple[set[str], list[str], dict[str, str], list[tuple[object, ...]]]
Refusal = tuple[str, str]


def app_grants(app: str, owner: str) -> list[str]:
    """Выдачи роли приложения из скрипта ролей деплоя: операторы `GRANT` и `ALTER DEFAULT
    PRIVILEGES … GRANT` роли `:"app_role"` — с ролями теста вместо переменных psql; строки psql и
    комментарии — мимо, `\\gexec` — конец оператора."""
    text = ROLES_SCRIPT.read_text(encoding="utf-8").replace("\\gexec\n", ";\n")
    found = []
    for piece in text.split(";\n"):
        kept = [line.strip() for line in piece.splitlines() if not line.startswith(("--", "\\"))]
        statement = " ".join(line for line in kept if line)
        if (
            statement.startswith(("GRANT ", "ALTER DEFAULT PRIVILEGES"))
            and 'TO :"app_role"' in statement
        ):
            found.append(
                statement.replace(':"app_role"', f'"{app}"').replace(
                    ':"migrate_role"', f'"{owner}"'
                )
            )
    return found


async def commit_user(email: str, password_hash: str) -> None:
    """Учётка до ревизии журнала — сырой вставкой, фиксацией."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        insert = "INSERT INTO users (email, password_hash) VALUES ($1, $2)"
        await conn.execute(insert, email, password_hash)
    finally:
        await conn.close()


async def journal_shape() -> Shape:
    """Что от ревизии журнала есть в базе: ограничения `audit_log`, функция и триггеры замка, две
    колонки `users` с их NULL и учётки — почта и значения этих колонок, если они есть."""
    names = await constraint_names({"audit_log"})
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        objects = sorted(row[0] for row in await conn.fetch(LOCK_OBJECTS))
        columns = {r["column_name"]: r["is_nullable"] for r in await conn.fetch(NEW_COLUMNS)}
        picked = ", ".join(["email", *sorted(columns)])
        users = [tuple(r) for r in await conn.fetch(f"SELECT {picked} FROM users ORDER BY id")]
    finally:
        await conn.close()
    return names, objects, columns, users


async def attempt(
    conn: asyncpg.Connection, statement: str, role: str | None = None
) -> tuple[Refusal, list[asyncpg.Record] | None]:
    """Оператор ролью `role` или суперпользователем — в точке сохранения с откатом: SQLSTATE и
    текст отказа; прошёл — «ok» и записи журнала после него, до отката: откат вернул бы их и после
    прошедшего оператора, а отказ записей не меняет."""
    point = conn.transaction()
    await point.start()
    seen = None
    try:
        if role:
            await conn.execute(f'SET LOCAL ROLE "{role}"')
        await conn.execute(statement)
    except asyncpg.PostgresError as refused:
        got = (str(refused.sqlstate), str(refused))
    else:
        got = ("ok", "")
        seen = await conn.fetch(READ)
    finally:
        await point.rollback()
    return got, seen


async def attempts(
    cases: dict[tuple[str, str], Refusal],
) -> tuple[dict[tuple[str, str], Refusal], int, bool, int]:
    """Роли без входа и две записи журнала — в транзакции с откатом; права роли приложения — из
    скрипта ролей деплоя; каждый случай — оператор его ролью: ответы случаев, записей до попыток,
    целы ли они после каждого прошедшего оператора (чтение до отката его точки) и сколько ролей
    осталось после отката."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        base = await conn.fetchval("SELECT current_database()")
        roles = {"приложение": f"{base}_app", "миграции": f"{base}_owner"}
        whole = conn.transaction()
        await whole.start()
        try:
            for role in roles.values():
                await conn.execute(f'CREATE ROLE "{role}" NOLOGIN')
            await conn.execute(PUBLIC_USAGE)
            await conn.execute(f'ALTER TABLE audit_log OWNER TO "{roles["миграции"]}"')
            for grant in app_grants(roles["приложение"], roles["миграции"]):
                await conn.execute(grant)
            await conn.execute(ENTRIES)
            before = await conn.fetch(READ)
            tries = {case: await attempt(conn, case[1], roles[case[0]]) for case in cases}
        finally:
            await whole.rollback()
        left = await conn.fetchval(ROLES_LEFT, list(roles.values()))
    finally:
        await conn.close()
    got = {case: refusal for case, (refusal, _) in tries.items()}
    intact = all(seen == before for _, seen in tries.values() if seen is not None)
    return got, len(before), intact, left


async def test_journal_revision_comes_over_old_users_and_goes_with_its_downgrade(
    engine: AsyncEngine, password_hash: str
) -> None:
    """Без номера (спека, In scope а; план, срез 0): с пустой схемы — подъём до ревизии перед
    журналом и учётка `a` фиксацией; `upgrade head` — голова `dbtools.HEAD`, ревизия журнала —
    своим файлом, `audit_log` с ограничениями по соглашению имён, функция и два триггера замка, у
    `a` «сменить пароль» — false, срока нет; сверка моделей с базой пуста, `alembic check` — код
    0; откат на ревизию до журнала — ни журнала, ни замка, ни двух колонок, `a` на месте; снова
    `upgrade head` — всё на месте. Голова — в `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        below = dbtools.alembic("upgrade", BEFORE_JOURNAL)
        await commit_user("a@example.test", password_hash)
        up = dbtools.alembic("upgrade", "head")
        head, made = await version(), await journal_shape()
        found = await diffs(engine, schema.metadata)
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", BEFORE_JOURNAL)
        left = await journal_shape()
        again = dbtools.alembic("upgrade", "head")
        made_again = await journal_shape()
    finally:
        await dbtools.prepare()
    script = ScriptDirectory.from_config(Config(str(dbtools.BACKEND / "alembic.ini")))
    files = {r.revision: Path(r.path).name for r in script.walk_revisions()}
    runs = {"до журнала": below, "вверх": up, "check": check, "вниз": down, "снова": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (head, files.get(JOURNAL), found) == (dbtools.HEAD, f"{JOURNAL}_audit_log.py", [])
    full = (CONSTRAINTS, LOCK, NULLS, [("a@example.test", False, None)])
    assert (made, made_again) == (full, full)
    assert left == (set(), [], {}, [("a@example.test",)])


async def test_journal_columns_nulls_and_defaults_are_the_plan() -> None:
    """Без номера (план, срез 0): NULL у колонок `audit_log` — только у автора и предмета,
    умолчание базы — только у подробностей, `'{}'`; у времени умолчания нет — его ставит
    вызывающий явным `now`; номер — автонумерацией. Сверка моделей с базой молчит, если NULL или
    умолчание разом в модели и ревизии."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        rows = await conn.fetch(JOURNAL_COLUMNS)
    finally:
        await conn.close()
    found = {r["column_name"]: tuple(r)[1:] for r in rows}
    assert found == SHAPE


async def test_a610_journal_lock_refuses_both_roles_and_the_entries_stay() -> None:
    """A610: ролью приложения — UPDATE и DELETE на `audit_log` и `SET session_replication_role =
    replica`; ролью миграций — UPDATE, DELETE и TRUNCATE: правка, удаление и очистка — отказ
    `42501` текстом триггера; `SET` — отказ `42501` прав роли: выключить триггеры ей нечем;
    записи целы. Роли без входа — в транзакции с откатом, после неё их нет."""
    assert await attempts(A610) == (A610, 2, True, 0)


async def test_truncate_by_the_app_and_set_by_the_owner_are_refused_by_rights() -> None:
    """Без номера (проба 1 T1, сверх строки спеки о замке журнала): TRUNCATE ролью приложения —
    отказ прав до триггера, права `roles.sql` очистки не дают; `SET session_replication_role`
    ролью миграций — тоже отказ прав; записи целы."""
    assert await attempts(BY_RIGHTS) == (BY_RIGHTS, 2, True, 0)


def entry(**change: object) -> dict[str, object]:
    """Годная запись журнала для сырой вставки: каждый случай меняет в ней одно поле (L182)."""
    at = datetime(2026, 12, 10, tzinfo=UTC)
    return {"at": at, "author": "user:1", "action": "account_created", **change}


async def test_the_base_entry_is_accepted() -> None:
    """Без номера (контроль): годная запись с автором принята — отказы ниже идут от автора, а не
    от строки."""
    assert await refused_by(("audit_log", entry())) is None


async def test_a614_an_entry_without_author_is_refused_by_its_check() -> None:
    """A614: вставка записи журнала с пустым автором и действием «заведение учётки» — отказ базы
    по CHECK `ck_audit_log_author`."""
    assert await refused_by(("audit_log", entry(author=None))) == "ck_audit_log_author"


@pytest.mark.parametrize("action", ["password_reset", "login"])
async def test_other_actions_without_author_are_refused_too(action: str) -> None:
    """Без номера (сверх строки спеки о пустом авторе): «сброс пароля» и «вход» с пустым автором —
    тот же отказ по CHECK `ck_audit_log_author`."""
    refused = await refused_by(("audit_log", entry(author=None, action=action)))
    assert refused == "ck_audit_log_author"


async def test_a614_a_failed_login_without_author_passes() -> None:
    """A614: запись «неудачный вход» с пустым автором — проходит."""
    assert await refused_by(("audit_log", entry(author=None, action="login_failed"))) is None


@pytest.mark.parametrize(
    ("author", "constraint"),
    [
        ("", "ck_audit_log_author_form"),
        ("user:", "ck_audit_log_author_form"),
        ("user:0", "ck_audit_log_author_form"),
        ("user:7 ", "ck_audit_log_author_form"),
        ("Консоль", "ck_audit_log_author_form"),
        ("console", "ck_audit_log_author_form"),
        ("user:42", None),
        ("консоль", None),
    ],
)
async def test_author_is_an_account_or_the_console(author: str, constraint: str | None) -> None:
    """Без номера (решение ведущей 2026-12-10, сверх плана, в сторону спеки: автор — `user:<id>`
    или «консоль», одной постоянной): пустая строка, `user:` без номера, `user:0`, пробел в
    конце, «Консоль» с заглавной и `console` — отказ базы `ck_audit_log_author_form`;
    `user:42` и «консоль» — проходят."""
    refused = await refused_by(("audit_log", entry(author=author)))
    assert refused == constraint


async def test_cleanup_empties_the_journal_and_the_lock_stays_on(committed: AsyncEngine) -> None:
    """Без номера (план, «Уроки до кода»: чистка тестовой базы — с журналом; проба 2 T1): запись
    журнала фиксацией, `dbtools.truncate` — записей нет, следующая — с номером 1; после чистки
    замок снова в силе: DELETE суперпользователем — отказ `42501` текстом триггера."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await conn.execute(ONE_ENTRY)
        await dbtools.truncate(committed)
        left = await conn.fetchval("SELECT count(*) FROM audit_log")
        number = await conn.fetchval(f"{ONE_ENTRY} RETURNING id")
        locked, _ = await attempt(conn, "DELETE FROM audit_log")
    finally:
        await conn.close()
    assert (left, number, locked) == (0, 1, LOCKED)


async def test_cleanup_leaves_its_connection_with_the_replication_role_at_origin() -> None:
    """Без номера (L302): чистка выключает триггеры `SET LOCAL` в своей транзакции — пулом в одно
    соединение: после `truncate` то же соединение видит `session_replication_role` — `origin`.
    Движок фикстур — без пула: каждый раз новое соединение, `SET` вместо `SET LOCAL` там не
    видно."""
    pooled = build_engine("test", url=dbtools.own_url(), pool_size=1, max_overflow=0)
    try:
        await dbtools.truncate(pooled)
        async with pooled.connect() as conn:
            role = await conn.scalar(text("SELECT current_setting('session_replication_role')"))
    finally:
        await pooled.dispose()
    assert role == "origin"
