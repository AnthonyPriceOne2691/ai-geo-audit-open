"""Таблица страниц на настоящем Postgres (A789): ревизия страниц над прежней головой и её откат,
модель в схеме и сверка перечислений, ограничения по имени с обеих сторон каждой границы, ключ
на аудит без каскада. Строки ставят сырые вставки в транзакции с откатом: набор, его активная
версия, редакция справочника и хозяин страниц (`OWNER`) — строки тестов таблицы шагов; страница
меняет в годной строке одно поле."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import asyncpg
import dbtools
import pytest
from dbtools import public_tables, version
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_models import BASE, EDGE, OVER, audit, insert_rows, seed

from ai_geo_audit import schema
from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.storage import models

#: Голова до ревизии страниц: откат на неё снимает таблицу.
BELOW = "0018"
#: Хозяин страниц — строка аудита тестов таблицы шагов.
OWNER = audit(id=10)
#: Годная строка страницы хозяина: исход «прочитана», без кода, причины и копии.
PAGE: dict[str, Any] = {
    "audit_id": 10,
    "path": "/a",
    "source": "crawl",
    "url": "https://example.org/a",
    "final_url": "https://example.org/a",
    "outcome": "read",
    "chain": "[]",
    "headers": "[]",
    "elapsed": timedelta(seconds=0.5),
    "body_bytes": 0,
    "truncated": False,
}
#: Ключ журнала смен статуса на аудит (ревизия 0016) — тоже без каскада.
JOURNAL_KEY = "fk_audit_transitions_audit_id_audits"
ACCEPTED = "принята"
#: Колонки-перечисления страницы: без них сверке перечислений с базой нечего сверять.
ENUMS = {"audit_pages.outcome", "audit_pages.source"}


def page(**changes: Any) -> tuple[str, dict[str, Any]]:
    """Строка страницы хозяина — `/a`, «прочитана», источник `crawl` — с правками."""
    return ("audit_pages", PAGE | changes)


async def verdict(*inserts: tuple[str, dict[str, Any]]) -> str:
    """Сырые вставки по порядку в транзакции с откатом: «принята» или имя нарушенного
    ограничения; NOT NULL — с именем колонки: иначе годный случай прошёл бы и без строки."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        transaction = conn.transaction()
        await transaction.start()
        try:
            await insert_rows(conn, *inserts)
        except asyncpg.NotNullViolationError as violation:
            return f"NOT NULL {violation.column_name}"
        except asyncpg.IntegrityConstraintViolationError as violation:
            return str(violation.constraint_name)
        finally:
            await transaction.rollback()
    finally:
        await conn.close()
    return ACCEPTED


