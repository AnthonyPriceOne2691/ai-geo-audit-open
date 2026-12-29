"""Чтение карточки аудита (Ч3.9б; Р7): `read_card` одной транзакцией REPEATABLE READ READ ONLY,
как список: строка аудита с набором, версией, местом, временем окончания, фактом и `repeat`,
затем цели и сделанные — два запроса, у идущего и ждущего — ещё N и снимок очереди (Ч3.7); номера
нет — `None` после первого. Причина — словами (`reasons`). Аудиты — сырые вставки без журнала смен
статуса; где нужны время окончания и факт, строки журнала — прямые вставки со своим временем."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import DateTime, event, literal
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_listing import read, row, step, t
from test_audits_models import BASE, insert_committed
from test_audits_timeline import path
from test_sets_models import NAME

from ai_geo_audit.audits import stage_names, timeline
from ai_geo_audit.audits.card import read_card
from ai_geo_audit.audits.closing import finish_step
from ai_geo_audit.audits.models import StepKind
from ai_geo_audit.audits.ordering import View
from ai_geo_audit.audits.sitemap_summary import SitemapSummary
from ai_geo_audit.audits.steps import claim_step
from ai_geo_audit.crawl.sitemap_parse import TOO_MANY
from ai_geo_audit.crawl.sitemap_record import FileRecord, Outcome, SitemapRecord, Source
from ai_geo_audit.crawl.sitemap_status import reading_status


async def test_read_card_takes_one_snapshot_and_says_the_reason(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Р7: № 1 «остановлен сбоем» на этапе `crawl` — набор `NAME` № 10, версия 1,
    время взятия, причина словами, `repeat` при активной версии; № 2 «в очереди» — место 1, без
    причины; № 3 нет — `None`. Запросы — два на карточку, у ждущего ещё три: N, время чтения и
    очередь (Ч3.7), один без карточки; все — REPEATABLE READ READ ONLY, после чтения сессия без
    транзакции."""
    monkeypatch.setitem(stage_names.TITLES, "crawl", "Обход сайта")
    failed = row(1, "failed", t(9), stage="crawl", started_at=t(10), reason="этап crawl: сбой E")
    await insert_committed(*BASE, failed, row(2, "queued", t(9)), journal=False)
    seen: list[tuple[object, object]] = []

    def listener(conn: Any, *_: Any) -> None:
        options = conn.get_execution_options()
        seen.append((options.get("isolation_level"), options.get("postgresql_readonly")))

    event.listen(committed.sync_engine, "before_cursor_execute", listener)
    try:
        async with AsyncSession(committed) as session:
            counts, cards = [], []
            for number in (1, 2, 3):
                before = len(seen)
                cards.append(await read_card(session, number))
                counts.append(len(seen) - before)
            still = session.in_transaction()
    finally:
        event.remove(committed.sync_engine, "before_cursor_execute", listener)
    one, two, three = cards
    assert one is not None and two is not None
    assert (one.set_id, one.set_name, one.version, one.started_at, one.item.repeat) == (
        10,
        NAME,
        1,
        t(10),
        True,
    )
    assert one.reason == "Этап «Обход сайта»: сбой — подробности в журнале сервиса"
    assert (two.item.place, two.reason, three) == (1, None, None)
    assert (counts, set(seen), still) == ([2, 5, 1], {("REPEATABLE READ", True)}, False)


