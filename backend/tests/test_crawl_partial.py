"""«Собрано частично» (Ч4.5; A1724): конец обхода не «сайт целиком» и не «лимит» — с причиной
словами, аудит идёт дальше. Каждая причина — свой сценарий на стенде `crawl_seed`; до
зависимостей стенд падает с причиной «зависимость не в main». «Нет данных» проверкам без
данных ставит Часть 5 — здесь проверено, что аудит идёт к следующему этапу. Главная на 429 и 5xx
повторяется (Р12): паузы обхода стенд пишет, а не спит."""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from email.utils import format_datetime
from typing import NamedTuple

import crawl_seed as seed
import params_sample
import pytest
from robots_fakes import crawl_env

pytestmark = pytest.mark.usefixtures("committed", "redis_url")

#: Итог сценария: номер аудита, итог последней задачи, сайт.
Scene = tuple[int, seed.Ran, seed.Site]


async def bounds(monkeypatch: pytest.MonkeyPatch, *, broken: bool = False) -> Scene:
    """Пределы очереди: лимит 3, у главной десять ссылок `/a1`…`/a10` — ждущих ссылок не больше
    двух лимитов, остальные отброшены; мягкая остановка после главной; robots.txt старше суток
    перечитан и закрывает `/a` — ждущие закрыты, очередь пуста раньше лимита; `broken` — до
    этого снимок испорчен, и ещё одна задача, до остановки на `/a1`, построила очередь заново."""
    audit = await seed.queued_audit(limit=3)
    links = tuple(f"/a{n}" for n in range(1, 11))
    pages = {"/": seed.Page(links=links), **{path: seed.Page() for path in links}}
    closed = "User-agent: *\nDisallow: /a\n"
    site = seed.site(monkeypatch, pages, robots=(seed.OPEN, closed))
    await seed.run_stage(audit, stop_at=1)
    if broken:
        await seed.break_snapshot(audit, "bytes")
        await seed.run_stage(audit, stop_at=1)
    await seed.age_robots(audit, hours=25)
    return audit, await seed.run_stage(audit), site


async def bounds_again(monkeypatch: pytest.MonkeyPatch) -> Scene:
    """Те же пределы очереди, а снимок испорчен: отбросившая ссылки очередь пропала; новая, по копии
    главной, отбросила их снова (К11)."""
    return await bounds(monkeypatch, broken=True)


def only_main(reply: seed.Reply) -> Callable[[pytest.MonkeyPatch], Awaitable[Scene]]:
    """robots.txt отвечает, главная на каждый запрос отвечает `reply`, других страниц нет — ни
    одна не «прочитана» (Р9, Р11)."""

    async def scene(monkeypatch: pytest.MonkeyPatch) -> Scene:
        audit = await seed.queued_audit(limit=30)
        site = seed.site(monkeypatch, {"/": seed.Page(replies=(reply,))})
        return audit, await seed.run_stage(audit), site

    return scene


async def no_links(monkeypatch: pytest.MonkeyPatch) -> Scene:
    """Ссылки записанной страницы не получены: цепочка из трёх страниц остановлена на третьей,
    снимок испорчен, копии `/p2` нет, её запрос ради ссылок отвечает 503 (К11) — без повтора: она
    не главная."""
    audit = await seed.queued_audit(limit=10)
    pages = seed.chain(3)
    pages["/p2"] = replace(pages["/p2"], replies=(seed.OK, seed.BROKEN))
    site = seed.site(monkeypatch, pages)
    await seed.run_stage(audit, stop_at=3)
    await seed.break_snapshot(audit, "bytes")
    await seed.drop_copy(audit, "/p2")
    return audit, await seed.run_stage(audit), site


#: robots.txt закрывает всё; закрыта только главная — `$` конец пути (RFC 9309).
CLOSED = "User-agent: *\nDisallow: /\n"
MAIN_CLOSED = "User-agent: *\nDisallow: /$\n"


def behind_robots(
    robots: str | seed.Reply, map_page: seed.Reply = seed.OK
) -> Callable[[pytest.MonkeyPatch], Awaitable[Scene]]:
    """robots.txt — `robots` (тело или ответ на каждое чтение); главная ссылается на `/p2`, путь
    карты `/p1` отвечает `map_page` (Р13, Р14)."""

    async def scene(monkeypatch: pytest.MonkeyPatch) -> Scene:
        audit = await seed.queued_audit(limit=30)
        pages = {
            "/": seed.Page(links=("/p2",)),
            "/p1": seed.Page(replies=(map_page,)),
            "/p2": seed.Page(),
        }
        site = seed.site(monkeypatch, pages, robots=(robots,), sitemap=("/p1",))
        return audit, await seed.run_stage(audit), site

    return scene


class Case(NamedTuple):
    """Причина конца, её вид, сценарий, запросы страниц по порядку, деталь конца."""

    reason: str
    kind: str
    scene: Callable[[pytest.MonkeyPatch], Awaitable[Scene]]
    asked: list[str]
    detail: str | None = None


