"""Форма создания аудита (Ч3.11а, ядро): ответ `form` — наборы с активной версией по имени, пары по
порядку настройки, пределы той же сборкой, что у создания, право на параметры обхода той же
функцией, что у создания; одним снимком REPEATABLE READ READ ONLY. Маршрут и ответ HTTP судят
тесты маршрута.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable

import params_sample
import pytest
from params_sample import ONE, TWO, Sample
from reference_sample import insert_all
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import FOUR, PAIRS, SHIFT, arrange, execute, pairs
from test_sets_create import ARCHIVE, PUBLISH, R1, fetch, ids_of, raw_set
from test_sets_models import NAME, OTHER

from ai_geo_audit import config
from ai_geo_audit.access.rights import Role
from ai_geo_audit.audits import form, rules
from ai_geo_audit.audits.address import PAGE_LIMIT
from ai_geo_audit.audits.params import COMPETITORS, QUERIES, QUERIES_MOST
from ai_geo_audit.sets.service import ALL_CHECKS

#: Хеш учёток теста: проверке `users` нужен только вид argon2id, входа по нему нет.
HASH = "$argon2id$заглушка"
ADD_USER = "INSERT INTO users (email, role, password_hash) VALUES ($1, $2, $3) RETURNING id"
#: Набор только в архиве — в форму не идёт.
ARCHIVED = "Набор В"


def expected_limits(sample: Sample) -> dict[str, object]:
    """Пределы формы по набору образцов: из него — значения настроек, длины — константы."""
    return {
        "page_limits": sorted(sample.page_limits),
        "page_limit": sample.page_limit_default,
        "priority_pages": sample.priority_pages_max,
        "page_length": PAGE_LIMIT,
        "queries": {"most": QUERIES_MOST, "longest": QUERIES.longest},
        "competitors": {"most": sample.competitors_max, "longest": COMPETITORS.longest},
    }


def as_locales(found: list[list[str]]) -> list[dict[str, str]]:
    return [{"country": country, "language": language} for country, language in found]


async def users() -> dict[Role, int]:
    """Учётки `pu`, `pm`, `pa` сырой вставкой с фиксацией — id по роли."""
    found: dict[Role, int] = {}
    for role in Role:
        rows = await fetch(ADD_USER, f"{role.value}@example.org", role.value, HASH)
        found[role] = rows[0][0]
    return found


async def builtin() -> dict[str, object]:
    """Встроенный «Все проверки» в ответе `form`: его пишет заготовка справочника, версия 1
    активна — форма показывает и его."""
    rows = await fetch("SELECT id FROM check_sets WHERE kind = 'all_checks'")
    return {"id": rows[0][0], "name": ALL_CHECKS, "description": "", "version": 1}


async def three_sets(engine: AsyncEngine) -> tuple[int, int]:
    """«Набор А» — v1 в архиве, v2 активна; «Набор Б» — v1 активна; «Набор В» — только в архиве;
    пары `PAIRS`. Номера «А» и «Б»."""
    await execute(SHIFT)
    await insert_all(R1)
    await pairs(engine)
    first = await raw_set(NAME, (1, "archived", 0, FOUR), (2, "active", 0, FOUR))
    second = await raw_set(OTHER, (1, "active", 0, FOUR), description="Сайт целиком")
    await raw_set(ARCHIVED, (1, "archived", 0, FOUR))
    return first, second


async def read(engine: AsyncEngine, user_id: int) -> tuple[dict[str, object], bool]:
    """Ответ `form` в своей сессии и, пока сессия открыта, — в транзакции ли она."""
    async with AsyncSession(engine) as session:
        found = await form.read_form(session, user_id)
        return found, session.in_transaction()


async def test_the_form_has_active_sets_by_name_pairs_limits_and_the_crawl_right(
    committed: AsyncEngine,
) -> None:
    """A1400: встроенный, «А» версии 2, затем «Б» версии 1, «В» нет; пары по порядку настройки;
    пределы — набор образцов `ONE`; право обхода — у Руководителя и Админа; сессия после чтения
    без транзакции."""
    first, second = await three_sets(committed)
    ids = await users()
    sets = [
        await builtin(),
        {"id": first, "name": NAME, "description": "", "version": 2},
        {"id": second, "name": OTHER, "description": "Сайт целиком", "version": 1},
    ]
    for role, crawl in ((Role.user, False), (Role.manager, True), (Role.admin, True)):
        found, busy = await read(committed, ids[role])
        assert found == {
            "sets": sets,
            "locales": as_locales(PAIRS),
            "limits": expected_limits(ONE),
            "crawl": crawl,
        }
        assert not busy


@pytest.mark.parametrize("sample", [ONE, TWO], ids=["one", "two"])
def test_the_limits_come_from_the_settings_and_the_constants(
    sample: Sample, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1400, оба набора образцов: пределы формы — значения настроек и констант сервиса."""
    params_sample.use(monkeypatch, sample)
    assert form.form_limits() == expected_limits(sample)


