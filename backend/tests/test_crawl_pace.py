"""Спешка обхода: пауза между страницами, ступени замедления, просьба сайта подождать и «срок».

Пауза (A450) при исходе (б) развилки `Crawl-delay`: в срочном режиме — пауза режима и с
`Crawl-delay`, и при замедлении. Режимы — значения аудита Ч3.1 (`AuditMode`). Пауза экономного
режима — из набора условных значений процесса; случаи считаются от неё. Сверх примеров — без
номера: три ступени замедления — восемь пауз: ступень удваивает паузу, а не умножает её на номер
ступени; в экономном режиме ступень удваивает действующую паузу — и `Crawl-delay` (порча T3
2026-12-04).

Ступени (Ч4.5, К15) — без базы: три плохих ответа подряд — вверх, десять хороших подряд — вниз,
отказ соединения — не ответ; сам обход — A1725 (`test_crawl_health.py`). `Retry-After` — секунды и
дата HTTP, негодное и прошедшее — просьбы нет. Признак «срок»: срок сайта и срок адреса — «срок»,
отказ соединения, негодный сертификат и любой ответ — нет."""

from __future__ import annotations

from datetime import UTC, datetime

import crawl_seed as seed
import httpx
import params_sample
import pytest
from page_fakes import HTML_TYPE, SITE, PageReply, PageSite, install_pages, page
from robots_fakes import ROBOTS, START, Reply, bad_certificate, crawl_env, install_site

from ai_geo_audit import config
from ai_geo_audit.audits.address import page_path
from ai_geo_audit.audits.models import AuditMode
from ai_geo_audit.crawl.pace import pause_for
from ai_geo_audit.crawl.page_fetch import PageFetch, fetch_page, page_client
from ai_geo_audit.crawl.robots import parse
from ai_geo_audit.crawl.robots_read import read_robots
from ai_geo_audit.crawl.slowdown import STEP_MAX, Answer, Slowdown, answer_of, retry_after

URGENT, ECONOMY = AuditMode.URGENT, AuditMode.ECONOMY
#: Пауза экономного режима первого набора (автоприменение) и потолок задержки по умолчанию.
PAUSE, CEILING = params_sample.ONE.economy_pause_seconds, 10
#: Режим, `Crawl-delay`, ступеней замедления, пауза.
A450 = {
    "economy": (ECONOMY, None, 0, PAUSE),
    "urgent": (URGENT, None, 0, 0.25),
    "urgent-delay-2": (URGENT, 2, 0, 0.25),
    "economy-delay-below": (ECONOMY, PAUSE / 2, 0, PAUSE),
    "economy-delay-0": (ECONOMY, 0, 0, PAUSE),
    "economy-delay-120": (ECONOMY, 120, 0, CEILING),
    "economy-slow-1": (ECONOMY, None, 1, 2 * PAUSE),
    "economy-slow-2": (ECONOMY, None, 2, 4 * PAUSE),
    "economy-slow-5": (ECONOMY, None, 5, CEILING),
    "urgent-delay-2-slow-1": (URGENT, 2, 1, 0.5),
}


@pytest.mark.parametrize(("mode", "delay", "slowdown", "pause"), A450.values(), ids=A450.keys())
def test_a450_pause_by_mode_delay_and_slowdown(
    mode: AuditMode, delay: float | None, slowdown: int, pause: float
) -> None:
    """A450: пауза режима, `Crawl-delay` больше неё — только в экономном режиме (при (б));
    `Crawl-delay: 0` — пауза режима; потолок 10 с; замедление удваивает действующую паузу — в
    срочном при (б) паузу режима."""
    assert 4 * PAUSE < CEILING < 32 * PAUSE, "условие набора: две ступени ниже потолка, пять — выше"
    assert pause_for(mode, delay, slowdown=slowdown) == pause


