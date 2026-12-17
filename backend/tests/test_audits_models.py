"""Таблицы аудитов и шагов на настоящем Postgres (A340, A352, A353, A362, A463, A464, A529):
ревизии `0006` и `0008` и их откаты, правила моделей, частичные уникальные индексы «такого же» и
живой попытки шага, ограничения по имени с обеих сторон каждой границы; колонки захвата Ч3.3а —
ревизия `0009` над строкой до неё и откат на `0008`.

Строки ставят сырые вставки в транзакции с откатом (`refused_by`): свои набор, его активная версия
и редакция справочника — с id 10; аудит меняет в годной строке одно поле, шаг аудита с id 10 —
тоже (L182)."""

from __future__ import annotations

import json
import random
import re
import string
from datetime import UTC, datetime
from typing import Any

import asyncpg
import dbtools
import pytest
from dbtools import public_tables, refused_by, version
from params_sample import ONE, TWO
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.ext.asyncio import AsyncEngine
from test_sets_models import NAME

from ai_geo_audit import schema
from ai_geo_audit.audits.models import ACTIVE, WORDS, Audit, AuditStatus
from ai_geo_audit.storage import locks, models

BODY = "SELECT pg_get_functiondef('check_set_frozen'::regproc)"
INDEX = "SELECT pg_get_indexdef('uq_audits_active_target'::regclass)"
PUBLISHED = datetime(2026, 12, 3, 9, tzinfo=UTC)
#: Годные набор, его активная версия и редакция справочника.
BASE: tuple[tuple[str, dict[str, Any]], ...] = (
    ("check_sets", {"id": 10, "name": NAME, "kind": "custom"}),
    (
        "check_set_versions",
        {"id": 10, "set_id": 10, "number": 1, "status": "active", "published_at": PUBLISHED},
    ),
    ("reference_revisions", {"id": 10, "number": 1, "status": "active", "source": "edit"}),
)
#: Годная строка аудита: канон домена, путь страницы, своя версия и редакция.
AUDIT: dict[str, Any] = {
    "domain": "example.org",
    "language": "uk",
    "country": "UA",
    "mode": "economy",
    "priority_pages": ["/"],
    "check_set_version_id": 10,
    "reference_revision_id": 10,
    "page_limit": ONE.page_limit_default,
}


def audit(**changes: Any) -> tuple[str, dict[str, Any]]:
    return ("audits", AUDIT | changes)


async def fetchval(query: str) -> Any:
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return await conn.fetchval(query)
    finally:
        await conn.close()


