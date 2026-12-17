"""Пачка обхода (Ч4.5; A1715, A1716): попытка страницы фиксируется до запроса, вне пачки; пачка —
ответы со строками страниц одной фиксацией, затем снимок очереди и отметка прогресса; отметка растёт
пачками. Обрыв — SIGKILL задачи в отдельном процессе копии воркера в миг запроса пути
(`crawl_seed.kill_at`) или между двумя фиксациями пачки (`crawl_seed.kill_between`); до зависимостей
стенд падает с причиной «зависимость не в main»."""

from __future__ import annotations

from dataclasses import replace

import crawl_seed as seed
import pytest

pytestmark = pytest.mark.usefixtures("committed", "redis_url")

#: Пути сайта `flat(24)` по порядку выдачи.
ORDER = ["/", *(f"/p{n}" for n in range(1, 25))]
#: Прогноз срока, с: 25 страниц с ответом через 8 с не упираются в срок режима.
LONG = 3600
#: Задержка ответа по часам стенда, обрыв в первой пачке, обрыв во второй, размер пачки.
BATCHES = {
    "ten-pages": (0.0, "/p5", "/p12", 10),
    "fifteen-seconds": (8.0, "/p1", "/p3", 2),
}


async def paths_of(audit: int, status: str) -> list[str]:
    """Пути попыток шагов аудита со статусом `status` — по номеру шага."""
    return [step.path for step in await seed.steps(audit) if step.status == status]


@pytest.mark.parametrize(("delay", "early", "late", "batch"), BATCHES.values(), ids=BATCHES.keys())
async def test_a1715_a_batch_lands_whole_or_not_at_all(
    monkeypatch: pytest.MonkeyPatch, delay: float, early: str, late: str, batch: int
) -> None:
    """A1715: главная ссылается на 24 страницы, лимит 30; пачка — десять страниц или 15 с, что
    раньше: без задержки — десять страниц, при ответе через 8 с — две (15 с вышли на второй).
    Обрыв до конца первой пачки (`early`) — в базе ни строки страниц, «записано» — 0, снимок ничего
    не выдал, а попытка каждой запрошенной страницы зафиксирована до её запроса и открыта, у
    `early` — тоже. Обрыв во второй пачке (`late`) — строк ровно пачка: первые `batch` путей по
    порядку выдачи, у каждой — закрытая попытка «сделан», такой попытки без строки нет; открыты
    только попытки страниц второй пачки до `late`; снимок выдал те же пути, «записано» — `batch`.
    Продолжение доводит обход до 25 строк по порядку выдачи, открытых попыток не остаётся."""
    seed.need(seed.ATTEMPT)
    audit = await seed.queued_audit(limit=30, forecast=LONG)
    site = seed.site(monkeypatch, seed.flat(24, delay=delay))
    await seed.kill_at(audit, site, early)
    assert await seed.rows(audit) == []
    begun = ORDER[: ORDER.index(early) + 1]
    first = [(step.path, step.attempt, step.status) for step in await seed.steps(audit)]
    assert first == [(path, 1, "running") for path in begun]
    before = await seed.record(audit)
    assert (before.written, before.issued_paths) == (0, ())
    await seed.kill_at(audit, site, late)
    landed = [row.path for row in await seed.rows(audit)]
    after = await seed.record(audit)
    assert landed == ORDER[:batch]
    assert sorted(await paths_of(audit, "done")) == sorted(landed)
    assert await paths_of(audit, "running") == ORDER[batch : ORDER.index(late) + 1]
    assert (after.written, after.issued_paths) == (batch, tuple(ORDER[:batch]))
    await seed.run_stage(audit)
    assert [row.path for row in await seed.rows(audit)] == ORDER
    assert await paths_of(audit, "running") == []


