"""Ссылки страницы (Ч4.3в, A588 и ссылочная часть A590): адреса по порядку документа, меню, отсев
по причинам и признаки пределов. Сверх примеров спеки — края правил без номера: ровно предел ссылок
и ровно 2 МиБ текста, повтор после предела, пустой `href` с пробелами, `<base>` без `href`, второй и
битый `<base>`, вложенные меню, конец предка закрывает меню, конец без открытого и конец пустого
элемента — мимо, `role` с пробелами и у элемента без конца, ссылка и вне меню, и в меню; повтор
отсеянного `href` — в отсев каждый раз; битые и «невидимые» ссылки и схема с опечаткой; края
разбора T0 2026-12-10: ровно N разных `href` без якоря, основа как у браузера, «\\» до «?» — «/»,
края `href`, атрибуты по HTML5, `<template>`, суррогат в адресе, меню при повторе адреса, `role` без
значения, все пустые элементы. Пределы — от ключа набора значений процесса: два набора — разный
исход, ключ не задан — отказ с его именем. Ожидания — словами спеки: причины и признаки — строками,
адреса — буквами."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator

import params_sample
import pytest
from hang_guard import no_hang, watch_of

from ai_geo_audit import config
from ai_geo_audit.crawl.links import PageLinks, page_links

SITE = "https://site.example"
HOME = f"{SITE}/"
PAGE = f"{SITE}/dir/page"
MIB = 1024 * 1024
SCHEME = "схема"
SELF = "ссылка на саму страницу"
BAD = "негодная"
MANY = "ссылок сверх предела"
DISTINCT = "разных href сверх предела"
LONG = "страница длиннее 2 МиБ"
#: N — предел разных `href` без якоря, ключ набора `ONE` (автоприменение); LINKS — предел ссылок,
#: его половина (In scope п. 1).
N = params_sample.ONE.page_hrefs_max
LINKS = N // 2
FIRST = tuple(f"{SITE}/l{k}" for k in range(LINKS))
#: Элементы без конца по HTML5 — все 13.
VOID = (
    *("area", "base", "br", "col", "embed", "hr", "img"),
    *("input", "link", "meta", "source", "track", "wbr"),
)


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: порча цикла разбора падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


def a(href: str) -> str:
    """Ссылка `<a>` с адресом `href`."""
    return f'<a href="{href}">ссылка</a>'


def test_a588_links_menu_and_drops_by_reason() -> None:
    """A588: основа `<base href>`, `<a>` и `<area>` по порядку документа, якорь — долой, повтор —
    один раз; меню — `<nav>`, `role="Navigation"` и `<header>`; отсев: схема — 4, ссылка на саму
    страницу — 2, негодная — 1; незакрытые теги."""
    html = (
        '<base href="/base/">'
        + a("x")
        + a("/y#f")
        + '<A HREF="z">z</A><A HREF="z">z</A>'
        + a("#top")
        + a("")
        + a("mailto:sales")
        + a("tel:+100")
        + a("javascript:go()")
        + a("data:text/html,x")
        + a("http://[::1")
        + "<a>без адреса</a>"
        + '<area href="/map">'
        + "<nav>"
        + a("/m1")
        + "</nav>"
        + '<div role="Navigation">'
        + a("/m2")
        + "</div>"
        + "<header><ul><li>"
        + a("/m3")
    )
    menu = (f"{SITE}/m1", f"{SITE}/m2", f"{SITE}/m3")
    assert page_links(html, PAGE) == PageLinks(
        links=(f"{SITE}/base/x", f"{SITE}/y", f"{SITE}/base/z", f"{SITE}/map", *menu),
        menu=menu,
        dropped={SCHEME: 4, SELF: 2, BAD: 1},
        flags=(),
    )


def test_a590_links_stop_at_the_limit_with_a_flag() -> None:
    """A590: страница с разными ссылками числом на пятую часть больше предела — первые по пределу и
    признак «ссылок сверх предела»."""
    html = "".join(a(f"/l{k}") for k in range(LINKS + LINKS // 5))
    assert page_links(html, HOME) == PageLinks(FIRST, (), {}, (MANY,))


def test_a590_text_after_2_mib_is_not_read() -> None:
    """A590: страница в 3 МиБ со ссылкой после 2 МиБ текста — ссылки нет, признак «страница длиннее
    2 МиБ»."""
    late = a("/late")
    html = "x" * (2 * MIB) + late + "y" * (MIB - len(late))
    assert len(html) == 3 * MIB
    assert page_links(html, HOME) == PageLinks((), (), {}, (LONG,))


def test_a590_distinct_hrefs_stop_at_the_limit_with_a_flag() -> None:
    """A590: страница с `href` `x:1`…`x:N`, затем `x:1#r`…`x:N#r`, затем `/x` и ещё раз `x:1`, N —
    предел разных `href` (ключ набора) — ссылок нет: `/x` — первый разный `href` без якоря сверх
    предела, признак «разных href сверх предела», отсев «схема» — 2N."""
    names = [f"x:{k}" for k in range(1, N + 1)]
    html = "".join(a(name) for name in names) + "".join(a(f"{name}#r") for name in names)
    page = html + a("/x") + a("x:1")
    assert page_links(page, HOME) == PageLinks((), (), {SCHEME: 2 * N}, (DISTINCT,))


def test_exactly_n_distinct_hrefs_has_no_flag() -> None:
    """Край предела разных `href`: ровно N разных и повтор одного с якорем — все и без признака,
    повтор — из памяти, в отсев; разный сверх N — тот же итог и признак."""
    exactly = "".join(a(f"x:{k}") for k in range(N - 1)) + a("/in") + a("x:0#r")
    within = PageLinks((f"{SITE}/in",), (), {SCHEME: N}, ())
    assert page_links(exactly, HOME) == within
    beyond = PageLinks(within.links, (), within.dropped, (DISTINCT,))
    assert page_links(exactly + a("/out"), HOME) == beyond


def test_exactly_the_links_limit_has_no_flag() -> None:
    """Край предела ссылок: ровно предел разных и повтор одной из них — все и без признака; ещё одна
    разная — первые по пределу и признак."""
    exactly = "".join(a(f"/l{k}") for k in range(LINKS))
    assert page_links(exactly + a("/l0"), HOME) == PageLinks(FIRST, (), {}, ())
    assert page_links(exactly + a(f"/l{LINKS}"), HOME) == PageLinks(FIRST, (), {}, (MANY,))


def test_links_limit_is_half_the_key_of_the_process_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ключ `CRAWL_PAGE_HREFS_MAX`, два набора — разный исход: страница с разными ссылками числом на
    одну больше предела набора `TWO` и не больше предела `ONE` — у `ONE` все и без признака, у
    `TWO` — первые по его пределу и признак; ключ не задан — отказ чтения с его именем."""
    two = params_sample.TWO.page_hrefs_max // 2
    assert two < LINKS
    every = tuple(f"{SITE}/l{k}" for k in range(two + 1))
    html = "".join(a(f"/l{k}") for k in range(two + 1))
    assert page_links(html, HOME) == PageLinks(every, (), {}, ())
    params_sample.use(monkeypatch, params_sample.TWO)
    assert page_links(html, HOME) == PageLinks(every[:two], (), {}, (MANY,))
    params_sample.unset(monkeypatch, params_sample.HREFS)
    with pytest.raises(config.NotSetError) as refused:
        page_links(html, HOME)
    assert str(refused.value) == "не задан `CRAWL_PAGE_HREFS_MAX`"


