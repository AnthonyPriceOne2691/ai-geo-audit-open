"""№2480. Действия оператора с наборами и порогами на синтетической базе.

Редакция Ф5, разные номера и id версий, настоящие фиксации. Факты поступают от
поставщика образца. Книги проходят сборку, сверку чисел и чтение из базы.
"""

from __future__ import annotations

import hashlib
import io
from contextlib import closing
from decimal import Decimal
from pathlib import Path

import pytest
from checks_sample import StubSupplier, registry
from filetools import use_stoplist
from openpyxl import load_workbook
from pydantic import ValidationError
from reference_sample import SECONDS, insert_all, row
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import job, parallel, take
from test_audits_create import REVISIONS, codes_of_audits, count, created, run, second
from test_checks_rows import ready, rows_of
from test_checks_stage import Work
from test_sets_create import fetch

from ai_geo_audit.api.reference import EditBody, check_out, parsed
from ai_geo_audit.checks.stage import Ending, run_checks
from ai_geo_audit.reference.edit import change_thresholds
from ai_geo_audit.reference.file import FileRefusedError
from ai_geo_audit.reference.models import Unit
from ai_geo_audit.reference.view import active_view
from ai_geo_audit.reports import setting
from ai_geo_audit.reports.assemble import Halt, assemble, order
from ai_geo_audit.reports.models import Outcome, ReportFile
from ai_geo_audit.sets.copies import copy_set
from ai_geo_audit.sets.drafts import create_set, save_draft
from ai_geo_audit.sets.listing import card
from ai_geo_audit.sets.publication import archive_set, publish
from ai_geo_audit.sets.service import SetRefusedError, StaleSetError

pytestmark = pytest.mark.usefixtures("audit_params")
NAME = "Синтетический набор"
FIELD = "param:max_seconds"
FACT = Decimal("3.5")
RESULTS = "SELECT code, status FROM check_results WHERE audit_id = $1 ORDER BY code"
PAGES = (
    "SELECT r.audit_id, p.page, p.status, p.value, p.threshold, r.unit"
    " FROM check_results r JOIN check_result_pages p ON p.result_id = r.id"
    " WHERE r.code = '92' ORDER BY r.audit_id, p.page"
)


