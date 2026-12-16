"""Шаги аудита (A358–A361, A367, A461): `claim_step`, `finish_step`, `fail_step`, `next_attempt` и
`done_count` в транзакции вызывающего на настоящих фиксациях. № 1 по П создаёт `create_audit`, его
статус ставит сырая команда с фиксацией (`first` Ч3.1б); счётчики аудитов и шагов — с 1 (L297):
номер шага — порядок взятий, откат его тратит. Попытки до вызова ставят сами функции шагов, каждый
вызов — со своей фиксацией (`put`): «не удался (retry)» — попытка, закрытая `fail_step` с видом
`retry`. Своя запись вызывающего до вызова — строка Z помощника `caller_session` (`caller`): после
фиксации теста она цела, если функция не сорвала и не откатила транзакцию; там же — были ли за
вызов команды на сервер (отказ до базы — ни одной; сессия без загруженных объектов, L353) и шаги
следующим запросом той же транзакции. Гонки — на двух соединениях, ожидание видно в `pg_locks`
(`row_waiters`). Тексты — литералами спеки (L36), знаки вне ASCII во входах — кодами (L128)."""

from __future__ import annotations

import asyncio
import json
import random
import string
from collections.abc import Awaitable, Callable
from typing import Any

import dbtools
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import P, execute
from test_audits_status import first, statements
from test_sets_create import fetch

from ai_geo_audit.audits import closing, create, steps
from ai_geo_audit.audits.domain import AuditRefusedError

#: Цели шагов `page` строк спеки.
C, D, E = "/a", "/d", "/e"
#: Причины сбоя строк спеки — «таймаут» и «исполнитель пропал».
TIMEOUT = "\u0442\u0430\u0439\u043c\u0430\u0443\u0442"
GONE = (
    "\u0438\u0441\u043f\u043e\u043b\u043d\u0438\u0442\u0435\u043b\u044c"
    " \u043f\u0440\u043e\u043f\u0430\u043b"
)
#: «п» — два байта UTF-8: причина считается в знаках, цель — в байтах.
LETTER = "\u043f"
NUL, LONE = "\x00", "\ud800"
#: Случайные знаки ASCII со своей затравкой: повторы в длинном значении Postgres сжимает, и край
#: индекса B-дерева строка из одной буквы не показала бы.
NOISE = "".join(random.Random(358).choices(string.ascii_letters + string.digits, k=2048))
#: Результат сделанной попытки в подготовке (`put`).
BYTES = {"bytes": 10}
STEPS_FROM_ONE = "SELECT setval(pg_get_serial_sequence('audit_steps', 'id'), 1, false)"
ROWS = "SELECT id, status FROM audit_steps ORDER BY id"
FULL = "SELECT id, attempt, status, result, error, failure FROM audit_steps ORDER BY id"

KIND = "вид шага — page, check, answer, file или speed"
TARGET = "цель шага — строка от 1 до 2048 байт UTF-8 без знака NUL"
AUDIT_NUMBER = "номер аудита — целое"
STEP_NUMBER = "номер шага — целое"
RESULT = (
    "результат шага — словарь JSON: ключи — строки, числа конечные, без знака NUL и одиночных"
    " суррогатов"
)
REASON = "причина сбоя — текст от 1 до 1000 знаков без знака NUL и одиночных суррогатов"
FAILURE = "вид сбоя — retry, final или unknown"
LIMIT = "предел попыток — целое от 1"
NO_STEP = "шага № 99 нет — перечитайте шаги аудита"

Call = Callable[[AsyncSession], Awaitable[object]]
#: Вызов глазами вызывающего: исход, были ли команды на сервер, шаги — номер и статус.
Seen = tuple[object, bool, list[tuple[Any, ...]]]

#: Взятие у № 1: аргументы после сессии, отказ и были ли за вызов команды на сервер — до базы
#: все, кроме аудита, которого нет.
CLAIMS: list[tuple[tuple[object, ...], str, bool]] = [
    ((1, "pages", C), KIND, False),
    ((1, "page", ""), TARGET, False),
    ((1, "page", NOISE + "x"), TARGET, False),
    ((1, "page", LETTER * 1025), TARGET, False),
    ((1, "page", C + NUL), TARGET, False),
    ((1, "page", C + LONE), TARGET, False),
    ((1, "page", None), TARGET, False),
    ((True, "page", C), AUDIT_NUMBER, False),
    (("1", "page", C), AUDIT_NUMBER, False),
    ((99, "page", C), "аудита № 99 нет — перечитайте аудиты", True),
]
#: Результаты, которые база не примет или примет не тем: не словарь, NaN, NUL, ключ не строка,
#: не JSON, одиночный суррогат, ключ не строка и NUL в ключе — вглубь.
RESULTS: list[object] = [
    None,
    [1],
    "x",
    {"x": float("nan")},
    {"x": "a" + NUL},
    {1: "x"},
    {"t": set()},
    {"x": "a" + LONE},
    {"a": {1: "x"}},
    {"a": {"b" + NUL: 1}},
]
#: Причины сбоя, которые база не примет; 1001 знак — по два байта.
REASONS: list[object] = ["", LETTER * 1001, None, "a" + NUL, "a" + LONE]


