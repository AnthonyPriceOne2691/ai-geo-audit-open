"""Этап «проверки сайта» (A754–A758, A761, A762): `run_checks` на настоящих фиксациях.

Аудит A — как у записи итогов: № 1 на встроенном наборе при редакции 1 из Ф5, взятый захватом
Ч3.3а задачей `ring-…a` с первым этапом `checks`. Реестр Т — правила образца со счётом вызовов;
поставщик П по области строки: страницы `/`, `/a`, `/b`, выборка — `/` и `/a`, приоритетные —
`/a`. Пауза и возврат «в работу» — сырыми командами. Тексты исходов — литералами спеки (L36)."""

from __future__ import annotations

import contextlib
import logging
import signal
import time
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, NamedTuple

import pytest
from checks_sample import F5, check_row, registry, threshold
from rq.timeouts import JobTimeoutException
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.util import await_only
from test_audits_claim import job, parallel, take
from test_audits_create import execute, next_revision, run
from test_checks_record import JOB_A, PAUSE, RESUME, audit_a, fetch
from test_checks_rows import ready

from ai_geo_audit.checks import stage
from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.rules import PageSet, Rule
from ai_geo_audit.checks.stage import Ending, run_checks
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.reference.models import Scope, Unit

Facts = Mapping[str, object]

#: Страницы области строки у поставщика П (A761).
AREAS: dict[Scope, tuple[str, ...]] = {
    Scope.PAGES: ("/", "/a", "/b"),
    Scope.SAMPLE: ("/", "/a"),
    Scope.PRIORITY: ("/a",),
    Scope.SITE: (),
}
#: Факты страницы: годны всем правилам страниц образца — «ОК».
FINE: Facts = {"lcp": Decimal(1), "ok": True, "mb": Decimal(1)}
CODES = [item["code"] for item in F5]
STEPS = (
    "SELECT id, target FROM audit_steps WHERE kind = 'check' AND status = 'done' ORDER BY target"
)
MARKER = "маркер-сбоя-правила"
#: Строк с маркером во всех полях итогов, выводов страниц и шагов (A756).
MARKED = (
    "SELECT (SELECT count(*) FROM check_results t WHERE t::text LIKE '%маркер-сбоя-правила%')"
    " + (SELECT count(*) FROM check_result_pages t WHERE t::text LIKE '%маркер-сбоя-правила%')"
    " + (SELECT count(*) FROM audit_steps t WHERE t::text LIKE '%маркер-сбоя-правила%')"
)
#: Второй порог `92` — условное число: правка порога редакцией 2 (A762).
SECOND = Decimal("3.8")
#: Путь ключевой страницы: длиннее предела детали, в пределе пути страницы.
LONG = "/" + "a" * 1500
#: Срок подставной задачи, с: сигнал взводит само правило — он приходит посреди его счёта.
DEADLINE = 0.45
#: Предел счёта правила-подставки без ожиданий, с: сигнал срока обязан прийти раньше.
SPIN = 5.0


class Work(NamedTuple):
    """Работа этапа — как у исполнителя Ч3.3б."""

    engine: AsyncEngine
    audit: int
    job: str


@dataclass(frozen=True, slots=True)
class AreaSupplier:
    """Поставщик П: страницы — по области строки; у кода из `failing` поток страниц бросает
    исключение; `areas` и `keys` — страницы областей и приоритетные страницы."""

    facts: Facts = field(default_factory=lambda: FINE)
    failing: Mapping[str, Exception] = field(default_factory=dict)
    areas: Mapping[Scope, tuple[str, ...]] = field(default_factory=lambda: AREAS)
    keys: Collection[str] = ("/a",)

    def pages(self, row: CheckRow, pages: PageSet) -> Iterator[tuple[str, Facts | None]]:
        if row.code in self.failing:
            raise self.failing[row.code]
        for page in self.areas[row.scope]:
            yield page, self.facts

    def site(self) -> Facts | None:
        return {"robots": "ok"}

    def priority(self) -> Collection[str]:
        return self.keys


def failing_rule(rules: dict[str, Rule], code: str, error: Exception) -> dict[str, Rule]:
    """Реестр, где правило `code` бросает `error`."""

    def judge(facts: Facts, limits: Mapping[str, Decimal]) -> Finding:
        raise error

    return rules | {code: replace(rules[code], judge=judge)}


