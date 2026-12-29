"""Запрос страницы (A770–A781): исход по коду, типу и классу ошибки; шаги перенаправлений — свои,
цель судится до запроса; цикл и предел; тело HTML под потолком и копия gzip, тело ошибки и не-HTML
не читается; сроки ответа и адреса; куки не хранятся; заголовки последнего ответа — парами. Сайт —
подмена внутреннего транспорта клиента защиты Ч4.1а; `own` — нормализатор аудита для
`site.example`; `allows` — «всё можно», если тест не сказал иного; срок адреса — настройка обхода.
Каждый тест — под сторожем `WATCH` с.

Сверх примеров — без номера: значение целиком на цепочке перенаправлений; адрес не страницы — без
пути; ровно предел перенаправлений — цель запрошена; `Location` с одним якорем — цикл; цель второго
шага — чужая или закрытая robots.txt; относительный `Location` — от адреса своего шага; тело ровно
в потолок — не «обрезана»; срок адреса держит и тело последнего ответа; копия без отметки времени;
срок адреса — аргументом без умолчания; последний запрос без ответа — код и заголовки пусты, ответ
шага — в цепочке; протокольная ошибка — «повтор поможет», как у robots.txt."""

from __future__ import annotations

import gzip
import inspect
import json
import socket
import zlib
from collections.abc import Callable, Iterator
from dataclasses import replace

import httpx
import pytest
from hang_guard import WATCH, no_hang
from page_fakes import (
    HTML,
    HTML_TYPE,
    MIB,
    SITE,
    Header,
    PageReply,
    PageSite,
    install_pages,
    moved,
    page,
    zero_gzip,
)
from robots_fakes import bad_certificate, crawl_env

from ai_geo_audit import config
from ai_geo_audit.audits.address import PageRefusal, page_path
from ai_geo_audit.crawl.page_fetch import Hop, PageFetch, fetch_page, page_client
from ai_geo_audit.crawl.robots_read import CERTIFICATE, bot_headers

ROOT = f"{SITE}/"
#: Тот же сайт для нормализатора аудита — с `www`; поддомен — чужой сайт.
WWW_SITE = SITE.replace("://", "://www.")
BLOG = SITE.replace("://", "://blog.")
WWW = f"{WWW_SITE}/new?x=1"
CANONICAL = '<https://site.example/>; rel="canonical"'
#: Имя и пароль перед хостом: адрес с ними собирается в тесте.
USERINFO = "name:word"
#: Тело каплей: по байту каждые 50 мс, 2 с целиком.
DRIP = PageReply(headers=(HTML_TYPE,), body=b"x" * 40, piece=1, pause=0.05)
#: Задержка до заголовков у каждого шага цепочки, что дольше срока адреса.
STEP = 0.12


@pytest.fixture(autouse=True)
def watched() -> Iterator[None]:
    """Каждый тест модуля — под сторожем `WATCH` с: зависший шаг или тело падает своей причиной."""
    with no_hang(WATCH):
        yield


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> PageSite:
    """Сайт и настройки обхода по умолчанию."""
    crawl_env(monkeypatch)
    return install_pages(monkeypatch)


@pytest.fixture
def short(site: PageSite, monkeypatch: pytest.MonkeyPatch) -> PageSite:
    """Сайт со сроком ответа 0,2 с: он ниже края проверки настроек, поэтому — тем же объектом
    настроек, что читает транспорт, мимо проверки."""
    briefer = config.crawl.model_copy(update={"deadline_seconds": 0.2})
    monkeypatch.setattr(config, "crawl", briefer)
    return site


def own(url: str) -> str | PageRefusal:
    """Путь своей страницы `site.example` или причина отказа."""
    return page_path(url, "site.example")


def everything(url: str) -> bool:
    """robots.txt разрешает всё."""
    return True


def not_closed(url: str) -> bool:
    """robots.txt закрывает `/closed/`."""
    return not httpx.URL(url).path.startswith("/closed/")


