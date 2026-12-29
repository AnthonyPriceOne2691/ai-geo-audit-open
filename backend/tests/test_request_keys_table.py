"""Ключи повторов создания аудита Ч3.9 на тестовой PostgreSQL.

Ревизия 0026 создаёт таблицу поверх существующих учёток и аудитов.
Ограничения проверяем сырыми вставками и чтением каталогов PostgreSQL.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import asyncpg
import dbtools
import pytest
from test_audits_models import BASE, audit, insert_rows, seed
from test_audits_page_table import JOURNAL_KEY
from test_sets_models import connect, fetch

from ai_geo_audit import schema
from ai_geo_audit.storage import models

TABLE = "request_keys"
BELOW = "0025"
KEY = UUID(int=1)
OTHER = UUID(int=2)
DIGEST = "0123456789abcdef" * 4
FINGERPRINT = "ck_request_keys_fingerprint"
RESPONSE = "ck_request_keys_response_code"
USER_FK = "fk_request_keys_user_id_users"
AUDIT_FK = "fk_request_keys_audit_id_audits"
INDEX = "ix_request_keys_user_id_created_at"
FIELDS = (
    "user_id",
    "key",
    "route",
    "fingerprint",
    "audit_id",
    "response_code",
    "created_at",
)
COLUMNS = (
    "SELECT column_name, data_type, is_nullable, column_default"
    " FROM information_schema.columns"
    " WHERE table_schema = 'public' AND table_name = 'request_keys'"
    " ORDER BY ordinal_position"
)
CONSTRAINTS = (
    "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint"
    " WHERE conrelid = 'public.request_keys'::regclass AND contype IN ('p', 'f')"
)
INDEXES = (
    "SELECT c.relname, i.indisunique, i.indisvalid, i.indnkeyatts,"
    " pg_get_indexdef(i.indexrelid, 1, true), pg_get_indexdef(i.indexrelid, 2, true),"
    " i.indpred IS NULL FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid"
    " WHERE i.indrelid = 'public.request_keys'::regclass AND NOT i.indisprimary"
)


def account(number: int) -> tuple[str, dict[str, Any]]:
    """Синтетическая учётка для проверки внешнего ключа без входа в сервис."""
    return "users", {
        "id": number,
        "email": f"request-{number}@example.invalid",
        "password_hash": "$argon2id$synthetic",
    }


PARENTS = (*BASE, audit(id=10), account(20), account(21))


def row(**changes: Any) -> tuple[str, dict[str, Any]]:
    """Годная строка с умолчанием времени и одной проверяемой правкой."""
    values: dict[str, Any] = {
        "user_id": 20,
        "key": KEY,
        "route": "POST /api/audits",
        "fingerprint": DIGEST,
        "audit_id": 10,
        "response_code": 201,
    }
    return TABLE, values | changes


def migrate(*args: str) -> None:
    result = dbtools.alembic(*args)
    assert result.returncode == 0, (args, result.stderr[-2000:])


async def test_request_keys_revision_up_down_up() -> None:
    """После отката остаются оба родителя, повторный подъём создаёт пустую таблицу."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        migrate("upgrade", BELOW)
        assert await dbtools.version() == BELOW
        assert TABLE not in await dbtools.public_tables()
        await seed(*PARENTS)
        migrate("upgrade", "head")
        assert await dbtools.version() == dbtools.HEAD
        assert TABLE in await dbtools.public_tables()
        await seed(row())
        assert await fetch("SELECT user_id, key, audit_id FROM request_keys") == [(20, KEY, 10)]
        migrate("check")
        migrate("downgrade", BELOW)
        assert await dbtools.version() == BELOW
        assert TABLE not in await dbtools.public_tables()
        assert await fetch("SELECT id FROM audits") == [(10,)]
        assert await fetch("SELECT id FROM users ORDER BY id") == [(20,), (21,)]
        migrate("upgrade", "head")
        assert await dbtools.version() == dbtools.HEAD
        assert TABLE in await dbtools.public_tables()
        assert await fetch("SELECT count(*) FROM request_keys") == [(0,)]
        await seed(row())
        assert await fetch("SELECT key FROM request_keys") == [(KEY,)]
        migrate("check")
    finally:
        await dbtools.prepare()


def test_request_keys_in_common_metadata_and_cleanup() -> None:
    """Общая схема управляет таблицей, её ограничениями и очисткой тестовой базы."""
    table = schema.metadata.tables[TABLE]
    assert table.metadata is models.Base.metadata
    assert tuple(table.columns.keys()) == FIELDS
    assert all(not column.nullable for column in table.columns)
    assert tuple(table.primary_key.columns.keys()) == ("user_id", "key")
    assert {constraint.name for constraint in table.constraints} == {
        "pk_request_keys",
        USER_FK,
        AUDIT_FK,
        FINGERPRINT,
        RESPONSE,
    }
    assert {index.name for index in table.indexes} == {INDEX}
    assert dbtools.service_tables().count("public.request_keys") == 1
    assert models.model_problems(schema.metadata) == []