@pytest.mark.parametrize("params", [params_sample.ONE, params_sample.TWO], ids=["first", "second"])
def test_a909_economy_pause_comes_from_the_process_set(
    monkeypatch: pytest.MonkeyPatch, params: params_sample.Sample
) -> None:
    """A909: пауза экономного режима — из набора процесса, у каждого набора своя; пауза срочного
    режима — прежняя."""
    assert params_sample.ONE.economy_pause_seconds != params_sample.TWO.economy_pause_seconds
    params_sample.use(monkeypatch, params)
    assert (pause_for(ECONOMY), pause_for(URGENT)) == (params.economy_pause_seconds, 0.25)


def test_a450_parsed_overflow_delay_is_the_ceiling() -> None:
    """A450: `economy` с `Crawl-delay` 10 из разбора 400 девяток (A444) — 10 с."""
    body = b"User-agent: *\nCrawl-delay: " + b"9" * 400
    delay = parse(body, crawler="AIGeoAuditBot", ceiling=10).for_crawler().crawl_delay
    assert (delay, pause_for(ECONOMY, delay)) == (10, 10)


async def test_a450_without_robots_delay_stays_and_urgent_keeps_its_pause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A450: `urgent` с `Crawl-delay: 2` и без robots.txt — при (б) 0,25 с: `Crawl-delay` без
    robots.txt остаётся (по вопросу 2) и действует в экономном режиме."""
    crawl_env(monkeypatch, ROBOTS_RETRY_SECONDS="0.1")
    install_site(monkeypatch).serve(ROBOTS, Reply(200, b"User-agent: *\nCrawl-delay: 2\n"))
    record = await read_robots(START, ignore_robots=True)
    delay = record.crawl_delay()
    assert PAUSE < 2, "условие набора"
    assert (delay, pause_for(URGENT, delay), pause_for(ECONOMY, delay)) == (2, 0.25, 2)


def test_three_slowdown_steps_double_three_times(monkeypatch: pytest.MonkeyPatch) -> None:
    """Без номера: `economy`, три ступени замедления — восемь пауз, а не три; потолок задержки
    поднят проверенной копией настроек обхода — её края судит валидация, а не подмена поля, —
    чтобы его не достать ни при одном наборе."""
    raised = config.crawl.model_dump() | {"max_delay_seconds": 60}
    monkeypatch.setattr(config, "crawl", config.CrawlSettings.model_validate(raised))
    assert pause_for(ECONOMY, slowdown=3) == 8 * PAUSE


def test_slowdown_doubles_the_crawl_delay_in_economy() -> None:
    """Без номера: в экономном режиме ступень замедления удваивает действующую паузу — max(режим,
    `Crawl-delay`) ([М]9): `Crawl-delay: 2`, одна ступень — 4 с, а не 2."""
    assert PAUSE < 2, "условие набора"
    assert pause_for(ECONOMY, 2, slowdown=1) == 4


def test_unset_economy_pause_is_refused_by_name_and_the_urgent_mode_needs_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без номера: пауза экономного режима не задана — `pause_for` в экономном режиме —
    `NotSetError` с именем ключа; срочный режим её не читает."""
    params_sample.unset(monkeypatch, params_sample.PAUSE)
    with pytest.raises(config.NotSetError) as refused:
        pause_for(ECONOMY)
    assert "CRAWL_ECONOMY_PAUSE_SECONDS" in str(refused.value)
    assert pause_for(URGENT) == 0.25


