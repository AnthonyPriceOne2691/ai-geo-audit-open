"""Сводка аудита (A759): `summary` на настоящих фиксациях.

Аудит A — как у записи итогов: № 1 на встроенном наборе при редакции 1 из Ф5, взятый захватом
задачей `ring-…a`; итоги пишет этап (A754), аудит без итогов — № 2 рядом с ним. Правило оценки —
версия 0 реестра настроек, набор `ONE` окружения тестов. Ожидание — `score` Ч5.1а над записанными
статусами и важностью строк Ф5; тексты — литералами спеки (L36). Сверх примеров — общие блоки с
именами не по алфавиту мест."""

from __future__ import annotations

from typing import Any

import params_sample
import pytest
import test_checks_score
from checks_sample import BY_CODE, F5, StubSupplier, registry
from reference_sample import insert_all
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import take
from test_audits_create import SHIFT as CREATE_SHIFT
from test_audits_create import builtin, created, execute, pairs, run
from test_checks_record import FOUR, JOB_A, SHIFT, audit_a, fetch, judged, write
from test_checks_stage import AreaSupplier, Work
from test_reports_source import CONTENT, RESULTS, SPEED, audit_r, insert_results
from test_sets_create import ids_of
from test_sets_models import NAME

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.checks.score import Score, score
from ai_geo_audit.checks.stage import Ending, run_checks
from ai_geo_audit.checks.summary import Summary, summary
from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reference.models import Importance
from ai_geo_audit.settings import values

#: Общие блоки: первые шесть строк Ф5 — `zeta`, прочие — `alpha`: имена не по алфавиту мест.
SHARED: list[dict[str, Any]] = [
    item | {"block": "zeta" if place < 6 else "alpha"} for place, item in enumerate(F5)
]


async def summed(engine: AsyncEngine, number: object) -> Summary:
    async with AsyncSession(engine) as session:
        return await summary(session, number)


async def written() -> dict[str, Status]:
    """Статусы записанных итогов по коду — сырым чтением."""
    found = await fetch("SELECT code, status FROM check_results")
    return {item["code"]: Status(item["status"]) for item in found}


async def after_a754(engine: AsyncEngine) -> int | None:
    """Аудит A после этапа A754: реестр Т, поставщик П, этап `checks` — до «кончен»."""
    number = await audit_a(engine)
    assert number is not None
    rules, _ = registry()
    work = Work(engine, number, JOB_A)
    assert await run_checks(work, rules=rules, facts=AreaSupplier()) is Ending.DONE
    return number


async def audit_with(engine: AsyncEngine, rows: list[dict[str, Any]]) -> int | None:
    """Аудит A над редакцией 1 из `rows` вместо Ф5 — как `audit_a`."""
    await execute(CREATE_SHIFT)
    await insert_all([{"rows": rows, "number": 1}])
    await pairs(engine)
    await run(engine, await builtin())
    await execute(SHIFT)
    return (await take(engine, JOB_A, "checks")).number