def test_exactly_2_mib_of_text_has_no_flag() -> None:
    """Край предела текста: ровно 2 097 152 знака со ссылкой в последних знаках — ссылка и без
    признака; на знак больше — та же ссылка и признак."""
    tail = '<a href="/z">'
    exactly = "x" * (2 * MIB - len(tail)) + tail
    assert len(exactly) == 2_097_152
    assert page_links(exactly, HOME) == PageLinks((f"{SITE}/z",), (), {}, ())
    assert page_links(exactly + "x", HOME) == PageLinks((f"{SITE}/z",), (), {}, (LONG,))


def test_blank_href_is_the_page_itself() -> None:
    """Край отсева: `href` из пробелов и якорь за пробелами — ссылка на саму страницу."""
    assert page_links(a("   ") + a("  #top"), PAGE) == PageLinks((), (), {SELF: 2}, ())


def test_base_without_href_is_skipped() -> None:
    """Край основы: `<base>` без `href` — не основа, берётся следующий с `href`; `<base href>` без
    значения — основа, как у браузера: адрес страницы, следующий не берётся."""
    html = '<base target="_top"><base href="/b/">' + a("x")
    assert page_links(html, PAGE) == PageLinks((f"{SITE}/b/x",), (), {}, ())
    assert page_links("<base href>" + html, PAGE) == PageLinks((f"{SITE}/dir/x",), (), {}, ())


def test_second_base_is_ignored() -> None:
    """Край основы: второй `<base href>` основы не меняет."""
    html = '<base href="/one/"><base href="/two/">' + a("x")
    assert page_links(html, PAGE) == PageLinks((f"{SITE}/one/x",), (), {}, ())