@pytest.mark.usefixtures("committed", "redis_url")
@pytest.mark.parametrize("mode", [ECONOMY, URGENT], ids=["economy", "urgent"])
async def test_a1717_pause_between_pages_follows_mode_delay_and_slowdown(
    monkeypatch: pytest.MonkeyPatch, mode: AuditMode
) -> None:
    """A1717: аудит в режиме `mode`, robots.txt с `Crawl-delay: 2`, главная ссылается на шесть
    страниц, `/p1`…`/p3` отвечают 429. Пауза после каждой страницы, кроме последней, —
    `pause_for` с режимом аудита, `Crawl-delay` и действующей ступенью замедления: ступень 0 до
    третьего 429 подряд, дальше 1; отсыпано ровно то, что дал `pause_for`; клиент страниц —
    один на обход аудита."""
    audit = await seed.queued_audit(limit=10, mode=mode.value)
    many = {f"/p{n}": seed.Page(replies=(seed.TOO_MANY,)) for n in (1, 2, 3)}
    robots = "User-agent: *\nCrawl-delay: 2\n"
    site = seed.site(monkeypatch, seed.flat(6) | many, robots=(robots,))
    await seed.run_stage(audit)
    steps = [0, 0, 0, 1, 1, 1]
    assert site.paces == [(mode.value, 2.0, step) for step in steps]
    assert site.slept == [pause_for(mode, 2.0, slowdown=step) for step in steps]
    assert site.clients == 1


BAD, GOOD, NONE = Answer.BAD, Answer.GOOD, Answer.NONE

RUNS = {
    "two bad": ([BAD] * 2, 0, 0),
    "three bad": ([BAD] * 3, 0, 1),
    "five bad": ([BAD] * 5, 0, 1),
    "six bad": ([BAD] * 6, 0, 2),
    "good between bad": ([BAD, BAD, GOOD, BAD, BAD], 0, 0),
    "none between bad": ([BAD, BAD, NONE, BAD], 0, 1),
    "nine good": ([GOOD] * 9, 2, 2),
    "ten good": ([GOOD] * 10, 2, 1),
    "nineteen good": ([GOOD] * 19, 2, 1),
    "twenty good": ([GOOD] * 20, 2, 0),
    "bad between good": ([*[GOOD] * 9, BAD, GOOD], 2, 2),
    "none between good": ([*[GOOD] * 9, NONE, GOOD], 2, 1),
    "good at zero": ([GOOD] * 30, 0, 0),
    "good at zero then bad": ([*[GOOD] * 30, *[BAD] * 3], 0, 1),
}


@pytest.mark.parametrize(("answers", "start", "step"), RUNS.values(), ids=RUNS.keys())
def test_steps_follow_answers_in_a_row(answers: list[Answer], start: int, step: int) -> None:
    """Ступень после ответов подряд, начиная со ступени записи обхода."""
    slowdown = Slowdown(start)
    for answer in answers:
        slowdown.answered(answer)
    assert slowdown.step == step