async def test_a1715_a_kill_between_the_two_commits_is_settled_on_resume(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1715: главная ссылается на 24 страницы, `/p12` — на `/deep`, лимит 30; воркер убит между
    двумя фиксациями второй пачки: строк и сделанных шагов — двадцать, снимок и «записано» — первой
    пачки, десять. Продолжение сводит строки новее снимка, как битый снимок К11: записанные страницы
    второй раз не запрашиваются, ссылка `/p12` взята из её копии — `/deep` прочитана; «записано» —
    все 26, конец — «сайт целиком»."""
    seed.need(seed.ATTEMPT)
    audit = await seed.queued_audit(limit=30)
    deep = {"/p12": seed.Page(links=("/deep",)), "/deep": seed.Page()}
    site = seed.site(monkeypatch, seed.flat(24) | deep)
    await seed.kill_between(audit, site, batch=2)
    assert [row.path for row in await seed.rows(audit)] == ORDER[:20]
    assert sorted(await paths_of(audit, "done")) == sorted(ORDER[:20])
    torn = await seed.record(audit)
    assert (torn.written, torn.issued_paths) == (10, tuple(ORDER[:10]))
    await seed.run_stage(audit)
    assert [row.path for row in await seed.rows(audit)] == [*ORDER, "/deep"]
    assert {path: site.asked(path) for path in ORDER[:20]} == dict.fromkeys(ORDER[:20], 1)
    found = await seed.record(audit)
    assert (found.written, found.end) == (26, seed.WHOLE)


async def test_a1716_progress_mark_follows_the_batches(monkeypatch: pytest.MonkeyPatch) -> None:
    """A1716: главная ссылается на 24 страницы, `/p3` отвечает 404, лимит 30. Отметка
    (выдано, записано, всего по лимиту) растёт пачками: обрыв на `/p12` — (10, 10, 30);
    продолжение с обрывом на `/p22` — (20, 20, 30); конец — (25, 25, 30). Счёт по исходам —
    `page_counts`: 24 «прочитана», одна «ошибка» — и совпадает со строками."""
    audit = await seed.queued_audit(limit=30)
    missing = {"/p3": seed.Page(replies=(seed.Reply(404),))}
    site = seed.site(monkeypatch, seed.flat(24) | missing)
    marks: list[tuple[int, int, int]] = []
    for path in ("/p12", "/p22"):
        await seed.kill_at(audit, site, path)
        found = await seed.record(audit)
        marks.append((found.issued, found.written, found.total))
    await seed.run_stage(audit)
    found = await seed.record(audit)
    marks.append((found.issued, found.written, found.total))
    assert marks == [(10, 10, 30), (20, 20, 30), (25, 25, 30)]
    written = await seed.rows(audit)
    assert await seed.counts(audit) == {"read": 24, "error": 1}
    assert {row.path: row.outcome for row in written}["/p3"] == "error"
    assert len(written) == 25


@pytest.mark.parametrize(
    ("weight", "marks"),
    [(2048, [2, 4, 6, 6]), (2049, [3, 6, 6]), (1, [1, 2, 3, 4, 5, 6, 6])],
    ids=["exactly", "one-byte-over", "every-page"],
)
async def test_a_batch_of_heavy_copies_lands_early(
    monkeypatch: pytest.MonkeyPatch, weight: int, marks: list[int]
) -> None:
    """К5, без номера (Р21): шесть страниц с копиями по 1 КиБ; вес копий пачки дошёл до предела —
    пачка легла, не дожидаясь десяти страниц и 15 с; на байт больше — ещё страница. Последняя
    отметка — конец обхода: «сайт целиком»."""
    audit = await seed.queued_audit(limit=30)
    pages = {path: replace(page, copy_bytes=1024) for path, page in seed.flat(5).items()}
    seed.site(monkeypatch, pages)
    seen = seed.batch_marks(monkeypatch, copy_bytes=weight)
    await seed.run_stage(audit)
    assert seen == marks
    assert (await seed.record(audit)).end == seed.WHOLE
