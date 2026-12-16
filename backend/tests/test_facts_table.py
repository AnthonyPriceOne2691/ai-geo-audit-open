"""Таблица фактов страниц на настоящем Postgres (A1146): ревизия фактов над прежней головой и её
откат, модель в схеме и сверка перечислений, ограничения по имени с обеих сторон каждой границы,
ключ на аудит без каскада. Строки ставят сырые вставки в транзакции с откатом: набор, его активная
версия, редакция справочника и хозяин фактов (`OWNER`) — строки тестов таблицы шагов; строка фактов
меняет в годной строке одно поле. Вставки с откатом и номера аудитов — помощники тестов таблицы
страниц."""

from __future__ import annotations

from typing import Any

import asyncpg
import dbtools
import pytest
from dbtools import public_tables, version
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_models import BASE, EDGE, OVER, audit, insert_rows, seed
from test_audits_page_table import ACCEPTED, JOURNAL_KEY, audit_ids, verdict

from ai_geo_audit import schema
from ai_geo_audit.storage import models

#: Голова до ревизии фактов: откат на неё снимает таблицу.
BELOW = "0024"
TABLE = "audit_page_facts"
#: Хозяин фактов — строка аудита тестов таблицы шагов.
OWNER = audit(id=10)
#: Годная строка фактов хозяина: `/a`, вид `raw`, версия 1, факты без причины сбоя.
FACTS: dict[str, Any] = {
    "audit_id": 10,
    "path": "/a",
    "view": "raw",
    "version": 1,
    "facts": '{"words": 3}',
}


def row(**changes: Any) -> tuple[str, dict[str, Any]]:
    """Строка фактов хозяина — `/a`, `raw`, версия 1, факты — с правками."""
    return (TABLE, FACTS | changes)


async def test_a1146_facts_revision() -> None:
    """A1146: `alembic upgrade` до прежней головы с пустой схемы, аудит 10 сырой вставкой; `upgrade
    head` — голова `dbtools.HEAD`, таблица `audit_page_facts`, в неё ложится строка; `alembic
    check` — код 0; откат на прежнюю голову снимает таблицу, аудит остаётся; снова `upgrade head`
    — код 0, таблица на месте. Голова — в `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        below = dbtools.alembic("upgrade", BELOW)
        await seed(*BASE, OWNER)
        up = dbtools.alembic("upgrade", "head")
        head, made = await version(), await public_tables()
        await seed(row())
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", BELOW)
        down_head, left, kept = await version(), await public_tables(), await audit_ids()
        again = dbtools.alembic("upgrade", "head")
        head_again, made_again = await version(), await public_tables()
    finally:
        await dbtools.prepare()
    runs = {"до прежней": below, "вверх": up, "check": check, "вниз": down, "снова вверх": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (head, TABLE in made) == (dbtools.HEAD, True)
    assert (down_head, TABLE in left, kept) == (BELOW, False, [10])
    assert (head_again, TABLE in made_again) == (dbtools.HEAD, True)


async def test_a1146_facts_model_is_in_schema(engine: AsyncEngine) -> None:
    """A1146: модель фактов — в `schema.py`; правила моделей и сверка перечислений с базой —
    нарушений 0; вид — колонка-перечисление: её сверка видит."""
    columns = [(t.name, c) for t in schema.metadata.sorted_tables for c in t.columns]
    enums = {f"{table}.{c.name}" for table, c in columns if isinstance(c.type, SqlEnum)}
    assert (TABLE in schema.metadata.tables, f"{TABLE}.view" in enums) == (True, True)
    assert models.model_problems(schema.metadata) == []
    async with engine.connect() as conn:
        assert await models.enum_drift(conn, schema.metadata) == []


#: Сломано одно поле — отказ по имени своего ограничения; годные по ту сторону границы — «принята».
ROWS: list[tuple[str, list[tuple[str, dict[str, Any]]], str]] = [
    ("view-printed", [row(view="printed")], "ck_audit_page_facts_view"),
    ("path-empty", [row(path="")], "ck_audit_page_facts_path"),
    ("path-2049", [row(path=OVER)], "ck_audit_page_facts_path"),
    ("version-negative", [row(version=-1)], "ck_audit_page_facts_version"),
    ("both", [row(failure="копия тела не распаковывается")], "ck_audit_page_facts_one_of"),
    ("neither", [row(facts=None)], "ck_audit_page_facts_one_of"),
    ("again", [row(), row(version=2)], "uq_audit_page_facts_audit_id_path_view"),
    ("no-audit", [row(audit_id=99)], "fk_audit_page_facts_audit_id_audits"),
    ("view-rendered", [row(view="rendered")], ACCEPTED),
    ("raw-and-rendered", [row(), row(view="rendered")], ACCEPTED),
    ("failure-only", [row(facts=None, failure="копии тела нет")], ACCEPTED),
    ("version-0", [row(version=0)], ACCEPTED),
    ("path-1", [row(path="/")], ACCEPTED),
    ("path-2048", [row(path=EDGE)], ACCEPTED),
    ("path-of-another-audit", [audit(id=11, language="en"), row(), row(audit_id=11)], ACCEPTED),
]


@pytest.mark.parametrize(
    ("rows", "expected"), [case[1:] for case in ROWS], ids=[case[0] for case in ROWS]
)
async def test_a1146_raw_insert_refused_by_its_constraint(
    rows: list[tuple[str, dict[str, Any]]], expected: str
) -> None:
    """A1146: сырые вставки фактов хозяина, каждая ломает одно: вид `printed`, путь пустой и 2049
    байт, версия −1, факты вместе с причиной сбоя и ни того ни другого, вторая строка «аудит, путь,
    вид», аудита нет — отказ по имени своего ограничения. Годные по ту сторону границы — вид
    `rendered`, `raw` и `rendered` одного пути, только причина сбоя, версия 0, путь 1 и 2048 байт,
    тот же путь у другого аудита — «принята»."""
    assert await verdict(*BASE, OWNER, *rows) == expected


async def test_a1146_audit_with_facts_is_not_deleted() -> None:
    """A1146: внешний ключ на аудит без каскада — удаление хозяина со строкой фактов — отказ по
    имени ключа; строка цела. Ключ журнала смен статуса снят в той же транзакции: первым отказал бы
    он, как у страниц (A789)."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    refused = None
    try:
        transaction = conn.transaction()
        await transaction.start()
        try:
            await conn.execute(f"ALTER TABLE audit_transitions DROP CONSTRAINT {JOURNAL_KEY}")
            await insert_rows(conn, *BASE, OWNER, row())
            async with conn.transaction():
                await conn.execute("DELETE FROM audits WHERE id = 10")
        except asyncpg.ForeignKeyViolationError as violation:
            refused = violation.constraint_name
        left = await conn.fetchval(f"SELECT count(*) FROM {TABLE} WHERE audit_id = 10")
        await transaction.rollback()
    finally:
        await conn.close()
    assert (refused, left) == ("fk_audit_page_facts_audit_id_audits", 1)