def test_step_stops_where_the_pause_is_already_at_its_ceiling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Сайт, что отвечает 503 на каждый запрос наибольшего лимита: ступень стоит на `STEP_MAX`,
    пауза считается, а не падает переполнением `2.0 ** ступень`. На `STEP_MAX` и наименьшая пауза
    уже у наибольшего потолка: выше ступень ничего не меняет."""
    slowdown = Slowdown()
    for _ in range(3 * 1100):
        slowdown.answered(BAD)
    assert slowdown.step == STEP_MAX
    monkeypatch.setenv("CRAWL_URGENT_PAUSE_SECONDS", "0.05")
    monkeypatch.setenv("CRAWL_MAX_DELAY_SECONDS", "60")
    monkeypatch.setattr(config, "crawl", config.CrawlSettings())
    assert pause_for("urgent", slowdown=slowdown.step) == 60
    assert pause_for("urgent", slowdown=slowdown.step - 1) < 60


@pytest.mark.parametrize("step", [-1, STEP_MAX + 1])
def test_step_of_the_record_out_of_bounds_is_taken_to_the_edge(step: int) -> None:
    """Ступень записи обхода вне краёв — у ближнего края, а не отказ этапа."""
    assert Slowdown(step).step == min(max(step, 0), STEP_MAX)


CODES = {
    "200": (200, False, GOOD),
    "301": (301, False, GOOD),
    "403": (403, False, GOOD),
    "404": (404, False, GOOD),
    "429": (429, False, BAD),
    "499": (499, False, GOOD),
    "500": (500, False, BAD),
    "503": (503, False, BAD),
    "599": (599, False, BAD),
    "late": (None, True, BAD),
    "late after 200": (200, True, BAD),
    "refused": (None, False, NONE),
}


@pytest.mark.parametrize(("status", "late", "answer"), CODES.values(), ids=CODES.keys())
def test_bad_answers_are_429_5xx_and_late(status: int | None, late: bool, answer: Answer) -> None:
    """Плохие — 429, 5xx и срок; прочий код — хороший: сайт отвечает без перегрузки; без кода и не
    срок (отказ соединения) — не ответ, счёт подряд прежний."""
    assert answer_of(status, late=late) is answer


NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)

VALUES = {
    "seconds": ("5", 5.0),
    "spaces": (" 120 ", 120.0),
    "zero": ("0", None),
    "ten-digits": ("9999999999", 9999999999.0),
    "eleven-digits": ("99999999999", None),
    "negative": ("-5", None),
    "fraction": ("1.5", None),
    "arabic-digits": ("٥", None),
    "date-ahead": ("Tue, 15 Dec 2026 12:00:30 GMT", 30.0),
    "date-now": ("Tue, 15 Dec 2026 12:00:00 GMT", None),
    "date-past": ("Sat, 01 Jan 2000 00:00:00 GMT", None),
    "date-without-zone": ("Tue, 15 Dec 2026 12:00:30 -0000", 30.0),
    "date-other-zone": ("Tue, 15 Dec 2026 15:00:30 +0300", 30.0),
    "date-year-over": ("Fri, 31 Dec 99999 23:59:59 GMT", None),
    "date-year-huge": ("Fri, 31 Dec 99999999999 23:59:59 GMT", None),
    "date-day-over": ("Tue, 35 Dec 2026 12:00:30 GMT", None),
    "words": ("soon", None),
    "empty": ("", None),
}


@pytest.mark.parametrize("case", VALUES)
def test_the_wait_a_site_asks_for(case: str) -> None:
    """Просьба сайта в секундах от «сейчас»; нет её — `None`."""
    value, seconds = VALUES[case]
    assert retry_after([("Content-Type", "text/html"), ("Retry-After", value)], NOW) == seconds


def test_the_first_header_counts_in_any_case() -> None:
    """Имя заголовка — в любом регистре, из двух — первый; без заголовка просьбы нет."""
    assert retry_after([("retry-after", "7"), ("RETRY-AFTER", "9")], NOW) == 7.0
    assert retry_after([], NOW) is None


ROOT = f"{SITE}/"
#: Тело каплей дольше срока ответа: заголовки уже пришли, код — 200.
DRIP = PageReply(headers=(HTML_TYPE,), body=b"x" * 40, piece=1, pause=0.05)

CASES = {
    "site-timeout": (httpx.ReadTimeout("срок"), True),
    "connect-timeout": (httpx.ConnectTimeout("срок"), True),
    "response-deadline": (DRIP, True),
    "address-deadline": (page(delay=0.5), True),
    "refused": (httpx.ConnectError("отказ"), False),
    "certificate": (bad_certificate(), False),
    "busy": (page(status=503), False),
    "read": (page(), False),
}


@pytest.mark.parametrize("case", CASES)
async def test_only_a_deadline_is_late(monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    """Запрос кончился сроком — сайта, ответа или адреса целиком — «срок»; иначе — нет."""
    reply, late = CASES[case]
    if case == "response-deadline":
        # Ниже края проверки настроек — тем же объектом, что читает транспорт, мимо проверки.
        brief = config.crawl.model_copy(update={"deadline_seconds": 0.1})
        monkeypatch.setattr(config, "crawl", brief)
    site: PageSite = install_pages(monkeypatch)
    site.serve(ROOT, reply)
    async with page_client() as client:
        fetched: PageFetch = await fetch_page(
            client,
            ROOT,
            own=lambda url: page_path(url, "site.example"),
            allows=lambda _url: True,
            seconds=0.3,
        )
    assert fetched.late is late
    if case == "response-deadline":
        assert (fetched.status, fetched.reason) == (200, "ответ дольше 0,1 с — оборван")
