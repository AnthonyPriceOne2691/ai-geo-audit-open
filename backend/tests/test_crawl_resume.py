"""Продолжение обхода после обрыва (Ч4.5; A1718–A1721): снимок очереди из базы, порядок выдачи,
страница в работе и её падения, испорченный снимок. Обрыв — SIGKILL задачи в отдельном процессе
копии воркера в миг запроса пути, мягкая остановка — флаг остановки (`crawl_seed`); до
зависимостей стенд падает с причиной «зависимость не в main»."""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import NamedTuple

import crawl_seed as seed
import pytest

pytestmark = pytest.mark.usefixtures("committed", "redis_url")

#: Пути сайта `flat(15)` по порядку выдачи.
ORDER = ["/", *(f"/p{n}" for n in range(1, 16))]


async def test_a1718_killed_crawl_resumes_without_fetching_written_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1718: главная ссылается на 15 страниц, лимит 30; воркер убит в миг запроса `/p12` —
    первая пачка (`/`, `/p1`…`/p9`) в базе, `/p10`, `/p11` потеряны. robots.txt старше суток,
    второй закрывает `/p11`. Новая задача продолжает с последней пачки — снимок очереди из базы:
    дальше тем же порядком `/p10`, `/p12`…`/p15`, а `/p11` перечитанный robots.txt уже не
    разрешает; записанные страницы второй раз не запрашиваются; строки — все пути, кроме `/p11`;
    конец — «сайт целиком»."""
    audit = await seed.queued_audit(limit=30)
    closed = "User-agent: *\nDisallow: /p11\n"
    site = seed.site(monkeypatch, seed.flat(15), robots=(seed.OPEN, closed))
    await seed.kill_at(audit, site, "/p12")
    killed = len(site.requests)
    assert (await seed.record(audit)).issued_paths == tuple(ORDER[:10])
    await seed.age_robots(audit, hours=25)
    await seed.run_stage(audit)
    resumed = [path for path in site.requests[killed:] if path not in seed.SERVICE]
    assert resumed == ["/p10", "/p12", "/p13", "/p14", "/p15"]
    assert {path: site.asked(path) for path in ORDER[:10]} == dict.fromkeys(ORDER[:10], 1)
    assert [row.path for row in await seed.rows(audit)] == [p for p in ORDER if p != "/p11"]
    assert (await seed.record(audit)).end == seed.WHOLE


async def test_a1718_lost_pages_keep_their_place_in_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1718: главная ссылается на 15 страниц, лимит 11; воркер убит в миг запроса `/p10`,
    одиннадцатого пути, — первая пачка (`/`, `/p1`…`/p9`) в базе, `/p10` потеряна. Продолжение
    выдаёт `/p10` на прежнем месте в лимите — одиннадцатой: строки — `/`…`/p10`, `/p11` не
    запрашивается, выдано 11, конец — «лимит 11»."""
    audit = await seed.queued_audit(limit=11)
    site = seed.site(monkeypatch, seed.flat(15))
    await seed.kill_at(audit, site, "/p10")
    await seed.run_stage(audit)
    assert [row.path for row in await seed.rows(audit)] == ORDER[:11]
    assert site.asked("/p11") == 0
    found = await seed.record(audit)
    assert (found.issued, found.end) == (11, seed.limit_end(11))


async def test_a_page_left_in_work_is_asked_again_though_the_rows_fill_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """К8 и К11, без номера: лимит 4, robots.txt закрывает `/p1` — записаны `/`, `/p2`, `/p3`.
    Снимок испорчен, robots.txt старше суток и `/p1` уже открывает: новая очередь выдала `/` из
    копии и `/p1`, а `/p2` и `/p3` — ещё нет. `/p1` ответила сроком, просят остановиться — страница
    осталась в работе. Следующая задача запрашивает её снова, а не кончает обход: выдано и записано
    вместе — уже четыре пути, но строки у `/p1` нет. В отметке «выдано» — все четыре."""
    audit = await seed.queued_audit(limit=4)
    late = {"/p1": seed.Page(replies=(seed.LATE, seed.OK))}
    closed = "User-agent: *\nDisallow: /p1\n"
    site = seed.site(monkeypatch, seed.flat(3) | late, robots=(closed, seed.OPEN))
    await seed.run_stage(audit, stop_at=3)
    await seed.break_snapshot(audit, "bytes")
    await seed.age_robots(audit, hours=25)
    stopped = await seed.run_stage(audit, stop_at=1)
    assert stopped.outcome == "в очереди"
    assert [row.path for row in await seed.rows(audit)] == ["/", "/p2", "/p3"]
    await seed.run_stage(audit)
    assert site.pages() == ["/", "/p2", "/p3", "/p1", "/p1"]
    assert [row.path for row in await seed.rows(audit)] == ["/", "/p2", "/p3", "/p1"]
    found = await seed.record(audit)
    assert (found.issued, found.end) == (4, seed.limit_end(4))


