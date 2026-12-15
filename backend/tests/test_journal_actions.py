"""Ревизия действий журнала: в перечень действий `audit_log` — «смена пароля», «неудачная смена
пароля», «выход». Откат — только на журнале без записей этих действий; с такой записью — отказ
словами, база остаётся на голове: журнал только дописывается.
"""

from __future__ import annotations

from pathlib import Path

import asyncpg
import dbtools
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import AsyncEngine
from test_migrations import diffs

from ai_geo_audit import schema

#: Ревизия действий и ревизия до неё — литералами, как у журнала Ч1.8а: следующая ревизия сервиса
#: их не сдвигает — подъём до `head` сверяется с `dbtools.HEAD`, откат идёт до `BEFORE` явным
#: номером (`downgrade -1` сдвинула бы любая ревизия выше). Номер — по голове main в день кода
#: (L224).
ACTIONS_REVISION, BEFORE = "0013", "0012"
#: Новые действия журнала — спека, «In scope» а.
NEW_ACTIONS = ("password_changed", "password_change_failed", "logout")
#: Отказ отката — слова спеки (A665) целиком.
REFUSED = "в журнале есть записи смены пароля или выхода — журнал только дописывается"
ENTRY = "INSERT INTO audit_log (at, author, action) VALUES (now(), 'user:42', $1)"


async def version() -> str:
    """Ревизия базы сейчас."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return str(await conn.fetchval("SELECT version_num FROM alembic_version"))
    finally:
        await conn.close()


async def tried(action: str) -> tuple[str, str]:
    """Запись журнала с действием `action` — в транзакции с откатом: «ok» или SQLSTATE и имя
    нарушенного ограничения. Журнал после попытки пуст."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        whole = conn.transaction()
        await whole.start()
        try:
            await conn.execute(ENTRY, action)
        except asyncpg.PostgresError as refused:
            return str(refused.sqlstate), str(getattr(refused, "constraint_name", ""))
        finally:
            await whole.rollback()
        return "ok", ""
    finally:
        await conn.close()


async def actions() -> list[str]:
    """Действия записей журнала по порядку записи."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        rows = await conn.fetch("SELECT action FROM audit_log ORDER BY id")
        return [row["action"] for row in rows]
    finally:
        await conn.close()


async def commit_entry(action: str) -> None:
    """Запись журнала с действием `action` фиксацией."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        await conn.execute(ENTRY, action)
    finally:
        await conn.close()


async def test_a665_the_actions_revision_comes_up_and_goes_down_on_an_empty_journal(
    engine: AsyncEngine,
) -> None:
    """A665: с пустой схемы `upgrade head` — голова `dbtools.HEAD`, ревизия действий — своим
    файлом; сверка моделей с базой пуста, `alembic check` — код 0; записи журнала с каждым из трёх
    новых действий проходят, с неизвестным — отказ по CHECK `ck_audit_log_action`; откат до
    ревизии журнала Ч1.8а на пустом журнале проходит, снова `upgrade head` — голова. Голова — в
    `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        up = dbtools.alembic("upgrade", "head")
        head = await version()
        found = await diffs(engine, schema.metadata)
        check = dbtools.alembic("check")
        entries = {action: await tried(action) for action in (*NEW_ACTIONS, "renamed")}
        down = dbtools.alembic("downgrade", BEFORE)
        below = await version()
        again = dbtools.alembic("upgrade", "head")
        head_again = await version()
    finally:
        await dbtools.prepare()
    runs = {"вверх": up, "check": check, "вниз": down, "снова": again}
    assert {what: run.stderr[-800:] for what, run in runs.items() if run.returncode} == {}
    script = ScriptDirectory.from_config(Config(str(dbtools.BACKEND / "alembic.ini")))
    files = {r.revision: Path(r.path).name for r in script.walk_revisions()}
    assert files.get(ACTIONS_REVISION) == f"{ACTIONS_REVISION}_journal_actions.py"
    assert (head, found, below, head_again) == (dbtools.HEAD, [], BEFORE, dbtools.HEAD)
    assert entries == {
        "password_changed": ("ok", ""),
        "password_change_failed": ("ok", ""),
        "logout": ("ok", ""),
        "renamed": ("23514", "ck_audit_log_action"),
    }


async def test_a665_a_downgrade_over_a_new_action_entry_is_refused_in_words(
    committed: AsyncEngine,
) -> None:
    """A665: на голове — запись «выход» фиксацией; откат до ревизии журнала Ч1.8а — отказ, в выводе
    alembic — текст ошибки Postgres целиком: «в журнале есть записи смены пароля или выхода —
    журнал только дописывается» (L338); откат идёт одной транзакцией — база на голове
    `dbtools.HEAD`, запись цела."""
    await commit_entry("logout")
    down = dbtools.alembic("downgrade", BEFORE)
    try:
        head = await version()
        kept = await actions()
    finally:
        if down.returncode == 0:
            dbtools.alembic("upgrade", "head")
    assert down.returncode != 0
    assert REFUSED in down.stderr, down.stderr[-1500:]
    assert (head, kept) == (dbtools.HEAD, ["logout"])
