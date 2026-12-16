"""Спешка обхода по ответам сайта (Ч4.5) — без базы. Ступени замедления (К15): три плохих ответа
подряд — вверх, десять хороших подряд — вниз, отказ соединения — не ответ; сам обход — A1725
(`test_crawl_health.py`). `Retry-After` — секунды и дата HTTP, негодное и прошедшее — просьбы нет.
Признак «срок»: срок сайта и срок адреса — «срок», отказ соединения, негодный сертификат и любой
ответ — нет."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from page_fakes import HTML_TYPE, SITE, PageReply, PageSite, install_pages, page
from robots_fakes import bad_certificate

from ai_geo_audit import config
from ai_geo_audit.audits.address import page_path
from ai_geo_audit.crawl.pace import pause_for
from ai_geo_audit.crawl.page_fetch import PageFetch, fetch_page, page_client
from ai_geo_audit.crawl.retry_after import retry_after
from ai_geo_audit.crawl.slowdown import STEP_MAX, Answer, Slowdown, answer_of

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