#: Страницы без ссылок.
LEAVES = ("/l1", "/l2", "/l3", "/l4", "/d2", "/d3", "/e1", "/s/1", "/s/2", "/t/1", "/t/2")
ORDERED = {
    "/": seed.Page(menu=("/m1", "/m2"), links=("/l1", "/l2", "/l3")),
    "/b": seed.Page(links=("/l4",)),
    "/m1": seed.Page(links=("/d1", "/d2")),
    "/m2": seed.Page(links=("/d3",)),
    "/d1": seed.Page(links=("/e1",)),
    **{path: seed.Page() for path in LEAVES},
}
#: Карта из двух разделов — `/s/` и `/t/`.
SITEMAP = ("/s/1", "/s/2", "/t/1", "/t/2")
PRIORITY = ("/b", "/")


async def test_a1719_resume_keeps_the_order_of_an_unbroken_crawl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1719: один сайт и один лимит 30 — приоритетные пути `/b`, `/`, меню главной, карта из
    двух разделов, ссылки на трёх глубинах, 16 путей. Обход первого аудита без обрыва даёт
    порядок выдачи; обход второго аудита убит в миг запроса 13-го пути и продолжен: первые
    запросы путей идут тем же порядком, строки — те же 16 путей в том же порядке."""
    first = await seed.queued_audit(limit=30, priority=PRIORITY)
    site = seed.site(monkeypatch, ORDERED, sitemap=SITEMAP)
    await seed.run_stage(first)
    order = site.pages()
    assert sorted(order) == sorted(ORDERED)
    second = await seed.queued_audit(limit=30, priority=PRIORITY)
    again = seed.site(monkeypatch, ORDERED, sitemap=SITEMAP)
    await seed.kill_at(second, again, order[12])
    await seed.run_stage(second)
    assert list(dict.fromkeys(again.pages())) == order
    assert [row.path for row in await seed.rows(second)] == order


async def test_a1720_only_the_page_in_work_counts_falls_and_is_given_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1720: главная ссылается на семь страниц, лимит 30. Воркер трижды убит в миг запроса `/p3`
    — отметка страницы в работе легла со взятием её попытки, до запроса: после каждого обрыва в
    записи обхода `/p3`, падений на ней 0, 1, 2; потерянные `/`, `/p1`, `/p2` запрашиваются заново
    без счёта падений: четвёртая попытка их шага взята, хотя предел попыток страницы — три.
    Четвёртая задача доходит до предела по падениям `/p3`: она не запрашивается, её строка — «не
    прочитана» (`given_up`); очередь идёт дальше — `/p4`…`/p7` прочитаны; пачка сняла отметку,
    открытых попыток не осталось. Попытки убитых задач закрыты пределом попытки — «не удался» с
    видом `retry`."""
    seed.need(seed.ATTEMPT)
    audit = await seed.queued_audit(limit=30)
    site = seed.site(monkeypatch, seed.flat(7))
    marks: list[tuple[str | None, int]] = []
    for _ in range(3):
        await seed.kill_at(audit, site, "/p3")
        found = await seed.record(audit)
        marks.append((found.in_work, found.falls))
    assert marks == [("/p3", 0), ("/p3", 1), ("/p3", 2)]
    await seed.run_stage(audit)
    after = await seed.record(audit)
    assert (after.in_work, after.falls) == (None, 0)
    [(falls,)] = await seed.fetch("SELECT falls FROM audit_crawls WHERE audit_id = $1", audit)
    assert falls == "{}"
    asked = {path: site.asked(path) for path in ("/", "/p1", "/p2", "/p3", "/p4", "/p7")}
    assert asked == {"/": 4, "/p1": 4, "/p2": 4, "/p3": 3, "/p4": 1, "/p7": 1}
    assert {row.path: row.outcome for row in await seed.rows(audit)}["/p3"] == "failed"
    assert await seed.counts(audit) == {"read": 7, "failed": 1}
    tried = await seed.steps(audit)
    assert [step for step in tried if step.status == "running"] == []
    lost = [(n, "failed", "retry") for n in (1, 2, 3)]
    for path in ("/", "/p1", "/p2"):
        found = [(step.attempt, step.status, step.failure) for step in tried if step.path == path]
        assert found == [*lost, (4, "done", None)]


