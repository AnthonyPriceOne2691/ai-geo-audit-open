"""Таблица версий файлов отчёта на настоящем Postgres (A1013): ревизия над головой Ч5.1б и её
откат, правила моделей и сверка перечислений; ограничения по имени с обеих сторон границы.

Строки ставят сырые вставки в транзакции с откатом (`refused_by`) над аудитом `OWNER`, как у
таблиц итогов; годные `ready` и `withheld` меняют одно поле (L182).
"""

from __future__ import annotations

import hashlib
from typing import Any

import asyncpg
import dbtools
import pytest
from dbtools import public_tables, refused_by, version
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_models import BASE, audit
from test_checks_models import OTHER, refused_on

from ai_geo_audit import schema
from ai_geo_audit.storage import models

#: Голова под ревизией файлов: подъём идёт с неё, откат — на неё. Номер сдвигает тот, кто
#: сливается позже, вместе с `dbtools.HEAD`.
PRIOR = "0021"
TABLE = "report_files"
ENUMS = {"report_files.kind", "report_files.state"}
ENUM_CHECKS = {"ck_" + name.replace(".", "_") for name in ENUMS}
CHECKS = "SELECT conname FROM pg_constraint WHERE contype = 'c' AND conname = ANY($1::text[])"
CK = "ck_report_files_"
OUTCOME = CK + "outcome"
OWNER = audit(id=10)
BODY = b"PK\x03\x04"
SUM = hashlib.sha256(BODY).hexdigest()
WIDE = chr(0x436)
#: Годная версия `ready` аудита 10: тело, размер и сумма; годная `withheld` — причина без тела.
READY: dict[str, Any] = {
    "audit_id": 10,
    "kind": "xls",
    "language": "ru",
    "version": 1,
    "state": "ready",
    "name": "example.org_2026-12-14_v1.xlsx",
    "body": BODY,
    "size": len(BODY),
    "sha256": SUM,
    "reason": None,
}
NO_BODY: dict[str, Any] = {"body": None, "size": None, "sha256": None}
WITHHELD: dict[str, Any] = READY | NO_BODY | {"state": "withheld", "reason": "формула в файле"}


def ready(**changes: Any) -> tuple[str, dict[str, Any]]:
    return (TABLE, READY | changes)


def withheld(**changes: Any) -> tuple[str, dict[str, Any]]:
    return (TABLE, WITHHELD | changes)


async def enum_checks() -> set[str]:
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return {row["conname"] for row in await conn.fetch(CHECKS, sorted(ENUM_CHECKS))}
    finally:
        await conn.close()