CASES = {
    "bounds": Case(seed.BOUNDS, "bounds", bounds, ["/"]),
    "bounds-broken-snapshot": Case(seed.BOUNDS, "bounds", bounds_again, ["/", "/a1"]),
    "down": Case(seed.DOWN, "down", only_main(seed.REFUSED), ["/"] * 3),
    "down-403": Case(seed.DOWN, "down", only_main(seed.Reply(403)), ["/"]),
    "down-404": Case(seed.DOWN, "down", only_main(seed.Reply(404)), ["/"]),
    "down-503": Case(seed.DOWN, "down", only_main(seed.BROKEN), ["/"] * 3),
    "down-429": Case(seed.DOWN, "down", only_main(seed.TOO_MANY), ["/"] * 3),
    "elsewhere": Case(seed.ELSEWHERE, "elsewhere", only_main(seed.away()), ["/"], seed.AWAY),
    "elsewhere-xn": Case(
        seed.ELSEWHERE, "elsewhere", only_main(seed.away(seed.AWAY_XN)), ["/"], seed.AWAY_XN
    ),
    "no-links": Case(seed.NO_LINKS, "no_links", no_links, ["/", "/p1", "/p2", "/p2"]),
    "robots-closed": Case(seed.ROBOTS_CLOSED, "robots", behind_robots(CLOSED), []),
    "robots-unread": Case(seed.DOWN, "down", behind_robots(seed.BROKEN), []),
    "main-closed-map-503": Case(
        seed.DOWN, "down", behind_robots(MAIN_CLOSED, seed.BROKEN), ["/p1"]
    ),
}


