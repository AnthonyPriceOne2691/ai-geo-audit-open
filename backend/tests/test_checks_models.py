"""Таблицы итогов проверок на настоящем Postgres (A750, A751): ревизия над головой main и её откат,
правила моделей и сверка перечислений; ограничения по имени с обеих сторон каждой границы.

Строки ставят сырые вставки в транзакции с откатом (`refused_by`): набор, версия, редакция и аудит
`OWNER` — со своими id, как у шагов аудита; итог 1 «Ошибка» и вывод его страницы меняют в годной
строке одно поле (L182)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import asyncpg
import dbtools
import pytest
from dbtools import public_tables, refused_by, version
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_models import BASE, audit, insert_rows, not_null

from ai_geo_audit import schema
from ai_geo_audit.checks.models import RECOMMENDATION_MAX
from ai_geo_audit.checks.verdict import DECISIVE, Basis
from ai_geo_audit.storage import models

#: Голова main под ревизией итогов: подъём идёт с неё, откат — на неё. Номер сдвигает тот, кто
#: сливается позже, вместе с `dbtools.HEAD`.
PRIOR = "0019"
TABLES = {"check_results", "check_result_pages"}
#: Колонки-перечисления итогов: их проверки снимает откат, их сверяет A16.
ENUMS = {
    "check_results.status",
    "check_results.basis",
    "check_results.unit",
    "check_result_pages.status",
    "check_result_pages.basis",
    "check_result_pages.unit",
}
ENUM_CHECKS = {"ck_" + name.replace(".", "_") for name in ENUMS}
CHECKS = "SELECT conname FROM pg_constraint WHERE contype = 'c' AND conname = ANY($1::text[])"
#: Начала имён проверок итога и вывода страницы — по соглашению `storage.models.NAMING`.
CK, CKP = "ck_check_results_", "ck_check_result_pages_"
KIND, PAGE_KIND, ADVICE = CK + "basis_kind", CKP + "basis_kind", CK + "recommendation"
OWNER = audit(id=10)
#: Аудит 11 другого домена — у него тот же код годен.
OTHER = audit(id=11, domain="example.net")
COUNTS = ("pages_ok", "pages_attention", "pages_error", "pages_no_data")
SEVEN, FIVE = Decimal("7"), Decimal("5")
#: Годный итог «Ошибка» по замеру: счёт страниц и рекомендация; годный вывод его страницы.
RESULT: dict[str, Any] = {
    "id": 1,
    "audit_id": 10,
    "code": "92",
    "status": "error",
    "basis": "measure",
    "value": SEVEN,
    "threshold": FIVE,
    "unit": "s",
    "detail": "detail",
    **dict(zip(COUNTS, (3, 0, 1, 0), strict=True)),
    "recommendation": "advice",
}
PAGE: dict[str, Any] = {
    "result_id": 1,
    "page": "/a",
    "status": "error",
    "basis": "measure",
    "value": SEVEN,
    "threshold": FIVE,
    "unit": "s",
    "detail": "detail",
}
#: Правки годного итога до «Нет данных» и до «ОК»; годной страницы — до «ОК».
NO_DATA: dict[str, Any] = {"status": "no_data", "basis": "no_source", "recommendation": None}
OK: dict[str, Any] = {"status": "ok", "recommendation": None}
OK_PAGE: dict[str, Any] = {
    "status": "ok",
    "basis": None,
    "value": None,
    "threshold": None,
    "unit": None,
    "detail": None,
}
#: Знак в два байта UTF-8, кодом (L128): деталь и рекомендация меряются знаками, страница —
#: байтами; страницы 2049 и 2048 байт — по 1025 знаков.
WIDE = chr(0x436)
LONG, EDGE = "/" + WIDE * 1024, "/" + WIDE * 1023 + "a"


def result(**changes: Any) -> tuple[str, dict[str, Any]]:
    """Итог 1 аудита 10 — «Ошибка» `92` по замеру — с правками."""
    return ("check_results", RESULT | changes)


def page(**changes: Any) -> tuple[str, dict[str, Any]]:
    """Вывод страницы `/a` итога 1 — «Ошибка» по замеру с деталью — с правками."""
    return ("check_result_pages", PAGE | changes)


async def enum_checks() -> set[str]:
    """Проверки колонок-перечислений итогов, что есть в базе."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return {row["conname"] for row in await conn.fetch(CHECKS, sorted(ENUM_CHECKS))}
    finally:
        await conn.close()