async def test_a1720_open_attempts_of_a_killed_task_are_waited_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1720: воркер убит в миг запроса `/p1`, и новая задача пришла сразу: предел открытых попыток
    `/` и `/p1` ещё не истёк. Обход не запрашивает их раньше предела — ждёт его остаток и берёт
    снова: ожидание — не короче предела без времени самого теста (десять секунд с запасом) и не
    дольше предела с секундой на каждую из двух попыток: сравнение у Ч3.5 строгое. Затем обход —
    обычный, конец — «сайт целиком»: прогноз аудита — час, ожидание в срок режима укладывается."""
    seed.need(seed.ATTEMPT)
    audit = await seed.queued_audit(limit=10, forecast=3600)
    site = seed.site(monkeypatch, seed.flat(2))
    await seed.kill_at(audit, site, "/p1", expired=False)
    assert site.waited == []
    await seed.run_stage(audit)
    limit = seed.attempt_limit()
    assert limit - 10 <= sum(site.waited) <= limit + 2
    assert site.pages() == ["/", "/p1", "/", "/p1", "/p2"]
    assert (await seed.record(audit)).end == seed.WHOLE


async def test_an_answer_that_lands_while_the_stage_waits_is_settled_not_asked_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без номера (К6, правило Ч3.5): воркер убит в миг запроса `/p1`, новая задача ждёт предел
    открытой попытки `/`, и в это время её ответ лёг — прежняя задача успела. Взятие после ожидания
    видит «сделан»: `/` второй раз не запрашивается, ссылки — из её копии: `/p1` и `/p2` прочитаны,
    конец — «сайт целиком»."""
    seed.need(seed.ATTEMPT)
    audit = await seed.queued_audit(limit=10, forecast=3600)
    site = seed.site(monkeypatch, seed.flat(2))
    await seed.kill_at(audit, site, "/p1", expired=False)
    seed.answer_while_waiting(monkeypatch, audit, "/")
    await seed.run_stage(audit)
    assert site.pages() == ["/", "/p1", "/p1", "/p2"]
    assert [row.path for row in await seed.rows(audit)] == ["/", "/p1", "/p2"]
    assert (await seed.record(audit)).end == seed.WHOLE


#: robots.txt, что после суток закрывает `/p2`.
CLOSED_P2 = "User-agent: *\nDisallow: /p2\n"


class Case(NamedTuple):
    """Случай A1721: страниц в цепочке; пути без копии по порядку; ответ второго запроса `/p2`;
    robots.txt после суток; запросы путей к концу; конец обхода."""

    size: int
    bare: tuple[str, ...]
    again: seed.Reply
    robots: str
    asked: dict[str, int]
    end: str


def map_reads(site: seed.Site) -> dict[str, int]:
    """Запросы служебных адресов карт — все служебные пути, кроме robots.txt."""
    return {path: site.asked(path) for path in sorted(seed.SERVICE - {"/robots.txt"})}


#: Записанные страницы без копии: `/p1` перезапрашивается первой, `/p2` — после паузы К7.
BARE = ("/p1", "/p2")
CASES = {
    "copy": Case(4, (), seed.OK, seed.OPEN, {"/p1": 1, "/p2": 1, "/p3": 1}, seed.WHOLE),
    "no-copy": Case(3, BARE, seed.OK, seed.OPEN, {"/p1": 2, "/p2": 2}, seed.WHOLE),
    "no-copy-forbidden": Case(
        3, BARE, seed.OK, CLOSED_P2, {"/p1": 2, "/p2": 1}, seed.partial(seed.NO_LINKS)
    ),
    "no-copy-failed": Case(
        3, BARE, seed.BROKEN, seed.OPEN, {"/p1": 2, "/p2": 2}, seed.partial(seed.NO_LINKS)
    ),
}


