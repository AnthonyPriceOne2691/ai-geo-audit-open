"""Запись обхода в базе (Ч4.5; A1712): таблица одной строкой на аудит — ревизия над головой main и
её откат, модель против базы. Ревизия ищется по имени файла, а не по номеру: номер — по голове
main на день слияния; ревизия под ней — из самого файла (приём `test_access_models`). Ниже — какую
строку таблица не примет и какую примет."""

from __future__ import annotations

from pathlib import Path

import asyncpg
import crawl_seed as seed
import dbtools
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from dbtools import public_tables, refused_by, version
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_models import BASE, audit
from test_migrations import VERSIONS, diffs

from ai_geo_audit import schema

#: Номер аудита строк записи обхода.
NUMBER = 21


def revision_of(table: str) -> tuple[str, str]:
    """Ревизия таблицы по имени файла `NNNN_<table>.py` и ревизия под ней; файл — ровно один."""
    paths = sorted(VERSIONS.glob(f"[0-9][0-9][0-9][0-9]_{table}.py"))
    assert len(paths) == 1, f"файлов ревизии {table}: {[path.name for path in paths]}"
    script = ScriptDirectory.from_config(Config(str(dbtools.BACKEND / "alembic.ini")))
    [found] = [rev for rev in script.walk_revisions() if Path(rev.path).name == paths[0].name]
    below = found.down_revision
    assert isinstance(below, str), f"{paths[0].name}: под ревизией не одна ревизия: {below!r}"
    return found.revision, below


async def test_a1712_crawl_record_table_comes_over_the_main_head_and_back(
    engine: AsyncEngine,
) -> None:
    """A1712: ревизия записи обхода — один файл `NNNN_audit_crawls.py`, её номер следом за
    ревизией под ней; `upgrade head` с пустой схемы — версия `dbtools.HEAD`, таблица на месте,
    сверка моделей с базой пуста, `alembic check` — код 0; вторая строка того же аудита — отказ
    ключа таблицы: строка на аудит одна; откат на ревизию под ней на пустой таблице убирает
    таблицу, снова `upgrade head` — код 0 и таблица на месте. В `finally` база — на голове."""
    seed.need(seed.PAGE_STORE, seed.RECORD)
    number, below = revision_of(seed.TABLE)
    row = seed.record_row(NUMBER)
    await dbtools.empty_schema(dbtools.own_url())
    try:
        up = dbtools.alembic("upgrade", "head")
        made, current = await public_tables(), await version()
        found = await diffs(engine, schema.metadata)
        check = dbtools.alembic("check")
        twice = await refused_by(*BASE, audit(id=NUMBER), (seed.TABLE, row), (seed.TABLE, row))
        down = dbtools.alembic("downgrade", below)
        after_down = await public_tables()
        again = dbtools.alembic("upgrade", "head")
        after_again = await public_tables()
    finally:
        await dbtools.prepare()
    runs = {"вверх": up, "check": check, "вниз": down, "снова вверх": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert number == f"{int(below) + 1:04d}"
    assert (current, seed.TABLE in made, found) == (dbtools.HEAD, True, [])
    assert twice in {f"pk_{seed.TABLE}", f"uq_{seed.TABLE}_audit_id"}
    assert (seed.TABLE in after_down, seed.TABLE in after_again) == (False, True)


#: Путь в 2049 байт: кириллица по два байта — знаков меньше предела.
OVER = "/" + "я" * 1024

REFUSED = {
    "version-without-snapshot": ({"snapshot_version": 1}, "ck_audit_crawls_snapshot"),
    "snapshot-without-version": ({"snapshot": b"{}"}, "ck_audit_crawls_snapshot"),
    "issued": ({"issued": -1}, "ck_audit_crawls_counts"),
    "written": ({"written": -1}, "ck_audit_crawls_counts"),
    "copy-bytes": ({"copy_bytes": -1}, "ck_audit_crawls_counts"),
    "slowdown": ({"slowdown": -1}, "ck_audit_crawls_counts"),
    "in-work-empty": ({"in_work": ""}, "ck_audit_crawls_in_work"),
    "in-work-2049": ({"in_work": OVER}, "ck_audit_crawls_in_work"),
    "end-empty": ({"end_kind": "whole", "end_words": ""}, "ck_audit_crawls_end"),
    "kind-without-words": ({"end_kind": "whole"}, "ck_audit_crawls_end"),
    "words-without-kind": ({"end_words": seed.WHOLE}, "ck_audit_crawls_end"),
    "unknown-kind": ({"end_kind": "partial", "end_words": "x"}, "ck_audit_crawls_end_kind"),
    "detail-without-end": ({"end_detail": seed.AWAY}, "ck_audit_crawls_end"),
    "no-audit": ({"audit_id": NUMBER + 1}, "fk_audit_crawls_audit_id_audits"),
}


@pytest.mark.usefixtures("committed")
@pytest.mark.parametrize("case", REFUSED)
async def test_the_table_refuses_a_broken_record(case: str) -> None:
    """Каждая негодная строка — отказ своей проверкой, по её имени."""
    changes, name = REFUSED[case]
    row = seed.record_row(NUMBER) | changes
    assert await refused_by(*BASE, audit(id=NUMBER), (seed.TABLE, row)) == name


@pytest.mark.usefixtures("committed")
async def test_a_negative_spent_time_is_refused_and_a_full_record_is_kept() -> None:
    """Отрицательное потраченное время — отказ; запись только с обязательными колонками — счёт с
    нуля, падений нет, конца нет; полная запись — край пути 2048 байт, конец с деталью."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        for table, row in (*BASE, audit(id=NUMBER), (seed.TABLE, seed.record_row(NUMBER))):
            marks = ", ".join(f"${n}" for n in range(1, len(row) + 1))
            names = ", ".join(row)
            await conn.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", *row.values())
        columns = (
            "issued, written, copy_bytes, slowdown, falls::text, spent::text, links_lost,"
            " sitemap, snapshot, in_work, end_kind, end_words, end_detail"
        )
        fresh = tuple(await conn.fetchrow(f"SELECT {columns} FROM {seed.TABLE}"))
        with pytest.raises(asyncpg.CheckViolationError) as refused:
            await conn.execute(f"UPDATE {seed.TABLE} SET spent = interval '-1 second'")
        full = await conn.execute(
            f"UPDATE {seed.TABLE} SET sitemap = '{{}}', snapshot = '{{}}', snapshot_version = 1,"
            " issued = 3, written = 2, in_work = $1, falls = '{\"/a\": 2}', end_words = $2,"
            " end_detail = $3, end_kind = 'elsewhere'",
            OVER[:-1],
            seed.partial(seed.ELSEWHERE),
            seed.AWAY,
        )
    finally:
        await conn.close()
    assert fresh == (0, 0, 0, 0, "{}", "00:00:00", False, None, None, None, None, None, None)
    assert refused.value.constraint_name == "ck_audit_crawls_counts"
    assert full == "UPDATE 1"