async def fetch(
    target: str, *, allows: Callable[[str], bool] = everything, seconds: float | None = None
) -> PageFetch:
    """Запрос пути `site.example` или адреса целиком новым клиентом страниц; срок адреса —
    настройка обхода, если не дан."""
    url = target if "://" in target else SITE + target
    limit = config.crawl.page_seconds if seconds is None else seconds
    async with page_client() as client:
        return await fetch_page(client, url, own=own, allows=allows, seconds=limit)


def hops(fetched: PageFetch) -> list[tuple[str | None, int, str | None]]:
    """Цепочка коротко: путь, код и `Location` каждого ответа."""
    return [(hop.path, hop.status, hop.location) for hop in fetched.chain]


def unpacked(fetched: PageFetch) -> bytes:
    """Копия, распакованная; копии нет — тест падает."""
    assert fetched.copy is not None
    return gzip.decompress(fetched.copy)


def first_type(accept: str) -> str:
    """Первый тип `Accept` без параметров."""
    return accept.partition(",")[0].partition(";")[0].strip()


def timeless(fetched: PageFetch) -> PageFetch:
    """Значение без секунд: их судят неравенства, а не равенство."""
    chain = tuple(replace(hop, seconds=0.0) for hop in fetched.chain)
    return replace(fetched, chain=chain, seconds=0.0, final_seconds=0.0)


def inflate_error(data: bytes) -> str:
    """Текст zlib у битого gzip: его отказ защиты несёт после двоеточия."""
    try:
        zlib.decompressobj(zlib.MAX_WBITS | 16).decompress(data)
    except zlib.error as error:
        return str(error)
    raise AssertionError("битый gzip распаковался")


def serve_chain(site: PageSite) -> None:
    """`/old` — 301 на `/mid`, `/mid` — 302 на `www` с запросом и якорем, там страница."""
    site.serve(f"{SITE}/old", moved("/mid"))
    site.serve(f"{SITE}/mid", moved(f"{WWW}#f", status=302))
    site.serve(WWW, page())


async def test_a770_read_page_is_recorded_with_headers_and_copy(site: PageSite) -> None:
    """A770: страница с `X-Robots-Tag` и `Link` — «прочитана», код 200, адрес последнего запроса —
    адрес запроса, оба пути — `/`; цепочка — один ответ без `Location`; заголовки — парами по
    порядку; копия распаковывается в тело побайтно, байт тела — его длина, не «обрезана»; секунды
    всего ≥ секунд последнего запроса ≥ секунд до заголовков ≥ 0; запрос — один, под открытым
    именем, `Accept` — HTML первым, без `Cookie` и `Accept-Language`."""
    site.serve(ROOT, page(HTML, HTML_TYPE, ("X-Robots-Tag", "noindex"), ("Link", CANONICAL)))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.status) == ("read", 200)
    assert (fetched.url, fetched.path, fetched.final_url, fetched.final_path) == (
        ROOT,
        "/",
        ROOT,
        "/",
    )
    assert [(hop.url, hop.path, hop.status, hop.location) for hop in fetched.chain] == [
        (ROOT, "/", 200, None)
    ]
    assert fetched.headers == (
        ("content-type", "text/html; charset=utf-8"),
        ("x-robots-tag", "noindex"),
        ("link", CANONICAL),
        ("content-length", str(len(HTML))),
    )
    assert unpacked(fetched) == HTML
    assert (fetched.body_bytes, fetched.truncated) == (len(HTML), False)
    assert fetched.seconds >= fetched.final_seconds >= fetched.chain[0].seconds >= 0
    [sent] = site.requests
    assert sent.headers["User-Agent"] == bot_headers()["User-Agent"]
    assert first_type(sent.headers["Accept"]) == "text/html"
    assert "cookie" not in sent.headers
    assert "accept-language" not in sent.headers