def call(function: Callable[..., Awaitable[object]], *args: object, **kwargs: object) -> Call:
    """Вызов функции шагов: сессия вызывающего — первым аргументом, прочие — как даны."""
    return lambda session: function(session, *args, **kwargs)


def plain(outcome: object) -> object:
    """Исход значением — всеми полями по порядку (spec.md:126): у взятия — номер шага, попытка,
    состояние, результат, слова, записан ли; у закрытия — номер шага, попытка, статус, слова,
    записан ли; счёт — как есть."""
    if isinstance(outcome, steps.Claim | closing.Closed):
        return tuple(outcome)
    return outcome


async def said(pending: Awaitable[object]) -> object:
    """Исход вызова (`plain`) или отказ текстом."""
    try:
        return plain(await pending)
    except AuditRefusedError as refused:
        return str(refused)


def taken(step: int, attempt: int) -> tuple[object, ...]:
    """Исход «взят»: с записью, без результата."""
    return step, attempt, "taken", None, f"взят: шаг № {step}, попытка {attempt}", True


def busy(step: int, attempt: int) -> tuple[object, ...]:
    """Исход «уже в работе»: без записи, без результата."""
    words = f"уже в работе: шаг № {step}, попытка {attempt}"
    return step, attempt, "running", None, words, False


async def ready(engine: AsyncEngine, status: str | None = "running") -> int:
    """№ 1 по П со статусом `status` (`first` Ч3.1б, счётчик аудитов — с 1), счётчик шагов — с 1
    (L297); id версии v1."""
    v1 = await first(engine, status)
    await execute(STEPS_FROM_ONE)
    return v1


async def put(
    engine: AsyncEngine, target: str, *ends: str, audit: int = 1, kind: str = "page"
) -> list[object]:
    """Попытки цели по порядку функциями шагов в одной сессии, каждый вызов — со своей фиксацией:
    первая — `claim_step`, следующие — `next_attempt` с пределом 3. Конец попытки: `running` — в
    работе, `done` — `finish_step` с `{"bytes": 10}`, `retry`, `final`, `unknown` — `fail_step` с
    этим видом и причиной «attempt <номер> failed». Исходы взятий — по порядку."""
    took = []
    async with AsyncSession(engine, expire_on_commit=False) as session:
        for attempt, end in enumerate(ends, 1):
            if attempt == 1:
                claim = await steps.claim_step(session, audit, kind, target)
            else:
                claim = await steps.next_attempt(session, audit, kind, target, max_attempts=3)
            took.append(plain(claim))
            await session.commit()
            if end == "done":
                await closing.finish_step(session, claim.number, BYTES)
            elif end != "running":
                reason = f"attempt {attempt} failed"
                await closing.fail_step(session, claim.number, reason, failure=end)
            await session.commit()
    return took


