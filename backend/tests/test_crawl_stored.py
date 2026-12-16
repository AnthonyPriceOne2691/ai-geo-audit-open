"""Записи обхода байтами (Ч4.5): запись чтения robots.txt, запись чтения карт и снимок очереди —
туда и обратно равны; чужие и битые байты — `None`, а не отказ."""

from __future__ import annotations

import gzip
import json
from dataclasses import fields, replace

import pytest
from frontier_site import START, L, Robots, a, crawl, own

from ai_geo_audit.crawl import robots, stored
from ai_geo_audit.crawl.frontier import Frontier, FrontierState
from ai_geo_audit.crawl.links import TEXT_MAX
from ai_geo_audit.crawl.robots_read import Outcome as RobotsOutcome
from ai_geo_audit.crawl.robots_read import RobotsRecord
from ai_geo_audit.crawl.sitemap_parse import Kind
from ai_geo_audit.crawl.sitemap_read import FileRecord, Outcome, Page, SitemapRecord, Source
from ai_geo_audit.worker import crawl_book


def robots_read(body: bytes) -> RobotsRecord:
    """Запись «прочитан» с разбором тела `body`."""
    parsed = robots.parse(body, crawler="AuditBot", ceiling=10.0)
    return RobotsRecord(
        RobotsOutcome.READ,
        "",
        status=200,
        final_url="https://site.example/robots.txt",
        robots=parsed,
        answer=parsed.for_crawler(),
    )


OWN_GROUP = (
    b"User-agent: AuditBot\nDisallow: /a\nCrawl-delay: 30\n\nUser-agent: *\nDisallow: /\n"
    b"Sitemap: https://site.example/m\x00ap.xml\r\n"
)
ROBOTS = {
    "read": robots_read(OWN_GROUP),
    "empty": robots_read(b""),
    "no-crawler-group": robots_read(b"User-agent: other\nDisallow: /\n"),
    "unavailable": RobotsRecord(RobotsOutcome.UNAVAILABLE, "недоступен (4xx)", status=404),
    "not-read": RobotsRecord(RobotsOutcome.NOT_READ, "не прочитан: сертификат", cause="сертификат"),
    "ignored": replace(robots_read(OWN_GROUP), ignore_robots=True),
}


@pytest.mark.parametrize("case", ROBOTS)
def test_robots_record_comes_back_equal(case: str) -> None:
    """Запись чтения robots.txt из своих байтов — равная: исход, причина, код, адрес, текст с NUL,
    группы, ответ своему имени с `Crawl-delay` под потолком и пометкой, «без robots.txt»."""
    record = ROBOTS[case]
    assert stored.robots_from(stored.robots_bytes(record)) == record


def test_robots_record_keeps_rules_after_replaced_bytes_near_the_limit() -> None:
    """Битые байты у предела разбора: замена в UTF-8 втрое длиннее байта, и текст записи больше
    512 КиБ. Правило после них действует и после базы."""
    tail = b"\nUser-agent: *\nDisallow: /closed\n"
    record = robots_read(b"# " + b"\xff" * (robots.LIMIT - len(tail) - 2) + tail)
    assert record.robots is not None
    assert len(record.robots.text.encode()) > robots.LIMIT
    again = stored.robots_from(stored.robots_bytes(record))
    assert again == record
    assert not again.allows("https://site.example/closed")


def test_a_cut_robots_file_stays_cut() -> None:
    """Файл длиннее предела: разрезанная строка не читается и после базы, отметка «обрезан» та
    же."""
    cut = b"User-agent: *\nDisallow: /\nAllow: /open\n#"
    record = robots_read(cut + b"x" * robots.LIMIT)
    assert record.robots is not None
    assert record.robots.truncated
    assert stored.robots_from(stored.robots_bytes(record)) == record
    parsed = robots.parse(
        b"User-agent: *\nDisallow: /\nAllow: /pri", crawler="b", ceiling=1, cut=True
    )
    short = replace(record, robots=parsed, answer=parsed.for_crawler())
    again = stored.robots_from(stored.robots_bytes(short))
    assert again == short
    assert not again.allows("https://site.example/private")


SITEMAP = SitemapRecord(
    lines=("https://site.example/m\x00ap.xml", "карта"),
    files=(
        FileRecord(
            "https://site.example/map.xml",
            Source.ROBOTS,
            Outcome.READ,
            status=200,
            final_url="https://site.example/map.xml",
            kind=Kind.MAP,
            entries=3,
            with_lastmod=1,
            signs=("XML не разобран: строка 4",),
            truncated=True,
        ),
        FileRecord("карта", Source.INDEX, Outcome.NOT_READ, "не прочитан: сертификат", cause="с"),
    ),
    pages=(
        Page("https://site.example/a", "/a", "2026-12-01"),
        Page("https://site.example/b", "/b"),
    ),
    dropped={"foreign": 2, "повтор": 1},
    end="не дочитан: файлов больше 20",
    interrupted=True,
)


@pytest.mark.parametrize("record", [SITEMAP, SitemapRecord()], ids=["full", "empty"])
def test_sitemap_record_comes_back_equal(record: SitemapRecord) -> None:
    """Запись чтения карт из своих байтов — равная, перечисления — членами: по ним судит
    полнота."""
    again = stored.sitemap_from(stored.sitemap_bytes(record))
    assert again == record
    assert (again.found, again.complete) == (record.found, record.complete)
    assert [type(file.kind) for file in again.files] == [type(file.kind) for file in record.files]
    assert all(type(file.outcome) is Outcome for file in again.files)
    assert all(type(file.source) is Source for file in again.files)


