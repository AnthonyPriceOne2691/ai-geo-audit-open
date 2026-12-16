"""Ограничения аудита без значений — миграции трёх фактов: лимит страниц — не меньше единицы,
приоритетные страницы — список не пуст, числа конкурентов база не судит, умолчания у лимита нет.
Ревизия ограничений аудита даёт одну схему на новой базе и на базе стенда, где прежние
ограничения со значениями уже стоят. Сверка — по каталогу Postgres (`pg_get_constraintdef` и
`column_default` таблицы `audits`): `alembic check` проверки CHECK не сравнивает. Данные ревизия
не трогает; откат прежних ограничений не возвращает. Числа прежних ограничений стенда — условные,
из набора фикстуры."""

from __future__ import annotations

from typing import Any

import asyncpg
import dbtools
from params_sample import ONE, Sample
from test_audits_models import AUDIT, BASE, LIFE, insert_rows

#: Ревизия ограничений аудита и ревизия до неё — литералами: следующая ревизия их не сдвигает.
LIMITS, BEFORE_LIMITS = "0011", "0010"
CHECKS = (
    "SELECT c.conname, pg_get_constraintdef(c.oid) FROM pg_constraint c "
    "JOIN pg_class t ON t.oid = c.conrelid JOIN pg_namespace n ON n.oid = t.relnamespace "
    "WHERE n.nspname = 'public' AND t.relname = 'audits' AND c.contype = 'c' ORDER BY 1"
)
DEFAULTS = (
    "SELECT column_name, column_default FROM information_schema.columns "
    "WHERE table_schema = 'public' AND table_name = 'audits' ORDER BY 1"
)
ROWS = "SELECT * FROM audits ORDER BY id"
#: Колонки аудита ревизий после ограничений — у прежних строк NULL: прогноз срока (Ч3.7) и
#: пауза (Ч3.5а), стратегии скорости (Ч4.8б); у колонок жизни аудита (Ч3.4) счёт — 0, пометки нет.
LATER = (
    dict.fromkeys(
        ("forecast_seconds", "pause_reason", "paused_by", "paused_role", "speed_strategies")
    )
    | LIFE
)
#: Как Postgres печатает общие ограничения ревизии.
PAGE_LIMIT = "CHECK ((page_limit >= 1))"
PAGES = "CHECK ((cardinality(priority_pages) >= 1))"

Catalog = tuple[list[tuple[str, str]], list[tuple[str, str | None]]]


def stand(sample: Sample) -> list[str]:
    """Прежние ограничения аудита и умолчание лимита — тем видом, что давала прежняя ревизия
    аудитов, но числами набора: так стоит база стенда до ревизии ограничений."""
    variants = ", ".join(str(n) for n in sample.page_limits)
    most = sample.priority_pages_max
    return [
        "ALTER TABLE audits DROP CONSTRAINT IF EXISTS ck_audits_page_limit",
        "ALTER TABLE audits DROP CONSTRAINT IF EXISTS ck_audits_priority_pages",
        "ALTER TABLE audits ADD CONSTRAINT ck_audits_page_limit"
        f" CHECK (page_limit = ANY (ARRAY[{variants}]))",
        "ALTER TABLE audits ADD CONSTRAINT ck_audits_priority_pages"
        f" CHECK (cardinality(priority_pages) >= 1 AND cardinality(priority_pages) <= {most})",
        "ALTER TABLE audits ADD CONSTRAINT ck_audits_competitors"
        f" CHECK (cardinality(competitors) <= {sample.competitors_max})",
        f"ALTER TABLE audits ALTER COLUMN page_limit SET DEFAULT {sample.page_limit_default}",
    ]


async def connect() -> asyncpg.Connection:
    return await asyncpg.connect(dbtools._raw(dbtools.own_url()))


