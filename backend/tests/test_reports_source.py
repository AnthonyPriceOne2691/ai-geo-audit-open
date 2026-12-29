"""Данные отчёта из базы (A1011, A1014): `report_data` над итогами Ч5.1б на настоящих фиксациях.

Аудит R — первый аудит на своём наборе `NAME`: редакция шире набора, две её строки в набор не
входят. Домен — с кириллицей, режим экономный. Итоги и выводы страниц — сырыми вставками: все
статусы, области, уровни важности и виды основания; пути выводов первой проверки страниц — в
процентной форме, вставлены не по порядку. Ожидание слов и текстов основания тест строит из своих
литералов строк таблицами проверок и справочника и функцией `describe` — теми, что у экрана и
журнала.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import hashlib
import io
import signal
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from types import FrameType
from typing import Any

import params_sample
import pytest
from openpyxl import load_workbook
from reference_sample import insert_all, row
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import SHIFT as CREATE_SHIFT
from test_audits_create import SHOWN, execute, pairs, run
from test_audits_models import seed
from test_sets_create import ids_of, raw_set
from test_sets_models import NAME, connect

from ai_geo_audit.audits.closing import finish_step
from ai_geo_audit.audits.models import StepKind
from ai_geo_audit.audits.sitemap_summary import MissingPage, SitemapSummary
from ai_geo_audit.audits.steps import claim_step
from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.summary import summary
from ai_geo_audit.checks.verdict import WORDS as CHECK_WORDS
from ai_geo_audit.checks.verdict import Basis, Finding, Status, Tally
from ai_geo_audit.reference.models import UNIT_WORDS, Importance, Scope, Unit
from ai_geo_audit.reference.models import WORDS as REFERENCE_WORDS
from ai_geo_audit.reports import numbers, source
from ai_geo_audit.reports.data import Block, CheckRow, Counts, ReportData, Score, Summary
from ai_geo_audit.reports.hide import hide
from ai_geo_audit.reports.readback import Verdict, inspect
from ai_geo_audit.reports.source import SourceRefusedError, report_data
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.reports.xls import build

SPEED, CONTENT, OUTER, MARKS = "Скорость", "Контент", "Внешние данные", "Отметки"
SITE: dict[str, Any] = {"scope": "site", "share_percent": None}
#: Редакция: тринадцать проверок набора и `24`, `25` вне его — между ними, а не в конце.
EDITION = [
    row("11", block=SPEED, importance="critical", **SITE),
    row("12", block=SPEED),
    row("13", block=CONTENT, importance="low", scope="sample", share_percent=Decimal("52")),
    row("24", block=SPEED),
    row("14", block=CONTENT, scope="priority", share_percent=Decimal("61")),
    row("15", block=OUTER, importance="critical", **SITE),
    row("16", block=OUTER, importance="low", **SITE),
    row("17", block=OUTER),
    row("18", block=OUTER, **SITE),
    row("19", block=MARKS, **SITE),
    row("20", block=MARKS, **SITE),
    row("21", block=OUTER),
    row("22", block=OUTER),
    row("25", block=MARKS),
    row("23", block=OUTER),
]
OUTSIDE = ("24", "25")
CODES = [item["code"] for item in EDITION if item["code"] not in OUTSIDE]
BY_CODE = {item["code"]: item for item in EDITION}
COUNTS = ("pages_ok", "pages_attention", "pages_error", "pages_no_data")


def result(code: str, status: str, basis: str, **more: Any) -> dict[str, Any]:
    """Итог проверки `code`: без чисел, детали и счёта страниц; у «Ошибки» и «Внимания» —
    рекомендация строки."""
    advised = status in ("error", "attention")
    return {
        "code": code,
        "status": status,
        "basis": basis,
        "value": None,
        "threshold": None,
        "unit": None,
        "detail": None,
        **dict.fromkeys(COUNTS),
        "recommendation": f"рекомендация {code}" if advised else None,
    } | more


def counted(ok: int, attention: int, error: int, no_data: int) -> dict[str, int]:
    return dict(zip(COUNTS, (ok, attention, error, no_data), strict=True))


#: Итоги: все статусы и все виды основания итога; `not_collected` — у вывода страницы `12`.
RESULTS = [
    result("11", "ok", "measure", value=Decimal("0.8"), threshold=Decimal("2.5"), unit="s"),
    result("12", "error", "share", threshold=Decimal("10"), unit="s", **counted(2, 1, 5, 1)),
    result("13", "attention", "finding", detail="нет заголовка", **counted(1, 2, 0, 0)),
    result("14", "error", "key_page", detail="/", **counted(3, 0, 1, 0)),
    result("15", "no_data", "no_source"),
    result("16", "no_data", "model"),
    result("17", "no_data", "model_part"),
    result("18", "no_data", "platforms"),
    result("19", "ok", "mark"),
    result("20", "no_data", "no_mark"),
    result("21", "no_data", "empty"),
    result("22", "no_data", "setup"),
    result("23", "no_data", "failed", detail="сбой чтения"),
]
RESULT = {item["code"]: item for item in RESULTS}
#: Выводы страниц: код, путь, статус, основание, значение, порог, единица, деталь — не по порядку.
PAGES: list[tuple[Any, ...]] = [
    ("12", "/q?x=%D0%B4", "error", "measure", Decimal("2700"), Decimal("2500"), "ms", None),
    ("12", "/a%2Fb", "error", "measure", Decimal("3"), Decimal("2.5"), None, None),
    ("12", "/%FF", "error", "finding", None, None, None, "нет ответа"),
    ("12", "/%D0%BA%D0%B0", "error", "measure", Decimal("4"), Decimal("2.5"), None, None),
    ("12", "/a%20b", "error", "measure", Decimal("2.6501"), Decimal("2.65"), None, None),
    ("12", "/b", "attention", "finding", None, None, None, "мелкий шрифт"),
    ("12", "/c", "no_data", "not_collected", None, None, None, None),
    ("12", "/d", "ok", None, None, None, None, None),
    ("12", "/e", "ok", None, None, None, None, None),
    ("13", "/s2", "attention", "mark", None, None, None, "отметка специалиста"),
    ("13", "/s1", "attention", "finding", None, None, None, "нет заголовка"),
    ("13", "/s0", "ok", None, None, None, None, None),
    ("14", "/", "error", "measure", Decimal("9"), Decimal("5"), None, None),
    *(("14", f"/k{n}", "ok", None, None, None, None, None) for n in (1, 2, 3)),
]
#: Строки листа книги «Страницы» по порядку: код, путь в базе, путь в файле.
STREAM = [
    ("12", "/%D0%BA%D0%B0", "/ка"),
    ("12", "/%FF", "/%FF"),
    ("12", "/a%20b", "/a%20b"),
    ("12", "/a%2Fb", "/a%2Fb"),
    ("12", "/q?x=%D0%B4", "/q?x=д"),
    ("12", "/b", "/b"),
    ("12", "/c", "/c"),
    ("13", "/s1", "/s1"),
    ("13", "/s2", "/s2"),
    ("14", "/", "/"),
]
RESULT_INSERT = (
    "INSERT INTO check_results (audit_id, code, status, basis, value, threshold, unit, detail,"
    " pages_ok, pages_attention, pages_error, pages_no_data, recommendation)"
    " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13) RETURNING id"
)
PAGE_INSERT = (
    "INSERT INTO check_result_pages (result_id, page, status, basis, value, threshold, unit,"
    " detail) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)"
)


async def audit_r(engine: AsyncEngine, *, skip: tuple[str, ...] = ()) -> int:
    """Аудит R: редакция `EDITION`, набор `NAME` из `CODES`, аудит на нём с доменом `SHOWN`,
    итоги `RESULTS` без кодов `skip` и выводы страниц `PAGES` — с фиксацией; номер аудита."""
    await execute(CREATE_SHIFT)
    await insert_all([{"rows": EDITION, "number": 1}])
    await pairs(engine)
    await raw_set(NAME, (1, "active", 0, CODES))
    said, _, _ = await run(engine, (await ids_of(NAME))[1][0])
    assert isinstance(said, tuple)
    number = int(said[0])
    await insert_results(number, [item for item in RESULTS if item["code"] not in skip])
    return number


async def insert_results(number: int, results: list[dict[str, Any]]) -> None:
    """Итоги и выводы их страниц сырыми вставками одной транзакцией — с фиксацией."""
    conn = await connect()
    try:
        async with conn.transaction():
            ids = {}
            for item in results:
                ids[item["code"]] = await conn.fetchval(RESULT_INSERT, number, *item.values())
            pages = [(ids[code], *rest) for code, *rest in PAGES if code in ids]
            await conn.executemany(PAGE_INSERT, pages)
    finally:
        await conn.close()


async def read(engine: AsyncEngine, number: int) -> tuple[ReportData, list[Any]]:
    """`report_data` в своей сессии и его поток страниц — прочитанный в потоке исполнения."""
    async with AsyncSession(engine) as session:
        data = await report_data(session, number)
        return data, await asyncio.to_thread(list, data.pages)


def unit_of(code: str) -> Unit | None:
    unit = RESULT[code]["unit"]
    return None if unit is None else Unit(unit)


def tally_of(code: str) -> Tally | None:
    counts = [RESULT[code][name] for name in COUNTS]
    return None if counts[0] is None else Tally(*counts)


def expected_check(code: str) -> CheckRow:
    """Строка «Проверок» из литералов: строка редакции и итог."""
    item, edition, unit, tally = RESULT[code], BY_CODE[code], unit_of(code), tally_of(code)
    finding = Finding(
        Status(item["status"]), Basis(item["basis"]), item["value"], item["threshold"],
        item["detail"],
    )  # fmt: skip
    return CheckRow(
        code=code,
        block=edition["block"],
        name=edition["name"],
        importance=edition["importance"],
        scope=edition["scope"],
        status=item["status"],
        basis_text=describe(finding, unit=unit, tally=tally),
        value=item["value"],
        threshold=item["threshold"],
        unit="%" if code == "12" else None if unit is None else UNIT_WORDS[unit],
        pages=None if tally is None else Counts(*tally),
        detail=item["detail"],
        recommendation=item["recommendation"],
    )


async def test_a1014_set_checks_in_edition_order_with_the_passport(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1014: итоги — только проверок набора, в порядке редакции, `24` и `25` вне набора — нет;
    паспорт: сайт — в виде для людей, набор `NAME` версии 1, редакция 1, режим словами, язык и
    страна аудита, время сборки — в UTC сейчас, версия файла — первая."""
    number = await audit_r(committed)
    before = datetime.now(UTC)
    data, _ = await read(committed, number)
    after = datetime.now(UTC)
    passport = data.passport
    assert [check.code for check in data.checks] == CODES
    assert (passport.site, passport.audit_id, passport.check_set) == (SHOWN, number, NAME)
    assert (passport.set_version, passport.edition) == (1, 1)
    assert passport.mode == "экономный"
    assert (passport.language, passport.country, passport.file_version) == ("uk", "UA", 1)
    assert before <= passport.built_at <= after