async def test_a771_redirects_inside_the_site_are_own_steps(site: PageSite) -> None:
    """A771: `/old` — 301 на `/mid`, `/mid` — 302 на `www` с запросом и якорем, там 200 —
    «прочитана», адрес последнего запроса — без якоря, его путь — `/new?x=1`; цепочка — три ответа
    с `Location` как дан; секунды последнего запроса ≤ секунд всего; каждый адрес — один запрос."""
    serve_chain(site)
    fetched = await fetch("/old")
    assert (fetched.outcome, fetched.final_url, fetched.final_path) == ("read", WWW, "/new?x=1")
    assert hops(fetched) == [
        ("/old", 301, "/mid"),
        ("/mid", 302, f"{WWW}#f"),
        ("/new?x=1", 200, None),
    ]
    assert fetched.final_seconds <= fetched.seconds
    assert [site.asked(url) for url in (f"{SITE}/old", f"{SITE}/mid", WWW)] == [1, 1, 1]


async def test_a771_scheme_change_on_the_same_path_is_read(site: PageSite) -> None:
    """A771, второй случай: `http://site.example/` — 301 на `https://site.example/`, там 200 —
    «прочитана», цепочка — два ответа с путём `/`, путь последнего запроса — `/`."""
    site.serve("http://site.example/", moved(ROOT))
    site.serve(ROOT, page())
    fetched = await fetch("http://site.example/")
    assert (fetched.outcome, fetched.final_path) == ("read", "/")
    assert [hop.path for hop in fetched.chain] == ["/", "/"]


#: A772: ответ `/` и причина конца «перенаправление» — по порядку примера.
A772 = {
    "other-site": (moved("https://other.example/x", status=302), "на чужой сайт"),
    "subdomain": (moved(f"{BLOG}/", status=302), "на чужой сайт"),
    "robots": (moved("/closed/a", status=302), "на путь, закрытый robots.txt"),
    "scheme": (moved("ftp://site.example/f", status=302), "не на страницу сайта: scheme"),
    "port": (moved("https://site.example:8443/", status=302), "не на страницу сайта: port"),
    "credentials": (
        moved(f"https://{USERINFO}@site.example/", status=302),
        "не на страницу сайта: credentials",
    ),
    "no-location": (moved(None), "без Location"),
    "bad-location": (moved("http://["), "негодный адрес перенаправления"),
    "300": (moved("/x", status=300), "код 300 дальше не ведёт"),
    "304": (moved(None, status=304), "код 304 дальше не ведёт"),
}


@pytest.mark.parametrize(("reply", "reason"), A772.values(), ids=A772.keys())
async def test_a772_redirect_out_of_the_site_ends_without_a_request(
    site: PageSite, reply: PageReply, reason: str
) -> None:
    """A772: цель на чужом сайте и на поддомене, на пути, закрытом robots.txt, не на страницу сайта
    (схема, порт, имя и пароль), без `Location`, негодный `Location`, коды 300 и 304 — у каждого
    «перенаправление» с причиной, цепочка — один ответ, к цели — ни одного запроса, копии нет."""
    site.serve(ROOT, reply)
    fetched = await fetch("/", allows=not_closed)
    assert (fetched.outcome, fetched.reason) == ("redirect", reason)
    assert [hop.status for hop in fetched.chain] == [reply.status]
    assert (len(site.requests), fetched.copy) == (1, None)


async def test_a773_cycle_through_a_fragment_ends_before_a_second_request(site: PageSite) -> None:
    """A773: `/a` — 301 на `/b`, `/b` — 301 на `/a#top` — «перенаправление», «цикл
    перенаправлений», цепочка — два ответа, `/a` запрошен один раз."""
    site.serve(f"{SITE}/a", moved("/b"))
    site.serve(f"{SITE}/b", moved("/a#top"))
    fetched = await fetch("/a")
    assert (fetched.outcome, fetched.reason) == ("redirect", "цикл перенаправлений")
    assert [hop.path for hop in fetched.chain] == ["/a", "/b"]
    assert site.asked(f"{SITE}/a") == 1