async def test_a340_audits_come_with_0006_and_go_with_its_downgrade() -> None:
    """A340: `alembic upgrade head` с пустой схемы — голова `dbtools.HEAD`, таблица `audits`;
    `alembic check` — модели против базы с флагами сверки — код 0; откат на `0005` снимает таблицу,
    тело `check_set_frozen()` после него — то же, что на голове (`pg_get_functiondef`); снова
    `upgrade head` — код 0, таблица на месте. Голова — в `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        up = dbtools.alembic("upgrade", "head")
        head, made, body = await version(), await public_tables(), await fetchval(BODY)
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", "0005")
        down_head, left, down_body = await version(), await public_tables(), await fetchval(BODY)
        again = dbtools.alembic("upgrade", "head")
        made_again = await public_tables()
    finally:
        await dbtools.prepare()
    runs = {"вверх": up, "check": check, "вниз": down, "снова вверх": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    assert (head, "audits" in made, "audits" in made_again) == (dbtools.HEAD, True, True)
    assert (down_head, "audits" in left, down_body) == ("0005", False, body)


async def test_a340_audit_model_is_in_schema_and_follows_the_rules(engine: AsyncEngine) -> None:
    """A340: модель аудита — в `schema.py`; правила моделей (A15) и сверка перечислений с базой
    (A16) по `schema.py` — нарушений 0; ключ `AUDIT_START` — в реестре замков, ключи различны
    (A19)."""
    assert Audit.__tablename__ in schema.metadata.tables
    assert models.model_problems(schema.metadata) == []
    async with engine.connect() as conn:
        assert await models.enum_drift(conn, schema.metadata) == []
    keys = list(locks.REGISTRY.values())
    assert (locks.REGISTRY["audit_start"], len(set(keys))) == (locks.AUDIT_START, len(keys))


SAME_TARGET: list[tuple[str, dict[str, Any], dict[str, Any], str | None]] = [
    ("same-running", {"status": "running"}, {}, "uq_audits_active_target"),
    ("same-review", {"status": "review"}, {}, None),
    ("other-domain", {"status": "running"}, {"domain": "example.net"}, None),
    ("other-language", {"status": "running"}, {"language": "en"}, None),
    ("other-country", {"status": "running"}, {"country": "PL"}, None),
]


@pytest.mark.parametrize(
    ("first", "second", "constraint"),
    [case[1:] for case in SAME_TARGET],
    ids=[case[0] for case in SAME_TARGET],
)
async def test_a352_second_audit_of_the_same_target_is_refused_by_the_index(
    first: dict[str, Any], second: dict[str, Any], constraint: str | None
) -> None:
    """A352: сырая вставка второго аудита «в очереди» с тем же доменом, языком и страной при № 1
    «в работе» — `uq_audits_active_target`; при № 1 `review` — проходит; другой домен, другой язык,
    другая страна — каждая отдельно — проходят (L252)."""
    assert await refused_by(*BASE, audit(**first), audit(**second)) == constraint


async def test_a352_index_condition_is_the_code_constant_and_words_are_the_spec_table() -> None:
    """A352: статусы в условии `uq_audits_active_target` из базы — ровно константа кода `ACTIVE`,
    кортежем (L251): `queued`, `running`, `paused`; слова семи статусов — ровно таблица спеки."""
    found = re.findall(r"'([^']*)'", (await fetchval(INDEX)).split(" WHERE ", 1)[1])
    expected = ["queued", "running", "paused"]
    assert (type(ACTIVE), found, [str(status) for status in ACTIVE]) == (tuple, expected, expected)
    assert set(WORDS) == set(AuditStatus)
    assert {str(status): word for status, word in WORDS.items()} == {
        "queued": "в очереди",
        "running": "в работе",
        "paused": "на паузе",
        "review": "ждёт подтверждения",
        "done": "готов",
        "cancelled": "отменён",
        "failed": "остановлен сбоем",
    }


async def test_the_model_index_condition_is_the_one_in_the_base() -> None:
    """Сверх строк примеров (находка второй проверяющей 2026-12-03): статусы условия частичного
    индекса «такого же» у модели — `postgresql_where` индекса `uq_audits_active_target` таблицы
    `audits` в метаданных — те же и в том же порядке, что в базе после `upgrade head`
    (`pg_get_indexdef`): `alembic check` условие частичного индекса не сравнивает, а базу строит
    ревизия."""
    indexes = Audit.metadata.tables["audits"].indexes
    [index] = [i for i in indexes if i.name == "uq_audits_active_target"]
    model = re.findall(r"'([^']*)'", str(index.dialect_options["postgresql"]["where"]))
    base = re.findall(r"'([^']*)'", (await fetchval(INDEX)).split(" WHERE ", 1)[1])
    expected = ["queued", "running", "paused"]
    assert (model, base) == (expected, expected)


def pages(count: int) -> list[str]:
    return [f"/{n}" for n in range(count)]


BOUNDS: list[tuple[str, dict[str, Any], str | None]] = [
    ("limit-0", {"page_limit": 0}, "ck_audits_page_limit"),
    ("limit-minus", {"page_limit": -1}, "ck_audits_page_limit"),
    ("pages-0", {"priority_pages": []}, "ck_audits_priority_pages"),
    ("queries-101", {"queries": pages(101)}, "ck_audits_queries"),
    ("status-lost", {"status": "lost"}, "ck_audits_status"),
    ("mode-fast", {"mode": "fast"}, "ck_audits_mode"),
    ("domain-upper", {"domain": "Example.org"}, "ck_audits_domain"),
    ("domain-2", {"domain": "ab"}, "ck_audits_domain"),
    ("domain-254", {"domain": "a" * 254}, "ck_audits_domain"),
    ("language-UK", {"language": "UK"}, "ck_audits_language"),
    ("language-u", {"language": "u"}, "ck_audits_language"),
    ("language-ukr", {"language": "ukr"}, "ck_audits_language"),
    ("country-ua", {"country": "ua"}, "ck_audits_country"),
    ("country-U", {"country": "U"}, "ck_audits_country"),
    ("country-UAA", {"country": "UAA"}, "ck_audits_country"),
    (
        "no-version",
        {"check_set_version_id": 999},
        "fk_audits_check_set_version_id_check_set_versions",
    ),
    (
        "no-revision",
        {"reference_revision_id": 999},
        "fk_audits_reference_revision_id_reference_revisions",
    ),
    ("limit-1", {"page_limit": 1}, None),
    ("limit-12345", {"page_limit": 12345}, None),
    ("pages-1", {"priority_pages": pages(1)}, None),
    ("pages-over-any-set", {"priority_pages": pages(TWO.priority_pages_max + 1)}, None),
    ("competitors-over-any-set", {"competitors": pages(TWO.competitors_max + 1)}, None),
    ("queries-100", {"queries": pages(100)}, None),
    ("domain-3", {"domain": "a.b"}, None),
    ("domain-253", {"domain": "a" * 253}, None),
]


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [case[1:] for case in BOUNDS],
    ids=[case[0] for case in BOUNDS],
)
async def test_a353_raw_audit_insert_is_refused_by_its_own_constraint(
    changes: dict[str, Any], constraint: str | None
) -> None:
    """A353, A914: сырая вставка аудита, где сломано одно поле, — отказ по имени своего
    ограничения: лимит страниц ноль и меньше; ни одной приоритетной страницы; 101 запрос; статус
    `lost`; режим `fast`; домен с заглавной, 2 и 254 знака; язык и страна не той формы; версии и
    редакции нет. Годные края — лимит единица и далёкий от вариантов любого набора; одна
    приоритетная страница и больше предела любого набора; конкурентов больше предела любого
    набора — их число база не судит (пределы — у ввода); 100 запросов; домен 3 и 253 знака —
    проходят (L225)."""
    assert await refused_by(*BASE, audit(**changes)) == constraint


async def insert_rows(conn: asyncpg.Connection, *rows: tuple[str, dict[str, Any]]) -> None:
    """Сырые вставки «таблица, строка» по порядку — как у `refused_by`."""
    for table, row in rows:
        marks = ", ".join(f"${n}" for n in range(1, len(row) + 1))
        insert = f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})"
        await conn.execute(insert, *row.values())


async def seed(*rows: tuple[str, dict[str, Any]]) -> None:
    """Сырые вставки по порядку одной транзакцией — с фиксацией."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            await insert_rows(conn, *rows)
    finally:
        await conn.close()