#: Главная с меню и тремя ссылками; после двух выданных остаётся, что продолжать.
SITE = {"/": f"<nav>{a('/m')}</nav>{a('/x')}{a('/y')}{a('/z')}", "/m": a("/deep")}


def left_midway() -> Frontier:
    """Очередь после двух открытых страниц: есть ждущие и выданные."""
    queue = Frontier(START, L, own, Robots())
    crawl(queue, SITE, stop=2)
    return queue


def test_queue_goes_on_in_the_same_order() -> None:
    """Очередь из снимка продолжает тем же порядком, что без обрыва."""
    queue = left_midway()
    text = stored.text_of(queue.snapshot().json_bytes())
    assert text is not None
    again = stored.queue_from(text, stored.SNAPSHOT_VERSION, START, L, own, Robots())
    assert again is not None
    rest = crawl(queue, SITE)
    assert [item.path for item in rest] == ["/x", "/y", "/z", "/deep"]
    assert crawl(again, SITE) == rest


#: Текст вместо снимка — или подмена полей своего; `no-field` — поля `seq` нет вовсе.
SNAPSHOTS: dict[str, str | dict[str, object]] = {
    "not-json": "{",
    "empty": "",
    "list": "[]",
    "number": "1",
    "extra-field": {"extra": 1},
    "no-field": {"seq": None},
    "short-row": {"waiting": [["/x", 4]]},
    "empty-key": {"waiting": [["/x", 4, [], 1]]},
    "path-not-text": {"waiting": [[7, 3, [1], None]]},
    "limit-not-number": {"limit": "5"},
    "other-limit": {"limit": L + 1},
    "other-start": {"start": f"{START}other/"},
}


@pytest.mark.parametrize("case", SNAPSHOTS)
def test_a_broken_snapshot_gives_no_queue(case: str) -> None:
    """Снимок испорчен или чужой — очереди нет, исключения тоже: обход построит её заново."""
    data = SNAPSHOTS[case]
    if isinstance(data, dict):
        saved = json.loads(left_midway().snapshot().json_bytes()) | data
        if case == "no-field":
            del saved["seq"]
        data = json.dumps(saved)
    assert stored.queue_from(data, stored.SNAPSHOT_VERSION, START, L, own, Robots()) is None


@pytest.mark.parametrize("version", [stored.SNAPSHOT_VERSION - 1, stored.SNAPSHOT_VERSION + 1])
def test_a_snapshot_of_another_version_is_not_read(version: int) -> None:
    """Годный снимок чужой версии не читается."""
    text = left_midway().snapshot().json_bytes().decode()
    assert stored.queue_from(text, version, START, L, own, Robots()) is None


def test_snapshot_bytes_that_are_not_text_give_none() -> None:
    """Снимок — JSON из ASCII: байт вне его — битый снимок, а не исключение."""
    assert stored.text_of(b'{"start": "\xff"}') is None


@pytest.mark.parametrize(
    "data",
    [b"{", b"[]", b"{}", b"null", b"\xff"],
    ids=["not-json", "list", "no-fields", "null", "not-utf8"],
)
def test_broken_records_are_read_again_and_not_refused(data: bytes) -> None:
    """Битые байты записей чтения — `None`: robots.txt и карты читаются заново."""
    assert stored.robots_from(data) is None
    assert stored.sitemap_from(data) is None


def test_an_unknown_outcome_is_a_foreign_record() -> None:
    """Исход, которого этот выпуск не знает, — чужая запись, а не строка вместо члена."""
    for pack, read, record in (
        (stored.robots_bytes, stored.robots_from, ROBOTS["read"]),
        (stored.sitemap_bytes, stored.sitemap_from, SITEMAP),
    ):
        data = pack(record).replace(json.dumps("прочитан").encode(), b'"later"')
        assert b"later" in data
        assert read(data) is None


def test_snapshot_version_follows_the_fields() -> None:
    """Состав снимка сменился — номер версии следующий: снимок прежнего выпуска под тем же номером
    читался бы как свой."""
    names = tuple(item.name for item in fields(FrontierState))
    assert (stored.SNAPSHOT_VERSION, names) == (
        1,
        (
            "start",
            "limit",
            "issued",
            "in_flight",
            "waiting",
            "sections",
            "closed",
            "seq",
            "counters",
            "end",
        ),
    )


def test_a_value_that_is_not_a_record_is_refused() -> None:
    """Значение, которого в записи не бывает, — отказ при записи, а не при чтении."""
    with pytest.raises(TypeError, match="в записи обхода — set"):
        stored._packed({"pages": {1}})


@pytest.mark.parametrize("letter", ["a", "я", "漢", "😀"], ids=["1", "2", "3", "4"])
def test_links_of_a_copy_are_read_to_the_text_limit_in_any_width(letter: str) -> None:
    """Ссылки копии — до предела текста разбора, сколько бы байт ни весил знак: ссылка перед самым
    пределом найдена, сразу за ним — нет."""
    near, far = '<a href="/near">x</a>', '<a href="/far">x</a>'
    html = letter * (TEXT_MAX - len(near)) + near + far + letter * 10
    copy = gzip.compress(html.encode(), compresslevel=1)
    found = crawl_book.copy_links(copy, [("Content-Type", "text/html; charset=utf-8")], START)
    assert found.links == (f"{START}near",)


def test_links_of_a_copy_are_read_in_the_charset_of_the_answer() -> None:
    """Ссылки копии — в кодировке из заголовка ответа: без неё адрес кириллицей не прочёлся бы."""
    copy = gzip.compress('<a href="/цены">x</a>'.encode("cp1251"))
    headers = [("Content-Type", "text/html; charset=windows-1251")]
    assert crawl_book.copy_links(copy, headers, START).links == (f"{START}цены",)