def test_broken_base_leaves_the_page_address_but_tab_or_newline_does_not() -> None:
    """Край основы: `<base href>`, который не сводится с адресом страницы, — основа — адрес
    страницы, как у браузера; TAB, LF и CR в имени хоста браузер выбрасывает до разбора — основа
    годная."""
    html = '<base href="http://[::1">' + a("x")
    assert page_links(html, PAGE) == PageLinks((f"{SITE}/dir/x",), (), {}, ())
    newline = '<base href="https://si\nte.ex\tam\rple/">' + a("x")
    assert page_links(newline, PAGE) == PageLinks((f"{SITE}/x",), (), {}, ())


@pytest.mark.parametrize(
    "base",
    [
        "http://localhost:{port}/",
        "/b\ud800/",
        "https://si te.example/",
        "https://si%20te.example/",
        "https://site.examp%6Ce/",
        "data:text/html,x",
        "JavaScript:void(0)",
    ],
    ids=["port", "surrogate", "host-space", "host-%20", "host-%6C", "data", "javascript"],
)
def test_base_not_taken_by_a_browser_leaves_the_page_address(base: str) -> None:
    """Край основы (In scope п. 1): негодная основа — порт не числом, суррогат, пробел или любой «%»
    в имени хоста (и раскрываемый браузером: отказ в безопасную сторону) — и основа со схемой
    `data:` или `javascript:` в любом регистре — основа — адрес страницы: ссылки на своём хосте."""
    html = f'<base href="{base}">' + a("x")
    assert page_links(html, PAGE) == PageLinks((f"{SITE}/dir/x",), (), {}, ())


def test_base_of_2048_characters_is_kept_and_a_longer_one_is_not() -> None:
    """Край основы (In scope п. 1): основа в 2048 знаков — основа; на знак длиннее — адрес
    страницы."""
    base = f"{SITE}/{'b' * (2048 - len(SITE) - 2)}/"
    assert len(base) == 2048
    longer = base.replace("/b", "/bb", 1)
    kept = PageLinks((f"{base}x",), (), {}, ())
    assert page_links(f'<base href="{base}">' + a("x"), PAGE) == kept
    page = PageLinks((f"{SITE}/dir/x",), (), {}, ())
    assert page_links(f'<base href="{longer}">' + a("x"), PAGE) == page


def test_a2055_a_link_with_a_long_host_is_dropped_before_it_is_folded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A2055: имя сайта в ссылке — буква и 100 000 знаков диакритики: ссылка — в отсев «негодная»,
    соседние целы; такая же основа — адрес страницы. К NFKC длинное имя не сводил никто: оно стоит
    квадрат длины."""
    lengths: list[int] = []

    def noted(form: str, text: str) -> str:
        lengths.append(len(text))
        return text

    monkeypatch.setattr(unicodedata, "normalize", noted)
    long = "https://a" + (chr(0x0301) + chr(0x0323)) * 50_000 + ".example/"
    html = f'<base href="{long}">' + a("x") + a(long) + a("y")
    expected = PageLinks((f"{SITE}/dir/x", f"{SITE}/dir/y"), (), {BAD: 1}, ())
    assert page_links(html, PAGE) == expected
    assert [length for length in lengths if length > 2048] == []


def test_backslashes_before_the_query_are_slashes() -> None:
    """Край ссылок (In scope п. 1): «\\» до «?» и «#» — «/», как у браузера, в основе и в `href`;
    после «?» — как есть; «/\\» в начале — другой хост, как «//»."""
    html = '<base href="\\b\\">' + a("help\\guide.html") + a("/q\\r?a\\b#c\\d")
    expected = (f"{SITE}/b/help/guide.html", f"{SITE}/q/r?a\\b")
    assert page_links(html, PAGE) == PageLinks(expected, (), {}, ())
    assert page_links(a("/\\other.example/x"), PAGE).links == ("https://other.example/x",)


def test_surrogate_in_href_is_bad_and_the_page_goes_on() -> None:
    """Край ссылок (разбор T0 2026-12-10): суррогат в `href` — «негодная», разбор идёт дальше."""
    html = a("/x\ud800") + a("/ok")
    assert page_links(html, HOME) == PageLinks((f"{SITE}/ok",), (), {BAD: 1}, ())


def test_href_edges_are_c0_controls_and_space_only() -> None:
    """Край ссылок (разбор T0 2026-12-10): края `href` — управляющие знаки C0 и пробел: неразрывный
    и идеографический пробелы — часть адреса; управляющий знак перед якорем — ссылка на саму
    страницу."""
    html = a(" /x ") + a("　/y　") + a("\x01#top")
    expected = (f"{SITE}/ /x ", f"{SITE}/　/y　")
    assert page_links(html, HOME) == PageLinks(expected, (), {SELF: 1}, ())


