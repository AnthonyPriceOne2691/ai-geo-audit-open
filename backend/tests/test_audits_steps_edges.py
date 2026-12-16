"""Шаги аудита — утверждения без примера (решения ведущей 2026-12-09 по чтению второй проверяющей):
исход `next_attempt`, проигравшего гонку за ту же попытку; номера за краями `bigint`; вложенность
результата списками и через один; края ввода — нехешируемые виды, нижние суррогаты, перевод строки
и табуляция, слова видов сбоя в «не удался». Подготовка и порядок — помощники
`test_audits_steps.py`: № 1 по П, счётчики с 1, каждый вызов подготовки — со своей фиксацией,
транзакция вызывающего — со строкой Z; гонка — на двух соединениях, ожидание видно в `pg_locks`
(`row_waiters`). Тексты — литералами спеки (L36), знаки вне ASCII во входах — кодами (L128)."""

from __future__ import annotations

import asyncio

import dbtools
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_steps import (
    AUDIT_NUMBER,
    BYTES,
    DEPTH,
    FAILURE,
    KIND,
    REASON,
    RESULT,
    ROWS,
    STEP_NUMBER,
    TARGET,
    TIMEOUT,
    C,
    D,
    E,
    alone,
    busy,
    call,
    caller,
    put,
    ready,
    said,
    stored,
    taken,
)
from test_sets_create import fetch

from ai_geo_audit.audits import closing, steps

#: Первое целое за верхним краем `bigint`; нижний край — `-BIG`.
BIG = 2**63
#: Нижние суррогаты — края второй половины D800–DFFF.
LOW, LAST = "\udc00", "\udfff"
#: Табуляция и перевод строки — годные знаки: отсекаются только NUL и суррогаты.
LINES = "a\tb\nc"
STEPS = "SELECT target, error FROM audit_steps ORDER BY id"

#: Как кончилась попытка 2 у сессии, взявшей её первой; предел второй сессии; исход её
#: `next_attempt`; шаги после — номер и статус.
RACED: list[tuple[str, int, tuple[object, ...], list[tuple[int, str]]]] = [
    (
        "unknown",
        3,
        (
            2,
            2,
            "unknown",
            None,
            "исход неизвестен: шаг № 2, попытка 2 — attempt 2 failed; повтор — после сверки с"
            " провайдером",
            False,
        ),
        [(1, "failed"), (2, "failed")],
    ),
    (
        "final",
        3,
        (2, 2, "final", None, "повтор не поможет: шаг № 2, попытка 2 — attempt 2 failed", False),
        [(1, "failed"), (2, "failed")],
    ),
    (
        "retry",
        2,
        (2, 2, "exhausted", None, "попытки исчерпаны: 2 из 2 — шаг № 2: attempt 2 failed", False),
        [(1, "failed"), (2, "failed")],
    ),
    ("retry", 3, taken(4, 3), [(1, "failed"), (2, "failed"), (4, "running")]),
    (
        "done",
        3,
        (2, 2, "done", BYTES, "сделан: шаг № 2, попытка 2", False),
        [(1, "failed"), (2, "done")],
    ),
    ("running", 3, busy(2, 2), [(1, "failed"), (2, "running")]),
]