async def test_a773_redirects_over_the_limit_end_without_the_next_request(site: PageSite) -> None:
    """A773, второй случай: `/r0` … `/r<предел>` — 301 каждый на следующий — «перенаправление»,
    «перенаправлений больше <предел>», цепочка — на ответ длиннее предела, следующий адрес не
    запрошен."""
    limit = config.crawl.max_redirects
    for step in range(limit + 1):
        site.serve(f"{SITE}/r{step}", moved(f"/r{step + 1}"))
    fetched = await fetch("/r0")
    assert (fetched.outcome, fetched.reason) == ("redirect", f"перенаправлений больше {limit}")
    assert len(fetched.chain) == limit + 1
    assert site.asked(f"{SITE}/r{limit + 1}") == 0


async def test_a773_empty_location_is_as_without_it(site: PageSite) -> None:
    """A773, третий случай: 301 с пустым `Location` — «перенаправление», «без Location»."""
    site.serve(ROOT, moved(""))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.reason, len(site.requests)) == ("redirect", "без Location", 1)


@pytest.mark.parametrize("code", [404, 410, 403, 429, 500, 503, 600])
async def test_a774_error_answer_is_recorded_without_its_body(site: PageSite, code: int) -> None:
    """A774: 404, 410, 403, 429, 500, 503 и 600 с телом в 1 МиБ — «ошибка ответа», код как дан,
    заголовки записаны, тело не прочитано ни байтом, копии нет."""
    site.serve(ROOT, page(bytes(MIB), status=code))
    fetched = await fetch("/")
    expected_requests = 2 if code in (429, 503) else 1
    assert site.asked(ROOT) == expected_requests
    assert [hop.status for hop in fetched.chain] == [code] * expected_requests
    assert not fetched.retry
    assert (fetched.outcome, fetched.status) == ("error", code)
    assert fetched.headers == (
        ("content-type", "text/html; charset=utf-8"),
        ("content-length", str(MIB)),
    )
    assert (site.read[ROOT], fetched.body_bytes, fetched.copy) == (0, 0, None)


async def test_a775_not_html_is_recorded_without_its_body(site: PageSite) -> None:
    """A775: ответ `application/pdf` — «не HTML», тело не прочитано ни байтом, копии нет."""
    site.serve(ROOT, page(b"%PDF-1.7", ("Content-Type", "application/pdf")))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.status) == ("not_html", httpx.codes.OK)
    assert (site.read[ROOT], fetched.body_bytes, fetched.copy) == (0, 0, None)


CP1251 = "<html><body>Привет</body></html>".encode("cp1251")
#: A775: ответы, что читаются как HTML.
A775 = {
    "no-type": PageReply(body=HTML),
    "cp1251": PageReply(
        headers=(("Content-Type", "text/html; charset=windows-1251"),), body=CP1251
    ),
    "xhtml": PageReply(headers=(("Content-Type", "application/xhtml+xml"),), body=HTML),
    "upper-case": PageReply(headers=(("Content-Type", "TEXT/HTML"),), body=HTML),
}


@pytest.mark.parametrize("reply", A775.values(), ids=A775.keys())
async def test_a775_html_is_read_as_it_came(site: PageSite, reply: PageReply) -> None:
    """A775: ответ без `Content-Type`, HTML в cp1251, `application/xhtml+xml` и `TEXT/HTML` —
    «прочитана», копия — байты тела как пришли: cp1251 не перекодирован."""
    site.serve(ROOT, reply)
    fetched = await fetch("/")
    assert (fetched.outcome, unpacked(fetched)) == ("read", reply.body)