async def audit_one() -> dict[str, Any]:
    """Аудит № 1 сырым запросом: колонка — значение; строки нет — пусто."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return dict(await conn.fetchrow("SELECT * FROM audits WHERE id = 1") or {})
    finally:
        await conn.close()


#: Колонки аудита Ч3.1: годная строка (лимит страниц — в ней: умолчания у него нет) и колонки
#: с умолчанием.
CH31 = set(AUDIT) | {"id", "queries", "competitors", "status", "created_at"}
#: Отметки прежнего аудита после подъёма `0008`: «нет» и «не отмечено».
RAISED = {
    "ignore_robots": False,
    "sc_sitemap_submitted": None,
    "sc_video_indexed": None,
    "logs_ai_bots": None,
}
#: Колонки жизни Ч3.4 у ждущего прежнего аудита.
LIFE = {"beat_at": None, "returns": 0, "hung": False, "resume_at": None}


async def test_a464_steps_and_marks_come_with_0008_and_go_with_its_downgrade() -> None:
    """A464: `alembic upgrade 0007` с пустой схемы, аудит № 1 сырой вставкой (с набором, версией и
    редакцией); `upgrade head` — голова `dbtools.HEAD`, таблица `audit_steps`, у № 1
    `ignore_robots` ложно, три отметки, четыре колонки захвата Ч3.3а, прогноз Ч3.7, три колонки
    паузы Ч3.5а и стратегии скорости Ч4.8б — NULL, колонки жизни Ч3.4 — счёт 0, пометки, отметки и
    срока нет, других новых колонок нет; `alembic check` — код 0; откат на `0007` снимает
    `audit_steps`, отметки, колонки захвата, прогноз, паузу, стратегии и жизнь, № 1 остаётся с
    колонками Ч3.1; снова `upgrade head` — код 0, голова — `dbtools.HEAD`. Голова — в
    `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        below = dbtools.alembic("upgrade", "0007")
        await seed(*BASE, audit(id=1))
        up = dbtools.alembic("upgrade", "head")
        head, made, raised = await version(), await public_tables(), await audit_one()
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", "0007")
        down_head, left, kept = await version(), await public_tables(), await audit_one()
        again = dbtools.alembic("upgrade", "head")
        head_again = await version()
    finally:
        await dbtools.prepare()
    runs = {"до 0007": below, "вверх": up, "check": check, "вниз": down, "снова вверх": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    marks = {column: value for column, value in raised.items() if column not in CH31}
    raised_too = RAISED | dict.fromkeys(CLAIM_COLUMNS) | dict.fromkeys(PAUSE_COLUMNS) | LIFE
    raised_too |= {"forecast_seconds": None, "speed_strategies": None}
    assert (head, "audit_steps" in made, marks) == (dbtools.HEAD, True, raised_too)
    assert (down_head, "audit_steps" in left, set(kept), kept.get("id")) == ("0007", False, CH31, 1)
    assert head_again == dbtools.HEAD


#: Колонки-перечисления Ч3.1в: без них сверке перечислений с базой нечего сверять.
ENUMS = {"audit_steps.kind", "audit_steps.status", "audit_steps.failure", "audits.logs_ai_bots"}


async def test_a464_the_step_model_is_in_schema_and_follows_the_rules(engine: AsyncEngine) -> None:
    """A464: модель шага — в `schema.py`; правила моделей (A15) и сверка перечислений с базой
    (A16) по `schema.py` — нарушений 0; вид, статус и вид сбоя шага и отметка ИИ-ботов аудита —
    колонки-перечисления: их сверка видит."""
    columns = [(t.name, c) for t in schema.metadata.sorted_tables for c in t.columns]
    enums = {f"{table}.{c.name}" for table, c in columns if isinstance(c.type, SqlEnum)}
    assert ("audit_steps" in schema.metadata.tables, ENUMS - enums) == (True, set())
    assert models.model_problems(schema.metadata) == []
    async with engine.connect() as conn:
        assert await models.enum_drift(conn, schema.metadata) == []


#: Аудит с id 10 — хозяин шагов A362.
OWNER = audit(id=10)
FINISHED = datetime(2026, 12, 8, 9, tzinfo=UTC)
#: Закрытые шаги — годные: «сделан» с результатом, «не удался» с причиной и видом сбоя.
DONE: dict[str, Any] = {"status": "done", "result": "{}", "finished_at": FINISHED}
FAILED: dict[str, Any] = {
    "status": "failed",
    "error": "timeout",
    "failure": "retry",
    "finished_at": FINISHED,
}
#: Случайные знаки ASCII со своей затравкой: повторы в длинном значении Postgres сжимает, и край
#: индекса B-дерева строка из одной буквы не показала бы.
NOISE = "".join(random.Random(362).choices(string.ascii_letters + string.digits, k=2047))
#: «п» — два байта UTF-8: причина — в знаках (байт вдвое больше, чем знаков), цель — в байтах.
LETTER = "\u043f"
#: Цель 2049 байт — 2048 знаков, 2048 байт — 2047 знаков: предел в знаках пропустил бы первую.
OVER, EDGE = NOISE + LETTER, NOISE[:2046] + LETTER


def step(**changes: Any) -> tuple[str, dict[str, Any]]:
    """Шаг «в работе» аудита 10 — `page` `/a`, попытка 1 по умолчанию — с правками."""
    return ("audit_steps", {"audit_id": 10, "kind": "page", "target": "/a"} | changes)


STEPS: list[tuple[str, list[tuple[str, dict[str, Any]]], str | None]] = [
    ("kind-pages", [step(kind="pages")], "ck_audit_steps_kind"),
    ("target-empty", [step(target="")], "ck_audit_steps_target"),
    ("target-2049", [step(target=OVER)], "ck_audit_steps_target"),
    ("attempt-0", [step(attempt=0)], "ck_audit_steps_attempt"),
    ("status-lost", [step(status="lost")], "ck_audit_steps_status"),
    ("done-without-result", [step(**DONE | {"result": None})], "ck_audit_steps_result"),
    ("running-with-result", [step(result="{}")], "ck_audit_steps_result"),
    ("failed-with-result", [step(**FAILED | {"result": "{}"})], "ck_audit_steps_result"),
    ("failed-without-error", [step(**FAILED | {"error": None})], "ck_audit_steps_error"),
    ("failed-without-failure", [step(**FAILED | {"failure": None})], "ck_audit_steps_error"),
    ("error-empty", [step(**FAILED | {"error": ""})], "ck_audit_steps_error"),
    ("error-1001", [step(**FAILED | {"error": LETTER * 1001})], "ck_audit_steps_error"),
    ("running-with-error", [step(error="timeout")], "ck_audit_steps_error"),
    ("done-with-failure", [step(**DONE | {"failure": "retry"})], "ck_audit_steps_error"),
    ("running-with-failure", [step(failure="retry")], "ck_audit_steps_error"),
    ("failure-maybe", [step(**FAILED | {"failure": "maybe"})], "ck_audit_steps_failure"),
    ("running-finished", [step(finished_at=FINISHED)], "ck_audit_steps_finished"),
    ("done-unfinished", [step(**DONE | {"finished_at": None})], "ck_audit_steps_finished"),
    ("failed-unfinished", [step(**FAILED | {"finished_at": None})], "ck_audit_steps_finished"),
    ("attempt-1-again", [step(**FAILED), step()], "uq_audit_steps_audit_id_kind_target_attempt"),
    ("second-live", [step(**DONE), step(attempt=2)], "uq_audit_steps_live"),
    ("no-audit", [step(audit_id=99)], "fk_audit_steps_audit_id_audits"),
    ("target-1", [step(target="/")], None),
    ("target-2048", [step(target=EDGE)], None),
    ("attempt-1", [step(attempt=1)], None),
    ("failed-then-running", [step(**FAILED), step(attempt=2)], None),
    ("error-1", [step(**FAILED | {"error": "x"})], None),
    ("error-1000", [step(**FAILED | {"error": LETTER * 1000})], None),
    ("done-with-empty-result", [step(**DONE)], None),
]


@pytest.mark.parametrize(
    ("steps", "constraint"),
    [case[1:] for case in STEPS],
    ids=[case[0] for case in STEPS],
)
async def test_a362_raw_step_insert_is_refused_by_its_own_constraint(
    steps: list[tuple[str, dict[str, Any]]], constraint: str | None
) -> None:
    """A362: сырые вставки шагов аудита с id 10, каждая ломает одно: вид `pages`; цель пустая и
    2049 байт; попытка 0; статус `lost`; `done` без результата, `running` и `failed` с ним; `failed`
    без причины, без вида сбоя, с причиной `''` и 1001 знак, `running` с причиной, `done` и
    `running` с видом сбоя; вид сбоя `maybe`; `running` с `finished_at`, `done` и `failed` без
    него; вторая попытка 1 той же цели; вторая живая попытка цели (`running` при `done`); аудита
    нет — отказ по имени своего ограничения. Соседние годные — цель 1 и 2048 байт (случайных),
    попытка 1, у цели `failed` и `running`, причина 1 и 1000 знаков, `done` с результатом `{}` —
    проходят (L225). Цели 2049 и 2048 байт кончаются на «п»: знаков в них на один меньше."""
    assert await refused_by(*BASE, OWNER, *steps) == constraint


LIVE_INDEX = "SELECT pg_get_indexdef('uq_audit_steps_live'::regclass)"


async def test_the_live_step_index_condition_is_the_one_in_the_base() -> None:
    """Без номера примера, источник — «Уроки до кода» плана Ч3.1в (L303): статусы условия
    частичного индекса `uq_audit_steps_live` у модели — `postgresql_where` индекса таблицы
    `audit_steps` в метаданных — те же и в том же порядке, что в базе после `upgrade head`
    (`pg_get_indexdef`): `running`, `done`. `alembic check` условие частичного индекса не
    сравнивает, а базу строит ревизия."""
    indexes = schema.metadata.tables["audit_steps"].indexes
    [index] = [i for i in indexes if i.name == "uq_audit_steps_live"]
    model = re.findall(r"'([^']*)'", str(index.dialect_options["postgresql"]["where"]))
    base = re.findall(r"'([^']*)'", (await fetchval(LIVE_INDEX)).split(" WHERE ", 1)[1])
    expected = ["running", "done"]
    assert (model, base) == (expected, expected)


MARKS: list[tuple[str, dict[str, Any], str | None]] = [
    ("bots-maybe", {"logs_ai_bots": "maybe"}, "ck_audits_logs_ai_bots"),
    ("bots-Served", {"logs_ai_bots": "Served"}, "ck_audits_logs_ai_bots"),
    ("bots-served", {"logs_ai_bots": "served"}, None),
    ("bots-blocked", {"logs_ai_bots": "blocked"}, None),
    ("bots-null", {"logs_ai_bots": None}, None),
    ("search-console-null", {"sc_sitemap_submitted": None, "sc_video_indexed": None}, None),
]


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [case[1:] for case in MARKS],
    ids=[case[0] for case in MARKS],
)
async def test_a463_raw_audit_marks_are_refused_by_their_own_constraint(
    changes: dict[str, Any], constraint: str | None
) -> None:
    """A463: сырая вставка аудита с годными колонками Ч3.1, где отметка ИИ-ботов — `maybe` или
    `Served`, — отказ `ck_audits_logs_ai_bots`; соседние годные — `served`, `blocked` и NULL у
    ИИ-ботов, NULL у обеих отметок Search Console — проходят."""
    assert await refused_by(*BASE, audit(**changes)) == constraint


async def not_null(*inserts: tuple[str, dict[str, Any]]) -> tuple[str, str | None] | None:
    """Сырые вставки по порядку в транзакции с откатом: код и колонка отказа NOT NULL или None.
    Имени ограничения у NOT NULL нет: `refused_by` вернул бы None, как у годной строки."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        transaction = conn.transaction()
        await transaction.start()
        try:
            await insert_rows(conn, *inserts)
        except asyncpg.NotNullViolationError as violation:
            return violation.sqlstate, violation.column_name
        finally:
            await transaction.rollback()
    finally:
        await conn.close()
    return None


async def test_a463_null_robots_mark_is_refused_by_not_null() -> None:
    """A463: сырая вставка аудита с годными колонками Ч3.1 и NULL у `ignore_robots` — отказ NOT
    NULL: код `23502`, колонка `ignore_robots`."""
    assert await not_null(*BASE, audit(ignore_robots=None)) == ("23502", "ignore_robots")


#: Ревизия под захватом Ч3.3а: откат на неё снимает колонки захвата. Номер переносит тот, кто
#: сливает вторым, вместе с оснасткой тестов (спека Ч3.3а, In scope).
BEFORE_CLAIM = "0008"
#: Колонки захвата в базе после ревизии: тип и «NULL можно» (`information_schema`).
CLAIM_COLUMNS = {
    "job_id": ("text", "YES"),
    "stage": ("text", "YES"),
    "started_at": ("timestamp with time zone", "YES"),
    "reason": ("text", "YES"),
}
CLAIM_CHECKS = {"ck_audits_job_id", "ck_audits_stage", "ck_audits_reason"}
COLUMNS = (
    "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
    "WHERE table_schema = 'public' AND table_name = 'audits' AND column_name = ANY($1::text[])"
)
CHECKS = (
    "SELECT conname FROM pg_constraint WHERE conrelid = 'public.audits'::regclass "
    "AND contype = 'c' AND conname = ANY($1::text[])"
)


async def claim_shape() -> tuple[dict[str, tuple[str, str]], set[str], list[dict[str, Any]]]:
    """Колонки захвата и их проверки в базе; строки аудитов — словарями «колонка → значение»."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        columns = await conn.fetch(COLUMNS, list(CLAIM_COLUMNS))
        checks = await conn.fetch(CHECKS, sorted(CLAIM_CHECKS))
        rows = [json.loads(row[0]) for row in await conn.fetch("SELECT to_jsonb(a) FROM audits a")]
    finally:
        await conn.close()
    found = {row["column_name"]: (row["data_type"], row["is_nullable"]) for row in columns}
    return found, {row["conname"] for row in checks}, rows


#: Триггер записи создания в журнал смен статуса (Ч3.9б): засев «без журнала» выключает его.
QUIET = "ALTER TABLE audits {} TRIGGER audits_created_journal"


async def insert_committed(*inserts: tuple[str, dict[str, Any]], journal: bool = True) -> None:
    """Сырые вставки «таблица, строка» по порядку одной фиксацией — строки до ревизии. При
    `journal=False` у вставленных аудитов строк журнала нет: триггер записи создания выключен по
    имени в той же транзакции, внешние ключи держат (проба 4 Ч3.9б)."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with conn.transaction():
            if not journal:
                await conn.execute(QUIET.format("DISABLE"))
            for table, row in inserts:
                marks = ", ".join(f"${n}" for n in range(1, len(row) + 1))
                insert = f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})"
                await conn.execute(insert, *row.values())
            if not journal:
                await conn.execute(QUIET.format("ENABLE"))
    finally:
        await conn.close()


async def test_a529_claim_columns_come_over_old_rows_and_go_with_the_downgrade() -> None:
    """A529: с пустой схемы `upgrade 0008` и аудит до ревизии — фиксацией; `upgrade head` — голова
    `dbtools.HEAD`, четыре колонки захвата с NULL и три проверки (`job_id`, `stage`, `reason`), у
    строки до ревизии во всех четырёх — NULL; `alembic check` — код 0 (выражения проверок модели и
    базы сверяет `test_a236_model_checks_mirror_the_database`: alembic их не сравнивает); откат на
    `0008` — ни колонок, ни проверок, строка на месте; снова `upgrade head` — колонки и проверки на
    месте. Голова — в `finally`."""
    await dbtools.empty_schema(dbtools.own_url())
    try:
        below = dbtools.alembic("upgrade", BEFORE_CLAIM)
        await insert_committed(*BASE, audit())
        up = dbtools.alembic("upgrade", "head")
        head, (made, checks, rows) = await version(), await claim_shape()
        check = dbtools.alembic("check")
        down = dbtools.alembic("downgrade", BEFORE_CLAIM)
        left, left_checks, left_rows = await claim_shape()
        again = dbtools.alembic("upgrade", "head")
        made_again, checks_again, _ = await claim_shape()
    finally:
        await dbtools.prepare()
    runs = {"до ревизии": below, "вверх": up, "check": check, "вниз": down, "снова вверх": again}
    assert {what: run.returncode for what, run in runs.items() if run.returncode} == {}
    claim = [{name: row.get(name, "нет колонки") for name in CLAIM_COLUMNS} for row in rows]
    nulls = [dict.fromkeys(CLAIM_COLUMNS)]
    assert (head, made, checks, claim) == (dbtools.HEAD, CLAIM_COLUMNS, CLAIM_CHECKS, nulls)
    assert (left, left_checks, len(left_rows)) == ({}, set(), 1)
    assert (made_again, checks_again) == (CLAIM_COLUMNS, CLAIM_CHECKS)


#: Колонки паузы Ч3.5а и годная пауза человека — учётки № 1 нет: её судит внешний ключ.
PAUSE_COLUMNS = ("pause_reason", "paused_by", "paused_role")
PAUSED = {"status": "paused", "pause_reason": "person", "paused_by": 1, "paused_role": "user"}
PAUSE_ONLY = "ck_audits_pause_only_paused"
PAUSES: tuple[tuple[str, dict[str, Any], str | None], ...] = (
    ("paused-without-columns", {"status": "paused"}, None),
    ("queued-with-reason", PAUSED | {"status": "queued"}, PAUSE_ONLY),
    ("cancelled-with-role", {"status": "cancelled", "paused_role": "user"}, PAUSE_ONLY),
    ("running-with-account", {"status": "running", "paused_by": 1}, PAUSE_ONLY),
    ("person-without-account", PAUSED | {"paused_by": None}, "ck_audits_pause_person"),
    ("person-without-role", PAUSED | {"paused_role": None}, "ck_audits_pause_person"),
    ("reason-unknown", PAUSED | {"pause_reason": "whim"}, "ck_audits_pause_reason"),
    ("role-unknown", PAUSED | {"paused_role": "root"}, "ck_audits_paused_role"),
    ("no-such-account", PAUSED, "fk_audits_paused_by_users"),
)


@pytest.mark.parametrize(
    ("changes", "constraint"), [case[1:] for case in PAUSES], ids=[case[0] for case in PAUSES]
)
async def test_the_base_keeps_the_pause_columns_whole(
    changes: dict[str, Any], constraint: str | None
) -> None:
    """A1785 (Ч3.5а): колонки паузы — только у «на паузе», пауза человека — с учёткой и ролью,
    причина и роль — из перечислений, учётка — из `users`; «на паузе» без колонок база принимает
    (пауза мимо действий Ч3.5а)."""
    assert await refused_by(*BASE, audit(**changes)) == constraint


#: Годный номер задачи: `ring-` и 32 строчных шестнадцатеричных знака.
JOB = "ring-" + "0123456789abcdef" * 2
CLAIM_BOUNDS: list[tuple[str, dict[str, Any], str | None]] = [
    ("job-31", {"job_id": JOB[:-1]}, "ck_audits_job_id"),
    ("job-33", {"job_id": f"{JOB}0"}, "ck_audits_job_id"),
    ("job-upper", {"job_id": "ring-" + "0123456789ABCDEF" * 2}, "ck_audits_job_id"),
    ("job-bare-hex", {"job_id": JOB.removeprefix("ring-")}, "ck_audits_job_id"),
    ("job-newline", {"job_id": f"{JOB}\n"}, "ck_audits_job_id"),
    ("stage-41", {"stage": "a" * 41}, "ck_audits_stage"),
    ("stage-underscore", {"stage": "_fetch"}, "ck_audits_stage"),
    ("stage-upper", {"stage": "Fetch"}, "ck_audits_stage"),
    ("stage-digit", {"stage": "step2"}, "ck_audits_stage"),
    ("stage-empty", {"stage": ""}, "ck_audits_stage"),
    ("reason-0", {"reason": ""}, "ck_audits_reason"),
    ("reason-1001", {"reason": "я" * 1001}, "ck_audits_reason"),
    ("job-32", {"job_id": JOB}, None),
    ("stage-1", {"stage": "a"}, None),
    ("stage-40", {"stage": "fetch_" + "a" * 34}, None),
    ("reason-1", {"reason": "я"}, None),
    ("reason-1000", {"reason": "я" * 1000}, None),
    ("started", {"started_at": PUBLISHED}, None),
]


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [case[1:] for case in CLAIM_BOUNDS],
    ids=[case[0] for case in CLAIM_BOUNDS],
)
async def test_a529_raw_claim_field_is_refused_by_its_own_constraint(
    changes: dict[str, Any], constraint: str | None
) -> None:
    """A529: сырая вставка аудита, где одно поле захвата не той формы, — отказ по имени своей
    проверки: номер задачи в 31 и 33 знака после `ring-`, заглавными, без `ring-`, с переводом
    строки в конце; этап в 41 знак, с подчёркивания, с заглавной, с цифрой, пустой; причина пустая и
    в 1001 знак. Соседние годные — номер в 32 знака, этап в 1 и 40 знаков, причина в 1 и 1000
    знаков кириллицей (предел — знаки, не байты), время первого захвата — проходят."""
    assert await refused_by(*BASE, audit(**changes)) == constraint