async def test_a750_check_tables_come_over_the_main_head_and_go_with_the_downgrade() -> None:
    """A750: с пустой схемы `upgrade` на голову main `PRIOR` — таблиц итогов нет; `upgrade head` —
    голова `dbtools.HEAD`, таблицы итогов и выводов страниц, проверки их перечислений; `alembic
    check` — код 0; откат на `PRIOR` снимает таблицы и проверки перечислений; снова `upgrade
    head` — код 0, таблицы на месте. Сбой alembic — его текстом. Голова — в `finally`."""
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
    runs = {"до головы main": below, "вверх": up, "check": check, "вниз": down, "снова": again}
    assert {what: run.stderr for what, run in runs.items() if run.returncode} == {}
    assert (TABLES & before, TABLES - made, enums) == (set(), set(), ENUM_CHECKS)
    assert (head, down_head, TABLES & left, enums_left) == (dbtools.HEAD, PRIOR, set(), set())
    assert TABLES - made_again == set()


async def test_a750_check_models_are_in_schema_and_follow_the_rules(engine: AsyncEngine) -> None:
    """A750: модели итогов — в `schema.py`; статус, вид основания и единица — колонки-перечисления,
    их сверка видит; правила моделей (A15) и сверка перечислений с базой (A16) по `schema.py` —
    нарушений 0."""
    columns = [(t.name, c) for t in schema.metadata.sorted_tables for c in t.columns]
    enums = {f"{table}.{c.name}" for table, c in columns if isinstance(c.type, SqlEnum)}
    assert (TABLES - set(schema.metadata.tables), ENUMS - enums) == (set(), set())
    assert models.model_problems(schema.metadata) == []
    async with engine.connect() as conn:
        assert await models.enum_drift(conn, schema.metadata) == []


ROWS: list[tuple[str, list[tuple[str, dict[str, Any]]], str | None]] = [
    ("status-maybe", [result(status="maybe")], CK + "status"),
    ("basis-x", [result(basis="x")], CK + "basis"),
    ("no-data-by-measure", [result(**NO_DATA | {"basis": "measure"})], KIND),
    ("error-by-failed", [result(basis="failed")], KIND),
    ("ok-with-advice", [result(**OK | {"recommendation": WIDE})], ADVICE),
    ("no-data-with-advice", [result(**NO_DATA | {"recommendation": WIDE})], ADVICE),
    ("error-without-advice", [result(recommendation=None)], ADVICE),
    ("attention-without-advice", [result(status="attention", recommendation=None)], ADVICE),
    ("advice-over-max", [result(recommendation=WIDE * (RECOMMENDATION_MAX + 1))], ADVICE),
    ("count-minus-1", [result(pages_error=-1)], CK + "pages"),
    ("count-partly-null", [result(pages_no_data=None)], CK + "pages"),
    ("detail-1001", [result(detail=WIDE * 1001)], CK + "detail"),
    ("detail-empty", [result(detail="")], CK + "detail"),
    ("code-9a", [result(code="9a")], CK + "code"),
    ("second-result-of-code", [result(), result(id=2)], "uq_check_results_audit_id_code"),
    ("ok-page-with-basis", [result(), page(**OK_PAGE | {"basis": "measure"})], PAGE_KIND),
    ("ok-page-with-value", [result(), page(**OK_PAGE | {"value": SEVEN})], CKP + "numbers"),
    ("ok-page-with-detail", [result(), page(**OK_PAGE | {"detail": WIDE})], CKP + "detail"),
    ("error-page-without-basis", [result(), page(basis=None)], PAGE_KIND),
    ("page-empty", [result(), page(page="")], CKP + "page"),
    ("page-2049", [result(), page(page=LONG)], CKP + "page"),
    ("second-pair", [result(), page(), page()], "pk_check_result_pages"),
    ("result-without-audit", [result(audit_id=99)], "fk_check_results_audit_id_audits"),
    ("page-without-result", [page()], "fk_check_result_pages_result_id_check_results"),
    ("detail-1", [result(detail=WIDE)], None),
    ("detail-1000", [result(detail=WIDE * 1000)], None),
    ("page-2048", [result(), page(page=EDGE)], None),
    ("advice-max", [result(recommendation=WIDE * RECOMMENDATION_MAX)], None),
]


