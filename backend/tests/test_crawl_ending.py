"""Конец обхода (Ч4.5): вид и слова по тому, что обход видел, и порядок причин. Слова — здесь
литералами: их увидит клиент; вид — для кода: `whole` — только без единой другой причины (Р20).
Хост чужого сайта, куда ведёт главная, — каноном (`address.page_host`)."""

from __future__ import annotations

import pytest
from frontier_site import START, Robots, a, crawl, own

from ai_geo_audit.audits.address import page_host
from ai_geo_audit.crawl.ending import NOT_BEGUN, End, EndKind, Seen, end_of
from ai_geo_audit.crawl.frontier import Frontier
from ai_geo_audit.crawl.links import page_links

AWAY = "elsewhere.test"
DOWN = End(EndKind.DOWN, "собрано частично: сайт недоступен", None)
CLOSED = End(EndKind.ROBOTS, "собрано частично: robots.txt закрывает сайт", None)
LATE = End(EndKind.TIME, "собрано частично: срок режима", None)
BOUNDS = End(EndKind.BOUNDS, "собрано частично: пределы очереди", None)
NO_LINKS = End(EndKind.NO_LINKS, "собрано частично: ссылки записанной страницы не получены", None)
WHOLE = End(EndKind.WHOLE, "сайт целиком", None)
LIMIT = End(EndKind.LIMIT, "лимит 5", None)

CASES = {
    "whole": (Seen(written=3, read=1), WHOLE),
    "limit": (Seen(written=5, read=5, queue="лимит 5"), LIMIT),
    "bounds": (Seen(written=3, read=3, queue="пределы очереди"), BOUNDS),
    "late": (Seen(written=3, read=3, late=True), LATE),
    "links-lost": (Seen(written=3, read=3, links_lost=True), NO_LINKS),
    "down": (Seen(written=1, read=0), DOWN),
    "elsewhere": (
        Seen(written=1, read=0, away=AWAY),
        End(EndKind.ELSEWHERE, "собрано частично: главная ведёт на другой сайт", AWAY),
    ),
    "elsewhere-no-host": (
        Seen(written=1, read=0, away=""),
        End(EndKind.ELSEWHERE, "собрано частично: главная ведёт на другой сайт", None),
    ),
    "closed": (Seen(written=0, read=0), CLOSED),
    # Порядок причин: первая названная сильнее.
    "late-before-first-page": (Seen(written=0, read=0, late=True), LATE),
    "down-over-late": (Seen(written=1, read=0, late=True), DOWN),
    "down-over-limit": (Seen(written=5, read=0, queue="лимит 5"), DOWN),
    "down-over-bounds": (Seen(written=3, read=0, queue="пределы очереди"), DOWN),
    "down-over-links-lost": (Seen(written=3, read=0, links_lost=True), DOWN),
    "late-over-links-lost": (Seen(written=3, read=3, late=True, links_lost=True), LATE),
    "limit-over-links-lost": (
        Seen(written=5, read=5, queue="лимит 5", links_lost=True),
        LIMIT,
    ),
    "bounds-over-links-lost": (
        Seen(written=3, read=3, queue="пределы очереди", links_lost=True),
        BOUNDS,
    ),
    "away-of-a-read-site": (Seen(written=3, read=2, away=AWAY), WHOLE),
}


@pytest.mark.parametrize("case", CASES)
def test_the_end_names_what_the_crawl_saw(case: str) -> None:
    """Вид, слова и деталь — по случаю; деталь есть только у «главная ведёт на другой сайт»."""
    seen, end = CASES[case]
    assert end_of(seen) == end


def test_every_kind_has_its_case_and_its_value_in_the_table() -> None:
    """Виды конца — восемь, значения — те, что читает граф ссылок; у каждого есть случай выше."""
    values = ["whole", "limit", "bounds", "time", "down", "elsewhere", "robots", "no_links"]
    assert [kind.value for kind in EndKind] == values
    assert {end.kind for _seen, end in CASES.values()} == set(EndKind)


def test_a_crawl_that_never_began_is_a_site_that_does_not_answer() -> None:
    """robots.txt «не прочитан» — «сайт недоступен», а не «robots.txt закрывает сайт»."""
    assert NOT_BEGUN == DOWN


def queue_end(limit: int, links: int) -> str:
    """Конец настоящей очереди: главная со ссылками `/a1`…, при лимите 3 robots.txt
    после неё закрывает их все."""
    robots = Robots()
    queue = Frontier(START, limit, own, robots)
    main = queue.next()
    assert main is not None
    body = "".join(a(f"/a{n}") for n in range(1, links + 1))
    queue.opened(main.path, page_links(body, main.url))
    if limit == 3:
        robots.starts.append("/a")
    crawl(queue, {})
    assert queue.end is not None
    return queue.end


@pytest.mark.parametrize(
    ("limit", "links", "end"),
    [(5, 2, WHOLE), (5, 9, LIMIT), (3, 9, BOUNDS)],
    ids=["whole", "limit", "bounds"],
)
def test_the_words_of_the_real_queue_are_understood(limit: int, links: int, end: End) -> None:
    """Конец, который даёт сама очередь, — не литерал теста: сменит слова она — увидит этот тест.
    «Пределы»: ссылок больше двух лимитов, остальные ждущие закрыл robots.txt."""
    assert end_of(Seen(written=3, read=3, queue=queue_end(limit, links))) == end


#: Метка из 63 знаков: четыре таких с точками — 255 знаков, длиннее имени домена.
LABEL = "a" * 63

HOSTS = {
    "plain": ("https://elsewhere.test/", "elsewhere.test"),
    "www-stays": ("http://www.elsewhere.test/a?b=1", "www.elsewhere.test"),
    "case-and-dot": ("https://ElseWhere.Test./", "elsewhere.test"),
    "port": ("https://elsewhere.test:443/", "elsewhere.test"),
    "foreign-port": ("https://elsewhere.test:8443/", None),
    "xn-stays": ("https://xn--strae-oqa.test/", "xn--strae-oqa.test"),
    "longest": (
        f"https://{'.'.join([LABEL] * 3)}.{'a' * 61}/",
        f"{'.'.join([LABEL] * 3)}.{'a' * 61}",
    ),
    "too-long": (f"https://{'.'.join([LABEL] * 4)}/", None),
    "no-host": ("https:///path", None),
    "bad-label": ("https://a..test/", None),
}


@pytest.mark.parametrize("case", HOSTS)
def test_page_host_is_canonical_or_none(case: str) -> None:
    """Хост строчными без порта и точки в конце, `www` и `xn--` на месте; 253 знака — ещё имя,
    длиннее, не разобран или порт не 80 и не 443 — нет."""
    url, host = HOSTS[case]
    assert page_host(url) == host
