"""Разбор адреса без исключений (A440): `split_url` и `join_url` — битый адрес `None`, годный — как
у `urllib.parse`; `clean_url` — края, табуляция и переводы строки, управляющие знаки, порт. Сверх
примера — без номера: края из управляющих знаков, которые `str.strip()` не берёт, табуляция и
переводы строки внутри адреса, `request_path` — путь, как его шлёт httpx; DEL — управляющий знак,
как C0 (приёмка третьей 2026-12-04). A2055 — имя сайта длиннее предела и метка вне ASCII длиннее 63
знаков: битый адрес, до сведения к NFKC и до punycode дело не доходит; судят длины и вызовы, а не
часы."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable
from unittest import mock
from urllib.parse import SplitResult, urlsplit

import idna
import pytest
from hypothesis import given
from hypothesis import strategies as st

from ai_geo_audit.net import url_parts
from ai_geo_audit.net.url_parts import clean_url, join_url, request_path, split_url

#: Полноширинная косая черта (U+FF0F): после NFKC — `/`, имя хоста меняется.
FULLWIDTH_SLASH = chr(0xFF0F)
#: Управляющие знаки C0, которых `str.strip()` без аргумента не срезает.
SOH, STX = chr(0x01), chr(0x02)
#: DEL (0x7F) — управляющий знак ASCII вне C0.
DEL = chr(0x7F)
GOOD = "https://site.example/a?b=1"
BROKEN = {
    "unpaired-bracket": "http://[broken",
    "bracket-in-host": "https://exa[mple.com/",
    "fullwidth-slash": f"https://site.example{FULLWIDTH_SLASH}x/",
}
CLEAN = {
    "edges": (" https://site.example/a b\t\n", "https://site.example/a b"),
    "control-in-path": (f"https://site.example/a{STX}b", "https://site.example/a%02b"),
    "control-in-host": (f"https://site{STX}.example/", None),
    "port-not-number": ("https://site.example:abc/", None),
}


@pytest.mark.parametrize("url", BROKEN.values(), ids=BROKEN.keys())
def test_a440_broken_address_is_none_without_exception(url: str) -> None:
    """A440: битый адрес — `None` у `split_url` и у `join_url`, без исключения."""
    assert split_url(url) is None
    assert join_url("https://site.example/", url) is None


def test_a440_good_address_is_as_urlsplit() -> None:
    """A440: годный адрес — как у `urlsplit` и `urljoin`."""
    assert split_url(GOOD) == urlsplit(GOOD)
    assert join_url("https://site.example/x/", "/a?b=1") == GOOD


@pytest.mark.parametrize(("url", "cleaned"), CLEAN.values(), ids=CLEAN.keys())
def test_a440_clean_url_reads_as_a_browser(url: str, cleaned: str | None) -> None:
    """A440: края, табуляция и перевод строки срезаны, пробел внутри остался; управляющий знак в
    пути — процентом, в имени хоста — `None`; порт не числом — `None`."""
    assert clean_url(url) == cleaned


def test_clean_url_cuts_control_edges_and_inner_tabs() -> None:
    """Без номера: с краёв срезаются и управляющие знаки, что `str.strip()` не берёт, и пробел;
    табуляция и переводы строки внутри адреса выбрасываются."""
    assert clean_url(f"{SOH} https://site.example/x {STX}") == "https://site.example/x"
    assert clean_url("https://site.example/a\tb\nc\rd") == "https://site.example/abcd"


def test_clean_url_treats_del_as_a_control_character() -> None:
    """Без номера: DEL — управляющий знак, как C0: в пути — процентом, в имени хоста — `None`."""
    assert clean_url(f"https://site.example/a{DEL}b") == "https://site.example/a%7Fb"
    assert clean_url(f"https://site{DEL}.example/") is None


def test_request_path_is_as_httpx_sends_it() -> None:
    """Без номера: путь с запросом без якоря, как его шлёт httpx; адрес, который httpx не
    разбирает, — `None`."""
    assert request_path("https://site.example/a b?q=1#top") == "/a%20b?q=1"
    assert request_path("http://[::1") is None


#: Край предела имени сайта с учёткой и портом — буквой, а не из кода.
HOST_EDGE = 2048
#: Буква и знаки диакритики вперемежку: к NFKC такая цепочка сводится за квадрат длины.
MARKS = chr(0x0301) + chr(0x0323)
LONG_HOST = ("a" + MARKS * HOST_EDGE)[: HOST_EDGE + 1]
SHAPES = {
    "scheme": "https://{}/",
    "scheme-case": "HTTPS://{}",
    "no-scheme": "//{}/x",
    "edges": " \t" + SOH + "https://{}/",
    "tab-inside": "ht\ntps:/\t/{}/",
    "port": "https://{}:443/",
    "account": "https://user:{}@site.example/",
    "query": "https://{}?q",
    "anchor": "https://{}#top",
}


@pytest.fixture
def folded(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Длины строк, которые свели к форме Unicode, — кто бы ни сводил: `urllib`, `idna`, `httpx`."""
    lengths: list[int] = []
    real = unicodedata.normalize

    def noted(form: str, text: str) -> str:
        lengths.append(len(text))
        return real(form, text)

    monkeypatch.setattr(unicodedata, "normalize", noted)
    urlsplit.cache_clear()  # ответ из кэша сведения не показал бы
    return lengths