def test_attributes_follow_html5() -> None:
    """Край атрибутов (разбор T0 2026-12-10): `href` без значения — пустой, ссылка на саму
    страницу, и при «&» в другом атрибуте; повтор `href` и `role` — первый; имя `HREF` в верхнем
    регистре с «&» в значении — тот же `href`; значение без кавычек после другого атрибута — тоже
    по правилу атрибутов."""
    html = (
        "<a href>пусто</a>"
        + '<a href title="a&b">пусто</a>'
        + '<a href="/1" href="/2">первый</a>'
        + '<A HREF="/u?x=1&param=2">верхний</A>'
        + "<a title=x href=/v?&param>без кавычек</a>"
        + '<div role="navigation" role="x">'
        + a("/m")
        + '</div><div role="x" role="navigation">'
        + a("/n")
        + "</div>"
    )
    links = (f"{SITE}/1", f"{SITE}/u?x=1&param=2", f"{SITE}/v?&param", f"{SITE}/m", f"{SITE}/n")
    assert page_links(html, HOME) == PageLinks(links, (f"{SITE}/m",), {SELF: 2}, ())


@pytest.mark.parametrize(
    ("href", "address"),
    [
        ("/p?x=1&param=2", "/p?x=1&param=2"),
        ("/p?a=1&amp;b=2", "/p?a=1&b=2"),
        ("/p?s=&para;", "/p?s=¶"),
        ("/p?a=1&#38;b=2", "/p?a=1&b=2"),
        ("/p?c=1&copy2", "/p?c=1&copy2"),
        ("/p?c=1&copy=2", "/p?c=1&copy=2"),
        ("/p?n=&not/", "/p?n=¬/"),
    ],
)
def test_character_references_in_href_follow_the_attribute_rule(href: str, address: str) -> None:
    """Край атрибутов (разбор T0 2026-12-10): ссылки на знаки в `href` — по правилу атрибутов HTML5:
    имя без «;» перед «=», буквой или цифрой — текст как есть; с «;», числовая и старое имя без «;»
    перед другим знаком — знак."""
    assert page_links(a(href), HOME) == PageLinks((f"{SITE}{address}",), (), {}, ())


def test_numeric_reference_without_semicolon_in_text_is_text() -> None:
    """Край разбора (In scope п. 1): «&#» без «;» в тексте — текст, ссылка после него найдена."""
    assert page_links("<p>Q&#A</p>" + a("/a"), HOME) == PageLinks((f"{SITE}/a",), (), {}, ())


def test_template_content_is_not_the_document() -> None:
    """Край разбора (разбор T0 2026-12-10): содержимое `<template>` — не документ: его основа,
    ссылки и меню не берутся, незакрытого — тоже; после конца `</template>` — документ."""
    html = (
        '<template><base href="/t/">'
        + a("/t")
        + "<nav>"
        + a("/tm")
        + "</nav></template>"
        + a("x")
        + "<template>"
        + a("/u")
    )
    assert page_links(html, PAGE) == PageLinks((f"{SITE}/dir/x",), (), {}, ())


def test_nav_inside_nav_is_menu_until_the_outer_ends() -> None:
    """Край меню: `<nav>` в `<nav>` — ссылка между концами внутреннего и внешнего — меню, после
    конца внешнего — нет."""
    html = "<nav><nav>" + a("/1") + "</nav>" + a("/2") + "</nav>" + a("/3")
    assert page_links(html, HOME) == PageLinks(
        (f"{SITE}/1", f"{SITE}/2", f"{SITE}/3"), (f"{SITE}/1", f"{SITE}/2"), {}, ()
    )


def test_header_end_closes_a_nav_left_open() -> None:
    """Край меню (In scope п. 1): `</header>` закрывает оставленный открытым `<nav>` — ссылка после
    него не меню."""
    html = "<header><nav>" + a("/m") + "</header>" + a("/after")
    assert page_links(html, HOME) == PageLinks(
        (f"{SITE}/m", f"{SITE}/after"), (f"{SITE}/m",), {}, ()
    )


def test_any_element_end_closes_the_menus_inside() -> None:
    """Край меню (In scope п. 1): конец элемента закрывает меню, открытые внутри него, — `</div>`
    закрывает `<nav>`, а меню, открытое до `<div>`, — нет."""
    html = (
        '<div role=" navigation ">'
        + "<div><nav>"
        + a("/m")
        + "</div>"
        + a("/outer")
        + "</div>"
        + a("/after")
    )
    links = (f"{SITE}/m", f"{SITE}/outer", f"{SITE}/after")
    assert page_links(html, HOME) == PageLinks(links, links[:2], {}, ())