async def test_a776_bad_certificate_is_a_finding_without_a_second_request(site: PageSite) -> None:
    """A776: ошибка проверки сертификата — «не прочитана», «сертификат не прошёл проверку»,
    `cause` — «сертификат», без повтора; запрос один, транспорт один — с проверкой."""
    site.serve(ROOT, bad_certificate())
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.reason, fetched.cause, fetched.retry) == (
        "failed",
        "сертификат не прошёл проверку",
        CERTIFICATE,
        False,
    )
    assert (len(site.requests), site.verify) == (1, [True])


async def test_a776_bad_certificate_after_a_redirect_keeps_the_chain(site: PageSite) -> None:
    """A776, второй случай: `http://site.example/` — 301 на `https://site.example/`, там ошибка
    сертификата — «не прочитана», `cause` — «сертификат», без повтора; цепочка — один ответ 301,
    адрес последнего запроса — `https://site.example/`, к нему запрос один."""
    site.serve("http://site.example/", moved(ROOT))
    site.serve(ROOT, bad_certificate())
    fetched = await fetch("http://site.example/")
    assert (fetched.outcome, fetched.reason, fetched.cause, fetched.retry) == (
        "failed",
        "сертификат не прошёл проверку",
        CERTIFICATE,
        False,
    )
    assert ([hop.status for hop in fetched.chain], fetched.final_url) == ([301], ROOT)
    assert site.asked(ROOT) == 1


async def test_a777_name_leading_inside_is_refused_without_retry(site: PageSite) -> None:
    """A777: имя `site.example` ведёт на `10.0.0.1` — «не прочитана», причина — текстом защиты,
    без повтора; к внутреннему адресу запроса нет."""
    site.dns.answers["site.example"] = ["10.0.0.1"]
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.reason, fetched.retry) == (
        "failed",
        "имя site.example ведёт на внутренний адрес 10.0.0.1",
        False,
    )
    assert site.requests == []


async def test_a777_reset_connection_asks_for_a_retry(site: PageSite) -> None:
    """A777: сбой соединения — «не прочитана», причина — текст ошибки, «повтор поможет»."""
    site.serve(ROOT, httpx.ConnectError("соединение сброшено"))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.reason, fetched.retry) == (
        "failed",
        "соединение сброшено",
        True,
    )


async def test_a777_unresolved_name_asks_for_a_retry(site: PageSite) -> None:
    """A777: имя не распознаётся — «не прочитана», причина — текстом защиты, «повтор поможет»."""
    site.dns.answers["site.example"] = socket.gaierror(socket.EAI_NONAME, "имя не найдено")
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.reason, fetched.retry) == (
        "failed",
        "имя site.example не распознаётся — страница не открыта",
        True,
    )
    assert site.requests == []


async def test_a778_drip_body_is_cut_at_the_response_deadline(short: PageSite) -> None:
    """A778: тело каплей при сроке ответа 0,2 с — «не прочитана», код 200 и заголовки записаны,
    «ответ дольше 0,2 с — оборван», «повтор поможет», копии нет."""
    short.serve(ROOT, DRIP)
    fetched = await fetch("/", seconds=0.3)
    assert (fetched.outcome, fetched.status, fetched.reason, fetched.retry, fetched.copy) == (
        "failed",
        200,
        "ответ дольше 0,2 с — оборван",
        True,
        None,
    )
    assert ("content-type", "text/html; charset=utf-8") in fetched.headers


async def test_a778_chain_longer_than_the_address_deadline_is_cut(short: PageSite) -> None:
    """A778, второй случай: 301 → 301 → 200, каждый ответ под сроком ответа, вся цепочка — дольше
    срока адреса 0,3 с — «не прочитана», «адрес дольше 0,3 с с перенаправлениями — оборван»,
    «повтор поможет»; цепочка — полученные ответы."""
    short.serve(ROOT, moved("/m", delay=STEP))
    short.serve(f"{SITE}/m", moved("/n", delay=STEP))
    short.serve(f"{SITE}/n", page(delay=STEP))
    fetched = await fetch("/", seconds=0.3)
    assert (fetched.outcome, fetched.reason, fetched.retry) == (
        "failed",
        "адрес дольше 0,3 с с перенаправлениями — оборван",
        True,
    )
    assert [hop.url for hop in fetched.chain] == short.answered