async def audit_ids() -> list[int]:
    """Номера аудитов новым соединением."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return [row["id"] for row in await conn.fetch("SELECT id FROM audits ORDER BY id")]
    finally:
        await conn.close()


async def test_a789_pages_come_with_their_revision_and_go_with_its_downgrade() -> None:
    """A789: `alembic upgrade` до прежней головы с пустой схемы, аудит 10 сырой вставкой; `upgrade
    head` — голова `dbtools.HEAD`, таблица `audit_pages`, в неё ложится страница; `alembic check`
    — код 0; откат на прежнюю голову снимает таблицу целиком, аудит остаётся; снова `upgrade
    head` — код 0, таблица на месте. Голова — в `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        below = dbtools.alembic("upgrade", BELOW)
        await seed(*BASE, OWNER)
        up = dbtools.alembic("upgrade", "head")
        head, made = await version(), await public_tables()
        await seed(page())
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", BELOW)
        down_head, left, kept = await version(), await public_tables(), await audit_ids()
        again = dbtools.alembic("upgrade", "head")
        head_again, made_again = await version(), await public_tables()
    finally:
        await dbtools.prepare()
    runs = {"до прежней": below, "вверх": up, "check": check, "вниз": down, "снова вверх": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (head, "audit_pages" in made) == (dbtools.HEAD, True)
    assert (down_head, "audit_pages" in left, kept) == (BELOW, False, [10])
    assert (head_again, "audit_pages" in made_again) == (dbtools.HEAD, True)


async def test_a789_the_page_model_is_in_schema_and_follows_the_rules(engine: AsyncEngine) -> None:
    """A789: модель страницы — в `schema.py`; правила моделей и сверка перечислений с базой по
    `schema.py` — нарушений 0; исход и источник — колонки-перечисления: их сверка видит."""
    columns = [(t.name, c) for t in schema.metadata.sorted_tables for c in t.columns]
    enums = {f"{table}.{c.name}" for table, c in columns if isinstance(c.type, SqlEnum)}
    assert ("audit_pages" in schema.metadata.tables, ENUMS - enums) == (True, set())
    assert models.model_problems(schema.metadata) == []
    async with engine.connect() as conn:
        assert await models.enum_drift(conn, schema.metadata) == []


#: Сломано одно поле — отказ по имени своего ограничения; годные по ту сторону границы — «принята».
PAGES: list[tuple[str, list[tuple[str, dict[str, Any]]], str]] = [
    ("outcome-lost", [page(outcome="lost")], "ck_audit_pages_outcome"),
    ("source-import", [page(source="import")], "ck_audit_pages_source"),
    ("path-empty", [page(path="")], "ck_audit_pages_path"),
    ("path-2049", [page(path=OVER)], "ck_audit_pages_path"),
    ("path-again", [page(), page(source="export")], "uq_audit_pages_audit_id_path"),
    ("no-audit", [page(audit_id=99)], "fk_audit_pages_audit_id_audits"),
    *((f"outcome-{outcome}", [page(outcome=outcome)], ACCEPTED) for outcome in Outcome),
    ("source-export", [page(source="export")], ACCEPTED),
    ("path-1", [page(path="/")], ACCEPTED),
    ("path-2048", [page(path=EDGE)], ACCEPTED),
    ("path-of-another-audit", [audit(id=11, language="en"), page(), page(audit_id=11)], ACCEPTED),
]


@pytest.mark.parametrize(
    ("pages", "expected"), [case[1:] for case in PAGES], ids=[case[0] for case in PAGES]
)
async def test_a789_raw_page_insert_is_refused_by_its_own_constraint(
    pages: list[tuple[str, dict[str, Any]]], expected: str
) -> None:
    """A789: сырые вставки страниц хозяина, каждая ломает одно: исход `lost`, источник `import`,
    путь пустой и 2049 байт, второй путь у аудита, аудита нет — отказ по имени своего
    ограничения. Годные по ту сторону границы — каждый из пяти исходов, источник `export`, путь 1
    и 2048 байт (случайных), тот же путь у другого аудита — «принята». Пути 2049 и 2048 байт
    кончаются на «п»: знаков в них на один меньше."""
    assert await verdict(*BASE, OWNER, *pages) == expected


async def test_a789_an_audit_with_pages_is_not_deleted() -> None:
    """A789: внешний ключ на аудит без каскада — удаление хозяина со страницей — отказ по имени
    ключа; страница цела. Ключ журнала смен статуса снят в той же транзакции: строка журнала есть
    у каждого аудита, и первым отказал бы он."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    refused = None
    try:
        transaction = conn.transaction()
        await transaction.start()
        try:
            await conn.execute(f"ALTER TABLE audit_transitions DROP CONSTRAINT {JOURNAL_KEY}")
            await insert_rows(conn, *BASE, OWNER, page())
            async with conn.transaction():
                await conn.execute("DELETE FROM audits WHERE id = 10")
        except asyncpg.ForeignKeyViolationError as violation:
            refused = violation.constraint_name
        left = await conn.fetchval("SELECT count(*) FROM audit_pages WHERE audit_id = 10")
        await transaction.rollback()
    finally:
        await conn.close()
    assert (refused, left) == ("fk_audit_pages_audit_id_audits", 1)