def test_end_without_an_open_element_is_skipped() -> None:
    """Край меню: конец без открытого — мимо: `</nav>` до `<nav>` ничего не закрывает, `</div>` в
    `<nav>` меню не закрывает, конец пустого элемента (`</img>`) — тоже."""
    html = "</nav><img src=i><nav></div></img>" + a("/m") + "</nav>" + a("/x")
    assert page_links(html, HOME) == PageLinks((f"{SITE}/m", f"{SITE}/x"), (f"{SITE}/m",), {}, ())


@pytest.mark.parametrize(
    "html",
    [
        '<header><nav></header><div role="navigation"></nav>',
        "<div><span></div><nav></span>",
    ],
)
def test_end_of_an_element_closed_with_its_parent_is_skipped(html: str) -> None:
    """Край меню: `</header>` закрыл `<nav>`, `</div>` — `<span>`; их поздний конец — конец без
    открытого, мимо: меню, открытое после, он не закрывает."""
    assert page_links(html + a("/x"), HOME) == PageLinks((f"{SITE}/x",), (f"{SITE}/x",), {}, ())


@pytest.mark.parametrize("tag", VOID)
def test_void_element_with_navigation_role_opens_no_menu(tag: str) -> None:
    """Край меню: у элемента без конца — любого из 13 по HTML5 — с `role="navigation"` внутри ничего
    нет — меню он не открывает, ссылка после него не меню."""
    html = f'<{tag} role="navigation">' + a("/x")
    assert page_links(html, HOME) == PageLinks((f"{SITE}/x",), (), {}, ())


def test_role_without_a_value_opens_no_menu() -> None:
    """Край меню (разбор T0 2026-12-10): `role` без значения — пустой, не меню."""
    html = "<div role>" + a("/x") + "</div>"
    assert page_links(html, HOME) == PageLinks((f"{SITE}/x",), (), {}, ())


def test_repeated_dropped_href_is_counted_each_time() -> None:
    """Край памяти разбора (decisions 2026-12-10): повтор текста `href` берёт причину отсева из
    памяти страницы и снова входит в отсев — схема дважды, ссылка на саму страницу дважды; повтор
    ссылки — в `links` один раз."""
    html = (a("mailto:sales") + a("#top") + a("/x")) * 2
    assert page_links(html, HOME) == PageLinks((f"{SITE}/x",), (), {SCHEME: 2, SELF: 2}, ())


def test_link_met_again_inside_a_menu_is_menu() -> None:
    """Край меню: ссылка вне меню и та же ссылка в меню — в `links` один раз, на первом месте, и в
    меню."""
    html = a("/m") + a("/x") + "<nav>" + a("/m") + "</nav>"
    assert page_links(html, HOME) == PageLinks((f"{SITE}/m", f"{SITE}/x"), (f"{SITE}/m",), {}, ())


def test_link_met_again_outside_the_menu_stays_menu() -> None:
    """Край меню (разбор T0 2026-12-10): ссылка в меню и та же ссылка после него, вне меню, — в
    меню."""
    html = "<nav>" + a("/m") + "</nav>" + a("/x") + a("/m")
    assert page_links(html, HOME) == PageLinks((f"{SITE}/m", f"{SITE}/x"), (f"{SITE}/m",), {}, ())


@pytest.mark.parametrize(
    ("href", "expected"),
    [
        ("/a\x02b", PageLinks((f"{SITE}/a%02b",), (), {}, ())),
        ("\x01/e\x01", PageLinks((f"{SITE}/e",), (), {}, ())),
        ("https://si\x02te.example/x", PageLinks((), (), {BAD: 1}, ())),
        ("https://site.example]/x", PageLinks((), (), {BAD: 1}, ())),
        ("https://site.example／other.example/x", PageLinks((), (), {BAD: 1}, ())),
    ],
)
def test_broken_and_invisible_links(href: str, expected: PageLinks) -> None:
    """Край ссылок: управляющий знак в пути — процентом, на краях — срезан; знак в имени хоста,
    непарная `]` и полноширинная косая черта в имени — «негодная»."""
    assert page_links(a(href), HOME) == expected


def test_scheme_typo_and_upper_case_are_schemes() -> None:
    """Край отсева: схема с опечаткой и в верхнем регистре — «схема», а не «негодная»."""
    html = a("hhttps://site.example/x") + a("JavaScript:go()") + a("MAILTO:sales")
    assert page_links(html, HOME) == PageLinks((), (), {SCHEME: 3}, ())
