"""Ч4.4. Повтор GET при замедлении сайта с подставными часами и транспортом."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, field

import httpx
import pytest
from hang_guard import WATCH, no_hang
from page_fakes import HTML, SITE, PageReply, PageSite, install_pages, moved, page
from robots_fakes import crawl_env
from test_crawl_page_fetch import ROOT, everything, own, unpacked

from ai_geo_audit import config
from ai_geo_audit.crawl import page_fetch
from ai_geo_audit.crawl.page_fetch import PageFetch, PageWaitStoppedError, fetch_page, page_client


@dataclass
class Clock:
    """Секунды ожидания и время отправки каждого запроса без изменения часов asyncio."""

    elapsed: float = 0.0
    sent: list[float] = field(default_factory=list)
    answers: list[httpx.Response] = field(default_factory=list)
    stopped: bool = False
    interrupt: bool = False

    def monotonic(self) -> float:
        return 100.0 + self.elapsed

    def time(self) -> float:
        return 10.0 + self.elapsed

    async def sleep(self, delay: float) -> None:
        assert 0 < delay <= 0.25
        assert self.answers[-1].is_closed
        self.elapsed += delay
        if self.interrupt:
            self.stopped = True

    async def request(self, request: httpx.Request) -> None:
        assert request.method == "GET"
        self.sent.append(self.elapsed)

    async def response(self, response: httpx.Response) -> None:
        self.answers.append(response)


@pytest.fixture(autouse=True)
def watched() -> Iterator[None]:
    with no_hang(WATCH):
        yield


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> PageSite:
    crawl_env(monkeypatch, MAX_DELAY_SECONDS="7", MAX_REDIRECTS="1")
    return install_pages(monkeypatch)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(page_fetch, "monotonic", fake.monotonic)
    monkeypatch.setattr(page_fetch, "time", fake.time)
    monkeypatch.setattr(page_fetch, "sleep", fake.sleep)
    return fake


async def read(clock: Clock, *, seconds: float = 30.0) -> PageFetch:
    async with page_client() as client:
        client.event_hooks["request"].append(clock.request)
        client.event_hooks["response"].append(clock.response)
        return await fetch_page(
            client,
            ROOT,
            own=own,
            allows=everything,
            seconds=seconds,
            pause=1.5,
            stopped=lambda: clock.stopped,
        )


@pytest.mark.parametrize("code", [429, 503])
@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("4", 4.0),
        ("Thu, 01 Jan 1970 00:00:15 GMT", 5.0),
        pytest.param("Thu Jan  1 00:00:15 1970", 5.0, id="asctime-utc"),
        pytest.param("Thu, 01 Jan 1970 00:00:15", 1.5, id="missing-timezone"),
        ("Thu, 01 Jan 1970 00:00:09 GMT", 1.5),
        ("Thu, 01 Jan 1970 00:01:00 GMT", 7.0),
        ("0", 1.5),
        ("1", 1.5),
        ("7", 7.0),
        ("99999", 7.0),
        ("-3", 1.5),
        ("3.5", 1.5),
        ("invalid", 1.5),
        (None, 1.5),
    ],
)
async def test_retry_after_then_success(
    site: PageSite, clock: Clock, code: int, header: str | None, expected: float
) -> None:
    """Первый ответ закрыт до паузы, его тело не прочитано, в копии только успешный ответ."""
    headers = () if header is None else (("Retry-After", header),)
    site.serve(ROOT, PageReply(status=code, headers=headers, body=b"wait"), page())
    fetched = await read(clock)
    assert clock.sent == [0.0, expected]
    assert clock.elapsed == expected
    assert (site.asked(ROOT), site.read[ROOT]) == (2, len(HTML))
    assert [hop.status for hop in fetched.chain] == [code, 200]
    assert (fetched.outcome, fetched.status, fetched.retry) == ("read", 200, False)
    assert unpacked(fetched) == HTML
    assert all(name != "retry-after" for name, _ in fetched.headers)
    assert all(answer.is_closed for answer in clock.answers)


@pytest.mark.parametrize(("first", "second"), [(429, 429), (503, 503), (429, 503), (503, 429)])
async def test_second_refusal_is_final(
    site: PageSite, clock: Clock, first: int, second: int
) -> None:
    site.serve(
        ROOT,
        page(b"first", ("Retry-After", "2"), status=first),
        page(b"second", ("Retry-After", "6"), status=second),
        page(),
    )
    fetched = await read(clock)
    assert clock.sent == [0.0, 2.0]
    assert clock.elapsed == 2.0
    assert (site.asked(ROOT), site.read[ROOT]) == (2, 0)
    assert (fetched.outcome, fetched.status, fetched.retry) == ("error", second, False)
    assert fetched.reason == f"сайт ответил {second}"
    assert [hop.status for hop in fetched.chain] == [first, second]
    assert ("retry-after", "6") in fetched.headers
    assert fetched.copy is None


@pytest.mark.parametrize("code", [404, 500])
async def test_other_errors_never_wait(site: PageSite, clock: Clock, code: int) -> None:
    site.serve(ROOT, page(b"error", ("Retry-After", "4"), status=code), page())
    fetched = await read(clock)
    assert (fetched.outcome, fetched.status, fetched.retry) == ("error", code, False)
    assert (clock.sent, clock.elapsed, site.asked(ROOT)) == ([0.0], 0.0, 1)


async def test_stop_interrupts_wait(site: PageSite, clock: Clock) -> None:
    site.serve(ROOT, page(b"wait", ("Retry-After", "6"), status=429), page())
    clock.interrupt = True
    with pytest.raises(PageWaitStoppedError):
        await read(clock)
    assert (clock.sent, clock.elapsed, site.asked(ROOT)) == ([0.0], 0.25, 1)
    assert clock.answers[0].is_closed


async def test_retry_preserves_redirect_limit(site: PageSite, clock: Clock) -> None:
    assert config.crawl.max_redirects == 1
    site.serve(ROOT, page(status=503), moved("/next"))
    site.serve(f"{SITE}/next", moved("/extra"))
    fetched = await read(clock)
    assert clock.sent == [0.0, 1.5, 1.5]
    assert [hop.status for hop in fetched.chain] == [503, 301, 301]
    assert (fetched.outcome, fetched.reason) == ("redirect", "перенаправлений больше 1")
    assert site.asked(f"{SITE}/extra") == 0


async def test_redirect_target_retries_its_own_address(site: PageSite, clock: Clock) -> None:
    target = f"{SITE}/next"
    site.serve(ROOT, moved("/next"))
    site.serve(target, page(status=429), page())
    fetched = await read(clock)
    assert clock.sent == [0.0, 0.0, 1.5]
    assert (site.asked(ROOT), site.asked(target)) == (1, 2)
    assert (fetched.outcome, fetched.final_url) == ("read", target)
    assert [hop.status for hop in fetched.chain] == [301, 429, 200]


async def test_redirect_does_not_reset_retry_budget(site: PageSite, clock: Clock) -> None:
    target = f"{SITE}/next"
    site.serve(ROOT, page(status=429), moved("/next"))
    site.serve(target, page(status=503), page())
    fetched = await read(clock)
    assert clock.sent == [0.0, 1.5, 1.5]
    assert (site.asked(ROOT), site.asked(target)) == (2, 1)
    assert (fetched.outcome, fetched.status, fetched.retry) == ("error", 503, False)


async def test_transport_failure_on_repeat_does_not_request_a_third_get(
    site: PageSite, clock: Clock
) -> None:
    site.serve(ROOT, page(status=429), httpx.ConnectError("сброс"), page())
    fetched = await read(clock)
    assert clock.sent == [0.0, 1.5]
    assert (fetched.outcome, fetched.status, fetched.retry) == ("failed", None, False)
    assert site.asked(ROOT) == 2


async def test_page_deadline_includes_retry_wait(
    site: PageSite, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    waiting = asyncio.Event()

    async def blocked_sleep(delay: float) -> None:
        assert delay > 0
        assert clock.answers[-1].is_closed
        waiting.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(page_fetch, "sleep", blocked_sleep)
    site.serve(ROOT, page(status=503), page())
    fetched = await read(clock, seconds=0.3)
    assert waiting.is_set()
    assert (fetched.outcome, fetched.retry) == ("failed", False)
    assert fetched.reason == "адрес дольше 0,3 с с перенаправлениями — оборван"
    assert (clock.sent, site.asked(ROOT)) == ([0.0], 1)
