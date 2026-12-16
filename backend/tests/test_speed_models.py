"""Таблица замеров скорости, стратегии аудита и вид шага `speed` (A1068): ревизия вверх, вниз и
снова вверх над строками до неё; каждое ограничение — по имени, случай ломает ровно одно."""

from __future__ import annotations

from typing import Any

import dbtools
import pytest
from dbtools import public_tables, refused_by, version
from speed_sample import execute, fetch
from test_audits_models import AUDIT, BASE, insert_committed

from ai_geo_audit.audits.models import SpeedStrategy
from ai_geo_audit.config.speed import STRATEGIES
from ai_geo_audit.speed.store import MAX_PATH_BYTES

BEFORE_SPEED = "0013"
COLUMN = (
    "SELECT data_type, is_nullable FROM information_schema.columns WHERE table_schema = 'public'"
    " AND table_name = 'audits' AND column_name = 'speed_strategies'"
)
FOREIGN = (
    "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
    " WHERE conname = 'fk_audit_speed_audit_id_audits'"
)
STEP = "INSERT INTO audit_steps (audit_id, kind, target) VALUES ($1, $2, $3)"
#: Годная строка замера «измерена» и поля, что делают из неё «не измерена».
SPEED: dict[str, Any] = {
    "audit_id": 10,
    "path": "/a",
    "strategy": "mobile",
    "outcome": "measured",
    "lab": "{}",
    "origin_fallback": False,
    "seconds": 1,
}
FAILED: dict[str, Any] = {"outcome": "failed", "lab": None, "reason": "причина", "kind": "api"}


