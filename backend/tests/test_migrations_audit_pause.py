"""Ревизия паузы и отмены (Ч3.5а; A1785): колонки паузы аудита и шесть новых действий журнала —
вверх и вниз. Сверка — по каталогу Postgres (колонки `audits`, проверки CHECK, внешний ключ):
`alembic check` проверки CHECK не сравнивает. Журнал действий только дописывается (триггеры
Ч1.8а), поэтому вниз при записях новых действий — отказ словами, ничего не снято."""

from __future__ import annotations

import re

import asyncpg
import dbtools

#: Ревизия паузы и ревизия до неё — литералами; номер ревизии — по голове main в миг слияния (L394).
PAUSE, BEFORE_PAUSE = "0018", "0017"
NEW_ACTIONS = (
    "audit_paused",
    "audit_resumed",
    "audit_cancelled",
    "audit_retried",
    "queue_cancelled",
    "user_pause_changed",
)
COLUMNS = (
    "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public'"
    " AND table_name = 'audits' AND column_name IN ('pause_reason', 'paused_by', 'paused_role')"
    " ORDER BY 1"
)
FOREIGN = (
    "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid"
    " WHERE t.relname = 'audits' AND c.contype = 'f' AND pg_get_constraintdef(c.oid) LIKE"
    " '%(paused_by)%'"
)
ACTION_CHECK = (
    "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid"
    " WHERE t.relname = 'audit_log' AND c.conname = 'ck_audit_log_action'"
)
LOGGED = "INSERT INTO audit_log (at, author, action) VALUES (now(), 'консоль', $1)"
COUNT = "SELECT count(*) FROM audit_log"
REFUSED = (
    "ревизию паузы не снять: в журнале есть записи паузы, отмены, повтора"
    " или выключателя «Пауза для Юзеров» — {}"
)


async def connect() -> asyncpg.Connection:
    return await asyncpg.connect(dbtools._raw(dbtools.own_url()))


async def schema() -> tuple[list[str], list[str], str]:
    """Колонки паузы, внешний ключ `paused_by` и проверка действий журнала — по каталогу."""
    conn = await connect()
    try:
        columns = [r[0] for r in await conn.fetch(COLUMNS)]
        foreign = [r[0] for r in await conn.fetch(FOREIGN)]
        actions = await conn.fetchval(ACTION_CHECK)
    finally:
        await conn.close()
    return columns, foreign, actions


def listed(check: str) -> list[str]:
    """Действия из проверки журнала — по алфавиту."""
    return sorted(re.findall(r"'(\w+)'", check))


async def logs(*actions: str) -> list[str]:
    """Каждое действие — своей вставкой в журнал; исход — «ок» или класс отказа базы."""
    found = []
    conn = await connect()
    try:
        for action in actions:
            try:
                await conn.execute(LOGGED, action)
            except asyncpg.PostgresError as error:
                found.append(type(error).__name__)
            else:
                found.append("ок")
    finally:
        await conn.close()
    return found


async def test_a1785_up_adds_the_pause_columns_and_the_new_actions() -> None:
    """A1785: `upgrade head` с пустой схемы — колонки `pause_reason`, `paused_by` (внешний ключ
    на `users`), `paused_role`; журнал принимает шесть новых действий; `alembic check` — код 0."""
    try:
        await dbtools.empty_schema(dbtools.own_url())
        up = dbtools.alembic("upgrade", "head")
        columns, foreign, _ = await schema()
        accepted = await logs(*NEW_ACTIONS)
        check = dbtools.alembic("check")
    finally:
        await dbtools.prepare()
    assert up.returncode == 0, up.stdout + up.stderr
    assert columns == ["pause_reason", "paused_by", "paused_role"]
    assert foreign == ["FOREIGN KEY (paused_by) REFERENCES users(id) ON DELETE RESTRICT"]
    assert accepted == ["ок"] * len(NEW_ACTIONS)
    assert check.returncode == 0, check.stdout + check.stderr


async def test_a1785_down_on_an_empty_journal_removes_them() -> None:
    """A1785: вверх — к прежним действиям журнала добавлены ровно шесть новых, прежние на месте;
    вниз на ревизию до паузы при журнале без новых действий — код 0; колонок паузы нет, журнал
    новых действий не принимает, проверка действий — та, что до ревизии; снова вверх — код 0."""
    try:
        await dbtools.empty_schema(dbtools.own_url())
        assert dbtools.alembic("upgrade", BEFORE_PAUSE).returncode == 0
        before = await schema()
        runs = {"вверх": dbtools.alembic("upgrade", PAUSE)}
        up = await schema()
        runs["вниз"] = dbtools.alembic("downgrade", BEFORE_PAUSE)
        down = await schema()
        refused = await logs("audit_paused")
        runs["снова вверх"] = dbtools.alembic("upgrade", "head")
    finally:
        await dbtools.prepare()
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert listed(up[2]) == sorted([*listed(before[2]), *NEW_ACTIONS])
    assert (down, refused) == (before, ["CheckViolationError"])
    assert down[:2] == ([], [])


async def test_a1785_down_with_new_actions_in_the_journal_is_refused_in_words() -> None:
    """A1785: записи новых действий в журнале — вниз отказ словами с их числом, код не 0;
    ничего не снято: колонки паузы и записи на месте."""
    try:
        await dbtools.empty_schema(dbtools.own_url())
        assert dbtools.alembic("upgrade", PAUSE).returncode == 0
        await logs("audit_paused", "queue_cancelled", "login")
        before = await schema()
        down = dbtools.alembic("downgrade", BEFORE_PAUSE)
        after = await schema()
        conn = await connect()
        try:
            kept = await conn.fetchval(COUNT)
        finally:
            await conn.close()
    finally:
        await dbtools.prepare()
    assert down.returncode != 0
    assert REFUSED.format(2) in down.stderr, down.stderr
    assert (after, kept) == (before, 3)