@pytest.mark.parametrize(
    ("rows", "constraint"), [case[1:] for case in ROWS], ids=[case[0] for case in ROWS]
)
async def test_a751_raw_result_rows_are_refused_by_their_own_constraint(
    rows: list[tuple[str, dict[str, Any]]], constraint: str | None
) -> None:
    """A751: сырые вставки над аудитом `OWNER`, каждая ломает одно: статус `maybe`; вид `x`;
    «Нет данных» с `measure`; «Ошибка» с `failed`; рекомендация у «ОК» и у «Нет данных»; «Ошибка» и
    «Внимание» без рекомендации; рекомендация `RECOMMENDATION_MAX` + 1; счёт −1; счёт частично NULL;
    деталь 1001 знак и пустая; код `9a`; второй итог кода у аудита; страница «ОК» с видом,
    значением, деталью; страница «Ошибка» без вида; страница пустая и 2049 байт; вторая пара «итог —
    страница»; итог без аудита; страница без итога — отказ по имени своего ограничения. Смежные
    годные — деталь 1 и 1000 знаков, страница 2048 байт, рекомендация длиной `RECOMMENDATION_MAX` —
    проходят."""
    assert await refused_by(*BASE, OWNER, *rows) == constraint


async def test_a751_result_without_a_basis_is_refused_by_not_null() -> None:
    """A751: итог без вида основания — отказ NOT NULL: код `23502`, колонка `basis`. Имени у NOT
    NULL нет: `refused_by` вернул бы None, как у годной строки."""
    assert await not_null(*BASE, OWNER, result(basis=None)) == ("23502", "basis")


MORE: list[tuple[str, list[tuple[str, dict[str, Any]]], str | None]] = [
    ("code-100", [result(code="100")], CK + "code"),
    ("code-94.123", [result(code="94.123")], CK + "code"),
    ("unit-km", [result(unit="km")], CK + "unit"),
    ("page-status-maybe", [result(), page(status="maybe")], CKP + "status"),
    ("page-basis-x", [result(), page(basis="x")], CKP + "basis"),
    ("page-detail-1001", [result(), page(detail=WIDE * 1001)], CKP + "detail"),
    ("page-detail-empty", [result(), page(detail="")], CKP + "detail"),
    ("ok-page-with-threshold", [result(), page(**OK_PAGE | {"threshold": FIVE})], CKP + "numbers"),
    ("site-result-without-counts", [result(**dict.fromkeys(COUNTS))], None),
    ("error-page-without-detail", [result(), page(detail=None)], None),
    ("ok-result-and-page", [result(**OK), page(**OK_PAGE)], None),
    ("same-code-other-audit", [OTHER, result(), result(id=2, audit_id=11)], None),
    ("code-9", [result(code="9")], None),
    ("code-99.99", [result(code="99.99")], None),
]


@pytest.mark.parametrize(
    ("rows", "constraint"), [case[1:] for case in MORE], ids=[case[0] for case in MORE]
)
async def test_other_raw_result_rows_are_refused_by_their_own_constraint(
    rows: list[tuple[str, dict[str, Any]]], constraint: str | None
) -> None:
    """Сверх примеров: код `100` и `94.123` — лишняя цифра до и после точки; единица `km`; статус
    `maybe` и вид `x` у страницы; деталь страницы 1001 знак и пустая; страница «ОК» с порогом —
    отказ по имени своего ограничения. Годные: итог «сайта» без счёта страниц, страница «Ошибка»
    без детали, «ОК» итога и страницы, тот же код у другого аудита, коды `9` и `99.99` —
    проходят (L225)."""
    assert await refused_by(*BASE, OWNER, *rows) == constraint


