"""Ревизия действий правок (A1215): в перечень действий `audit_log` — семь действий Ч2.3 разом.
Откат — только на журнале без записей этих действий; с такой записью — отказ словами, база остаётся
на голове: журнал только дописывается. Помощники записи и чтения журнала — `test_journal_actions`.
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

#: Ревизия действий правок и ревизия до неё — литералами: следующая ревизия их не сдвигает,
#: голова сверяется с `dbtools.HEAD`, откат идёт до явного номера. Номер — по голове main в день
#: кода (L224).
CHANGES_REVISION, BEFORE = "0014", "0013"
#: Семь действий спеки — в её порядке.
NEW_ACTIONS = (
    "reference_changed",
    "set_created",
    "set_saved",
    "set_discarded",
    "set_published",
    "set_archived",
    "set_described",
)
#: Отказ отката — слова спеки «журнал только дописывается» в тексте ошибки базы.
REFUSED = "журнал только дописывается"


async def test_a1215_the_change_actions_revision_comes_up_and_goes_down_on_an_empty_journal(
    engine: AsyncEngine,
) -> None:
    """A1215: с пустой схемы `upgrade head` — голова `dbtools.HEAD`, ревизия действий правок —
    своим файлом; сверка моделей с базой пуста, `alembic check` — код 0; записи журнала с каждым из
    семи действий проходят, с неизвестным — отказ по CHECK `ck_audit_log_action`; откат до ревизии
    действий входа на пустом журнале проходит, снова `upgrade head` — голова. Голова — в
    `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        up = dbtools.alembic("upgrade", "head")
        head = await version()
        found = await diffs(engine, schema.metadata)
        check = dbtools.alembic("check")
        entries = {action: await tried(action) for action in (*NEW_ACTIONS, "set_renamed")}
        down = dbtools.alembic("downgrade", BEFORE)
        below = await version()
        before = {action: await tried(action) for action in NEW_ACTIONS[:1]}
        again = dbtools.alembic("upgrade", "head")
        head_again = await version()
    finally:
        await dbtools.prepare()
    runs = {"вверх": up, "check": check, "вниз": down, "снова": again}
    assert {what: run.stderr[-800:] for what, run in runs.items() if run.returncode} == {}
    script = ScriptDirectory.from_config(Config(str(dbtools.BACKEND / "alembic.ini")))
    files = {r.revision: Path(r.path).name for r in script.walk_revisions()}
    assert files.get(CHANGES_REVISION) == f"{CHANGES_REVISION}_change_actions.py"
    assert (head, found, below, head_again) == (dbtools.HEAD, [], BEFORE, dbtools.HEAD)
    assert entries == dict.fromkeys(NEW_ACTIONS, ("ok", "")) | {
        "set_renamed": ("23514", "ck_audit_log_action")
    }
    assert before == {"reference_changed": ("23514", "ck_audit_log_action")}


async def test_a1215_a_downgrade_over_a_change_entry_is_refused_in_words(
    committed: AsyncEngine,
) -> None:
    """A1215: на голове — запись `set_published` фиксацией; откат до ревизии действий входа —
    отказ, в выводе alembic — «журнал только дописывается» текстом ошибки базы; откат идёт одной
    транзакцией — база на голове, запись цела."""
    await commit_entry("set_published")
    down = dbtools.alembic("downgrade", BEFORE)
    try:
        head = await version()
        kept = await actions()
    finally:
        if down.returncode == 0:
            dbtools.alembic("upgrade", "head")
    assert down.returncode != 0
    assert REFUSED in down.stderr, down.stderr[-1500:]
    assert (head, kept) == (dbtools.HEAD, ["set_published"])