@pytest.mark.parametrize(
    ("end", "limit", "then", "left"),
    RACED,
    ids=["unknown", "final", "retry-at-limit", "retry", "done", "running"],
)
async def test_a_new_attempt_lost_in_a_race_follows_how_the_raced_one_ended(
    committed: AsyncEngine,
    end: str,
    limit: int,
    then: tuple[object, ...],
    left: list[tuple[int, str]],
) -> None:
    """Без номера, утверждение без примера (spec.md:120–123, :210 — «не удался» без записи даёт
    только `claim_step`; решение ведущей 2026-12-09): аудит № 1 «в работе», у C попытка 1 «не
    удался (retry)». Сессия 1 — `next_attempt(№ 1, page, C, max_attempts)` без фиксации: «взят: шаг
    № 2, попытка 2»; сессия 2 — тот же вызов: прочла попытку 1, её вставка попытки 2 ждёт (видна в
    `pg_locks`). Сессия 1 закрывает попытку 2 — «не удался» с видом `unknown`, `final`, `retry`
    (предел 2 и 3), «сделан» — или оставляет «в работе», и фиксирует. У сессии 2 — исход тем же
    судом по перечитанной попытке 2: «исход неизвестен», «повтор не поможет», «попытки исчерпаны:
    2 из 2», при пределе 3 — «взят: шаг № 4, попытка 3» (номер 3 потратила вставка, что не прошла),
    «сделан» с результатом, «уже в работе»."""
    await ready(committed)
    await put(committed, C, "retry")
    again = call(steps.next_attempt, 1, "page", C, max_attempts=limit)
    async with AsyncSession(committed, expire_on_commit=False) as one:
        took = await said(again(one))
        second = asyncio.create_task(alone(committed, again))
        waiting = await dbtools.row_waiters()
        if end == "done":
            await closing.finish_step(one, 2, BYTES)
        elif end != "running":
            await closing.fail_step(one, 2, "attempt 2 failed", failure=end)
        await one.commit()
    assert (took, waiting, await second, await fetch(ROWS)) == (taken(2, 2), 1, then, left)


async def test_numbers_beyond_bigint_are_refused_before_the_base(committed: AsyncEngine) -> None:
    """Без номера, утверждение без примера (spec.md:102–104 — вход, который база не примет, — отказ
    до запроса к базе; решение ведущей 2026-12-09): аудит № 1 «в работе», у C попытка 1 «в
    работе», одна транзакция вызывающего. Номер аудита 2**63 у `claim_step`, `next_attempt` и
    `done_count`, −2**63 − 1 у `claim_step` — «номер аудита — целое»; номер шага 2**63 у
    `finish_step` и `fail_step` — «номер шага — целое»: отказы до запроса к базе. Края `bigint` —
    2**63 − 1 и −2**63 — доходят до базы: «аудита № … нет — перечитайте аудиты», «шага № … нет —
    перечитайте шаги аудита» после чтения. У каждого запись вызывающего цела (Z), новых строк
    нет."""
    await ready(committed)
    await put(committed, C, "running")
    beyond = [
        call(steps.claim_step, BIG, "page", C),
        call(steps.claim_step, -BIG - 1, "page", C),
        call(steps.next_attempt, BIG, "page", C, max_attempts=3),
        call(steps.done_count, BIG, "page"),
        call(closing.finish_step, BIG, BYTES),
        call(closing.fail_step, BIG, TIMEOUT, failure="retry"),
    ]
    edges = [
        call(steps.claim_step, BIG - 1, "page", C),
        call(steps.claim_step, -BIG, "page", C),
        call(closing.finish_step, BIG - 1, BYTES),
    ]
    seen, kept = await caller(committed, *beyond, *edges)
    running = [(1, "running")]
    assert seen == [
        *((refusal, False, running) for refusal in [AUDIT_NUMBER] * 4 + [STEP_NUMBER] * 2),
        ("аудита № 9223372036854775807 нет — перечитайте аудиты", True, running),
        ("аудита № -9223372036854775808 нет — перечитайте аудиты", True, running),
        ("шага № 9223372036854775807 нет — перечитайте шаги аудита", True, running),
    ]
    assert kept == len(beyond) + len(edges)


def nested(levels: int, form: str) -> dict[str, object]:
    """Результат вложенностью `levels` без рекурсии, корень — первый уровень и словарь; ниже —
    списки (`list`: `{"a": [[… []]]}`) или списки и словари через один (`mixed`: `{"a": [{"a":
    [… ]}]}`)."""
    root: dict[str, object] = {}
    inner: dict[str, object] | list[object] = root
    for level in range(2, levels + 1):
        child: dict[str, object] | list[object] = [] if form == "list" or level % 2 == 0 else {}
        if isinstance(inner, dict):
            inner["a"] = child
        else:
            inner.append(child)
        inner = child
    return root