def stub_stage(monkeypatch: pytest.MonkeyPatch, code: str) -> Work:
    """Этап без базы: чтение — одна строка Ф5 `code` без шагов и отметок, запись — «записано»."""

    async def read(_: object) -> tuple[list[CheckRow], frozenset[str], dict[str, object]]:
        return [check_row(code)], frozenset(), dict.fromkeys(stage.MARKS)

    async def write(*_: object) -> bool:
        return True

    monkeypatch.setattr(stage, "_read", read)
    monkeypatch.setattr(stage, "_write", write)
    return Work(None, 1, JOB_A)  # type: ignore[arg-type]


@contextlib.contextmanager
def job_deadline() -> Iterator[None]:
    """Срок задачи как у rq: по SIGALRM — `JobTimeoutException` в главном потоке. В конце —
    прежний обработчик сигнала, таймер снят."""

    def fire(_signum: int, _frame: object) -> None:
        raise JobTimeoutException("срок")

    previous = signal.signal(signal.SIGALRM, fire)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


async def checks(
    engine: AsyncEngine, number: int, rules: dict[str, Rule], facts: AreaSupplier | None = None
) -> Ending:
    return await run_checks(Work(engine, number, JOB_A), rules=rules, facts=facts or AreaSupplier())


async def statuses() -> dict[str, str]:
    found = await fetch("SELECT code, status FROM check_results")
    return {item["code"]: item["status"] for item in found}


async def test_a754_the_stage_gives_every_check_of_the_set_a_result(
    committed: AsyncEngine,
) -> None:
    """A754: аудит A, реестр Т, поставщик П; этап `checks` — «кончен»; итогов 12 — по одному на
    строку Ф5, статус — из четырёх; шагов `check` «сделан» — 12, цель — код."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()
    assert await checks(committed, number, rules) is Ending.DONE
    found = await statuses()
    assert sorted(found) == sorted(CODES)
    assert set(found.values()) <= {status.value for status in Status}
    assert sorted(item["target"] for item in await fetch(STEPS)) == sorted(CODES)


async def test_a755_a_stopped_stage_goes_on_from_its_place(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A755: аудит A на паузе после третьей проверки — «остановлен», итогов 3; возврат «в работу»
    и этап снова той же задачей — правила первых трёх не звались, итогов 12, номера шагов первых
    трёх прежние."""
    number = await audit_a(committed)
    assert number is not None
    rules, calls = registry()
    real = stage.hold
    seen = 0

    async def paused_before_fourth(*args: Any) -> Any:
        nonlocal seen
        seen += 1
        if seen == 4:
            await execute(PAUSE, number)
        return await real(*args)

    monkeypatch.setattr(stage, "hold", paused_before_fourth)
    assert await checks(committed, number, rules) is Ending.STOPPED
    first = {item["target"]: item["id"] for item in await fetch(STEPS)}
    assert sorted(await statuses()) == sorted(CODES[:3])
    monkeypatch.setattr(stage, "hold", real)
    await execute(RESUME, number)
    before = dict(calls)
    assert await checks(committed, number, rules) is Ending.DONE
    assert sorted(await statuses()) == sorted(CODES)
    assert all(calls[code] == before.get(code, 0) for code in CODES[:3])
    after = {item["target"]: item["id"] for item in await fetch(STEPS)}
    assert {code: after[code] for code in first} == first


async def test_a756_a_failing_rule_is_no_data_and_the_stage_goes_on(
    committed: AsyncEngine, caplog: pytest.LogCaptureFixture
) -> None:
    """A756: правило `93` бросает исключение с маркером — `93` «Нет данных», `failed`; прочие 11
    — по правилам; маркера нет в итогах, выводах страниц, шагах и журнале."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()
    broken = failing_rule(rules, "93", ValueError(MARKER))
    with caplog.at_level(logging.DEBUG):
        assert await checks(committed, number, broken) is Ending.DONE
    [row] = await fetch("SELECT status, basis FROM check_results WHERE code = '93'")
    assert (row["status"], row["basis"]) == ("no_data", "failed")
    assert len(await statuses()) == len(CODES)
    [hits] = await fetch(MARKED)
    assert hits[0] == 0
    assert MARKER not in caplog.text


async def test_a757_a_database_error_leaves_no_half_written_check(committed: AsyncEngine) -> None:
    """A757: поставщик бросает ошибку базы на пятой проверке — ошибка выходит из этапа; у пятой ни
    итога, ни шага, итоги 1–4 целы; этап снова — с пятой, «кончен»."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()
    fifth = CODES[4]
    error = OperationalError("SELECT 1", {}, Exception("connection lost"))
    with pytest.raises(OperationalError):
        await checks(committed, number, rules, AreaSupplier(failing={fifth: error}))
    assert sorted(await statuses()) == sorted(CODES[:4])
    assert fifth not in [item["target"] for item in await fetch(STEPS)]
    assert await checks(committed, number, rules) is Ending.DONE
    assert sorted(await statuses()) == sorted(CODES)


