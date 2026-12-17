"""Вес копий аудита (Ч4.5; A1730): бюджет `CRAWL_COPY_BUDGET_MIB` — сумма байт сохранённых копий,
сжатых, как в базе; сверх него строка страницы — без копии, обход идёт дальше. Копии ровно
заданного размера даёт стенд `crawl_seed`: до зависимостей он падает с причиной «зависимость не
в main»."""

from __future__ import annotations

from dataclasses import replace

import crawl_seed as seed
import pytest
from pydantic import ValidationError
from robots_fakes import crawl_env

from ai_geo_audit import config

pytestmark = pytest.mark.usefixtures("committed", "redis_url")

MIB = 1024 * 1024
#: Потолок ответа ниже бюджета в 1 МиБ: бюджет не меньше потолка одной копии.
CAP = MIB - 64 * 1024
HALF, SMALL = MIB // 2, 1024


@pytest.mark.parametrize(
    ("extra", "kept", "bare"),
    [(0, ["/", "/p1", "/p2"], "/p3"), (1, ["/", "/p1", "/p3"], "/p2")],
    ids=["exactly-the-budget", "one-byte-over"],
)
async def test_a1730_copies_stop_at_the_audit_budget_and_pages_go_on(
    monkeypatch: pytest.MonkeyPatch, extra: int, kept: list[str], bare: str
) -> None:
    """A1730: умолчание `CRAWL_COPY_BUDGET_MIB` — 1024; бюджет меньше потолка одной копии — отказ
    настроек с именем ключа. Бюджет 1 МиБ, цепочка `/` → `/p1` → `/p2` → `/p3` с копиями 1 КиБ,
    512 КиБ, 511 КиБ + `extra` байт и 1 КиБ; мягкая остановка после `/p1` и продолжение. Сумма
    с `/p2` ровно равна бюджету — её копия сохранена, а `/p3` уже не умещается; на байт больше —
    копии `/p2` нет, `/p3` умещается и сохранена. Строка без копии — со своим исходом
    «прочитана» и причиной «копия не сохранена: предел аудита»; её ссылки — в очереди: обход
    идёт дальше и готов. Сумма в отметке прогресса после остановки — копии `/` и `/p1`, в конце
    — сумма сохранённых."""
    audit = await seed.queued_audit(limit=10)
    fields = {item.validation_alias: item for item in config.CrawlSettings.model_fields.values()}
    assert fields["CRAWL_COPY_BUDGET_MIB"].default == 1024
    with pytest.raises(ValidationError, match="CRAWL_COPY_BUDGET_MIB"):
        crawl_env(monkeypatch, COPY_BUDGET_MIB="1", MAX_RESPONSE_BYTES=str(2 * MIB))
    crawl_env(monkeypatch, COPY_BUDGET_MIB="1", MAX_RESPONSE_BYTES=str(CAP))
    sizes = {"/": SMALL, "/p1": HALF, "/p2": HALF - SMALL + extra, "/p3": SMALL}
    pages = {path: replace(page, copy_bytes=sizes[path]) for path, page in seed.chain(4).items()}
    site = seed.site(monkeypatch, pages)
    await seed.run_stage(audit, stop_at=2)
    assert (await seed.record(audit)).copies == SMALL + HALF
    ran = await seed.run_stage(audit)
    found = {row.path: row for row in await seed.rows(audit)}
    assert {path: row.copy for path, row in found.items()} == {
        path: sizes[path] if path in kept else 0 for path in sizes
    }
    assert (found[bare].outcome, found[bare].reason) == ("read", seed.NO_COPY)
    assert site.pages() == ["/", "/p1", "/p2", "/p3"]
    assert (await seed.record(audit)).copies == sum(sizes[path] for path in kept)
    assert (ran.outcome, ran.stages) == ("готов", (seed.STAGE, seed.NEXT))


async def test_a1730_copy_sum_holds_after_a_kill_mid_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A1730: главная ссылается на 15 страниц, у каждой копия своего размера, лимит 30, бюджет —
    умолчание; воркер убит в миг запроса `/p12` — во второй пачке. После обрыва сумма в отметке —
    ровно сумма копий строк первой пачки; продолжение заново запрашивает потерянные `/p10` и
    `/p11`, и к концу сумма в отметке — сумма копий всех 16 строк: копии потерянной пачки не
    посчитаны дважды."""
    audit = await seed.queued_audit(limit=30)
    sizes = {path: SMALL + n for n, path in enumerate(seed.flat(15))}
    pages = {path: replace(page, copy_bytes=sizes[path]) for path, page in seed.flat(15).items()}
    site = seed.site(monkeypatch, pages)
    await seed.kill_at(audit, site, "/p12")
    landed = await seed.rows(audit)
    assert len(landed) == 10
    found = (await seed.record(audit)).copies
    assert found == sum(row.copy for row in landed) == sum(sizes[row.path] for row in landed)
    await seed.run_stage(audit)
    assert (site.asked("/p10"), site.asked("/p11")) == (2, 2)
    rows = await seed.rows(audit)
    assert len(rows) == 16
    found = (await seed.record(audit)).copies
    assert found == sum(row.copy for row in rows) == sum(sizes.values())