def chain(value: object) -> str:
    """Цепочка `nested` видами уровней — «d» словарь, «l» список — обходом без рекурсии (`==`
    упёрлось бы в предел рекурсии C); не цепочка — пусто."""
    kinds: list[str] = []
    while True:
        if isinstance(value, dict) and set(value) <= {"a"}:
            kinds.append("d")
            if not value:
                return "".join(kinds)
            value = value["a"]
        elif isinstance(value, list) and len(value) <= 1:
            kinds.append("l")
            if not value:
                return "".join(kinds)
            value = value[0]
        else:
            return ""


@pytest.mark.parametrize("form", ["mixed", "list"])
async def test_a_deep_result_of_lists_is_written_and_read_back_up_to_the_depth_limit(
    committed: AsyncEngine, form: str
) -> None:
    """Без номера, утверждение без примера (решение ведущей 2026-12-09, по чтению второй): предел
    вложенности результата — 9000 уровней (`RESULT_DEPTH`, корень — первый) — держат и списки под
    корнем-словарём, и списки со словарями через один, не только словари (`test_audits_steps.py`).
    Шаги № 1–3 «в работе»: у шага № 3 результат в 9001 уровень — «результат шага — словарь JSON:
    …» до запроса к базе, запись вызывающего цела (Z); затем в своих сессиях с фиксацией
    `finish_step` шагов № 1 и № 2 с результатом в 1000 и в 9000 уровней — «сделан»; `claim_step` их
    целей и сырое чтение новым соединением отдают ту же цепочку уровней."""
    await ready(committed)
    for target in (C, D, E):
        await put(committed, target, "running")
    seen = await caller(committed, call(closing.finish_step, 3, nested(DEPTH + 1, form)))
    assert seen == ([(RESULT, False, [(1, "running"), (2, "running"), (3, "running")])], 1)
    for step, levels in ((1, 1000), (2, DEPTH)):
        done = await alone(committed, call(closing.finish_step, step, nested(levels, form)))
        assert done == (step, 1, "done", f"сделан: шаг № {step}, попытка 1", True)
    async with AsyncSession(committed) as session:
        claims = [await steps.claim_step(session, 1, "page", target) for target in (C, D)]
    expected = [chain(nested(levels, form)) for levels in (1000, DEPTH)]
    assert [len(links) for links in expected] == [1000, DEPTH]
    assert [chain(claim.result) for claim in claims] == expected
    assert [chain(row[3]) for row in (await stored())[:2]] == expected


async def test_unhashable_kinds_are_refused_before_the_base(committed: AsyncEngine) -> None:
    """Без номера, утверждение без примера (spec.md:196, :204; решение ведущей 2026-12-09): аудит
    № 1 «в работе», у C попытка 1 «в работе», одна транзакция вызывающего. Вид шага `[]` у
    `claim_step` и `done_count`, `{}` у `next_attempt` — «вид шага — page, check, answer,
    file или speed»; вид сбоя `[]` у `fail_step` — «вид сбоя — retry, final или unknown»: отказы
    до запроса к базе, а не `TypeError` нехешируемого; запись вызывающего цела (Z)."""
    await ready(committed)
    await put(committed, C, "running")
    seen, kept = await caller(
        committed,
        call(steps.claim_step, 1, [], C),
        call(steps.next_attempt, 1, {}, C, max_attempts=3),
        call(steps.done_count, 1, []),
        call(closing.fail_step, 1, TIMEOUT, failure=[]),
    )
    running = [(1, "running")]
    assert seen == [(KIND, False, running)] * 3 + [(FAILURE, False, running)]
    assert kept == 4