async def test_a758_the_job_timeout_leaves_the_stage(committed: AsyncEngine) -> None:
    """A758: правило четвёртой проверки бросает `JobTimeoutException` — исключение выходит из
    этапа; итогов 3, у четвёртой ни итога, ни шага."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()
    fourth = CODES[3]
    with pytest.raises(JobTimeoutException):
        await checks(committed, number, failing_rule(rules, fourth, JobTimeoutException("срок")))
    assert sorted(await statuses()) == sorted(CODES[:3])
    assert fourth not in [item["target"] for item in await fetch(STEPS)]


async def test_the_job_deadline_stops_the_count_in_the_middle_of_a_rule(
    committed: AsyncEngine,
) -> None:
    """Сверх спеки (чтение риска, решение ведущей 2026-12-14): срок задачи приходит сигналом, пока
    правило четвёртой проверки считает без ожиданий, — счёт прерван, `JobTimeoutException` выходит
    из этапа; итогов 3, у четвёртой ни итога, ни шага (выводы страниц — только под итогом)."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()
    fourth = CODES[3]
    real = rules[fourth].judge

    def spin(facts: Facts, limits: Mapping[str, Decimal]) -> Finding:
        signal.setitimer(signal.ITIMER_REAL, DEADLINE)
        end = time.monotonic() + SPIN
        while time.monotonic() < end:
            continue
        return real(facts, limits)

    spinning = rules | {fourth: replace(rules[fourth], judge=spin)}
    with job_deadline(), pytest.raises(JobTimeoutException):
        await checks(committed, number, spinning)
    assert sorted(await statuses()) == sorted(CODES[:3])
    assert fourth not in [item["target"] for item in await fetch(STEPS)]


async def test_a_rule_may_await_the_loop_inside_the_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """Сверх спеки (стык с поставщиком фактов из базы, решение ведущей 2026-12-14): правило `91`
    ждёт корутину цикла через `await_only` — движок идёт под `greenlet_spawn`, ожидание проходит в
    том же потоке. Чтение и запись этапа подменены: базы тест не трогает."""
    freed: list[bool] = []
    rules, _ = registry()
    real = rules["91"].judge

    async def release() -> None:
        freed.append(True)

    def judge(facts: Facts, limits: Mapping[str, Decimal]) -> Finding:
        await_only(release())
        return real(facts, limits)

    work = stub_stage(monkeypatch, "91")
    waiting = rules | {"91": replace(rules["91"], judge=judge)}
    ending = await run_checks(work, rules=waiting, facts=AreaSupplier())
    assert (ending, freed) == (Ending.DONE, [True])