async def test_a779_body_over_the_cap_is_cut_and_marked(site: PageSite) -> None:
    """A779: HTML на МиБ длиннее потолка ответа — «прочитана», «обрезана», байт тела — потолок,
    копия распаковывается в начало тела длиной в потолок."""
    limit = config.crawl.max_response_bytes
    body = b"x" * (limit + MIB)
    site.serve(ROOT, page(body))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.truncated, fetched.body_bytes) == ("read", True, limit)
    assert unpacked(fetched) == body[:limit]


async def test_a779_gzip_bomb_is_cut_at_the_cap(site: PageSite) -> None:
    """A779: тело gzip, распакованное — 100 МиБ нулей, — «прочитана», «обрезана», байт тела —
    потолок, копия — нули длиной в потолок."""
    limit = config.crawl.max_response_bytes
    bomb = zero_gzip(100 * MIB)
    site.serve(ROOT, page(bomb, HTML_TYPE, ("Content-Encoding", "gzip")))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.truncated, fetched.body_bytes) == ("read", True, limit)
    assert unpacked(fetched) == bytes(limit)


BROKEN = b"not gzip at all"
#: A779: сжатие, которое защита не распаковывает, и текст её отказа.
A779 = {
    "br": (
        page(b"\x0b\x02\x80", HTML_TYPE, ("Content-Encoding", "br")),
        f"сайт сжал ответ {ROOT} в «br»: такое сжатие не просили и распаковать с пределом не можем",
    ),
    "broken-gzip": (
        page(BROKEN, HTML_TYPE, ("Content-Encoding", "gzip")),
        f"сжатый ответ (gzip) не распаковывается: {inflate_error(BROKEN)}",
    ),
}


@pytest.mark.parametrize(("reply", "reason"), A779.values(), ids=A779.keys())
async def test_a779_body_that_does_not_unpack_is_not_read(
    site: PageSite, reply: PageReply, reason: str
) -> None:
    """A779: `Content-Encoding: br` с непустым телом и битый gzip — «не прочитана», причина —
    текстом защиты, без повтора."""
    site.serve(ROOT, reply)
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.reason, fetched.retry) == ("failed", reason, False)


async def test_a780_cookies_are_neither_kept_nor_sent(site: PageSite) -> None:
    """A780: `/` — 302 на `/check` с `Set-Cookie`, `/check` — 302 на `/` — «перенаправление»,
    «цикл перенаправлений»; запрос `/check` — без `Cookie`, следующий запрос `/b` тем же клиентом —
    тоже."""
    site.serve(ROOT, moved("/check", ("Set-Cookie", "s=1"), status=302))
    site.serve(f"{SITE}/check", moved("/", status=302))
    site.serve(f"{SITE}/b", page())
    seconds = config.crawl.page_seconds
    async with page_client() as client:
        first = await fetch_page(client, ROOT, own=own, allows=everything, seconds=seconds)
        await fetch_page(client, f"{SITE}/b", own=own, allows=everything, seconds=seconds)
    assert (first.outcome, first.reason) == ("redirect", "цикл перенаправлений")
    assert "cookie" not in site.sent_to(f"{SITE}/check").headers
    assert "cookie" not in site.sent_to(f"{SITE}/b").headers


#: A781: заголовки как на сети — повторы и байт 0xE9 вне UTF-8.
SENT: tuple[Header, ...] = (
    HTML_TYPE,
    ("Set-Cookie", "a=1; Path=/"),
    ("Link", "</a.css>; rel=preload"),
    ("Set-Cookie", "b=2; Path=/"),
    ("Link", CANONICAL),
    ("X-Name", b"caf\xe9"),
    ("X-Robots-Tag", "noindex"),
)


