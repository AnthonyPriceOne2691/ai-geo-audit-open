"""Остановка обхода (Ч4.5; A1722, A1723): мягкая остановка воркера — на границе страницы, пауза и
отмена аудита снаружи — на взятии следующей страницы. Аудит, сайт и задачу строит стенд
`crawl_seed`: до зависимостей он падает с причиной «зависимость не в main»."""

from __future__ import annotations

import crawl_seed as seed
import pytest

pytestmark = pytest.mark.usefixtures("committed", "redis_url")

#: Пути сайта `flat(24)` по порядку выдачи.
ORDER = ["/", *(f"/p{n}" for n in range(1, 25))]
#: `/p11` ссылается на страницу, которой у главной нет.
DEEP = {"/p11": seed.Page(links=("/deep",)), "/deep": seed.Page()}


async def test_a1722_soft_stop_lands_the_batch_at_a_page_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1722: главная ссылается на восемь страниц, лимит 30, `/p3` отвечает через 2 с; SIGTERM в
    миг запроса `/p3`, четвёртой страницы. Текущая страница закрыта: строки и сделанные шаги —
    у `/`, `/p1`, `/p2`, `/p3`, пачка зафиксирована: «записано» — 4, страницы в работе нет, конца
    обхода нет; `/p4` не запрашивается. Этап «остановлен»: аудит снова в очереди на этапе
    «обход», следующий этап не начат; от сигнала до конца задачи — меньше мягкого срока
    остановки копии worker."""
    audit = await seed.queued_audit(limit=30)
    slow = {"/p3": seed.Page(replies=(seed.Reply(delay=2.0),))}
    site = seed.site(monkeypatch, seed.flat(8) | slow)
    ran = await seed.run_stage(audit, stop_at=4)
    landed = ["/", "/p1", "/p2", "/p3"]
    assert (ran.outcome, ran.stages) == ("в очереди", (seed.STAGE,))
    assert (ran.status, ran.stage) == ("queued", seed.STAGE)
    assert site.pages() == landed
    assert [row.path for row in await seed.rows(audit)] == landed
    done = [step.path for step in await seed.steps(audit) if step.status == "done"]
    assert sorted(done) == landed
    found = await seed.record(audit)
    assert (found.written, found.in_work) == (4, None)
    assert (found.end, found.end_kind) == (None, None)
    assert ran.stop_seconds < seed.stop_grace()


#: Статус снаружи → сколько строк страниц в базе: при паузе ответы начатых попыток записаны,
#: при отмене — нет.
LANDED = {"paused": 13, "cancelled": 10}


@pytest.mark.parametrize("status", LANDED)
async def test_a1723_pause_and_cancel_stop_the_crawl_at_the_next_page(
    monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    """A1723: главная ссылается на 24 страницы, `/p11` — на `/deep`, лимит 30; другое соединение
    ставит аудиту «на паузе» или «отменён» в миг запроса 13-й страницы — во второй пачке. Взятие
    14-й под `hold` не держит: ни её попытки, ни запроса; исход задачи — «потерян», статус — тот,
    что поставлен снаружи, следующий этап не начат. Ответы трёх начатых попыток второй пачки — всё
    или ничего: при паузе записаны — строк и сделанных шагов 13, при отмене нет — их по 10, три
    попытки так и открыты. Снимок и отметка — под `hold`, в обоих случаях прежней пачки: «записано»
    — 10."""
    seed.need(seed.ATTEMPT)
    audit = await seed.queued_audit(limit=30)
    site = seed.site(monkeypatch, seed.flat(24) | DEEP)
    ran = await seed.run_stage(audit, outside=(13, status))
    assert (ran.outcome, ran.status, ran.stages) == ("потерян", status, (seed.STAGE,))
    assert site.pages() == ORDER[:13]
    landed = LANDED[status]
    assert [row.path for row in await seed.rows(audit)] == ORDER[:landed]
    tried = [(step.path, step.status) for step in await seed.steps(audit)]
    done, open_ = ORDER[:landed], ORDER[landed:13]
    assert tried == [*((path, "done") for path in done), *((path, "running") for path in open_)]
    found = await seed.record(audit)
    assert (found.written, found.issued_paths, found.end) == (10, tuple(ORDER[:10]), None)


async def test_a1723_a_failed_attempt_is_closed_under_the_pause_and_retried_after_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1723, К19: главная ссылается на три страницы, `/p2` отвечает сроком, затем 200; аудит
    поставлен на паузу в миг её запроса. Следующая попытка не взята, но исход начатой записан —
    «не удался» с видом `retry`, строки у `/p2` нет; строки `/` и `/p1` в базе. Пауза снята —
    вторая попытка `/p2` взята сразу, без ожидания предела: открытых попыток пауза не оставила;
    конец — «сайт целиком»."""
    seed.need(seed.ATTEMPT)
    audit = await seed.queued_audit(limit=10)
    late = {"/p2": seed.Page(replies=(seed.LATE, seed.OK))}
    site = seed.site(monkeypatch, seed.flat(3) | late)
    ran = await seed.run_stage(audit, outside=(3, "paused"))
    assert (ran.outcome, ran.status) == ("потерян", "paused")
    assert site.pages() == ["/", "/p1", "/p2"]
    tried = [(step.path, step.status, step.failure) for step in await seed.steps(audit)]
    assert tried == [("/", "done", None), ("/p1", "done", None), ("/p2", "failed", "retry")]
    assert [row.path for row in await seed.rows(audit)] == ["/", "/p1"]
    await seed.unpause(audit)
    await seed.run_stage(audit)
    assert site.waited == []
    assert site.pages() == ["/", "/p1", "/p2", "/p2", "/p3"]
    assert [row.path for row in await seed.rows(audit)] == ["/", "/p1", "/p2", "/p3"]
    assert (await seed.record(audit)).end == seed.WHOLE


async def test_a1723_unpaused_crawl_settles_the_rows_newer_than_the_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1723: тот же обход на паузе с 13-й страницы: строк 13, снимок — на десяти. Пауза снята —
    новая задача сводит строки новее снимка, как битый снимок К11: записанные страницы второй раз не
    запрашиваются, ссылка `/p11` — из её копии, `/deep` прочитана; строк 26, конец — «сайт
    целиком», аудит готов."""
    seed.need(seed.ATTEMPT)
    audit = await seed.queued_audit(limit=30)
    site = seed.site(monkeypatch, seed.flat(24) | DEEP)
    await seed.run_stage(audit, outside=(13, "paused"))
    await seed.unpause(audit)
    ran = await seed.run_stage(audit)
    assert site.pages() == [*ORDER, "/deep"]
    assert [row.path for row in await seed.rows(audit)] == [*ORDER, "/deep"]
    found = await seed.record(audit)
    assert (found.written, found.end) == (26, seed.WHOLE)
    assert (ran.outcome, ran.status) == ("готов", "done")