@pytest.mark.parametrize("case", CASES)
async def test_a1724_partial_crawl_names_its_reason_and_the_audit_goes_on(
    monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """A1724: пределы очереди отбросили пути, а ждущие кончились раньше лимита; сайт недоступен — ни
    одна страница не «прочитана» при любом исходе главной (Р9, Р11): отказ соединения на каждой из
    трёх попыток, 403 и 404 — без повтора, 503 и 429 — три попытки (Р12); главная ведёт на другой
    сайт — деталь конца — хост цели каноном, метка `xn--` не раскрыта (Р11); ссылки записанной
    страницы не получены после битого снимка; robots.txt закрывает сайт — ни одного запроса страницы
    (Р13); robots.txt «не прочитан» — «сайт недоступен», запросов нет (Р14); закрыта только главная,
    путь карты отвечает 503 — «сайт недоступен». Конец обхода — «собрано частично» с этой причиной
    словами; запросы страниц — ровно те, что дал сценарий; аудит идёт к следующему этапу и готов."""
    reason, kind, scene, asked, detail = CASES[case]
    audit, ran, site = await scene(monkeypatch)
    record = await seed.record(audit)
    assert (record.end, record.end_kind, record.end_detail) == (seed.partial(reason), kind, detail)
    assert site.pages() == asked
    assert (ran.outcome, ran.stages, ran.status) == ("готов", (seed.STAGE, seed.NEXT), "done")


#: Ответ каждой страницы в случаях срока режима, с; пауза К7 — экономный режим набора `ONE`.
DELAY, MODE_PAUSE = 20.0, params_sample.ONE.economy_pause_seconds


def started_within(deadline: float) -> int:
    """Сколько страниц обход начнёт за `deadline` с: следующая начата, пока потрачено меньше.
    Условие набора: счёт один, проверен ли срок до паузы К7 или после неё."""
    step = DELAY + MODE_PAUSE
    pages = math.ceil(deadline / step)
    assert (pages - 1) * step < deadline <= pages * step - MODE_PAUSE
    return pages


@pytest.mark.parametrize(
    ("reserve", "stop_at"),
    [(0, 0), (30, 0), (0, 2)],
    ids=["no-reserve", "reserve", "resumed"],
)
async def test_a1724_mode_time_ends_the_crawl_at_the_audit_deadline(
    monkeypatch: pytest.MonkeyPatch, reserve: int, stop_at: int
) -> None:
    """A1724, Р15: ключи прогноза — набор `ONE`, экономный режим, лимит 30, каждая страница отвечает
    через 20 с. Срок обхода — `forecast.of_audit` аудита: страниц запрошено столько, сколько начато
    до срока, — от срока, задержки и паузы К7; текущая закрыта, строк столько же; конец —
    «собрано частично: срок режима», аудит идёт дальше и готов. Запас на проверки 30 с — конец на
    «срок − запас», страниц меньше. Мягкая остановка на второй странице и час в очереди счёта не
    меняют: потрачено — время «в работе», копится в записи обхода и переживает продолжение."""
    deadline = seed.mode_deadline(monkeypatch, limit=30)
    expected = started_within(deadline - reserve)
    assert (expected < started_within(deadline)) == (reserve > 0), "условие набора"
    if reserve:
        seed.checks_reserve(monkeypatch, reserve)
    audit = await seed.queued_audit(limit=30)
    site = seed.site(monkeypatch, seed.flat(9, delay=DELAY))
    if stop_at:
        await seed.run_stage(audit, stop_at=stop_at)
        await seed.age_start(audit, hours=1)
    ran = await seed.run_stage(audit)
    record = await seed.record(audit)
    assert (record.end, record.end_detail) == (seed.partial(seed.MODE_TIME), None)
    assert record.end_kind == "time"
    assert site.pages() == ["/", *(f"/p{n}" for n in range(1, expected))]
    assert [row.path for row in await seed.rows(audit)] == site.pages()
    assert (ran.outcome, ran.stages[-1], ran.status) == ("готов", seed.NEXT, "done")


#: Пауза К7 стенда и потолок `CRAWL_MAX_DELAY_SECONDS`, с.
PAUSE, CEILING = 1.0, 8.0


def http_date(year: int) -> str:
    """`Retry-After` датой HTTP — первое января года `year`, полночь UTC."""
    return format_datetime(datetime(year, 1, 1, tzinfo=UTC), usegmt=True)


#: `Retry-After` главной, пауза перед каждым повтором.
WAITS = {
    "none": ("", PAUSE),
    "zero": ("0", PAUSE),
    "between": ("5", 5.0),
    "over": ("3600", CEILING),
    "date-ahead": (http_date(2099), CEILING),
    "date-past": (http_date(2000), PAUSE),
    "junk": ("soon", PAUSE),
}


@pytest.mark.parametrize("code", [429, 503])
@pytest.mark.parametrize("wait", WAITS)
async def test_a1724_main_page_retries_wait_for_retry_after_under_the_ceiling(
    monkeypatch: pytest.MonkeyPatch, wait: str, code: int
) -> None:
    """A1724, Р12: главная отвечает `code` с `Retry-After` на каждый запрос — три попытки, затем
    «сайт недоступен». Пауза перед повтором — пауза К7 (1 с), а `Retry-After` длиннее неё —
    `Retry-After`, но не дольше потолка 8 с; без него, ноль, прошедшая дата и негодный — пауза
    К7. Три плохих ответа подряд поднимают ступень замедления до 1 (К15)."""
    crawl_env(monkeypatch, ECONOMY_PAUSE_SECONDS=str(PAUSE), MAX_DELAY_SECONDS=str(CEILING))
    header, pause = WAITS[wait]
    audit = await seed.queued_audit(limit=30)
    site = seed.site(monkeypatch, {"/": seed.Page(replies=(seed.Reply(code, retry_after=header),))})
    await seed.run_stage(audit)
    record = await seed.record(audit)
    assert (record.end, record.slowdown) == (seed.partial(seed.DOWN), 1)
    assert site.pages() == ["/"] * 3
    assert site.slept == [pause, pause]


async def test_a1724_main_page_answering_after_a_503_is_crawled_as_usual(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1724, отдельный случай Р12: главная сначала отвечает 503, на повторе — 200. Обычный
    обход: главная прочитана со второй попытки (первая — «не удался» с видом `retry`), её ссылки
    `/p1`, `/p2` прочитаны, конец — «сайт целиком» без детали, ступень замедления — 0."""
    audit = await seed.queued_audit(limit=10)
    pages = seed.flat(2)
    pages["/"] = replace(pages["/"], replies=(seed.BROKEN, seed.OK))
    site = seed.site(monkeypatch, pages)
    ran = await seed.run_stage(audit)
    record = await seed.record(audit)
    assert (record.end, record.end_detail, record.slowdown) == (seed.WHOLE, None, 0)
    assert site.pages() == ["/", "/", "/p1", "/p2"]
    tried = await seed.steps(audit)
    main = [(step.attempt, step.status, step.failure) for step in tried if step.path == "/"]
    assert main == [(1, "failed", "retry"), (2, "done", None)]
    outcomes = {row.path: row.outcome for row in await seed.rows(audit)}
    assert outcomes == {"/": "read", "/p1": "read", "/p2": "read"}
    assert (ran.outcome, ran.status) == ("готов", "done")


async def test_a1724_closed_main_with_an_open_map_page_is_crawled_as_usual(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1724, отдельный случай Р13: robots.txt закрывает только главную (`Disallow: /$`), путь карты
    `/p1` открыт и прочитан — обычный обход: главная не запрошена, конец «сайт целиком» без
    детали, не «robots.txt закрывает сайт»."""
    audit, ran, site = await behind_robots(MAIN_CLOSED)(monkeypatch)
    record = await seed.record(audit)
    assert (record.end, record.end_detail) == (seed.WHOLE, None)
    assert site.pages() == ["/p1"]
    assert {row.path: row.outcome for row in await seed.rows(audit)} == {"/p1": "read"}
    assert (ran.outcome, ran.status) == ("готов", "done")