@pytest.fixture
def report_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Локальная настройка сборки с выдуманной записью стоп-листа."""
    path = tmp_path / "operator-list.txt"
    entry = "синтетическая запись стоп-листа"
    path.write_text(f"{entry}\n", encoding="utf-8")
    use_stoplist(monkeypatch, path)
    assert setting.stoplist().found(entry)


async def first_version(engine: AsyncEngine) -> tuple[int, int]:
    await ready(engine)
    async with AsyncSession(engine) as session:
        draft = await create_set(
            session,
            name=NAME,
            description="Два правила",
            codes=["91", "92"],
        )
        owner, version = draft.set_id, draft.version_id
        assert owner is not None and version is not None
        live = await publish(session, owner, expected=(version, 0))
        assert (live.written, live.version_id, live.number) == (True, version, 1)
    return owner, version


async def remove_speed(engine: AsyncEngine, owner: int, version: int) -> int:
    async with AsyncSession(engine) as session:
        draft = await save_draft(
            session,
            owner,
            expected=(version, 0),
            codes=["91"],
            platform_models="lite",
        )
        new = draft.version_id
        assert new is not None and new != version
        assert (draft.number, draft.saves, draft.written) == (2, 0, True)
        live = await publish(session, owner, expected=(new, 0))
        assert (live.number, live.version_id, live.written) == (2, new, True)
    return new


async def start(engine: AsyncEngine, version: int, number: int) -> Work:
    country = {1: "UA", 2: "PL"}[number]
    assert await run(engine, version, country=country) == (created(number), False, 0)
    task = job(number)
    claimed = await take(engine, task, "checks")
    assert claimed.number == number, claimed.words
    return Work(engine, number, task)


async def check_site(work: Work, expected: list[tuple[str, str]]) -> None:
    rules, calls = registry()
    facts = StubSupplier([("/p", {"lcp": FACT})], site_facts={"robots": "ok"})
    assert await run_checks(work, rules=rules, facts=facts) is Ending.DONE
    assert dict(calls) == {code: 1 for code, _ in expected}
    assert await fetch(RESULTS, work.audit) == expected


async def save_book(engine: AsyncEngine, number: int, version: int = 1) -> bytes:
    """Сборка Ч5.6в с пересчётом и проверкой содержимого, без отправки уведомлений."""
    request = await order(engine, number)
    assert request.version == version
    file = await assemble(engine, request, Halt(lambda: False))
    assert file.body is not None, file.detail
    assert file.reason is None
    async with AsyncSession(engine) as session:
        session.add(file.row(number))
        await session.commit()
    assert await stored_book(engine, number, version) == file.body
    return file.body


async def stored_book(engine: AsyncEngine, number: int, version: int = 1) -> bytes:
    query = select(ReportFile).where(
        ReportFile.audit_id == number,
        ReportFile.version == version,
        ReportFile.kind == "xls",
        ReportFile.language == "ru",
    )
    async with AsyncSession(engine) as session:
        file = (await session.execute(query)).scalar_one()
        assert file.state is Outcome.READY
        assert file.body is not None
        assert file.size == len(file.body)
        assert file.sha256 == hashlib.sha256(file.body).hexdigest()
        return file.body


def assert_book(
    body: bytes,
    audit: int,
    version: int,
    edition: int,
    checks: list[tuple[str, str]],
    threshold: float | None,
    file_version: int = 1,
) -> None:
    """Паспорт, полный состав и замеры страниц с замечаниями по Ч5.6а и A1014."""
    with io.BytesIO(body) as stream, closing(load_workbook(stream)) as book:
        assert book.sheetnames == ["Сводка", "Проверки", "Страницы"]
        summary = book["Сводка"]
        assert [summary[f"B{i}"].value for i in (2, 3, 4, 5, 10, 15)] == [
            audit,
            NAME,
            version,
            edition,
            file_version,
            len(checks),
        ]
        lines = book["Проверки"].iter_rows(min_row=2, values_only=True)
        assert [(line[0], line[5]) for line in lines] == checks
        pages = list(book["Страницы"].iter_rows(min_row=2, values_only=True))
        if threshold is None:
            assert pages == []
        else:
            [page] = pages
            assert page[:4] == ("92", "проверка 92", "/p", "Ошибка")
            assert page[5:7] == (3.5, threshold)
            assert "3,5\u00a0с" in page[4]


def body_of(value: str, expected: int = 1, field: str = FIELD) -> EditBody:
    change = {"code": "92", "field": field, "value": value}
    return EditBody.model_validate({"expected": expected, "changes": [change]})


async def edit(engine: AsyncEngine, body: EditBody, *, apply: bool = True) -> int:
    [change] = body.changes
    value = parsed(change.field, change.value)
    assert type(value) is Decimal
    async with AsyncSession(engine) as session:
        result = await change_thresholds(
            session,
            expected=body.expected,
            changes=[(change.code, change.field, value)],
            apply=apply,
        )
    assert result.lines[-1] == f"редакция {body.expected} → {body.expected + 1}"
    return result.number


async def assert_seconds(engine: AsyncEngine, edition: int, value: Decimal) -> None:
    async with AsyncSession(engine) as session:
        view = await active_view(session)
    assert view.revision is not None and view.revision.number == edition
    [speed] = [item for item in view.rows if item.code == "92"]
    [param] = speed.params
    assert param == ("max_seconds", value, "s", Decimal("0.1"), Decimal(60))
    [shown] = check_out(speed)["params"]
    assert (shown.value, shown.unit, shown.min, shown.max) == (str(value), "s", "0.1", "60")
    assert len(await fetch(REVISIONS)) == edition


async def test_two_editors_one_draft(committed: AsyncEngine) -> None:
    """Ч2.2б A324, A328. Второй редактор получает конфликт, первая правка остаётся."""
    await ready(committed)
    async with AsyncSession(committed) as left, AsyncSession(committed) as right:
        draft = await create_set(left, name=NAME, codes=["91"])
        owner = draft.set_id
        assert owner is not None
        [a] = (await card(left, owner)).versions
        [b] = (await card(right, owner)).versions
        assert a == b
        assert (a.status, a.saves, a.codes) == ("draft", 0, ["91"])
        saved = await save_draft(left, owner, expected=(a.version_id, a.saves), codes=["92"])
        assert (saved.written, saved.saves) == (True, 1)
        with pytest.raises(StaleSetError) as refused:
            await save_draft(right, owner, expected=(b.version_id, b.saves), codes=["93"])
        reason = "черновик изменён после того, как вы его видели — перечитайте набор"
        assert str(refused.value) == reason
        assert not right.in_transaction()
        [actual] = (await card(right, owner)).versions
        assert actual == a._replace(saves=1, codes=["92"])


async def test_empty_publication_keeps_active_version(committed: AsyncEngine) -> None:
    """Ч2.2б A325, A331. Пустой состав отклоняется до архивации активной версии."""
    owner, version = await first_version(committed)
    reason = "в наборе нет ни одного кода — отметьте хотя бы одну проверку или метрику"
    async with AsyncSession(committed) as session:
        with pytest.raises(SetRefusedError) as empty:
            await save_draft(session, owner, expected=(version, 0), codes=[])
        assert str(empty.value) == reason
        # Штатное сохранение уже отклоняет пустой состав. Проверяем и саму публикацию.
        draft = await second(owner, [])
        before = await card(session, owner)
        active, pending = before.versions
        assert (active.version_id, active.status, active.codes) == (version, "active", ["91", "92"])
        assert (pending.version_id, pending.status, pending.codes) == (draft, "draft", [])
        with pytest.raises(SetRefusedError) as refused:
            await publish(session, owner, expected=(draft, 0))
        assert str(refused.value) == reason
        assert await card(session, owner) == before


async def test_copy_of_published_v2_is_independent(committed: AsyncEngine) -> None:
    """A333. Копия v2 получает свой черновик 1, описание, модели и состав источника."""
    owner, v1 = await first_version(committed)
    v2 = await remove_speed(committed, owner, v1)
    async with AsyncSession(committed) as session:
        source = await card(session, owner)
        [live] = source.versions
        assert (live.version_id, live.number, live.status) == (v2, 2, "active")
        copied = await copy_set(session, v2, name="Копия второй версии")
        other = copied.set_id
        assert other is not None and other != owner
        clone = await card(session, other)
        assert clone.description == source.description == "Два правила"
        [draft] = clone.versions
        assert draft.version_id == copied.version_id
        assert draft.version_id not in (v1, v2)
        assert (draft.number, draft.saves, draft.status) == (1, 0, "draft")
        assert (draft.codes, draft.platform_models) == (["91"], "lite")
        await save_draft(session, other, expected=(draft.version_id, 0), codes=["92"])
        [changed] = (await card(session, other)).versions
        assert changed == draft._replace(codes=["92"], saves=1)
        assert await card(session, owner) == source


@pytest.mark.usefixtures("report_list")
async def test_archive_preserves_running_audit(committed: AsyncEngine) -> None:
    """A348, A349, A742. Архив сохраняет состав взятого аудита и закрывает новый старт."""
    owner, version = await first_version(committed)
    await parallel(committed, 2)
    work = await start(committed, version, 1)
    [(revision,)] = await fetch(REVISIONS)
    async with AsyncSession(committed) as session:
        result = await archive_set(session, owner, expected_active=1)
        assert (result.written, result.version_id) == (True, version)
        [archived] = (await card(session, owner)).versions
        assert archived.status == "archived" and archived.archived_at is not None
    assert await run(committed, version, country="PL") == (inactive(), False, 0)
    assert await codes_of_audits(committed) == [(version, revision, ["91", "92"])]
    await check_site(work, [("91", "ok"), ("92", "error")])
    book = await save_book(committed, 1)
    assert_book(book, 1, 1, 1, [("91", "ОК"), ("92", "Ошибка")], 2.65)


@pytest.mark.usefixtures("report_list")
async def test_removed_check_only_disappears_from_new_book(committed: AsyncEngine) -> None:
    """A348, A742, A1014. Код 92 остаётся в первой книге и отсутствует в обоих листах второй."""
    owner, v1 = await first_version(committed)
    await parallel(committed, 2)
    old = await start(committed, v1, 1)
    await check_site(old, [("91", "ok"), ("92", "error")])
    original = await save_book(committed, 1)
    v2 = await remove_speed(committed, owner, v1)
    new = await start(committed, v2, 2)
    await check_site(new, [("91", "ok")])
    await save_book(committed, 2)
    [(revision,)] = await fetch(REVISIONS)
    assert await codes_of_audits(committed) == [
        (v1, revision, ["91", "92"]),
        (v2, revision, ["91"]),
    ]
    first = await stored_book(committed, 1)
    assert first == original
    assert_book(first, 1, 1, 1, [("91", "ОК"), ("92", "Ошибка")], 2.65)
    assert_book(await stored_book(committed, 2), 2, 2, 1, [("91", "ОК")], None)


@pytest.mark.usefixtures("report_list")
async def test_threshold_change_during_audit(committed: AsyncEngine) -> None:
    """A741, A762. При 3,5 с первый аудит сохраняет порог 3 и ошибку, новый с 3,8 даёт ОК."""
    _, version = await first_version(committed)
    await parallel(committed, 2)
    assert await edit(committed, body_of("3")) == 2
    old = await start(committed, version, 1)
    await assert_seconds(committed, 2, Decimal(3))
    assert await edit(committed, body_of("3.8", 2)) == 3
    await assert_seconds(committed, 3, Decimal("3.8"))
    new = await start(committed, version, 2)
    [_, (r2,), (r3,)] = await fetch(REVISIONS)
    assert await codes_of_audits(committed) == [
        (version, r2, ["91", "92"]),
        (version, r3, ["91", "92"]),
    ]
    for work, limit in ((old, Decimal(3)), (new, Decimal("3.8"))):
        [speed] = [item for item in await rows_of(committed, work.audit) if item.code == "92"]
        assert speed.thresholds["max_seconds"] == (limit, Unit.SECONDS)
    await check_site(old, [("91", "ok"), ("92", "error")])
    await check_site(new, [("91", "ok"), ("92", "ok")])
    assert await fetch(PAGES) == [
        (1, "/p", "error", FACT, Decimal(3), "s"),
        (2, "/p", "ok", None, None, "s"),
    ]
    first = await save_book(committed, 1)
    latest = await save_book(committed, 2)
    assert_book(first, 1, 1, 2, [("91", "ОК"), ("92", "Ошибка")], 3)
    assert_book(latest, 2, 1, 3, [("91", "ОК"), ("92", "ОК")], None)


async def test_zero_depends_on_unit(committed: AsyncEngine) -> None:
    """A315–A319, A1654. Ноль ниже минимума секунд, но разрешён для единицы NUMBER."""
    params = [
        {"name": "max_seconds", "value": Decimal(3), "unit": "s"},
        {"name": "ratio", "value": Decimal(1), "unit": Unit.NUMBER.value},
    ]
    await insert_all([{"number": 1, "rows": [row("92", params=params)]}])
    with pytest.raises(FileRefusedError) as refused:
        await edit(committed, body_of("0"))
    assert refused.value.reasons == ["92 · max_seconds: 0 вне пределов 0.1–60 с"]
    assert len(await fetch(REVISIONS)) == 1
    assert await edit(committed, body_of("0", field="param:ratio")) == 2
    async with AsyncSession(committed) as session:
        view = await active_view(session)
    assert view.revision is not None and view.revision.number == 2
    [item] = view.rows
    by_name = {p.name: p for p in item.params}
    assert by_name["max_seconds"].value == Decimal(3)
    assert by_name["ratio"] == ("ratio", Decimal(0), Unit.NUMBER.value, Decimal(0), Decimal(10))


def assert_bad_format(value: str) -> None:
    with pytest.raises(ValidationError) as invalid:
        body_of(value)
    [error] = invalid.value.errors()
    assert error["loc"] == ("changes", 0, "value")
    assert error["type"] == "value_format"


async def test_empty_threshold_is_not_zero(committed: AsyncEngine) -> None:
    """A1654, Ч2.3. Пустое поле негодно, API отклоняет его до записи редакции."""
    await ready(committed)
    assert_bad_format("")
    await assert_seconds(committed, 1, SECONDS)


async def test_comma_and_decimal_api_body(committed: AsyncEngine) -> None:
    """A1654–A1655, Ч2.3. Экран передаёт 3,8 как 3.8. Сырая запятая в API недопустима."""
    await ready(committed)
    assert_bad_format("3,8")
    await assert_seconds(committed, 1, SECONDS)
    # Тело после normalized из frontend/src/reference/edit.ts по договору экрана.
    normalized = body_of("3.8")
    assert await edit(committed, normalized, apply=False) == 2
    await assert_seconds(committed, 1, SECONDS)
    assert await edit(committed, normalized) == 2
    await assert_seconds(committed, 2, Decimal("3.8"))


async def test_above_seconds_ceiling(committed: AsyncEngine) -> None:
    """A315–A319, A1654. 60,000001 с даёт отказ без записи, ровно 60 с допустимо."""
    await ready(committed)
    with pytest.raises(FileRefusedError) as refused:
        await edit(committed, body_of("60.000001"))
    assert refused.value.reasons == ["92 · max_seconds: 60.000001 вне пределов 0.1–60 с"]
    await assert_seconds(committed, 1, SECONDS)
    assert await edit(committed, body_of("60")) == 2
    await assert_seconds(committed, 2, Decimal(60))


@pytest.mark.usefixtures("report_list")
async def test_reference_edit_after_book(committed: AsyncEngine) -> None:
    """A348, A741, A1014. Файл неизменен, пересборка сохраняет редакцию и замер аудита."""
    _, version = await first_version(committed)
    await parallel(committed, 2)
    work = await start(committed, version, 1)
    await check_site(work, [("91", "ok"), ("92", "error")])
    original = await save_book(committed, 1)
    assert await edit(committed, body_of("3.8")) == 2
    await assert_seconds(committed, 2, Decimal("3.8"))
    [(r1,), (r2,)] = await fetch(REVISIONS)
    assert r1 != r2
    assert await codes_of_audits(committed) == [(version, r1, ["91", "92"])]
    assert await fetch(PAGES) == [(1, "/p", "error", FACT, SECONDS, "s")]
    rebuilt = await save_book(committed, 1, version=2)
    kept = await stored_book(committed, 1)
    assert kept == original
    expected = [("91", "ОК"), ("92", "Ошибка")]
    assert_book(kept, 1, 1, 1, expected, 2.65)
    assert_book(rebuilt, 1, 1, 1, expected, 2.65, file_version=2)


def inactive() -> str:
    return f"набор «{NAME}», версия 1 уже не активна — перечитайте наборы и выберите набор снова"


async def test_old_version_refused_for_new_audit(committed: AsyncEngine) -> None:
    """A349. Устаревший выбор отклонён без аудита, явный выбор активной v2 создаёт аудит."""
    owner, v1 = await first_version(committed)
    v2 = await remove_speed(committed, owner, v1)
    assert await run(committed, v1) == (inactive(), False, 0)
    assert await count() == 0
    assert await run(committed, v2) == (created(1), False, 0)
    [(revision,)] = await fetch(REVISIONS)
    assert await codes_of_audits(committed) == [(v2, revision, ["91"])]