@pytest.mark.parametrize("how", ["version", "bytes"], ids=["foreign-version", "broken-bytes"])
@pytest.mark.parametrize("case", CASES)
async def test_a1721_a_broken_snapshot_takes_links_from_copy_or_one_refetch(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, case: str, how: str
) -> None:
    """A1721: цепочка страниц, лимит 10, мягкая остановка на третьей — записаны `/`, `/p1`,
    `/p2`; снимок чужой версии или испорченный, robots.txt старше суток. Продолжение строит
    очередь заново с начала аудита; этап не отказывает: аудит готов. Копии есть — ссылки из них,
    запросов нет: `/p3` найдена и прочитана, «выдано» 3 → 4. Копий `/p1` и `/p2` нет — по одному
    запросу ради ссылок, как любой запрос — с паузой К7 и по robots.txt: пауза — перед каждым
    запросом страницы, кроме первого после старта задачи, значит, и перед запросом `/p2`; строки
    те же, «выдано» до и после — одно и то же число, конец «сайт целиком»; запрос `/p2` запрещён
    перечитанным robots.txt или отвечает 503 — ссылок нет, конец «собрано частично» с этой
    причиной. Карты при сборке заново не перечитываются ни по одному адресу (К16). Версия
    снимка — снова своя. Строка WARNING о снимке — одна, тела снимка (метки) в журнале нет."""
    scene = CASES[case]
    audit = await seed.queued_audit(limit=10)
    pages = seed.chain(scene.size)
    for path in scene.bare:
        again = scene.again if path == "/p2" else seed.OK
        pages[path] = replace(pages[path], replies=(seed.OK, again))
    site = seed.site(monkeypatch, pages, robots=(seed.OPEN, scene.robots))
    stopped = await seed.run_stage(audit, stop_at=3)
    assert stopped.outcome == "в очереди"
    own = (await seed.record(audit)).version
    await seed.break_snapshot(audit, how)
    for path in scene.bare:
        await seed.drop_copy(audit, path)
    await seed.age_robots(audit, hours=25)
    written = {row.path: row for row in await seed.rows(audit)}
    before = await seed.record(audit)
    asked, paced, maps = len(site.pages()), len(site.paces), map_reads(site)
    caplog.set_level(logging.INFO)
    caplog.clear()
    ran = await seed.run_stage(audit)
    after = await seed.record(audit)
    assert (ran.outcome, ran.stages) == ("готов", (seed.STAGE, seed.NEXT))
    assert {path: site.asked(path) for path in scene.asked} == scene.asked
    resumed = site.pages()[asked:]
    assert site.paces[paced:] == [("economy", None, 0)] * max(len(resumed) - 1, 0)
    if scene.bare and scene.robots == seed.OPEN:
        assert resumed[:2] == list(BARE)
    assert map_reads(site) == maps
    kind = "whole" if scene.end == seed.WHOLE else "no_links"
    assert (after.end, after.end_kind, after.version) == (scene.end, kind, own)
    grown = 0 if scene.bare else 1
    assert (before.issued, after.issued) == (3, 3 + grown)
    rows = {row.path: row for row in await seed.rows(audit)}
    assert {path: rows[path] for path in written} == written
    warned = [
        line
        for line in caplog.records
        if line.levelno == logging.WARNING and "снимок" in line.getMessage()
    ]
    assert len(warned) == 1
    assert seed.MARK not in caplog.text