async def test_low_surrogates_are_refused_before_the_base(committed: AsyncEngine) -> None:
    """Без номера, утверждение без примера (spec.md:197, :202–203 — без одиночных суррогатов;
    решение ведущей 2026-12-09): аудит № 1 «в работе», у C попытка 1 «в работе», одна транзакция
    вызывающего. Цель с U+DFFF — «цель шага — …»; причина с U+DC00 — «причина сбоя — …»; результат
    с U+DFFF в значении и с U+DC00 в ключе — «результат шага — …»: отказы до запроса к базе,
    запись вызывающего цела (Z)."""
    await ready(committed)
    await put(committed, C, "running")
    seen, kept = await caller(
        committed,
        call(steps.claim_step, 1, "page", D + LAST),
        call(closing.fail_step, 1, "a" + LOW, failure="retry"),
        call(closing.finish_step, 1, {"x": "a" + LAST}),
        call(closing.finish_step, 1, {LOW: 1}),
    )
    running = [(1, "running")]
    assert seen == [
        (TARGET, False, running),
        (REASON, False, running),
        (RESULT, False, running),
        (RESULT, False, running),
    ]
    assert kept == 4


async def test_tabs_and_line_feeds_are_taken_closed_and_kept(committed: AsyncEngine) -> None:
    """Без номера, утверждение без примера (spec.md:197, :202–203 — отсекаются только NUL и
    суррогаты; решение ведущей 2026-12-09): аудит № 1 «в работе», каждый вызов — в своей сессии с
    фиксацией. `claim_step(№ 1, page, "/a<TAB>b<LF>c")` — «взят: шаг № 1, попытка 1»,
    `claim_step(№ 1, page, D)` — «взят: шаг № 2, попытка 1»; `fail_step(1, "a<TAB>b<LF>c",
    failure="retry")` — «не удался: шаг № 1, попытка 1 — a<TAB>b<LF>c (повтор поможет)»;
    `finish_step(2, {"a<TAB>b<LF>c": "a<TAB>b<LF>c"})` — «сделан: шаг № 2, попытка 1». Новым
    соединением — те же знаки в цели, причине и результате."""
    await ready(committed)
    moves = [
        call(steps.claim_step, 1, "page", "/" + LINES),
        call(steps.claim_step, 1, "page", D),
        call(closing.fail_step, 1, LINES, failure="retry"),
        call(closing.finish_step, 2, {LINES: LINES}),
    ]
    later = [await alone(committed, step) for step in moves]
    failed = "не удался: шаг № 1, попытка 1 — a\tb\nc (повтор поможет)"
    assert later == [
        taken(1, 1),
        taken(2, 1),
        (1, 1, "failed", failed, True),
        (2, 1, "done", "сделан: шаг № 2, попытка 1", True),
    ]
    assert await fetch(STEPS) == [("/" + LINES, LINES), (D, None)]
    assert [row[3] for row in await stored()] == [None, {LINES: LINES}]


@pytest.mark.parametrize(
    ("failure", "words"), [("final", "повтор не поможет"), ("unknown", "исход неизвестен")]
)
async def test_a_failed_attempt_names_its_failure_kind(
    committed: AsyncEngine, failure: str, words: str
) -> None:
    """Без номера, утверждение без примера (spec.md:188 — виды сбоя словами, :210 — «не удался»;
    решение ведущей 2026-12-09): аудит № 1 «в работе», у D попытка 1 «не удался» с видом `final`,
    `unknown`; `claim_step(№ 1, page, D)` — без записи «не удался: шаг № 1, попытка 1 — <причина>
    (повтор не поможет)», «(исход неизвестен)» (Z), строк 1."""
    await ready(committed)
    await put(committed, D, failure)
    seen = await caller(committed, call(steps.claim_step, 1, "page", D))
    failed = f"не удался: шаг № 1, попытка 1 — attempt 1 failed ({words})"
    assert seen == ([((1, 1, "failed", None, failed, False), True, [(1, "failed")])], 1)