async def test_a781_headers_are_pairs_in_order_with_repeats(site: PageSite) -> None:
    """A781: два `Set-Cookie`, два `Link`, `X-Name` с байтом 0xE9, `X-Robots-Tag` — пары по
    порядку с повторами, имена строчными, `x-name` — `café`: блок не UTF-8 читается latin-1, как у
    httpx; пары переживают круг через JSON без потерь."""
    site.serve(ROOT, page(HTML, *SENT))
    fetched = await fetch("/")
    expected = (
        ("content-type", "text/html; charset=utf-8"),
        ("set-cookie", "a=1; Path=/"),
        ("link", "</a.css>; rel=preload"),
        ("set-cookie", "b=2; Path=/"),
        ("link", CANONICAL),
        ("x-name", "café"),
        ("x-robots-tag", "noindex"),
        ("content-length", str(len(HTML))),
    )
    assert fetched.headers == expected
    assert [tuple(pair) for pair in json.loads(json.dumps(fetched.headers))] == list(expected)


async def test_value_whole_after_redirects(site: PageSite) -> None:
    """Значение целиком на цепочке `/old` → `/mid` → `www`, без секунд: адрес и путь запроса,
    последнего запроса и каждого ответа; заголовки, байт тела и копия — последнего ответа; причины,
    `cause` и «повтор поможет» нет."""
    serve_chain(site)
    fetched = await fetch("/old")
    assert timeless(fetched) == PageFetch(
        url=f"{SITE}/old",
        path="/old",
        final_url=WWW,
        final_path="/new?x=1",
        status=200,
        outcome="read",
        reason="",
        cause=None,
        chain=(
            Hop(url=f"{SITE}/old", path="/old", status=301, location="/mid", seconds=0.0),
            Hop(url=f"{SITE}/mid", path="/mid", status=302, location=f"{WWW}#f", seconds=0.0),
            Hop(url=WWW, path="/new?x=1", status=200, location=None, seconds=0.0),
        ),
        headers=(("content-type", "text/html; charset=utf-8"), ("content-length", str(len(HTML)))),
        seconds=0.0,
        final_seconds=0.0,
        body_bytes=len(HTML),
        truncated=False,
        copy=fetched.copy,
        retry=False,
    )
    assert unpacked(fetched) == HTML


async def test_address_not_a_page_has_no_path(site: PageSite) -> None:
    """Адрес не страницы сайта — без пути: у запроса, последнего запроса и ответа."""
    site.serve("https://site.example:8443/", page())
    fetched = await fetch("https://site.example:8443/")
    assert (fetched.outcome, fetched.path, fetched.final_path) == ("read", None, None)
    assert [hop.path for hop in fetched.chain] == [None]


async def test_redirects_up_to_the_limit_reach_the_target(site: PageSite) -> None:
    """Ровно предел перенаправлений — цель запрошена: «прочитана», цепочка — на ответ длиннее
    предела."""
    limit = config.crawl.max_redirects
    for step in range(limit):
        site.serve(f"{SITE}/r{step}", moved(f"/r{step + 1}"))
    site.serve(f"{SITE}/r{limit}", page())
    fetched = await fetch("/r0")
    assert (fetched.outcome, len(fetched.chain)) == ("read", limit + 1)
    assert site.asked(f"{SITE}/r{limit}") == 1


async def test_location_with_only_a_fragment_is_a_cycle(site: PageSite) -> None:
    """`Location: #x` — та же страница: «цикл перенаправлений», запрос один."""
    site.serve(ROOT, moved("#x"))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.reason, len(site.requests)) == (
        "redirect",
        "цикл перенаправлений",
        1,
    )


#: Цель второго шага и причина конца.
SECOND = {
    "foreign": ("https://other.example/x", "на чужой сайт"),
    "robots": ("/closed/b", "на путь, закрытый robots.txt"),
}