async def test_a761_every_page_of_the_row_area_gets_a_row(committed: AsyncEngine) -> None:
    """A761: страницы `/`, `/a`, `/b`; выборка — `/`, `/a`; приоритетные — `/a`: у `92`, `98` и `96`
    («правила + модель» с правилом в реестре — A1470) — по три строки страниц, у `92.1` — две, у
    `93` и `94` — по одной, у прочих — ни одной; статус — у каждой строки, вид — только у не
    «ОК»."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()
    mixed = AreaSupplier(facts={"lcp": Decimal(1), "ok": False, "mb": Decimal(1)})
    assert await checks(committed, number, rules, mixed) is Ending.DONE
    found = await fetch(
        "SELECT r.code, count(p.page) AS pages, count(p.status) AS statuses,"
        " count(*) FILTER (WHERE p.status = 'ok' AND p.basis IS NOT NULL) AS ok_basis,"
        " count(*) FILTER (WHERE p.status <> 'ok' AND p.basis IS NULL) AS bare"
        " FROM check_results r LEFT JOIN check_result_pages p ON p.result_id = r.id"
        " GROUP BY r.code"
    )
    pages = {item["code"]: item["pages"] for item in found}
    expected = {"92": 3, "96": 3, "98": 3, "92.1": 2, "93": 1, "94": 1}
    assert {code: pages[code] for code in expected} == expected
    assert all(pages[code] == 0 for code in CODES if code not in expected)
    assert all(item["pages"] == item["statuses"] for item in found)
    assert sum(item["ok_basis"] + item["bare"] for item in found) == 0


async def test_a_long_key_page_path_is_cut_to_the_detail_limit(committed: AsyncEngine) -> None:
    """Сверх примеров: у `92` ключевая страница с «Ошибкой» и путём в 1501 знак — итог записан,
    деталь — до предела детали с «…», как у детали правила; путь в выводе страницы — целиком."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()
    slow = AreaSupplier(
        facts=FINE | {"lcp": Decimal(97)},
        areas=AREAS | {Scope.PAGES: ("/", LONG)},
        keys=(LONG,),
    )
    assert await checks(committed, number, rules, slow) is Ending.DONE
    found = await fetch(
        "SELECT r.basis, r.detail, p.page FROM check_results r"
        " JOIN check_result_pages p ON p.result_id = r.id WHERE r.code = '92' ORDER BY p.page"
    )
    assert [(item["basis"], item["detail"]) for item in found] == [
        ("key_page", LONG[:999] + "…")
    ] * 2
    assert [item["page"] for item in found] == ["/", LONG]


async def test_a_page_finding_keeps_its_own_unit(committed: AsyncEngine) -> None:
    """Сверх примеров: правило `98` ставит выводу страницы свою единицу — она в строках выводов
    страниц; у итога — единица порога строки."""
    number = await audit_a(committed)
    assert number is not None
    rules, _ = registry()

    def judge(facts: Facts, limits: Mapping[str, Decimal]) -> Finding:
        return Finding(Status.ERROR, Basis.MEASURE, Decimal(2), Decimal(1), unit=Unit.MILLISECONDS)

    timed = rules | {"98": replace(rules["98"], judge=judge)}
    assert await checks(committed, number, timed) is Ending.DONE
    found = await fetch(
        "SELECT r.unit AS total, p.unit AS page FROM check_results r"
        " JOIN check_result_pages p ON p.result_id = r.id WHERE r.code = '98'"
    )
    assert [(item["total"], item["page"]) for item in found] == [("mb", "ms")] * 3


async def test_a762_each_audit_keeps_the_threshold_of_its_revision(
    committed: AsyncEngine,
) -> None:
    """A762: аудиты № 1 и № 2 A741 — № 1 при редакции 1, № 2 при редакции 2 с правкой порога
    `92`; этап у обоих — у выводов страниц `92` пороги своих редакций. Сайт у них
    один: второй берут, когда первый кончен (Ч3.4)."""
    built_in = await ready(committed)
    await run(committed, built_in)
    second = [{"name": "max_seconds", "value": SECOND, "unit": "s"}]
    await next_revision(
        [item | ({"params": second} if item["code"] == "92" else {}) for item in F5], 2
    )
    await run(committed, built_in, country="PL")
    await parallel(committed, 2)
    rules, _ = registry()
    slow = AreaSupplier(facts={"lcp": Decimal(100), "ok": True, "mb": Decimal(1)})
    for job_id in (JOB_A, job(0xC)):
        number = (await take(committed, job_id, "checks")).number
        assert number is not None
        ending = await run_checks(Work(committed, number, job_id), rules=rules, facts=slow)
        assert ending is Ending.DONE
        await execute("UPDATE audits SET status = 'done' WHERE id = $1", number)
    found = await fetch(
        "SELECT r.audit_id, min(p.threshold) AS low, max(p.threshold) AS high"
        " FROM check_results r JOIN check_result_pages p ON p.result_id = r.id"
        " WHERE r.code = '92' GROUP BY r.audit_id ORDER BY r.audit_id"
    )
    assert [(item["low"], item["high"]) for item in found] == [
        (threshold("92", "max_seconds"),) * 2,
        (SECOND, SECOND),
    ]