async def test_a759_the_summary_is_the_score_over_the_written_statuses(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A759: после этапа A754 — счёт по статусам; оценка каждого блока и сайта и «проверено N из
    M» — равны `score` над записанными статусами и важностью строк Ф5."""
    number = await after_a754(committed)
    statuses = await written()
    rule = test_checks_score.rule(audit_params)
    by_block = {
        item["block"]: (Importance(item["importance"]), statuses[item["code"]]) for item in F5
    }
    found = await summed(committed, number)
    counts = list(statuses.values())
    assert (found.counts, list(found.blocks.items()), found.site) == (
        {status: counts.count(status) for status in Status},
        [(block, score([pair], rule)) for block, pair in by_block.items()],
        score(by_block.values(), rule),
    )
    assert [type(status) for status in found.counts] == [Status] * len(Status)


async def test_a759_an_audit_without_results_has_no_score(committed: AsyncEngine) -> None:
    """A759: аудит без итогов (№ 2 рядом с аудитом A после этапа) — оценки нет, «проверено 0 из
    12»."""
    await after_a754(committed)
    await run(committed, await builtin(), country="PL")
    found = await summed(committed, 2)
    assert (found.counts, found.site.value, found.site.words) == (
        dict.fromkeys(Status, 0),
        None,
        "проверено 0 из 12",
    )


async def test_a759_a_number_beyond_bigint_is_refused(committed: AsyncEngine) -> None:
    """A759: номер `2**63` — «номер аудита — целое»."""
    with pytest.raises(AuditRefusedError) as refused:
        await summed(committed, 2**63)
    assert str(refused.value) == "номер аудита — целое"


async def test_blocks_share_rows_and_go_in_the_order_of_their_first_place(
    committed: AsyncEngine,
) -> None:
    """Сверх примеров: редакция с общими блоками — у блока все его строки, блоки — в порядке
    первого места, не по алфавиту. Итоги `FOUR` — `record`: `91` «ОК» (Критично), `92` «Ошибка»,
    `93` «Внимание», `94.2` «Нет данных»; у `zeta` 9 + 5 × 0,375 из 19 — 57, у `alpha` итогов нет.
    """
    number = await audit_with(committed, SHARED)
    for code, supplier in FOUR.items():
        await write(committed, number, JOB_A, await judged(committed, number, code, supplier))
    found = await summed(committed, number)
    assert (found, list(found.blocks)) == (
        Summary(
            counts=dict.fromkeys(Status, 1),
            site=Score(57, 3, 12),
            blocks={"zeta": Score(57, 3, 6), "alpha": Score(None, 0, 6)},
        ),
        ["zeta", "alpha"],
    )


async def test_rules_and_model_error_is_counted_but_not_scored(committed: AsyncEngine) -> None:
    """Сверх примеров: у строки `96` «правила + модель» записана «Ошибка» — в счёте итогов она
    «Ошибка», а в оценке блока и сайта и в «проверено N из M» её нет (Ч5.5, п. 1); `91` «ОК» — в
    оценке."""
    number = await audit_a(committed)
    for code, supplier in {
        "91": FOUR["91"],
        "96": StubSupplier([("/p1", {"ok": False})]),
    }.items():
        await write(committed, number, JOB_A, await judged(committed, number, code, supplier))
    assert await written() == {"91": Status.OK, "96": Status.ERROR}
    found = await summed(committed, number)
    assert found.counts == dict.fromkeys(Status, 0) | {Status.OK: 1, Status.ERROR: 1}
    assert (found.site, found.site.words) == (Score(100, 1, 12), "проверено 1 из 12")
    assert found.blocks[BY_CODE["96"]["block"]] == Score(None, 0, 1)


# №2455, A759. В образце R оценены пять строк из тринадцати.
# 11 и 19 — «ОК», 12 и 14 — «Ошибка», 13 — «Внимание» низкой важности.
OLD_RULE = {"weights": params_sample.ONE.score_weights, "middle_share": "0.550"}
NEW_RULE = {
    "weights": params_sample.TWO.score_weights,
    "middle_share": params_sample.TWO.score_middle_share,
}


async def save_rule(engine: AsyncEngine, rule: dict[str, object], version: int) -> None:
    """Записать новую версию штатным способом в отдельной транзакции."""
    async with AsyncSession(engine) as session:
        stored = await values.put_setting(session, "score_rule", rule, expected=version - 1)
        assert stored.version == version
        await session.commit()


async def score_history(engine: AsyncEngine) -> tuple[int, int, int]:
    """Три аудита одной редакции с одинаковыми итогами при версиях правила 0, 1 и 2."""
    initial = await audit_r(engine)
    version_id = (await ids_of(NAME))[1][0]
    await save_rule(engine, OLD_RULE, 1)
    old, _, _ = await run(engine, version_id, country="PL")
    assert old == created(2)
    await insert_results(2, RESULTS)
    await save_rule(engine, NEW_RULE, 2)
    new, _, _ = await run(engine, version_id, language="en")
    assert new == created(3)
    await insert_results(3, RESULTS)
    return initial, 2, 3


async def test_a759_score_history(committed: AsyncEngine) -> None:
    """№2455. После обеих смен карточка каждого аудита сохраняет своё правило.

    Умолчание даёт (9 + 5 + 4 × 0,375) / 28 = 55,36 %.
    Первая версия даёт (9 + 5 + 4 × 0,550) / 28 = 57,86 %.
    Вторая версия даёт (8 + 7 + 5 × 0,625) / 34 = 53,31 %.
    """
    initial, old, new = await score_history(committed)
    default = await summed(committed, initial)
    previous = await summed(committed, old)
    latest = await summed(committed, new)
    assert default.site == Score(55, 5, 13)
    assert previous.site == Score(58, 5, 13)
    assert latest.site == Score(53, 5, 13)
    assert default.counts == previous.counts == latest.counts
    # Скорость — 9/14 и 8/15. Контент — 1,5/9, 2,2/9 и 3,125/12.
    assert default.blocks[CONTENT] == Score(17, 2, 2)
    assert previous.blocks[SPEED] == Score(64, 2, 2)
    assert previous.blocks[CONTENT] == Score(24, 2, 2)
    assert latest.blocks[SPEED] == Score(53, 2, 2)
    assert latest.blocks[CONTENT] == Score(26, 2, 2)


async def test_a759_rule_at_creation_is_validated(committed: AsyncEngine) -> None:
    """Версия точно на границе входит в расчёт. Более поздняя правка не скрывает сбой A235."""
    number = await audit_r(committed)
    await execute(
        "INSERT INTO setting_versions (name, version, value, created_at)"
        " SELECT 'score_rule', 1, '{}'::jsonb, created_at FROM audits WHERE id = $1",
        number,
    )
    await save_rule(committed, NEW_RULE, 2)
    with pytest.raises(values.SettingInvalid, match="Правило оценки"):
        await summed(committed, number)