@pytest.mark.parametrize("basis", list(Basis), ids=str)
async def test_the_basis_kind_follows_the_status_of_a_result_and_of_a_page(basis: Basis) -> None:
    """Вид основания — по роду статуса, у итога и у страницы: решающий годен у «Ошибки» и не годен
    у «Нет данных», причина — наоборот. Каждый из видов `Basis`: списки родов в базе — те же, что
    `DECISIVE` в коде."""
    as_error = [result(basis=basis.value)], [result(), page(basis=basis.value)]
    as_no_data = (
        [result(**NO_DATA | {"basis": basis.value})],
        [result(), page(status="no_data", basis=basis.value)],
    )
    found = [await refused_by(*BASE, OWNER, *rows) for rows in (*as_error, *as_no_data)]
    decisive = [None, None, KIND, PAGE_KIND]
    assert found == (decisive if basis in DECISIVE else [KIND, PAGE_KIND, None, None])


async def test_nul_in_a_detail_is_not_taken_by_the_base() -> None:
    """NUL в детали база не берёт сама: текст Postgres его не держит — отказ кодом `22021`."""
    with pytest.raises(asyncpg.CharacterNotInRepertoireError):
        await refused_by(*BASE, OWNER, result(detail="d" + chr(0)))


async def refused_on(statement: str, *rows: tuple[str, dict[str, Any]]) -> str | None:
    """Сырые вставки по порядку, затем `statement` — в транзакции с откатом: имя нарушенного
    ограничения или None."""
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        transaction = conn.transaction()
        await transaction.start()
        try:
            await insert_rows(conn, *rows)
            # Строку журнала переходов ставит триггер вставки аудита: её ключ отказал бы первым.
            await conn.execute("SET LOCAL session_replication_role = replica")
            await conn.execute("DELETE FROM audit_transitions")
            await conn.execute("SET LOCAL session_replication_role = origin")
            await conn.execute(statement)
        except asyncpg.IntegrityConstraintViolationError as violation:
            return violation.constraint_name
        finally:
            await transaction.rollback()
    finally:
        await conn.close()
    return None


DROP_AUDIT = "DELETE FROM audits WHERE id = 10"
DROP_RESULT = "DELETE FROM check_results WHERE id = 1"


async def test_an_audit_or_a_result_with_rows_under_it_is_not_deleted() -> None:
    """Ключи итога на аудит и вывода страницы на итог — `RESTRICT`: удаление аудита с итогом и
    итога с выводом страницы — отказ именем ключа; без строк под ними оба удаляются."""
    found = [
        await refused_on(DROP_AUDIT, *BASE, OWNER, result()),
        await refused_on(DROP_RESULT, *BASE, OWNER, result(), page()),
        await refused_on(DROP_AUDIT, *BASE, OWNER),
        await refused_on(DROP_RESULT, *BASE, OWNER, result()),
    ]
    assert found == [
        "fk_check_results_audit_id_audits",
        "fk_check_result_pages_result_id_check_results",
        None,
        None,
    ]


async def test_a764_a_page_unit_is_absent_at_ok_and_named_by_the_list() -> None:
    """A764: единица вывода страницы — член перечисления единиц (`km` — отказ проверкой
    перечисления); у страницы «ОК» единицы нет (отказ `numbers`); вывод без единицы годен."""
    cases = (
        [result(), page(unit="km")],
        [result(), page(**OK_PAGE | {"unit": "s"})],
        [result(), page(unit=None)],
    )
    found = [await refused_by(*BASE, OWNER, *rows) for rows in cases]
    assert found == [CKP + "unit", CKP + "numbers", None]


async def test_a1493_a_result_and_a_page_in_months_are_taken() -> None:
    """A1493, итог и вывод страницы: сырые вставки с единицей `months` приняты; единица вне
    перечня, `years`, — отказ проверкой единицы своей таблицы."""
    months, years = {"unit": "months"}, {"unit": "years"}
    cases = (
        [result(**months), page(**months)],
        [result(**years)],
        [result(**months), page(**years)],
    )
    found = [await refused_by(*BASE, OWNER, *rows) for rows in cases]
    assert found == [None, CK + "unit", CKP + "unit"]
