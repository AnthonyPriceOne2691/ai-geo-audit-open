"""Ревизия действий настроек и ключей (A1876): в перечень действий `audit_log` — пять действий
Ч1.12б. Откат — только на журнале без записей этих действий; с такой записью — отказ словами, база
остаётся на голове: журнал только дописывается.
"""

from __future__ import annotations

from pathlib import Path

import dbtools
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import AsyncEngine
from test_journal_actions import actions, commit_entry, tried, version
from test_migrations import diffs

from ai_geo_audit import schema

#: Ревизия действий и ревизия до неё — литералами; номер — по голове main в день слияния.
SETTINGS_REVISION, BEFORE = "0024", "0023"
NEW_ACTIONS = (
    "setting_changed",
    "key_set",
    "key_dropped",
    "keys_rekeyed",
    "password_confirm_failed",
)
#: Отказ отката текстом ошибки базы.
REFUSED = "в журнале есть записи правок настроек или ключей — журнал только дописывается"


async def test_a1876_the_settings_actions_revision_comes_up_and_goes_down(
    engine: AsyncEngine,
) -> None:
    """A1876: с пустой схемы `upgrade head` — голова `dbtools.HEAD`, ревизия — своим файлом; сверка
    моделей с базой пуста, `alembic check` — код 0; записи журнала с каждым из пяти действий
    проходят, с неизвестным — отказ по CHECK `ck_audit_log_action`; откат на пустом журнале
    проходит, после него новое действие — отказ, снова `upgrade head` — голова."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        up = dbtools.alembic("upgrade", "head")
        head = await version()
        found = await diffs(engine, schema.metadata)
        check = dbtools.alembic("check")
        entries = {action: await tried(action) for action in (*NEW_ACTIONS, "key_renamed")}
        down = dbtools.alembic("downgrade", BEFORE)
        below = await version()
        before = await tried("key_set"), await tried("set_saved")
        again = dbtools.alembic("upgrade", "head")
        head_again = await version()
    finally:
        await dbtools.prepare()
    runs = {"вверх": up, "check": check, "вниз": down, "снова": again}
    assert {what: run.stderr[-800:] for what, run in runs.items() if run.returncode} == {}
    script = ScriptDirectory.from_config(Config(str(dbtools.BACKEND / "alembic.ini")))
    files = {r.revision: Path(r.path).name for r in script.walk_revisions()}
    assert files.get(SETTINGS_REVISION) == f"{SETTINGS_REVISION}_settings_actions.py"
    assert (head, found, below, head_again) == (dbtools.HEAD, [], BEFORE, dbtools.HEAD)
    foreign = ("23514", "ck_audit_log_action")
    assert entries == dict.fromkeys(NEW_ACTIONS, ("ok", "")) | {"key_renamed": foreign}
    assert before == (foreign, ("ok", ""))


async def test_a1876_a_downgrade_over_a_key_entry_is_refused_in_words(
    committed: AsyncEngine,
) -> None:
    """A1876: на голове — запись `key_set` фиксацией; откат до ревизии ниже — отказ, в выводе
    alembic — «журнал только дописывается» текстом ошибки базы; база на голове, запись цела."""
    await commit_entry("key_set")
    down = dbtools.alembic("downgrade", BEFORE)
    try:
        head = await version()
        kept = await actions()
    finally:
        if down.returncode == 0:
            dbtools.alembic("upgrade", "head")
    assert down.returncode != 0
    assert REFUSED in down.stderr, down.stderr[-1500:]
    assert (head, kept) == (dbtools.HEAD, ["key_set"])