async def catalog() -> Catalog:
    """Проверки CHECK и умолчания колонок таблицы `audits` — как их печатает Postgres."""
    conn = await connect()
    try:
        checks = [(r[0], r[1]) for r in await conn.fetch(CHECKS)]
        defaults = [(r[0], r[1]) for r in await conn.fetch(DEFAULTS)]
    finally:
        await conn.close()
    return checks, defaults


async def fresh(to: str = "head") -> Catalog:
    """Каталог новой базы: пустая схема, `upgrade` до ревизии `to`."""
    await dbtools.empty_schema(dbtools.own_url())
    assert dbtools.alembic("upgrade", to).returncode == 0
    return await catalog()


async def stand_rows() -> list[dict[str, Any]]:
    """База стенда до ревизии ограничений: ревизия до неё, прежние ограничения числами набора,
    два аудита — с крайним вариантом лимита и с умолчанием стенда. Итог — строки аудитов."""
    await dbtools.empty_schema(dbtools.own_url())
    assert dbtools.alembic("upgrade", BEFORE_LIMITS).returncode == 0
    conn = await connect()
    try:
        for statement in stand(ONE):
            await conn.execute(statement)
        first = ("audits", AUDIT | {"page_limit": ONE.page_limits[0]})
        second = ("audits", AUDIT | {"domain": "example.net"})
        await insert_rows(conn, *BASE, first, second)
        return [dict(r) for r in await conn.fetch(ROWS)]
    finally:
        await conn.close()


async def rows() -> list[dict[str, Any]]:
    conn = await connect()
    try:
        return [dict(r) for r in await conn.fetch(ROWS)]
    finally:
        await conn.close()


async def test_a911_a_fresh_base_has_the_value_free_limits() -> None:
    """A911: `upgrade head` с пустой схемы — лимит страниц не меньше единицы,
    страницы не пусты, ограничения конкурентов нет, умолчания у лимита нет; `alembic check` —
    код 0."""
    try:
        checks, defaults = await fresh()
        check = dbtools.alembic("check")
    finally:
        await dbtools.prepare()
    found = dict(checks)
    assert (found.get("ck_audits_page_limit"), found.get("ck_audits_priority_pages")) == (
        PAGE_LIMIT,
        PAGES,
    )
    assert ("ck_audits_competitors" in found, dict(defaults)["page_limit"]) == (False, None)
    assert check.returncode == 0, check.stdout + check.stderr


async def test_a912_the_stand_base_comes_to_the_fresh_schema_and_keeps_its_rows() -> None:
    """A912: прежние ограничения числами набора, умолчание лимита, два аудита;
    `upgrade head` — прежних ограничений нет, общие стоят, умолчания нет: каталог тот же, что у
    новой базы; строки аудитов те же, значение за значением, а колонки поздних ревизий — пустые."""
    try:
        expected = await fresh()
        before = await stand_rows()
        up = dbtools.alembic("upgrade", "head")
        found, after = await catalog(), await rows()
    finally:
        await dbtools.prepare()
    assert up.returncode == 0, up.stdout + up.stderr
    assert (found, after) == (expected, [row | LATER for row in before])


async def test_a913_a_step_down_and_up_on_the_stand_brings_no_values_back() -> None:
    """A913: база стенда после ревизии ограничений — вниз на шаг и снова вверх — код 0;
    откат прежних ограничений и умолчания не возвращает: после шага вниз каталог тот же, что у
    новой базы на ревизии ограничений (её откат пуст), после подъёма — что у новой базы на
    голове."""
    try:
        limits, expected = await fresh(LIMITS), await fresh()
        await stand_rows()
        runs = {"вверх": dbtools.alembic("upgrade", "head")}
        runs["вниз"] = dbtools.alembic("downgrade", BEFORE_LIMITS)
        down = await catalog()
        runs["снова вверх"] = dbtools.alembic("upgrade", "head")
        again = await catalog()
    finally:
        await dbtools.prepare()
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (down, again) == (limits, expected)
