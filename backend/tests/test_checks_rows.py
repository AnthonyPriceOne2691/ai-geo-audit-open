"""Пороги и состав аудита (A741, A742): `check_rows` на настоящих фиксациях. Справочник Ф5, пары и
наборы ставят сырые вставки оснастки Ч3.1 (`next_revision`, `raw_set`); аудиты — `create_audit`
(`run`); счётчик аудитов — с 1, редакции и версии сдвинуты — id ≠ номер (`SHIFT`; L250, L297).
Тексты отказов — литералами спеки (L36). Сверх примеров — единица порога от строки до итога и
порядок строк по месту в редакции, а не по вставке."""

from __future__ import annotations

from decimal import Decimal

import pytest
from checks_sample import BY_CODE, F5, StubSupplier, registry
from reference_sample import SECONDS, insert_all
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import SHIFT, builtin, execute, next_revision, pairs, run
from test_sets_create import ids_of, raw_set

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.rows import CheckRow, check_rows
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reference.models import Unit

#: Свой набор: `93`, метрика каталога и `92` — не в порядке редакции.
OWN = "Два кода"
TWO = ["93", "visibility_score:metric", "92"]


async def rows_of(engine: AsyncEngine, audit: object) -> list[CheckRow]:
    async with AsyncSession(engine) as session:
        return await check_rows(session, audit)


async def ready(engine: AsyncEngine, positions: list[int] | None = None) -> int:
    """Сдвиг последовательностей, редакция 1 из Ф5 (места — `positions`, иначе по порядку Ф5),
    пары; id версии встроенного набора."""
    await execute(SHIFT)
    await insert_all([{"rows": F5, "number": 1, "positions": positions}])
    await pairs(engine)
    return await builtin()


async def test_a741_an_audit_keeps_the_thresholds_of_its_revision(committed: AsyncEngine) -> None:
    """A741: № 1 при редакции 1 (`max_seconds` — `SECONDS` образца), правка порога — редакция 2
    (`max_seconds` 3,8), № 2 при ней; `evaluate(92)` над строками `check_rows` обоих, одна страница
    3,5 с, — у № 1 «Ошибка», у № 2 «ОК»."""
    built_in = await ready(committed)
    await run(committed, built_in)
    second = [{"name": "max_seconds", "value": Decimal("3.8"), "unit": "s"}]
    await next_revision(
        [item | ({"params": second} if item["code"] == "92" else {}) for item in F5], 2
    )
    await run(committed, built_in, country="PL")
    rules, _ = registry()
    facts = StubSupplier([("/p1", {"lcp": Decimal("3.5")})])
    found = []
    for audit in (1, 2):
        [row] = [item for item in await rows_of(committed, audit) if item.code == "92"]
        verdict = evaluate(row, rules=rules, facts=facts, marks={})
        found.append((row.thresholds["max_seconds"].value, verdict.finding.status))
    assert found == [(SECONDS, Status.ERROR), (Decimal("3.8"), Status.OK)]


async def test_threshold_unit_from_the_row_to_the_verdict(committed: AsyncEngine) -> None:
    """Сверх примеров: единица порога `max_seconds` у `92` — секунды в строке `check_rows` и в
    итоге `evaluate(92)` над ней."""
    built_in = await ready(committed)
    await run(committed, built_in)
    rules, _ = registry()
    [row] = [item for item in await rows_of(committed, 1) if item.code == "92"]
    facts = StubSupplier([("/p1", {"lcp": Decimal("3.5")})])
    verdict = evaluate(row, rules=rules, facts=facts, marks={})
    assert (row.thresholds["max_seconds"].unit, verdict.unit) == (Unit.SECONDS, Unit.SECONDS)


async def test_a742_rows_follow_the_set_in_the_order_of_the_revision(
    committed: AsyncEngine,
) -> None:
    """A742: № 1 на своём наборе с `92`, `93` и метрикой каталога — `92`, `93` в порядке
    редакции, метрики нет; № 2 на встроенном — все строки Ф5 в порядке редакции."""
    built_in = await ready(committed)
    await raw_set(OWN, (1, "active", 0, TWO))
    two = (await ids_of(OWN))[1][0]
    await run(committed, two)
    await run(committed, built_in, country="PL")
    found = [[row.code for row in await rows_of(committed, audit)] for audit in (1, 2)]
    assert found == [["92", "93"], list(BY_CODE)]


async def test_rows_follow_positions_not_insertion(committed: AsyncEngine) -> None:
    """Сверх примеров: строки Ф5 вставлены в редакцию 1 не по порядку мест — `91` на месте 2,
    `92` на месте 1; `check_rows` отдаёт строки по месту, а не по порядку вставки."""
    built_in = await ready(committed, positions=[2, 1, *range(3, len(F5) + 1)])
    await run(committed, built_in)
    found = [row.code for row in await rows_of(committed, 1)]
    assert found == ["92", "91", *list(BY_CODE)[2:]]


@pytest.mark.parametrize(
    ("audit", "refusal"),
    [
        (True, "номер аудита — целое"),
        (2**63, "номер аудита — целое"),
        (-(2**63) - 1, "номер аудита — целое"),
        (99, "аудита № 99 нет — перечитайте аудиты"),
    ],
    ids=["bool", "above_bigint", "below_bigint", "missing"],
)
async def test_a742_refusals(committed: AsyncEngine, audit: object, refusal: str) -> None:
    """A742: номер `True`, `2**63`, `-(2**63) - 1` — «номер аудита — целое»; аудит № 99 —
    «аудита № 99 нет — перечитайте аудиты»."""
    with pytest.raises(AuditRefusedError) as refused:
        await rows_of(committed, audit)
    assert str(refused.value) == refusal