@pytest.mark.parametrize("shape", SHAPES.values(), ids=SHAPES.keys())
def test_a2055_a_long_host_is_broken_before_it_is_folded(folded: list[int], shape: str) -> None:
    """A2055: имя сайта длиннее 2048 знаков — битый адрес у всех трёх функций, в ссылке и в основе;
    к NFKC его не сводил никто."""
    url = shape.format(LONG_HOST)
    assert split_url(url) is None
    assert clean_url(url) is None
    assert join_url("https://site.example/", url) is None
    assert join_url(url, "x") is None
    assert [length for length in folded if length > HOST_EDGE] == []


def test_a2055_a_host_at_the_edge_is_read_as_before(folded: list[int]) -> None:
    """A2055: имя ровно в 2048 знаков разбирает `urlsplit`, на знак длиннее — битый адрес и без
    диакритики."""
    edge = "a" * HOST_EDGE
    assert split_url(f"https://{edge}/x") == urlsplit(f"https://{edge}/x")
    assert join_url("https://site.example/", f"//{edge}/x") == f"https://{edge}/x"
    assert split_url(f"https://{edge}a/x") is None
    assert split_url(f"https://{LONG_HOST[:HOST_EDGE]}/") is not None
    assert max(folded) == HOST_EDGE


@pytest.mark.parametrize("read", [split_url, clean_url], ids=["split", "clean"])
def test_a2055_a_long_path_is_not_a_long_host(read: Callable[[str], object]) -> None:
    """A2055: предел — у имени сайта: длинный путь, и с «//» внутри, запрос и якорь сразу за именем
    — не битые."""
    tail = LONG_HOST * 2
    site = "//site.example"
    for url in (f"/x//{tail}", f"{site}//{tail}", f"{site}?{tail}", f"{site}#{tail}"):
        assert read(f"https:{url}") is not None
        assert join_url("https://site.example/", url) is not None


def judged(url: str, most: int) -> SplitResult | None:
    """Ответ `split_url` словами спеки: как у `urlsplit`, битый или длинный хост — `None`."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    return parts if len(parts.netloc) <= most else None


@given(st.text(alphabet="ah2:/?#@[].+-_ \t\n\u0301", max_size=14))
def test_a2055_the_host_is_where_urlsplit_finds_it(url: str) -> None:
    """A2055: длину судят у того же куска адреса, который `urlsplit` зовёт именем сайта."""
    with mock.patch.object(url_parts, "HOST_MAX", 3):
        assert split_url(url) == judged(url, 3)


#: Точки, по которым имя делит `idna`.
DOTS = {
    "ascii": ".",
    "ideographic": chr(0x3002),
    "fullwidth": chr(0xFF0E),
    "halfwidth": chr(0xFF61),
}


def label(length: int) -> str:
    """Метка из разных иероглифов: на таких punycode дороже всего."""
    return "".join(chr(0x4E00 + place) for place in range(length))


@pytest.fixture
def encoded(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Имена, которые httpx отдал в `idna` — считать punycode."""
    hosts: list[str] = []
    real = idna.encode

    def noted(host: str) -> bytes:
        hosts.append(host)
        return real(host)

    monkeypatch.setattr(idna, "encode", noted)
    return hosts


@pytest.mark.parametrize("dot", DOTS.values(), ids=DOTS.keys())
def test_a2055_a_long_label_is_broken_before_punycode(encoded: list[str], dot: str) -> None:
    """A2055: метка вне ASCII в 64 знака, с любой точкой вокруг и с учёткой и портом, — `None`, и до
    `idna` имя не доходит; две метки по 40 знаков вместе длиннее предела, но порознь — нет: их судит
    `idna`, как раньше."""
    assert clean_url(f"https://www{dot}{label(64)}{dot}example/") is None
    assert clean_url(f"https://user:x@{label(64)}{dot}example:443/") is None
    assert encoded == []
    two = f"{label(40)}{dot}{label(40)}{dot}example"
    clean_url(f"https://{two}/")
    assert encoded == [two]


def test_a2055_labels_at_the_edge_are_judged_as_before(encoded: list[str]) -> None:
    """A2055: метку вне ASCII в 63 знака судит `idna`; метка ASCII в 64 знака и короткое имя вне
    ASCII, и с длинной учёткой, — годные, как раньше."""
    assert clean_url(f"https://{label(63)}.example/") is None
    assert encoded == [f"{label(63)}.example"]
    for host in (
        "a" * 64 + ".example",
        label(5) + ".example",
        "u" * 64 + "@" + label(5) + ".example",
    ):
        assert clean_url(f"https://{host}/") == f"https://{host}/"