@pytest.mark.parametrize(("location", "reason"), SECOND.values(), ids=SECOND.keys())
async def test_second_step_target_is_judged_before_its_request(
    site: PageSite, location: str, reason: str
) -> None:
    """Цель второго шага судится, как первого: конец с причиной, цепочка — два ответа, к цели — ни
    одного запроса."""
    site.serve(f"{SITE}/old", moved("/mid"))
    site.serve(f"{SITE}/mid", moved(location, status=302))
    fetched = await fetch("/old", allows=not_closed)
    assert (fetched.outcome, fetched.reason) == ("redirect", reason)
    assert (len(fetched.chain), len(site.requests)) == (2, 2)


async def test_relative_location_is_joined_to_its_own_step(site: PageSite) -> None:
    """Относительный `Location` — от адреса своего шага, а не запроса: `/x/` — 301 на `/d/`
    сайта с `www`, там 301 на `e` — цель `/d/e` сайта с `www`."""
    site.serve(f"{SITE}/x/", moved(f"{WWW_SITE}/d/"))
    site.serve(f"{WWW_SITE}/d/", moved("e"))
    site.serve(f"{WWW_SITE}/d/e", page())
    fetched = await fetch("/x/")
    assert (fetched.outcome, fetched.final_url, fetched.final_path) == (
        "read",
        f"{WWW_SITE}/d/e",
        "/d/e",
    )


async def test_body_exactly_at_the_cap_is_whole(site: PageSite) -> None:
    """Тело ровно в потолок ответа — не «обрезана»: отметку ставит транспорт, а не длина тела."""
    limit = config.crawl.max_response_bytes
    site.serve(ROOT, page(b"x" * limit))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.truncated, fetched.body_bytes) == ("read", False, limit)


async def test_address_deadline_holds_the_last_body(site: PageSite) -> None:
    """Срок адреса держит и тело последнего ответа: капля под сроком ответа, но дольше срока адреса
    — «не прочитана», причина — срок адреса, «повтор поможет», копии нет."""
    site.serve(ROOT, DRIP)
    fetched = await fetch("/", seconds=0.3)
    assert (fetched.outcome, fetched.reason, fetched.retry, fetched.copy) == (
        "failed",
        "адрес дольше 0,3 с с перенаправлениями — оборван",
        True,
        None,
    )


async def test_copy_has_no_timestamp(site: PageSite) -> None:
    """Копия gzip — без отметки времени: поле времени заголовка — нули."""
    site.serve(ROOT, page())
    fetched = await fetch("/")
    assert fetched.copy is not None
    assert (fetched.copy[:2], fetched.copy[4:8]) == (b"\x1f\x8b", bytes(4))


def test_address_deadline_has_no_default() -> None:
    """Срок адреса — только аргументом по имени, без умолчания: срок даёт вызывающий."""
    seconds = inspect.signature(fetch_page).parameters["seconds"]
    assert (seconds.kind, seconds.default) == (
        inspect.Parameter.KEYWORD_ONLY,
        inspect.Parameter.empty,
    )


async def test_last_request_without_an_answer_has_no_code_or_headers(site: PageSite) -> None:
    """Последний запрос без ответа — кода и заголовков нет: своего ответа у страницы нет, ответ
    шага остаётся в цепочке."""
    site.serve("http://site.example/", moved(ROOT, ("X-Step", "1")))
    site.serve(ROOT, bad_certificate())
    fetched = await fetch("http://site.example/")
    assert (fetched.status, fetched.headers, len(fetched.chain)) == (None, (), 1)


async def test_protocol_error_asks_for_a_retry(site: PageSite) -> None:
    """Протокольная ошибка ответа — «не прочитана», причина — текст ошибки, «повтор поможет»: у
    страниц и у robots.txt одно правило."""
    site.serve(ROOT, httpx.RemoteProtocolError("заголовки ответа не разобраны"))
    fetched = await fetch("/")
    assert (fetched.outcome, fetched.reason, fetched.retry) == (
        "failed",
        "заголовки ответа не разобраны",
        True,
    )