async def test_request_keys_postgres_columns_keys_and_index() -> None:
    """Каталоги показывают фактические типы, обязательность полей и порядок ключей."""
    assert await fetch(COLUMNS) == [
        ("user_id", "bigint", "NO", None),
        ("key", "uuid", "NO", None),
        ("route", "text", "NO", None),
        ("fingerprint", "text", "NO", None),
        ("audit_id", "bigint", "NO", None),
        ("response_code", "bigint", "NO", None),
        ("created_at", "timestamp with time zone", "NO", "now()"),
    ]
    assert dict(await fetch(CONSTRAINTS)) == {
        "pk_request_keys": "PRIMARY KEY (user_id, key)",
        USER_FK: "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT",
        AUDIT_FK: "FOREIGN KEY (audit_id) REFERENCES audits(id) ON DELETE RESTRICT",
    }
    assert await fetch(INDEXES) == [(INDEX, False, True, 2, "user_id", "created_at", True)]


@pytest.fixture
async def parents() -> AsyncIterator[asyncpg.Connection]:
    """Учётки и аудит видны только в транзакции текущего теста."""
    conn = await connect()
    try:
        outer = conn.transaction()
        await outer.start()
        try:
            await insert_rows(conn, *PARENTS)
            yield conn
        finally:
            await outer.rollback()
    finally:
        await conn.close()


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        pytest.param({"fingerprint": "a" * 63}, FINGERPRINT, id="short"),
        pytest.param({"fingerprint": "a" * 65}, FINGERPRINT, id="long"),
        pytest.param({"fingerprint": "A" * 64}, FINGERPRINT, id="uppercase"),
        pytest.param({"fingerprint": "a" * 63 + "g"}, FINGERPRINT, id="non-hex"),
        pytest.param({"response_code": 200}, RESPONSE, id="code-200"),
        pytest.param({"response_code": 202}, RESPONSE, id="code-202"),
        pytest.param({"user_id": 99}, USER_FK, id="missing-user"),
        pytest.param({"audit_id": 99}, AUDIT_FK, id="missing-audit"),
    ],
)
async def test_request_key_refused_by_its_constraint(
    parents: asyncpg.Connection, changes: dict[str, Any], constraint: str
) -> None:
    """Каждая негодная вставка нарушает своё именованное ограничение."""
    with pytest.raises(asyncpg.IntegrityConstraintViolationError) as refused:
        async with parents.transaction():
            await insert_rows(parents, row(**changes))
    assert refused.value.constraint_name == constraint
    assert await parents.fetchval("SELECT count(*) FROM request_keys") == 0


@pytest.mark.parametrize("field", FIELDS)
async def test_request_key_rejects_explicit_null(parents: asyncpg.Connection, field: str) -> None:
    """Явный NULL недопустим и у времени с серверным умолчанием."""
    with pytest.raises(asyncpg.NotNullViolationError) as refused:
        async with parents.transaction():
            await insert_rows(parents, row(**{field: None}))
    assert refused.value.column_name == field
    assert await parents.fetchval("SELECT count(*) FROM request_keys") == 0


async def test_request_key_unique_per_user_and_time_defaults_to_now(
    parents: asyncpg.Connection,
) -> None:
    """Один UUID допустим у разных учёток, одна учётка может иметь несколько UUID."""
    await insert_rows(parents, row(), row(user_id=21), row(key=OTHER))
    with pytest.raises(asyncpg.UniqueViolationError) as refused:
        async with parents.transaction():
            await insert_rows(parents, row(route="POST /api/audits/10/retry"))
    assert refused.value.constraint_name == "pk_request_keys"
    saved = await parents.fetch(
        "SELECT user_id, key, created_at = now(), response_code FROM request_keys"
        " ORDER BY user_id, key"
    )
    assert [tuple(item) for item in saved] == [
        (20, KEY, True, 201),
        (20, OTHER, True, 201),
        (21, KEY, True, 201),
    ]


async def test_request_key_prevents_user_deletion(parents: asyncpg.Connection) -> None:
    """Удаление учётки с сохранённым ключом отклоняется без потери строки."""
    await insert_rows(parents, row())
    with pytest.raises(asyncpg.ForeignKeyViolationError) as refused:
        async with parents.transaction():
            await parents.execute("DELETE FROM users WHERE id = 20")
    assert refused.value.constraint_name == USER_FK
    assert await parents.fetchval("SELECT user_id FROM request_keys") == 20


async def test_audit_with_key_is_kept(parents: asyncpg.Connection) -> None:
    """Ключ повтора запрещает удалить аудит. Обе строки сохраняются после отказа."""
    # Ключ журнала также запрещает удаление аудита. Его восстановит откат фикстуры.
    await parents.execute(f"ALTER TABLE audit_transitions DROP CONSTRAINT {JOURNAL_KEY}")
    await insert_rows(parents, row())
    with pytest.raises(asyncpg.ForeignKeyViolationError) as refused:
        async with parents.transaction():
            await parents.execute("DELETE FROM audits WHERE id = 10")
    assert refused.value.constraint_name == AUDIT_FK
    assert await parents.fetchval("SELECT id FROM audits WHERE id = 10") == 10
    saved = await parents.fetch("SELECT user_id, key, audit_id FROM request_keys")
    assert [tuple(item) for item in saved] == [(20, KEY, 10)]