async def test_a1013_the_table_comes_over_the_prior_head_and_goes_with_the_downgrade() -> None:
    """A1013: с пустой схемы `upgrade` на `PRIOR` — таблицы нет; `upgrade head` — голова
    `dbtools.HEAD`, таблица и проверки её перечислений; `alembic check` — код 0; откат на `PRIOR`
    снимает таблицу и проверки; снова `upgrade head` — таблица на месте. Голова — в `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        below = dbtools.alembic("upgrade", PRIOR)
        before = await public_tables()
        up = dbtools.alembic("upgrade", "head")
        head, made, enums = await version(), await public_tables(), await enum_checks()
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", PRIOR)
        down_head, left, enums_left = await version(), await public_tables(), await enum_checks()
        again = dbtools.alembic("upgrade", "head")
        made_again = await public_tables()
    finally:
        await dbtools.prepare()
    runs = {"до головы": below, "вверх": up, "check": check, "вниз": down, "снова": again}
    assert {what: run.stderr for what, run in runs.items() if run.returncode} == {}
    assert (TABLE in before, TABLE in made, enums) == (False, True, ENUM_CHECKS)
    assert (head, down_head, TABLE in left, enums_left) == (dbtools.HEAD, PRIOR, False, set())
    assert TABLE in made_again


async def test_a1013_the_model_is_in_schema_and_follows_the_rules(engine: AsyncEngine) -> None:
    """A1013: модель версий — в `schema.py`; вид и исход — колонки-перечисления; правила моделей
    (A15) и сверка перечислений с базой (A16) — нарушений 0."""
    columns = [(t.name, c) for t in schema.metadata.sorted_tables for c in t.columns]
    enums = {f"{table}.{c.name}" for table, c in columns if isinstance(c.type, SqlEnum)}
    assert (TABLE in schema.metadata.tables, ENUMS - enums) == (True, set())
    assert models.model_problems(schema.metadata) == []
    async with engine.connect() as conn:
        assert await models.enum_drift(conn, schema.metadata) == []


ROWS: list[tuple[str, list[tuple[str, dict[str, Any]]], str | None]] = [
    ("ready-without-body", [ready(**NO_BODY)], OUTCOME),
    ("ready-without-sum", [ready(sha256=None)], OUTCOME),
    ("ready-with-reason", [ready(reason="формула в файле")], OUTCOME),
    ("withheld-without-reason", [withheld(reason=None)], OUTCOME),
    ("withheld-with-body", [withheld(body=BODY, size=len(BODY), sha256=SUM)], OUTCOME),
    ("version-0", [ready(version=0)], CK + "version"),
    ("same-version", [ready(), withheld()], "uq_report_files_audit_id_kind_language_version"),
    ("kind-pdf", [ready(kind="pdf")], CK + "kind"),
    ("state-building", [ready(state="building")], CK + "state"),
    ("language-RU", [ready(language="RU")], CK + "language"),
    ("name-empty", [ready(name="")], CK + "name"),
    ("name-256-bytes", [ready(name="a" * 254 + WIDE)], CK + "name"),
    ("size-off", [ready(size=len(BODY) + 1)], CK + "size"),
    ("sum-upper", [ready(sha256=SUM.upper())], CK + "sha256"),
    ("reason-1001", [withheld(reason=WIDE * 1001)], CK + "reason"),
    ("reason-empty", [withheld(reason="")], CK + "reason"),
    ("without-audit", [ready(audit_id=99)], "fk_report_files_audit_id_audits"),
    ("ready", [ready()], None),
    ("withheld", [withheld()], None),
    ("name-255-bytes", [ready(name="a" * 253 + WIDE)], None),
    ("reason-1000", [withheld(reason=WIDE * 1000)], None),
    ("next-version", [withheld(), ready(version=2)], None),
    ("same-version-other-language", [ready(), ready(language="en")], None),
]


@pytest.mark.parametrize(
    ("rows", "constraint"), [case[1:] for case in ROWS], ids=[case[0] for case in ROWS]
)
async def test_a1013_raw_rows_are_refused_by_their_own_constraint(
    rows: list[tuple[str, dict[str, Any]]], constraint: str | None
) -> None:
    """A1013: `ready` без тела, без суммы и с причиной, `withheld` без причины и с телом — отказ
    `outcome`; версия 0; вторая строка той же версии; вид и исход не из перечня; язык заглавными;
    имя пустое и в 256 байт; размер не тела; сумма заглавными; причина 1001 знак и пустая; версия
    без аудита — отказ по имени своего ограничения. Годные: обе строки исхода, имя в 255 байт,
    причина в 1000 знаков, следующая версия, та же версия на другом языке."""
    assert await refused_by(*BASE, OWNER, *rows) == constraint


async def test_a1013_an_audit_with_a_file_is_not_deleted() -> None:
    """A1013: удаление аудита с версией файла — отказ ключом `RESTRICT`; без версий — удаляется."""
    drop = "DELETE FROM audits WHERE id = 10"
    found = [await refused_on(drop, *BASE, OWNER, ready()), await refused_on(drop, *BASE, OWNER)]
    assert found == ["fk_report_files_audit_id_audits", None]


async def test_a1013_the_row_number_and_the_version_are_apart() -> None:
    """A1013: `id` — номер строки, версия — своя у аудита: при счётчике строк, сдвинутом на 40,
    версия 1 двух аудитов — строки 41 и 42, версия 2 первого — строка 43."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        transaction = conn.transaction()
        await transaction.start()
        try:
            for table, row in (*BASE, OWNER, OTHER):
                marks = ", ".join(f"${n}" for n in range(1, len(row) + 1))
                await conn.execute(
                    f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})", *row.values()
                )
            insert = (
                "INSERT INTO report_files (audit_id, kind, language, version, state, name, reason)"
                " VALUES ($1, 'xls', 'ru', $2, 'withheld', 'f.xlsx', 'причина') RETURNING id"
            )
            await conn.execute("SELECT setval(pg_get_serial_sequence('report_files', 'id'), 40)")
            ids = [await conn.fetchval(insert, *pair) for pair in ((10, 1), (11, 1), (10, 2))]
        finally:
            await transaction.rollback()
    finally:
        await conn.close()
    assert ids == [41, 42, 43]