async def alone(engine: AsyncEngine, step: Call) -> object:
    """Вызов в своей сессии, затем её фиксация; исход — `said`."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        outcome = await said(step(session))
        await session.commit()
    return outcome


async def caller(engine: AsyncEngine, *calls: Call) -> tuple[list[Seen], int]:
    """Вызовы по порядку в одной транзакции вызывающего, каждый — после своей строки Z: исход
    (`said`), были ли за вызов команды на сервер, шаги — номер и статус — следующим запросом той же
    транзакции. Затем фиксация теста и строк Z: меньше числа вызовов — функция сорвала или
    откатила транзакцию. Сессия новая: пока вызовы не читали базу, загруженных объектов в ней нет,
    и отказ до базы виден по пустому списку команд (L353) — такие отказы идут в списке первыми."""
    seen: list[Seen] = []
    async with dbtools.caller_session(engine) as session:
        for step in calls:
            await dbtools.write_z(session)
            with statements(engine) as sent:
                outcome = await said(step(session))
            rows = (await session.execute(text(ROWS))).all()
            seen.append((outcome, bool(sent), [tuple(row) for row in rows]))
        await session.commit()
        return seen, await dbtools.z_rows(session)


async def stored() -> list[tuple[Any, ...]]:
    """Шаги новым соединением — то есть зафиксированное; результат — разобранным JSON."""
    rows = await fetch(FULL)
    return [(*row[:3], None if row[3] is None else json.loads(row[3]), *row[4:]) for row in rows]


async def test_a358_a_target_is_taken_once_and_its_done_step_is_not_taken_again(
    committed: AsyncEngine,
) -> None:
    """A358: аудит № 1 «в работе»; `claim_step(№ 1, page, C)` — «взят: шаг № 1, попытка 1»; тот же
    вызов снова — без записи «уже в работе: шаг № 1, попытка 1» (Z), строк шагов 1;
    `finish_step(1, {"bytes": 10})` — «сделан: шаг № 1, попытка 1»; затем `claim_step(№ 1, page,
    C)` — без записи «сделан: шаг № 1, попытка 1» с результатом `{"bytes": 10}` (Z), строк 1:
    повтор шага — ноль новых строк."""
    await ready(committed)
    took = await put(committed, C, "running")
    again = await caller(committed, call(steps.claim_step, 1, "page", C))
    done = await alone(committed, call(closing.finish_step, 1, {"bytes": 10}))
    repeat = await caller(committed, call(steps.claim_step, 1, "page", C))
    made = (1, 1, "done", {"bytes": 10}, "сделан: шаг № 1, попытка 1", False)
    assert took == [taken(1, 1)]
    assert again == ([(busy(1, 1), True, [(1, "running")])], 1)
    assert done == (1, 1, "done", "сделан: шаг № 1, попытка 1", True)
    assert repeat == ([(made, True, [(1, "done")])], 1)


async def test_a358_a_failed_attempt_is_told_with_its_reason(committed: AsyncEngine) -> None:
    """A358: аудит № 1 «в работе», у D попытка 1 «не удался (retry)»; `claim_step(№ 1, page, D)` —
    без записи «не удался: шаг № 1, попытка 1 — <причина> (повтор поможет)» (Z), строк 1."""
    await ready(committed)
    await put(committed, D, "retry")
    seen = await caller(committed, call(steps.claim_step, 1, "page", D))
    failed = "не удался: шаг № 1, попытка 1 — attempt 1 failed (повтор поможет)"
    assert seen == ([((1, 1, "failed", None, failed, False), True, [(1, "failed")])], 1)


async def test_a358_unfit_input_is_refused_and_edge_targets_are_taken(
    committed: AsyncEngine,
) -> None:
    """A358: аудит № 1 «в работе», одна транзакция вызывающего. Вид `"pages"` — «вид шага — page,
    check, answer, file или speed»; цель `""`, 2049 знаков ASCII, 1025 знаков кириллицы (2050
    байт), с NUL, с одиночным суррогатом, `None` — «цель шага — строка от 1 до 2048 байт UTF-8
    без знака NUL»; номер аудита `True`, `"1"` — «номер аудита — целое»: отказы до запроса к базе.
    Аудит № 99 — «аудита № 99 нет — перечитайте аудиты» после чтения. У каждого отказа запись
    вызывающего цела (Z), следующий запрос в его транзакции проходит, новых строк нет. Затем цели
    `/` (1 байт) и 2048 случайных знаков ASCII — «взят» с № 1 и № 2: вставка с `WHERE EXISTS` у
    аудита № 99 номера не тратит (проба 3 шага 0, 2026-12-09). Слова — по таблице исходов,
    spec.md:207–214, виды — :188."""
    await ready(committed)
    refused = [call(steps.claim_step, *args) for args, _, _ in CLAIMS]
    edges = [call(steps.claim_step, 1, "page", target) for target in ("/", NOISE)]
    seen, kept = await caller(committed, *refused, *edges)
    assert seen == [
        *((refusal, sent, []) for _, refusal, sent in CLAIMS),
        (taken(1, 1), True, [(1, "running")]),
        (taken(2, 1), True, [(1, "running"), (2, "running")]),
    ]
    assert kept == len(CLAIMS) + 2


@pytest.mark.parametrize(
    ("commit", "then", "left"),
    [(True, busy(1, 1), [(1, "running")]), (False, taken(2, 1), [(2, "running")])],
    ids=["commit", "rollback"],
)
async def test_a359_two_claims_at_once_make_one_step(
    committed: AsyncEngine, commit: bool, then: object, left: list[tuple[int, str]]
) -> None:
    """A359: аудит № 1 «в работе»; сессия 1 — `claim_step(№ 1, page, C)` без фиксации; сессия 2 —
    тот же вызов ждёт (видна в `pg_locks`); сессия 1 фиксирует — у сессии 2 «уже в работе: шаг
    № 1, попытка 1», строк 1; отдельно — сессия 1 откатывает — у сессии 2 «взят: шаг № 2,
    попытка 1» (номер 1 потрачен откатом), строк 1. У сессии 1 — «взят: шаг № 1, попытка 1».
    Слова — по таблице исходов, spec.md:207–214, виды — :188."""
    await ready(committed)
    claim = call(steps.claim_step, 1, "page", C)
    async with AsyncSession(committed, expire_on_commit=False) as one:
        took = await said(claim(one))
        second = asyncio.create_task(alone(committed, claim))
        waiting = await dbtools.row_waiters()
        await (one.commit() if commit else one.rollback())
    assert (took, waiting, await second, await fetch(ROWS)) == (taken(1, 1), 1, then, left)


async def test_a359_two_new_attempts_at_once_make_one(committed: AsyncEngine) -> None:
    """A359: аудит № 1 «в работе», у C попытка 1 «не удался (retry)»; две сессии разом —
    `next_attempt(№ 1, page, C, max_attempts=3)`: первая без фиксации, вторая ждёт (видна в
    `pg_locks`), первая фиксирует — «взят: шаг № 2, попытка 2» и «уже в работе: шаг № 2,
    попытка 2», строк 2."""
    await ready(committed)
    await put(committed, C, "retry")
    again = call(steps.next_attempt, 1, "page", C, max_attempts=3)
    async with AsyncSession(committed, expire_on_commit=False) as one:
        took = await said(again(one))
        second = asyncio.create_task(alone(committed, again))
        waiting = await dbtools.row_waiters()
        await one.commit()
    left = [(1, "failed"), (2, "running")]
    assert (took, waiting, await second, await fetch(ROWS)) == (taken(2, 2), 1, busy(2, 2), left)


async def test_a360_a_step_is_closed_once(committed: AsyncEngine) -> None:
    """A360: шаги № 1 и № 2 «в работе». `finish_step(1, {"ok": true})` — «сделан: шаг № 1,
    попытка 1»; второй раз — без записи «шаг № 1 уже «сделан» — не перезаписан» (Z), результат
    прежний. `fail_step(2, "таймаут", failure="retry")` — «не удался: шаг № 2, попытка 1 — таймаут
    (повтор поможет)»; затем `finish_step(2, {})` и `fail_step(2, "x", failure="final")` — оба без
    записи «шаг № 2 уже «не удался» — не перезаписан», причина и вид прежние. «Прежние» —
    столбцы шагов, с попыткой, другим соединением. Слова — по таблице исходов, spec.md:207–214,
    виды — :188."""
    await ready(committed)
    for target in (C, D):
        await put(committed, target, "running")
    done = await alone(committed, call(closing.finish_step, 1, {"ok": True}))
    again = await caller(committed, call(closing.finish_step, 1, {"ok": True}))
    failed = await alone(committed, call(closing.fail_step, 2, TIMEOUT, failure="retry"))
    late = await caller(
        committed,
        call(closing.finish_step, 2, {}),
        call(closing.fail_step, 2, "x", failure="final"),
    )
    kept = (1, 1, "done", "шаг № 1 уже «сделан» — не перезаписан", False)
    timeout = "не удался: шаг № 2, попытка 1 — таймаут (повтор поможет)"
    closed = (2, 1, "failed", "шаг № 2 уже «не удался» — не перезаписан", False)
    assert done == (1, 1, "done", "сделан: шаг № 1, попытка 1", True)
    assert again == ([(kept, True, [(1, "done"), (2, "running")])], 1)
    assert failed == (2, 1, "failed", timeout, True)
    assert late == ([(closed, True, [(1, "done"), (2, "failed")])] * 2, 2)
    assert await stored() == [
        (1, 1, "done", {"ok": True}, None, None),
        (2, 1, "failed", None, "таймаут", "retry"),
    ]


async def test_a360_unfit_input_is_refused_and_the_step_stays_running(
    committed: AsyncEngine,
) -> None:
    """A360: шаги № 1–3 «в работе», одна транзакция вызывающего. У шага № 3 результат `None`,
    `[1]`, `"x"`, NaN, с NUL, ключ `1`, `set()`, с суррогатом D800, ключ `1` и ключ с NUL вглубь —
    «результат шага — словарь JSON: …»; причина `""`, 1001 знак, `None`, с NUL, с одиночным
    суррогатом — «причина сбоя — текст …»; вид сбоя `"maybe"`, `None` — «вид сбоя — retry, final
    или unknown»; номер шага `True`, `"1"` у `finish_step` и `fail_step` — «номер шага — целое»:
    отказы до запроса к базе; шаг № 99 у обеих — «шага № 99 нет — перечитайте шаги аудита» после
    чтения. После каждого запись вызывающего цела (Z), следующий запрос в его транзакции проходит
    и видит шаг № 3 «в работе». Затем `fail_step(3, <1000 знаков>, failure="retry")` — «не удался:
    шаг № 3, попытка 1 — <причина> (повтор поможет)»; без `failure` — `TypeError`."""
    await ready(committed)
    for target in (C, D, E):
        await put(committed, target, "running")
    refused = [
        *(call(closing.finish_step, 3, result) for result in RESULTS),
        *(call(closing.fail_step, 3, reason, failure="retry") for reason in REASONS),
        *(call(closing.fail_step, 3, TIMEOUT, failure=failure) for failure in ("maybe", None)),
        *(call(closing.finish_step, number, {"ok": True}) for number in (True, "1")),
        *(call(closing.fail_step, number, TIMEOUT, failure="retry") for number in (True, "1")),
    ]
    absent = [
        call(closing.finish_step, 99, {"ok": True}),
        call(closing.fail_step, 99, TIMEOUT, failure="retry"),
    ]
    last = call(closing.fail_step, 3, LETTER * 1000, failure="retry")
    seen, kept = await caller(committed, *refused, *absent, last)
    async with AsyncSession(committed) as session:
        with pytest.raises(TypeError, match="failure"):
            await closing.fail_step(session, 3, TIMEOUT)
    refusals = [RESULT] * 10 + [REASON] * 5 + [FAILURE] * 2 + [STEP_NUMBER] * 4
    running = [(1, "running"), (2, "running"), (3, "running")]
    words = f"не удался: шаг № 3, попытка 1 — {LETTER * 1000} (повтор поможет)"
    failed = (3, 1, "failed", words, True)
    assert seen == [
        *((refusal, False, running) for refusal in refusals),
        (NO_STEP, True, running),
        (NO_STEP, True, running),
        (failed, True, [*running[:2], (3, "failed")]),
    ]
    assert kept == len(refused) + 3


async def test_a361_new_attempts_come_within_the_limit_counted_in_the_base(
    committed: AsyncEngine,
) -> None:
    """A361: аудит № 1 «в работе», у C попытка 1 «не удался (retry)»; `next_attempt(№ 1, page, C,
    max_attempts=3)` — «взят: шаг № 2, попытка 2»; попытка 2 — «не удался (retry)», снова —
    «взят: шаг № 3, попытка 3»; попытка 3 — «не удался (retry)», снова — в новой сессии
    (перезапуск исполнителя): без записи «попытки исчерпаны: 3 из 3 — шаг № 3: <причина>» (Z),
    строк 3."""
    await ready(committed)
    took = await put(committed, C, "retry", "retry", "retry")
    seen = await caller(committed, call(steps.next_attempt, 1, "page", C, max_attempts=3))
    over = (3, 3, "exhausted", None, "попытки исчерпаны: 3 из 3 — шаг № 3: attempt 3 failed", False)
    assert took[1:] == [taken(2, 2), taken(3, 3)]
    assert seen == ([(over, True, [(1, "failed"), (2, "failed"), (3, "failed")])], 1)


#: Конец попытки 1, цель, предел и исход `next_attempt` без записи — состояние, слова и результат.
APART: list[tuple[str, str, int, str, str, object]] = [
    ("final", C, 3, "final", "повтор не поможет: шаг № 1, попытка 1 — attempt 1 failed", None),
    (
        "unknown",
        C,
        3,
        "unknown",
        "исход неизвестен: шаг № 1, попытка 1 — attempt 1 failed; повтор — после сверки с"
        " провайдером",
        None,
    ),
    ("running", C, 3, "running", "уже в работе: шаг № 1, попытка 1", None),
    ("done", C, 3, "done", "сделан: шаг № 1, попытка 1", BYTES),
    ("retry", E, 1, "exhausted", "попытки исчерпаны: 1 из 1 — шаг № 1: attempt 1 failed", None),
]


@pytest.mark.parametrize(
    ("end", "target", "limit", "state", "words", "result"), APART, ids=[case[0] for case in APART]
)
async def test_a361_a_new_attempt_follows_how_the_last_one_ended(
    committed: AsyncEngine,
    end: str,
    target: str,
    limit: int,
    state: str,
    words: str,
    result: object,
) -> None:
    """A361, каждый отдельно: аудит № 1 «в работе»; у C попытка 1 «не удался (final)», «не удался
    (unknown)», «в работе», «сделан»; у E попытка 1 «не удался (retry)» и `max_attempts=1`.
    `next_attempt(№ 1, page, цель, max_attempts)` — без записи «повтор не поможет: шаг № 1,
    попытка 1 — <причина>», «исход неизвестен: шаг № 1, попытка 1 — <причина>; повтор — после
    сверки с провайдером», «уже в работе: шаг № 1, попытка 1», «сделан: шаг № 1, попытка 1» с
    результатом, «попытки исчерпаны: 1 из 1 — шаг № 1: <причина>»; запись вызывающего цела (Z),
    новых строк нет."""
    await ready(committed)
    await put(committed, target, end)
    seen = await caller(committed, call(steps.next_attempt, 1, "page", target, max_attempts=limit))
    status = end if end in ("running", "done") else "failed"
    assert seen == ([((1, 1, state, result, words, False), True, [(1, status)])], 1)


async def test_a361_unfit_limits_and_a_target_without_steps_are_refused(
    committed: AsyncEngine,
) -> None:
    """A361: аудит № 1 «в работе», у C попытка 1 «не удался (retry)», одна транзакция
    вызывающего. `max_attempts` — `0`, `True`, `"3"` — «предел попыток — целое от 1»; номер аудита
    `True` — «номер аудита — целое»: отказы до запроса к базе; у D шагов нет — «шага «page /d» у
    аудита № 1 ещё нет — возьмите его claim_step» после чтения. У каждого запись вызывающего цела
    (Z), новых строк нет; без `max_attempts` — `TypeError`."""
    await ready(committed)
    await put(committed, C, "retry")
    refused = [
        *(call(steps.next_attempt, 1, "page", C, max_attempts=limit) for limit in (0, True, "3")),
        call(steps.next_attempt, True, "page", C, max_attempts=3),
        call(steps.next_attempt, 1, "page", D, max_attempts=3),
    ]
    seen, kept = await caller(committed, *refused)
    async with AsyncSession(committed) as session:
        with pytest.raises(TypeError, match="max_attempts"):
            await steps.next_attempt(session, 1, "page", C)
    absent = "шага «page /d» у аудита № 1 ещё нет — возьмите его claim_step"
    failed = [(1, "failed")]
    assert seen == [
        (LIMIT, False, failed),
        (LIMIT, False, failed),
        (LIMIT, False, failed),
        (AUDIT_NUMBER, False, failed),
        (absent, True, failed),
    ]
    assert kept == 5


async def test_attempts_of_another_audit_or_kind_are_not_the_targets_last(
    committed: AsyncEngine,
) -> None:
    """Без номера, утверждение без примера (spec.md:108–110, :125, :128–129, :133; решение
    ведущей 2026-12-09): исход без записи и отказ «попыток нет» — по последней попытке цели с
    ключом «аудит, вид, цель», попытки другого аудита и другого вида не в счёт. Аудит № 1 «в
    работе», у `page` C и у `check` D — «в работе», одна транзакция вызывающего.
    `claim_step(№ 99, page, C)` — «аудита № 99 нет — перечитайте аудиты»; `next_attempt(№ 1,
    page, D, max_attempts=3)` — «шага «page /d» у аудита № 1 ещё нет — возьмите его claim_step».
    Оба — после чтения, запись вызывающего цела (Z), новых строк нет."""
    await ready(committed)
    await put(committed, C, "running")
    await put(committed, D, "running", kind="check")
    seen, kept = await caller(
        committed,
        call(steps.claim_step, 99, "page", C),
        call(steps.next_attempt, 1, "page", D, max_attempts=3),
    )
    absent = "шага «page /d» у аудита № 1 ещё нет — возьмите его claim_step"
    running = [(1, "running"), (2, "running")]
    assert seen == [
        ("аудита № 99 нет — перечитайте аудиты", True, running),
        (absent, True, running),
    ]
    assert kept == 2


async def test_a367_done_count_is_the_targets_of_a_kind_with_a_done_attempt(
    committed: AsyncEngine,
) -> None:
    """A367: аудит № 1: у `page` `/a` — «сделан»; `/b` — попытка 1 «не удался (retry)», попытка 2
    «сделан»; `/c` — «в работе»; `/d` — «не удался (final)»; у `check` `91` — «сделан»; аудит № 2
    (П со страной `PL`): у `page` `/a` — «сделан»; аудит № 3 (П с языком `en`) — шагов нет.
    `done_count(№ 1, page)`, `done_count(№ 1, check)`, `done_count(№ 3, page)` — 2, 1, 0;
    отдельно — вид `"pages"` — «вид шага — page, check, answer, file или speed» (Z), номер аудита
    `True` — «номер аудита — целое»: до запроса к базе, строки шагов те же."""
    v1 = await ready(committed, None)
    async with AsyncSession(committed) as session:
        for other in ({"country": "PL"}, {"language": "en"}):
            await create.create_audit(session, P | other, set_version_id=v1)
    for target, ends in ((C, ["done"]), ("/b", ["retry", "done"]), ("/c", ["running"])):
        await put(committed, target, *ends)
    await put(committed, D, "final")
    await put(committed, "91", "done", kind="check")
    await put(committed, C, "done", audit=2)
    before = await fetch(ROWS)
    async with AsyncSession(committed) as session:
        counts = [
            await steps.done_count(session, audit, kind)
            for audit, kind in ((1, "page"), (1, "check"), (3, "page"))
        ]
    seen, kept = await caller(
        committed, call(steps.done_count, 1, "pages"), call(steps.done_count, True, "page")
    )
    assert counts == [2, 1, 0]
    assert (seen, kept) == ([(KIND, False, before), (AUDIT_NUMBER, False, before)], 2)


async def test_a461_the_callers_rollback_takes_back_what_the_step_functions_wrote(
    committed: AsyncEngine,
) -> None:
    """A461: аудит № 1 «в работе», вызывающий — сессия теста. `claim_step(№ 1, page, C)` и откат —
    другое соединение строк шагов не видит; снова и фиксация — «взят: шаг № 2, попытка 1» (номер 1
    потрачен откатом); `finish_step(2, {"bytes": 10})` и откат, затем `fail_step(2, "таймаут",
    failure="retry")` и откат — другое соединение видит шаг № 2 «в работе» без результата и
    причины; `claim_step(№ 1, page, C)` — «уже в работе: шаг № 2, попытка 1»; `fail_step(2,
    "исполнитель пропал", failure="unknown")` с фиксацией (разбор зависших), затем
    `next_attempt(№ 1, page, C, max_attempts=3)` — без записи «исход неизвестен: шаг № 2, попытка
    1 — исполнитель пропал; повтор — после сверки с провайдером». Исходы откатанных вызовов — как
    их вернули вызовы: записанное снял откат. Слова — по таблице исходов, spec.md:207–214, виды —
    :188."""
    await ready(committed)
    claim = call(steps.claim_step, 1, "page", C)
    undone = [
        (claim, False),
        (claim, True),
        (call(closing.finish_step, 2, {"bytes": 10}), False),
        (call(closing.fail_step, 2, TIMEOUT, failure="retry"), False),
    ]
    seen: list[tuple[object, list[tuple[Any, ...]]]] = []
    async with AsyncSession(committed, expire_on_commit=False) as session:
        for step, keep in undone:
            outcome = await said(step(session))
            await (session.commit() if keep else session.rollback())
            seen.append((outcome, await stored()))
    stuck = [
        claim,
        call(closing.fail_step, 2, GONE, failure="unknown"),
        call(steps.next_attempt, 1, "page", C, max_attempts=3),
    ]
    later = [await alone(committed, step) for step in stuck]
    running = [(2, 1, "running", None, None, None)]
    done = (2, 1, "done", "сделан: шаг № 2, попытка 1", True)
    failed = (2, 1, "failed", "не удался: шаг № 2, попытка 1 — таймаут (повтор поможет)", True)
    gone = "не удался: шаг № 2, попытка 1 — исполнитель пропал (исход неизвестен)"
    unknown = (
        "исход неизвестен: шаг № 2, попытка 1 — исполнитель пропал; повтор — после сверки с"
        " провайдером"
    )
    assert seen == [(taken(1, 1), []), (taken(2, 1), running), (done, running), (failed, running)]
    assert later == [
        busy(2, 1),
        (2, 1, "failed", gone, True),
        (2, 1, "unknown", None, unknown, False),
    ]


async def test_a461_a_stuck_step_closed_with_retry_gets_attempt_two(
    committed: AsyncEngine,
) -> None:
    """A461: аудит № 1 «в работе»; то же у D с `failure="retry"`: `claim_step(№ 1, page, D)`,
    `fail_step(шаг, "исполнитель пропал", failure="retry")` с фиксацией (разбор зависших), затем
    `next_attempt(№ 1, page, D, max_attempts=3)` — «взят» с попыткой 2. «То же у D» прочитано как
    та же стадия разбора зависшего, с retry вместо unknown: ход с откатами обещан и проверен у C.
    Своя подготовка: взятие, что не вставилось (`ON CONFLICT DO NOTHING`), тоже тратит номер шага
    (проба 3 шага 0, 2026-12-09), и номер у D зависел бы от взятий C. Слова — по таблице исходов,
    spec.md:207–214, виды — :188."""
    await ready(committed)
    moves = [
        call(steps.claim_step, 1, "page", D),
        call(closing.fail_step, 1, GONE, failure="retry"),
        call(steps.next_attempt, 1, "page", D, max_attempts=3),
    ]
    later = [await alone(committed, step) for step in moves]
    gone = "не удался: шаг № 1, попытка 1 — исполнитель пропал (повтор поможет)"
    assert later == [taken(1, 1), (1, 1, "failed", gone, True), taken(2, 2)]


#: Предел вложенности результата — 9000 уровней, корень — первый (решение ведущей 2026-12-09):
#: числом, а не `closing.RESULT_DEPTH` — тест держит число, а не сам себя.
DEPTH = 9000


def deep(levels: int) -> dict[str, object]:
    """Результат вложенностью `levels` без рекурсии: `{"a": {"a": … {}}}`, корень — первый
    уровень."""
    root: dict[str, object] = {}
    inner = root
    for _ in range(levels - 1):
        child: dict[str, object] = {}
        inner["a"] = child
        inner = child
    return root


def levels_of(value: object) -> int:
    """Вложенность цепочки `deep` обходом без рекурсии — сравнение `==` упёрлось бы в предел
    рекурсии C; не та форма — 0."""
    levels = 0
    while isinstance(value, dict) and set(value) <= {"a"}:
        levels += 1
        if not value:
            return levels
        value = value["a"]
    return 0


async def test_a_deep_result_is_written_and_read_back_up_to_the_depth_limit(
    committed: AsyncEngine,
) -> None:
    """Без номера, утверждения без примера (spec.md:341, :372 — объём результата не ограничен;
    решение ведущей 2026-12-09): вложенность результата — до 9000 уровней (`RESULT_DEPTH`, корень
    — первый). Шаги № 1–3 «в работе», одна транзакция вызывающего: у шага № 3 результат в 9001 и
    в 20 000 уровней (за пределом рекурсии кодировщика), NUL в строке списка, суррогат в словаре
    внутри кортежа — «результат шага — словарь JSON: …» до запроса к базе, запись вызывающего цела
    (Z), шаги «в работе». Затем в своих сессиях с фиксацией `finish_step` шагов № 1 и № 2 с
    результатом в 1000 и в 9000 уровней — «сделан»; `claim_step` их целей и сырое чтение новым
    соединением отдают ту же вложенность. На 9000 тест сторожит смену версий: Python, SQLAlchemy
    или Postgres мельче предела — красный."""
    await ready(committed)
    for target in (C, D, E):
        await put(committed, target, "running")
    unfit = [
        deep(DEPTH + 1),
        deep(20_000),
        {"a": ["b", "c" + NUL]},
        {"a": ("b", {"c": "d" + LONE})},
    ]
    seen, kept = await caller(committed, *(call(closing.finish_step, 3, item) for item in unfit))
    running = [(1, "running"), (2, "running"), (3, "running")]
    assert seen == [(RESULT, False, running)] * len(unfit)
    assert kept == len(unfit)
    for step, levels in ((1, 1000), (2, DEPTH)):
        done = await alone(committed, call(closing.finish_step, step, deep(levels)))
        assert done == (step, 1, "done", f"сделан: шаг № {step}, попытка 1", True)
    async with AsyncSession(committed) as session:
        claims = [await steps.claim_step(session, 1, "page", target) for target in (C, D)]
    assert [(claim.state, claim.written, levels_of(claim.result)) for claim in claims] == [
        ("done", False, 1000),
        ("done", False, DEPTH),
    ]
    assert [(row[2], levels_of(row[3])) for row in await stored()] == [
        ("done", 1000),
        ("done", DEPTH),
        ("running", 0),
    ]