async def test_a1721_limit_end_stays_the_limit_when_a_bare_page_gives_no_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1721: главная ссылается на пять страниц, лимит 5, мягкая остановка на третьей — записаны
    `/`, `/p1`, `/p2`; снимок испорчен, копии `/p2` нет, её запрос ради ссылок отвечает 503.
    Продолжение доходит до лимита: `/p3`, `/p4` прочитаны, `/p5` не запрашивается; ссылок `/p2`
    нет, но конец — «лимит 5», а не «собрано частично»; аудит готов."""
    audit = await seed.queued_audit(limit=5)
    pages = seed.flat(5)
    pages["/p2"] = replace(pages["/p2"], replies=(seed.OK, seed.BROKEN))
    site = seed.site(monkeypatch, pages)
    await seed.run_stage(audit, stop_at=3)
    await seed.break_snapshot(audit, "bytes")
    await seed.drop_copy(audit, "/p2")
    ran = await seed.run_stage(audit)
    assert {path: site.asked(path) for path in ("/p2", "/p3", "/p4", "/p5")} == {
        "/p2": 2,
        "/p3": 1,
        "/p4": 1,
        "/p5": 0,
    }
    assert [row.path for row in await seed.rows(audit)] == ORDER[:5]
    found = await seed.record(audit)
    assert (found.end, found.end_kind) == (seed.limit_end(5), "limit")
    assert ran.outcome == "готов"


async def test_a_queue_built_anew_keeps_the_audit_alive_and_its_place(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """К11 и Ч3.4, без номера: записаны четыре страницы, снимок испорчен, чтение каждой строки
    дольше пачки. Сбор очереди заново ответов не копит, но пачка по времени ложится: перед каждым
    чтением отметка жизни свежая — сторож не сочтёт задачу застрявшей, — а снимок уже держит
    собранное: следующая задача начнёт с этого места. Записанное не запрашивается."""
    audit = await seed.queued_audit(limit=10, forecast=3600)
    site = seed.site(monkeypatch, seed.flat(4))
    await seed.run_stage(audit, stop_at=4)
    await seed.break_snapshot(audit, "bytes")
    seen = seed.slow_rows(monkeypatch, audit)
    ran = await seed.run_stage(audit)
    assert [issued for _age, issued in seen] == [0, 1, 2, 3]
    assert [age < 60 for age, _issued in seen] == [True] * 4
    assert (ran.outcome, site.pages()) == ("готов", ORDER[:5])


async def map_crawl(monkeypatch: pytest.MonkeyPatch) -> tuple[int, seed.Site]:
    """Главная без ссылок и страница карты `/from-map`; мягкая остановка после главной; снимок и
    запись карт испорчены."""
    audit = await seed.queued_audit(limit=10)
    pages = {"/": seed.Page(), "/from-map": seed.Page()}
    site = seed.site(monkeypatch, pages, sitemap=("/from-map",))
    await seed.run_stage(audit, stop_at=1)
    await seed.break_snapshot(audit, "bytes")
    await seed.break_maps(audit)
    return audit, site


async def test_broken_maps_are_read_again_and_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    """К11, без номера: не читаются и снимок, и запись карт — карты прочитаны заново, новая запись
    сохранена: по ней судят о полноте карт. `/from-map` прочитана, конец — «сайт целиком»."""
    audit, site = await map_crawl(monkeypatch)
    maps = map_reads(site)
    ran = await seed.run_stage(audit)
    found = await seed.record(audit)
    assert (ran.outcome, found.sitemap) == ("готов", ("/from-map",))
    assert maps["/sitemap.xml"] == 1
    assert map_reads(site) == {path: 2 * times for path, times in maps.items()}
    assert site.pages() == ["/", "/from-map"]
    assert (found.end, found.end_kind) == (seed.WHOLE, "whole")


async def test_a_stop_while_broken_maps_are_read_again_loses_no_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """К11, без номера: остановка посреди повторного чтения карт — недочитанная запись не сохранена,
    снимок очереди без их страниц — тоже: следующая задача читает карты сама и доходит до
    `/from-map`."""
    audit, site = await map_crawl(monkeypatch)
    with monkeypatch.context() as halted:
        seed.stop_at_maps(halted)
        stopped = await seed.run_stage(audit)
    assert (stopped.outcome, site.pages()) == ("в очереди", ["/"])
    ran = await seed.run_stage(audit)
    found = await seed.record(audit)
    assert (ran.outcome, site.pages()) == ("готов", ["/", "/from-map"])
    assert (found.sitemap, found.end_kind) == (("/from-map",), "whole")