async def test_a1068_revision_up_down_up() -> None:
    """A1068: с пустой схемы до ревизии, аудит с шагом `page` — фиксацией; вверх — таблица замеров,
    колонка стратегий с NULL у старого аудита, ключ строки без каскада, шаг `speed` база принимает;
    `alembic check` — код 0; вниз — таблицы, колонки и шага `speed` нет, шаг `page` цел, а новый
    `speed` база не берёт; снова вверх — таблица на месте. Голова — в `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        below = dbtools.alembic("upgrade", BEFORE_SPEED)
        await insert_committed(*BASE, ("audits", AUDIT | {"id": 10}))
        await execute(STEP, 10, "page", "/")
        up = dbtools.alembic("upgrade", "head")
        head, made, column = await version(), await public_tables(), await fetch(COLUMN)
        old, key = await fetch("SELECT speed_strategies FROM audits"), await fetch(FOREIGN)
        await execute(STEP, 10, "speed", "mobile:/")
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", BEFORE_SPEED)
        left, gone = await public_tables(), await fetch(COLUMN)
        kinds = await fetch("SELECT kind FROM audit_steps")
        step = {"audit_id": 10, "kind": "speed", "target": "mobile:/"}
        refused = await refused_by(("audit_steps", step))
        again = dbtools.alembic("upgrade", "head")
        made_again = await public_tables()
    finally:
        await dbtools.prepare()
    runs = {"до ревизии": below, "вверх": up, "check": check, "вниз": down, "снова вверх": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (head, "audit_speed" in made, "audit_speed" in made_again) == (dbtools.HEAD, True, True)
    assert (column, old) == ([("ARRAY", "YES")], [(None,)])
    assert key == [("FOREIGN KEY (audit_id) REFERENCES audits(id) ON DELETE RESTRICT",)]
    assert ("audit_speed" in left, gone, kinds) == (False, [], [("page",)])
    assert refused == "ck_audit_steps_kind"


def test_strategies_of_the_base_are_the_strategies_of_the_settings() -> None:
    """Стратегии базы и настройки — один список: иначе замер прошёл бы, а строка — нет."""
    assert tuple(SpeedStrategy) == STRATEGIES


BOUNDS: list[tuple[str, dict[str, Any], str | None]] = [
    ("measured", {}, None),
    ("failed", FAILED, None),
    ("desktop", {"strategy": "desktop"}, None),
    ("path-empty", {"path": ""}, "ck_audit_speed_path"),
    ("path-2040", {"path": "/" + "п" * 1019 + "a"}, None),
    ("path-2041", {"path": "/" + "п" * 1020}, "ck_audit_speed_path"),
    ("strategy-other", {"strategy": "tablet"}, "ck_audit_speed_strategy"),
    ("kind-other", FAILED | {"kind": "other"}, "ck_audit_speed_kind"),
    ("reason-empty", FAILED | {"reason": ""}, "ck_audit_speed_reason"),
    ("reason-1000", FAILED | {"reason": "я" * 1000}, None),
    ("reason-1001", FAILED | {"reason": "я" * 1001}, "ck_audit_speed_reason"),
    ("measured-without-lab", {"lab": None}, "ck_audit_speed_measured"),
    ("measured-with-reason", {"reason": "причина"}, "ck_audit_speed_measured"),
    ("measured-with-kind", {"kind": "api"}, "ck_audit_speed_measured"),
    ("failed-with-lab", FAILED | {"lab": "{}"}, "ck_audit_speed_failed"),
    ("failed-without-reason", FAILED | {"reason": None}, "ck_audit_speed_failed"),
    ("failed-without-kind", FAILED | {"kind": None}, "ck_audit_speed_failed"),
    ("key-both", {"key_source": "env", "key_fingerprint": "0123456789ab"}, None),
    ("key-source-only", {"key_source": "env"}, "ck_audit_speed_key"),
    ("key-fingerprint-only", {"key_fingerprint": "0123456789ab"}, "ck_audit_speed_key"),
    (
        "key-source-other",
        {"key_source": "file", "key_fingerprint": "0123456789ab"},
        "ck_audit_speed_key_source",
    ),
    ("audit-absent", {"audit_id": 11}, "fk_audit_speed_audit_id_audits"),
]


@pytest.mark.parametrize(
    ("changes", "constraint"), [case[1:] for case in BOUNDS], ids=[case[0] for case in BOUNDS]
)
async def test_a1068_raw_row_is_refused_by_its_own_constraint(
    changes: dict[str, Any], constraint: str | None
) -> None:
    """A1068: сырая строка замера с одним негодным полем — отказ по имени своего ограничения;
    годные соседи по обе стороны границы проходят."""
    audit = ("audits", AUDIT | {"id": 10})
    assert await refused_by(*BASE, audit, ("audit_speed", SPEED | changes)) == constraint


async def test_a1068_outcome_is_one_of_two() -> None:
    """A1068: исход вне списка — отказ проверки исхода."""
    row = SPEED | {"outcome": "skipped"}
    audit = ("audits", AUDIT | {"id": 10})
    assert await refused_by(*BASE, audit, ("audit_speed", row)) == "ck_audit_speed_outcome"


@pytest.mark.parametrize(
    ("second", "constraint"),
    [
        ({}, "uq_audit_speed_audit_id_path_strategy"),
        ({"strategy": "desktop"}, None),
        ({"path": "/b"}, None),
    ],
    ids=["same", "other-strategy", "other-path"],
)
async def test_a1068_audit_path_and_strategy_is_one_row(
    second: dict[str, Any], constraint: str | None
) -> None:
    """A1068: вторая строка того же аудита, пути и стратегии — отказ; соседняя — проходит."""
    audit = ("audits", AUDIT | {"id": 10})
    lines = (("audit_speed", SPEED), ("audit_speed", SPEED | second))
    assert await refused_by(*BASE, audit, *lines) == constraint


@pytest.mark.parametrize(
    ("strategies", "constraint"),
    [
        (["mobile"], None),
        (["mobile", "desktop"], None),
        (None, None),
        ([], "ck_audits_speed_strategies"),
        (["tablet"], "ck_audits_speed_strategies"),
        (["mobile", "desktop", "mobile"], "ck_audits_speed_strategies"),
    ],
)
async def test_a1068_audit_strategies_are_known_and_not_empty(
    strategies: list[str] | None, constraint: str | None
) -> None:
    """A1068: стратегии аудита — не выбраны (NULL), одна или обе; пустой список, чужое имя и три
    имени — отказ."""
    row = AUDIT | {"speed_strategies": strategies}
    assert await refused_by(*BASE, ("audits", row)) == constraint


def test_step_target_has_room_for_the_longest_path() -> None:
    """Путь в 2040 байт с приставкой самой длинной стратегии — ровно предел цели шага."""
    longest = max(len(strategy) for strategy in SpeedStrategy)
    assert longest + len(":") + MAX_PATH_BYTES == 2048