def test_the_page_limit_variants_go_in_ascending_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """Варианты предела записаны не по порядку — в форме по возрастанию."""
    monkeypatch.setenv("AUDIT_PAGE_LIMITS", "977,241,331")
    monkeypatch.setenv("AUDIT_PAGE_LIMIT_DEFAULT", "331")
    monkeypatch.setattr(config, "audit", config.AuditSettings())
    assert form.form_limits()["page_limits"] == [241, 331, 977]


def test_an_unset_limits_key_is_a_failure_with_the_key_name(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1429: ключ пределов не задан — сбой формы, а не отказ создания; строка журнала с именем
    ключа и без значений прочих ключей."""
    params_sample.unset(monkeypatch, "AUDIT_PAGE_LIMITS")
    with caplog.at_level(logging.ERROR, "ai_geo_audit.audits.form"):
        with pytest.raises(form.FormLimitsError, match="AUDIT_PAGE_LIMITS"):
            form.form_limits()
    (record,) = caplog.records
    assert (record.levelno, getattr(record, "event", None)) == (logging.ERROR, "form-limits")
    assert record.getMessage() == "пределы формы: не задан `AUDIT_PAGE_LIMITS`"


async def test_without_limits_the_base_is_not_touched(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ключ пределов не задан — сбой до базы: сессия не начала транзакции."""
    params_sample.unset(monkeypatch, *params_sample.KEYS)
    async with AsyncSession(committed) as session:
        with pytest.raises(form.FormLimitsError):
            await form.read_form(session, 1)
        assert not session.in_transaction()


async def test_a_started_transaction_is_refused(committed: AsyncEngine) -> None:
    """Сессия уже в транзакции — снимок формы не взять: отказ, транзакция вызывающего цела."""
    async with AsyncSession(committed) as session:
        await session.execute(text("SELECT 1"))
        with pytest.raises(RuntimeError, match="с новой транзакции"):
            await form.read_form(session, 1)
        assert session.in_transaction()


#: Верхний предел списка наборов Ч2.3 (`limit` до 200) — предел формы: литералом, не из модуля.
LIST_MOST = 200
#: Свои наборы пачкой в одном соединении: черновик v1 у каждого, затем публикация — теми командами,
#: что пропускает триггер; пустой состав формы не касается.
MANY = (
    "WITH made AS (INSERT INTO check_sets (name, kind, description)"
    " SELECT 'Набор ' || lpad(n::text, 3, '0'), 'custom', '' FROM generate_series(1, $1) AS n"
    " RETURNING id)"
    " INSERT INTO check_set_versions (set_id, number, status, saves)"
    " SELECT id, 1, 'draft', 0 FROM made RETURNING id"
)
PUBLISH_ALL = (
    "UPDATE check_set_versions SET status = 'active', published_at = now() WHERE id = ANY($1)"
)


async def many_sets(engine: AsyncEngine, count: int) -> list[str]:
    """`count` наборов с активной версией: встроенный, «Набор А» из `arrange` и «Набор 001»… —
    имена по порядку."""
    await arrange(engine)
    drafts = [row[0] for row in await fetch(MANY, count - 2)]
    await execute(PUBLISH_ALL, drafts)
    return sorted([ALL_CHECKS, NAME, *(f"Набор {n:03}" for n in range(1, count - 1))])


async def test_form_sets_fit_and_one_more_is_refused_with_the_count_logged(
    committed: AsyncEngine, caplog: pytest.LogCaptureFixture
) -> None:
    """A1401: 200 наборов с «Все проверки» — форма, все по имени, наборы читаются до 201 строки;
    201 — отказ с числом 200 в тексте и строка журнала с числом наборов: набор только в архиве —
    не в счёте."""
    names = await many_sets(committed, LIST_MOST)
    admin = (await users())[Role.admin]
    sent: list[tuple[str, object]] = []

    def remember(*call: object) -> None:
        # (соединение, курсор, запрос, параметры, контекст, пачка) — событие движка SQLAlchemy
        sent.append((str(call[2]), call[3]))

    event.listen(committed.sync_engine, "before_cursor_execute", remember)
    try:
        found, _ = await read(committed, admin)
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", remember)
    assert [one["name"] for one in found["sets"]] == names  # type: ignore[attr-defined]
    # запрос наборов; у чтения настройки пар — свой `LIMIT 1`
    limited = [params for query, params in sent if "LIMIT" in query and "check_set_" in query]
    assert len(limited) == 1
    assert LIST_MOST + 1 in limited[0]  # type: ignore[operator]
    await raw_set(ARCHIVED, (1, "archived", 0, FOUR))
    await raw_set("Набор 999", (1, "active", 0, FOUR))
    with caplog.at_level(logging.WARNING, "ai_geo_audit.audits.form"):
        with pytest.raises(form.TooManySetsError) as refused:
            await read(committed, admin)
    assert str(refused.value) == form.TOO_MANY_SETS.format(LIST_MOST)
    assert "больше 200 —" in str(refused.value)
    (record,) = caplog.records
    assert (getattr(record, "event", None), getattr(record, "sets", None)) == (
        "too-many-sets",
        LIST_MOST + 1,
    )
    assert record.getMessage() == "действующих наборов 201 — больше 200"


async def test_an_unfit_pairs_setting_is_null_without_its_value_in_the_log(
    committed: AsyncEngine, caplog: pytest.LogCaptureFixture
) -> None:
    """A1402: пары записаны в обход проверки негодным значением — `locales` `null`, ответ есть, в
    журнале значения нет; пустой список — `[]`."""
    await arrange(committed, locales=False)
    admin = (await users())[Role.admin]
    raw = "INSERT INTO setting_versions (name, version, value) VALUES ($1, 1, $2::jsonb)"
    await execute(raw, "audit_locales", json.dumps("НЕ-ДЛЯ-ЖУРНАЛА"))
    with caplog.at_level(logging.INFO):
        found, _ = await read(committed, admin)
    assert (found["locales"], found["crawl"]) == (None, True)
    assert all("НЕ-ДЛЯ-ЖУРНАЛА" not in record.getMessage() for record in caplog.records)
    await pairs(committed, [])
    found, _ = await read(committed, admin)
    assert found["locales"] == []


Step = Callable[[AsyncSession], Awaitable[list[list[str]] | None]]


async def test_sets_pairs_and_role_are_of_one_moment(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1403: после чтения наборов другая транзакция публикует версию 3 «А», меняет пары и роль
    вошедшего: ответ — до всех правок, версия 2, прежние пары, прежнее право."""
    await three_sets(committed)
    user = (await users())[Role.user]
    original: Step = rules.pairs

    async def changed_between(session: AsyncSession) -> list[list[str]] | None:
        _, (_, v2) = await ids_of(NAME)
        draft = (
            "INSERT INTO check_set_versions (set_id, number, status, saves)"
            " SELECT set_id, 3, 'draft', 0 FROM check_set_versions WHERE id = $1 RETURNING id"
        )
        v3 = (await fetch(draft, v2))[0][0]
        await execute(ARCHIVE, v2)
        await execute(PUBLISH, v3)
        await pairs(committed, [["DE", "de"]])
        await execute("UPDATE users SET role = 'manager' WHERE id = $1", user)
        return await original(session)

    monkeypatch.setattr(rules, "pairs", changed_between)
    found, _ = await read(committed, user)
    assert [one["version"] for one in found["sets"]] == [1, 2, 1]  # type: ignore[attr-defined]
    assert (found["locales"], found["crawl"]) == (as_locales(PAIRS), False)
    monkeypatch.setattr(rules, "pairs", original)
    found, _ = await read(committed, user)
    assert [one["version"] for one in found["sets"]] == [1, 3, 1]  # type: ignore[attr-defined]
    assert (found["locales"], found["crawl"]) == (as_locales([["DE", "de"]]), True)


async def test_the_form_is_read_in_a_repeatable_read_read_only_transaction(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Уровень и режим транзакции чтения формы — с её же соединения."""
    await arrange(committed)
    user = (await users())[Role.user]
    original: Step = rules.pairs
    seen: list[str] = []

    async def probe(session: AsyncSession) -> list[list[str]] | None:
        for setting in ("transaction_isolation", "transaction_read_only"):
            seen.append(str(await session.scalar(text(f"SHOW {setting}"))))
        return await original(session)

    monkeypatch.setattr(rules, "pairs", probe)
    await read(committed, user)
    assert seen == ["repeatable read", "on"]


async def test_an_unknown_user_has_no_crawl_right(committed: AsyncEngine) -> None:
    """Учётки нет в снимке — права на параметры обхода нет."""
    await arrange(committed)
    found, _ = await read(committed, 999_999)
    assert found["crawl"] is False


@pytest.mark.parametrize(
    ("role", "crawl"),
    [(Role.user, False), (Role.manager, True), (Role.admin, True)],
    ids=["user", "manager", "admin"],
)
def test_the_crawl_rule_is_the_manager_and_the_admin(role: Role, crawl: bool) -> None:
    """Параметры обхода ставят Руководитель и Админ."""
    assert rules.can_crawl(role) is crawl