async def test_a1014_each_check_row_carries_its_result(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1014: строка «Проверок» — блок и имя строки редакции, важность и область кодами, статус,
    текст основания, значение, порог, единица словом, счёт страниц (у итога без счёта — нет),
    деталь и рекомендация итога."""
    data, _ = await read(committed, await audit_r(committed))
    assert list(data.checks) == [expected_check(code) for code in CODES]


async def test_share_threshold_and_page_measurements_in_xlsx(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """№2392. Доля страниц измеряется в процентах, замеры сохраняют свои единицы."""
    number = await audit_r(committed)
    async with AsyncSession(committed) as session:
        data = await report_data(session, number)
        body = await asyncio.to_thread(build, data)
    with io.BytesIO(body) as stream, contextlib.closing(load_workbook(stream)) as book:
        checks = book["Проверки"]
        assert checks["A3"].value == "12"
        assert (checks["I3"].value, checks["J3"].value) == (10, "%")
        assert "доля — 10\u00a0%" in checks["G3"].value
        assert (checks["I2"].value, checks["J2"].value) == (2.5, "с")
        pages = {
            values[2]: values[4]
            for values in book["Страницы"].iter_rows(min_row=2, values_only=True)
            if values[0] == "12"
        }
        assert pages["/a%2Fb"] == "3\u00a0с; порог — 2,5\u00a0с"
        assert pages["/q?x=д"] == "2700\u00a0мс; порог — 2500\u00a0мс"


async def test_key_page_has_the_same_readable_path_on_both_sheets(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """№2397. Кириллица раскрывается одинаково, особые байты сохраняются в адресе."""
    number = await audit_r(committed)
    encoded = "/%D0%BA%D0%BE%D1%82%20%D0%B0%2F%FF?x=%D0%B4"
    expected = "/кот%20а%2F%FF?x=д"
    async with AsyncSession(committed) as session:
        result_id = await session.scalar(
            text(
                "UPDATE check_results SET detail = :path"
                " WHERE audit_id = :audit AND code = '14' RETURNING id"
            ),
            {"path": encoded, "audit": number},
        )
        assert result_id is not None
        saved = await session.scalar(
            text(
                "UPDATE check_result_pages SET page = :path"
                " WHERE result_id = :result AND page = '/' RETURNING page"
            ),
            {"path": encoded, "result": result_id},
        )
        assert saved == encoded
        data = await report_data(session, number)
        body = await asyncio.to_thread(build, data)
        original = await session.execute(
            text(
                "SELECT r.detail, p.page FROM check_results r"
                " JOIN check_result_pages p ON p.result_id = r.id"
                " WHERE r.id = :result AND p.status = 'error'"
            ),
            {"result": result_id},
        )
        assert tuple(original.one()) == (encoded, encoded)
    with io.BytesIO(body) as stream, contextlib.closing(load_workbook(stream)) as book:
        checks = book["Проверки"]
        assert checks["A5"].value == "14"
        paths = [
            values[2]
            for values in book["Страницы"].iter_rows(min_row=2, values_only=True)
            if values[0] == "14"
        ]
        assert paths == [expected]
        assert checks["G5"].value == f"ошибка на ключевой странице {expected}"
        assert checks["O5"].value == expected


async def test_a1014_the_summary_is_the_summary_of_the_results(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1014: сводка — `summary` Ч5.1б в виде данных: счёт итогов по статусам, оценка сайта и
    блоки в порядке первого места строки блока."""
    number = await audit_r(committed)
    data, _ = await read(committed, number)
    async with AsyncSession(committed) as session:
        total = await summary(session, number)
    site, blocks = total.site, total.blocks
    assert data.summary == Summary(
        score=Score(site.value, site.checked, site.total),
        counts=Counts(ok=2, attention=1, error=2, no_data=8),
        blocks=tuple(Block(name, Score(*score)) for name, score in blocks.items()),
    )
    assert ([block.name for block in data.summary.blocks], site.total) == (
        [SPEED, CONTENT, OUTER, MARKS],
        len(CODES),
    )


async def test_a1014_pages_go_by_check_status_and_path_bytes_shown_in_letters(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1014: поток — выводы не «ОК»: проверки по порядку, «Ошибка», «Внимание», «Нет данных»,
    путь — по пути из базы побайтно; в файле путь буквами: кириллица раскрыта, служебный знак,
    пробел и неверная последовательность — процентами."""
    _, pages = await read(committed, await audit_r(committed))
    statuses = [(page.code, page.status) for page in pages]
    assert [(page.code, page.path) for page in pages] == [(code, path) for code, _, path in STREAM]
    assert statuses == [("12", "error")] * 5 + [("12", "attention"), ("12", "no_data")] + [
        ("13", "attention")
    ] * 2 + [("14", "error")]


async def test_a1014_pages_are_read_lazily_in_batches(
    committed: AsyncEngine, audit_params: params_sample.Sample, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1014: пачками — при пачке в два вывода первая строка потока берёт одну пачку; весь поток —
    пачки по порядку проверок и статусов, полная пачка — с запросом следующей; итоги без счёта
    страниц поток не читает."""
    number = await audit_r(committed)
    sizes: list[int] = []
    real = source._batch

    async def batch(*args: Any) -> list[Any]:
        found = await real(*args)
        sizes.append(len(found))
        return found

    monkeypatch.setattr(source, "BATCH", 2)
    monkeypatch.setattr(source, "_batch", batch)
    async with AsyncSession(committed) as session:
        data = await report_data(session, number)
        first = await asyncio.to_thread(next, data.pages)
        taken = list(sizes)
        rest = await asyncio.to_thread(list, data.pages)
    assert (first.path, taken, len(rest)) == (STREAM[0][2], [2], len(STREAM) - 1)
    assert sizes == [2, 2, 1, 1, 1, 0, 2, 0, 0, 1, 0, 0]


@contextlib.contextmanager
def deadline(seconds: float) -> Iterator[None]:
    """Предел времени блока: по истечении — `TimeoutError` сигналом таймера в главном потоке, даже
    если блок ждёт будущий результат на замке."""

    def expire(signum: int, frame: FrameType | None) -> None:
        raise TimeoutError

    old = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


async def test_the_stream_is_refused_on_the_event_loop(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """Сверх примеров: поток, читаемый на самом цикле событий сессии, — отказ словами за пять
    секунд, а не вечное ожидание своей же пачки: зависание прервал бы таймер (`TimeoutError`)."""
    number = await audit_r(committed)
    async with AsyncSession(committed) as session:
        data = await report_data(session, number)
        with deadline(5), pytest.raises(RuntimeError) as refused:
            next(data.pages)
    assert str(refused.value) == (
        "поток страниц читается вне цикла событий сессии — через asyncio.to_thread"
    )


def test_the_deadline_breaks_a_wait_on_a_future() -> None:
    """Сверх примеров: сам предел работает — ожидание результата, который не придёт, прерывается
    `TimeoutError` за долю секунды."""
    never: concurrent.futures.Future[None] = concurrent.futures.Future()
    with deadline(0.2), pytest.raises(TimeoutError):
        never.result()


async def test_a1014_a_set_check_without_result_withholds_the_file(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1014: у одной проверки набора нет итога — отказ «проверок без итога — 1 из 13»."""
    number = await audit_r(committed, skip=("23",))
    async with AsyncSession(committed) as session:
        with pytest.raises(SourceRefusedError) as refused:
            await report_data(session, number)
    assert str(refused.value) == "проверок без итога — 1 из 13"


async def test_the_file_version_follows_the_last_xls_version_of_the_file_language(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """Сверх примеров: версия файла — следующая за последней строкой XLS на русском; строка
    другого языка с большим номером не в счёт."""
    number = await audit_r(committed)
    body = b"PK"
    ready = {"body": body, "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    reason = {"reason": "формула в файле"}
    rows: list[tuple[str, int, str, dict[str, Any]]] = [
        ("ru", 1, "withheld", reason),
        ("ru", 2, "ready", ready),
        ("en", 7, "withheld", reason),
    ]
    head = ("audit_id", "kind", "language", "version", "state", "name")
    await seed(
        *(
            (
                "report_files",
                dict(zip(head, (number, "xls", *row[:3], "f.xlsx"), strict=True)) | row[3],
            )
            for row in rows
        )
    )
    data, _ = await read(committed, number)
    assert data.passport.file_version == 3


async def test_a1011_words_and_basis_texts_come_from_the_tables_of_the_screen(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1011: слова статусов — таблица проверок, важности и области — справочника; текст основания
    итога и вывода страницы — `describe` над его статусом, видом, числами, деталью и единицей (у
    вывода без своей — единица итога). Итоги и выводы образца — все статусы, области, уровни
    важности и виды основания."""
    data, pages = await read(committed, await audit_r(committed))
    kinds = {item["basis"] for item in RESULTS} | {page[3] for page in PAGES}
    assert (kinds - {None}, {item["status"] for item in RESULTS}) == (
        {str(kind) for kind in Basis},
        {str(status) for status in Status},
    )
    assert ({c.scope for c in data.checks}, {c.importance for c in data.checks}) == (
        {str(scope) for scope in Scope},
        {str(level) for level in Importance},
    )
    assert (data.words.status, data.words.importance, data.words.scope) == (
        {str(status): CHECK_WORDS[status] for status in Status},
        {str(level): REFERENCE_WORDS[level] for level in Importance},
        {str(scope): REFERENCE_WORDS[scope] for scope in Scope},
    )
    assert [check.basis_text for check in data.checks] == [
        expected_check(code).basis_text for code in CODES
    ]
    assert [page.basis_text for page in pages] == [basis_text(*key) for key in STREAM]


async def test_a1710_entries_in_site_details_from_the_base_leave_the_file_released(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """A1710 на данных базы: записи в деталях итога `13` и выводов `/%FF` и `/s1` — «[скрыто]»
    в детали и в построенном из неё основании, шесть ячеек; собранная книга годна."""
    number = await audit_r(committed)
    stoplist = parse("нет заголовка\nнет ответа\n")
    async with AsyncSession(committed) as session:
        data = hide(await report_data(session, number), stoplist)
        body = await asyncio.to_thread(build, data)
    assert (data.hidden.cells, inspect(body, stoplist)) == (6, Verdict(ok=True))


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        ({"reading": "size"}, "Карта слишком большая"),
        ({"reading": "broken"}, "Карта повреждена"),
        ({}, "Сведения о полноте карты не сохранены"),
    ],
)
async def test_saved_sitemap_reason_in_built_book(
    committed: AsyncEngine,
    audit_params: params_sample.Sample,
    extra: dict[str, str],
    reason: str,
) -> None:
    """№2859. Книга показывает причину из сохранённого шага и читает прежние записи."""
    number = await audit_r(committed)
    async with AsyncSession(committed) as session:
        async with session.begin():
            claim = await claim_step(session, number, StepKind.PAGE, "sitemaps")
            saved = {"paths": ["/kept", "/kept", "/other"]} | extra
            assert (await finish_step(session, claim.number, saved)).written
        data = await report_data(session, number)
        assert data.sitemap == SitemapSummary(2, reason, ())
        body = await asyncio.to_thread(build, data)
    assert numbers.verify(body, data) == Verdict(ok=True)
    with io.BytesIO(body) as stream, contextlib.closing(load_workbook(stream)) as book:
        rows = list(book["Сводка"].iter_rows(max_col=2, values_only=True))
        assert [value for label, value in rows if label == "Адресов из карты сайта"] == [2]
        assert [value for label, value in rows if label == "Чтение карты"] == [reason]


async def test_sitemap_paths_are_hidden_and_checked_in_the_book(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    number = await audit_r(committed)
    stoplist = parse("sensitive-example\n")
    missing = (MissingPage("/sensitive-example", 404), MissingPage("/gone", 410))
    async with AsyncSession(committed) as session:
        original = await report_data(session, number)
        assert original.sitemap is None
        data = hide(replace(original, sitemap=SitemapSummary(3, None, missing)), stoplist)
        body = await asyncio.to_thread(build, data)
    assert data.hidden.cells == 1
    assert inspect(body, stoplist) == Verdict(ok=True)
    assert numbers.verify(body, data) == Verdict(ok=True)
    with io.BytesIO(body) as stream, contextlib.closing(load_workbook(stream)) as book:
        sheet = book["Сводка"]
        rows = list(sheet.iter_rows(max_col=2, values_only=True))
        assert rows[-5:] == [
            ("Адресов из карты сайта", 3),
            ("Чтение карты", "Карта прочитана полностью"),
            ("Ответ сайта", "Страница из карты"),
            (404, "[скрыто]"),
            (410, "/gone"),
        ]
        assert len(rows) - 4 == 28
        assert sheet["B28"].value == 3
        sheet["B28"].value = 4
        changed = io.BytesIO()
        book.save(changed)
    verdict = numbers.verify(changed.getvalue(), data)
    assert not verdict.ok
    assert verdict.reason == numbers.DATA + " — лист книги «Сводка», ячейка B28"


async def test_sitemap_shows_cyrillic_and_hides_readable_paths(
    committed: AsyncEngine, audit_params: params_sample.Sample
) -> None:
    """Пути карты сохраняют служебные байты, а стоп-лист скрывает читаемое слово."""
    number = await audit_r(committed)
    encoded = "/%D0%BA%D0%BE%D1%82%20%D0%B0%2F%FF?x=%D0%B4"
    forbidden = "/%D0%BA%D0%BE%D1%82%D0%B8%D0%BA"
    expected = "/кот%20а%2F%FF?x=д"
    missing = (MissingPage(encoded, 404), MissingPage(forbidden, 410))
    original = SitemapSummary(2, None, missing)
    readable = source._shown_sitemap(original)
    visible = (MissingPage(expected, 404), MissingPage("/котик", 410))
    assert readable == SitemapSummary(2, None, visible)
    assert original.missing == (MissingPage(encoded, 404), MissingPage(forbidden, 410))
    stoplist = parse("котик\n")
    async with AsyncSession(committed) as session:
        report = await report_data(session, number)
        data = hide(replace(report, sitemap=readable), stoplist)
        body = await asyncio.to_thread(build, data)
    assert data.hidden.cells == 1
    assert inspect(body, stoplist) == Verdict(ok=True)
    assert numbers.verify(body, data) == Verdict(ok=True)
    with io.BytesIO(body) as stream, contextlib.closing(load_workbook(stream)) as book:
        sheet = book["Сводка"]
        rows = list(sheet.iter_rows(max_col=2, values_only=True))
        assert rows[-5:] == [
            ("Адресов из карты сайта", 2),
            ("Чтение карты", "Карта прочитана полностью"),
            ("Ответ сайта", "Страница из карты"),
            (404, expected),
            (410, "[скрыто]"),
        ]
        assert sheet["B11"].value == 1


def basis_text(code: str, path: str, _: str) -> str:
    """Текст основания вывода страницы из литералов `PAGES`: единица — своя или итога."""
    _, _, status, basis, value, threshold, unit, detail = next(
        page for page in PAGES if page[:2] == (code, path)
    )
    own = None if unit is None else Unit(unit)
    finding = Finding(Status(status), Basis(basis), value, threshold, detail, own)
    return describe(finding, unit=own or unit_of(code))