async def test_the_card_says_the_same_numbers_as_the_list(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Р7: процент карточка считает своим запросом, окончание и факт берёт своим соединением — числа
    те же, что в списке. № 1 «готов»: две цели, обе сделаны, в работе полчаса; № 2 «в работе» с
    12:00, чтение в 12:10: сделана одна цель из четырёх, со второй попытки; № 3 «отменён»: сделаны
    две цели из трёх, в работе четверть часа. Цели у аудитов разные: чужие шаги сдвинули бы счёт."""
    monkeypatch.setattr(timeline, "READ_AT", literal(t(12, 10), DateTime(timezone=True)))
    audits = [(1, "done"), (2, "running"), (3, "cancelled")]
    done = [(1, "/a", 1), (1, "/b", 1), (2, "/c", 2), (3, "/g", 1), (3, "/h", 1)]
    rest = [(2, "/c", "failed"), (2, "/d", "failed"), (2, "/e", "running"), (2, "/f", "running")]
    await insert_committed(
        *BASE,
        *(row(n, status, t(9)) for n, status in audits),
        *(step(n, "page", target, attempt, "done") for n, target, attempt in done),
        *(step(n, "page", target, 1, status) for n, target, status in rest),
        step(3, "page", "/i", 1, "failed"),
        journal=False,
    )
    await insert_committed(
        *path(1, ("queued", t(10)), ("running", t(10, 5)), ("done", t(10, 35))),
        *path(2, ("queued", t(11, 50)), ("running", t(12))),
        *path(3, ("queued", t(9)), ("running", t(9, 10)), ("cancelled", t(9, 25))),
    )
    async with AsyncSession(committed) as session:
        cards = [await read_card(session, number) for number, _ in audits]
    items = {card.item.id: card.item for card in cards if card is not None}
    assert {n: (i.progress, i.fact, i.finished_at) for n, i in items.items()} == {
        1: (100, 1800, t(10, 35)),
        2: (25, 600, None),
        3: (66, 900, t(9, 25)),
    }
    listed = (await read(committed)).items + (await read(committed, View.FINISHED)).items
    assert items == {item.id: item for item in listed}


@pytest.mark.parametrize(
    ("end", "code", "reason"),
    [
        ("файлов больше 3", "files", "Достигнут предел числа файлов карты"),
        ("адресов больше 5", "urls", "Достигнут предел числа адресов карты"),
        ("дольше 1 с", "time", "Вышло время чтения карты"),
        ("превышен размер", "size", "Карта слишком большая"),
    ],
)
async def test_card_keeps_sitemap_limit_and_legacy_paths(
    committed: AsyncEngine, end: str, code: str, reason: str
) -> None:
    await insert_committed(*BASE, row(1, "done", t(9)), row(2, "done", t(9)))
    record = SitemapRecord(end=f"не дочитан: {end}")
    assert reading_status(record) == code
    async with AsyncSession(committed) as session:
        async with session.begin():
            for number, extra in ((1, {"reading": code}), (2, {})):
                claim = await claim_step(session, number, StepKind.PAGE, "sitemaps")
                result = {"paths": ["/first", "/first", "/other"]} | extra
                assert (await finish_step(session, claim.number, result)).written
        current = await read_card(session, 1)
        legacy = await read_card(session, 2)
    assert current is not None and current.sitemap == SitemapSummary(2, reason, ())
    assert legacy is not None
    assert legacy.sitemap == SitemapSummary(2, "Сведения о полноте карты не сохранены", ())


@pytest.mark.parametrize(
    ("signs", "code", "reason"),
    [
        ((), "size", "Карта слишком большая"),
        (("сжатый файл (gzip) оборван",), "broken", "Карта повреждена"),
    ],
)
async def test_card_distinguishes_sitemap_size_and_damage(
    committed: AsyncEngine, signs: tuple[str, ...], code: str, reason: str
) -> None:
    """№2859. Два неполных файла дают разные объяснения в карточке."""
    await insert_committed(*BASE, row(1, "done", t(9)))
    file = FileRecord(
        "https://site.example/map.gz", Source.ROBOTS, Outcome.READ, signs=signs, truncated=True
    )
    reading = reading_status(SitemapRecord(files=(file,)))
    assert reading == code
    async with AsyncSession(committed) as session:
        async with session.begin():
            claim = await claim_step(session, 1, StepKind.PAGE, "sitemaps")
            result = {"paths": ["/kept"], "reading": reading}
            assert (await finish_step(session, claim.number, result)).written
        card = await read_card(session, 1)
    assert card is not None
    assert card.sitemap == SitemapSummary(1, reason, ())


@pytest.mark.parametrize(
    ("outcome", "options", "expected"),
    [
        (Outcome.READ, {}, "complete"),
        (Outcome.READ, {"truncated": True}, "size"),
        (Outcome.READ, {"signs": (TOO_MANY,)}, "urls"),
        (Outcome.READ, {"signs": ("XML не разобран: marker",)}, "broken"),
        (Outcome.NOT_MAP, {}, "broken"),
        (Outcome.CLOSED, {}, "closed"),
        (Outcome.NOT_READ, {"reason": "marker"}, "unavailable"),
        (Outcome.ABSENT, {}, "absent"),
    ],
)
def test_sitemap_reading_uses_safe_codes(
    outcome: Outcome, options: dict[str, Any], expected: str
) -> None:
    file = FileRecord("https://site.example/map", Source.ROBOTS, outcome, **options)
    assert reading_status(SitemapRecord(files=(file,))) == expected


def test_sitemap_limit_precedes_file_errors_in_request_order() -> None:
    """№2910. Общий предел важнее ошибок файлов, сами ошибки учитываются по порядку."""
    closed = FileRecord("a", Source.ROBOTS, Outcome.CLOSED)
    failed = FileRecord("b", Source.INDEX, Outcome.NOT_READ)
    files = (closed, failed)
    assert reading_status(SitemapRecord(files=files, end="не дочитан: дольше 1 с")) == "time"
    assert reading_status(SitemapRecord(files=files)) == "closed"
    assert reading_status(SitemapRecord(files=(failed, closed))) == "unavailable"


@pytest.mark.parametrize(
    ("truncated", "signs", "expected"),
    [
        (True, (TOO_MANY, "XML не разобран"), "size"),
        (True, (TOO_MANY, "сжатый файл (gzip) оборван"), "broken"),
        (False, ("XML не разобран", TOO_MANY), "urls"),
        (False, ("после сжатых данных — не gzip",), "broken"),
        (False, ("сжатый файл (gzip) не распаковывается",), "broken"),
    ],
)
def test_sitemap_body_signs_precede_guess_fallback(
    truncated: bool, signs: tuple[str, ...], expected: str
) -> None:
    """№2910. Найденная карта не скрывает признаки потери данных у типичного адреса."""
    first = FileRecord("a", Source.GUESS, Outcome.NOT_MAP, signs=signs, truncated=truncated)
    second = FileRecord("b", Source.GUESS, Outcome.READ)
    assert reading_status(SitemapRecord(files=(first, second))) == expected


def test_sitemap_guess_failure_precedes_found_map() -> None:
    failed = FileRecord("a", Source.GUESS, Outcome.NOT_READ)
    closed = FileRecord("b", Source.GUESS, Outcome.CLOSED)
    found = FileRecord("c", Source.GUESS, Outcome.READ)
    assert reading_status(SitemapRecord(files=(failed, found))) == "unavailable"
    assert reading_status(SitemapRecord(files=(closed, found))) == "complete"
    assert reading_status(SitemapRecord(files=(closed,))) == "closed"
    assert reading_status(SitemapRecord()) == "absent"


def test_failed_guess_does_not_hide_the_index_error() -> None:
    files = (
        FileRecord("a", Source.GUESS, Outcome.NOT_MAP),
        FileRecord("b", Source.GUESS, Outcome.READ),
        FileRecord("c", Source.INDEX, Outcome.CLOSED),
    )
    assert reading_status(SitemapRecord(files=files)) == "closed"
