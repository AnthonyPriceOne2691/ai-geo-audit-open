"""Факты страницы (Ч5.2а1): A1130, A1134, A1135, A1138–A1140 и случай `<img>` в `<svg>`."""

from __future__ import annotations

import pytest
from facts_sample import URL, facts

HEAD = (
    '<html lang="ru"><head><title>Главная</title><meta name="description" content="Про нас">'
    '<meta name="robots" content="index,follow"><link rel="canonical" href="/p">'
    '<link rel="alternate" hreflang="en" href="/en/p">'
    '<link rel="alternate" hreflang="de" href="/de/p">'
    '<link rel="next" href="/p?page=2"><link rel="stylesheet" href="/s.css">'
    '<script src="/a.js"></script><script type="application/ld+json">'
    '{"@type": "Article", "author": "Анна", "datePublished": "2026-11-01"}</script></head>'
)
BODY = (
    "<body><header>шапка</header><nav>меню</nav><main><h1>Раз</h1><h2>Два</h2><h2>Три</h2>"
    + "<p>"
    + " ".join(["слово"] * 110)
    + ' 7, 8 и 9</p><img src="/1.png"><img src="/2.png" alt=""><img src="/3.png" alt="три">'
    '<time datetime="2026-11-01">ноябрь</time><a rel="author" href="/anna">Анна</a>'
    "<div data-nosnippet>скрыто</div></main><footer>подвал</footer></body></html>"
)


def test_a1130_page_facts_by_table() -> None:
    """A1130: обычная страница — факты по таблице, обрезок нет."""
    f = facts(HEAD + BODY)
    assert (f["lang"], f["titles"], f["descriptions"]) == ("ru", ["Главная"], ["Про нас"])
    robots = f["robots"]
    assert (robots["noindex"], robots["nofollow"], robots["nosnippet"]) == (False, False, False)
    assert f["canonicals"] == [{"address": URL, "path": "/p", "in_head": True}]
    assert len(f["hreflang"]) == 2
    assert f["pagination"]["next"] == URL + "?page=2"
    assert [level for level, _ in f["headings"]] == [1, 2, 2]
    assert (f["words"], f["numbers"]) == (120, 3)
    assert (f["images"]["count"], f["images"]["no_alt"]) == (3, 1)
    assert f["json_ld"]["types"] == ["Article"]
    assert (f["times"], f["authors"]) == (["2026-11-01"], ["https://site.example/anna"])
    assert f["nosnippet_blocks"] == 1
    tags = ("header", "nav", "main", "footer")
    assert {tag: f["semantic"][tag] for tag in tags} == dict.fromkeys(tags, 1)
    assert f["scripts"] == ["https://site.example/a.js"]
    assert f["styles"] == ["https://site.example/s.css"]
    assert f.get("cut", []) == []


@pytest.mark.parametrize(
    ("head", "titles"),
    [
        ("<title>  Раз\n два  </title>", ["Раз два"]),
        ("<title></title>", [""]),
        ("<svg><title>иконка</title></svg>", []),
        ("<title>Раз</title><title>Два</title>", ["Раз", "Два"]),
    ],
)
def test_a1134_titles(head: str, titles: list[str]) -> None:
    """A1134: пробелы сведены, пустой — пустая строка, из `svg` не взят, два — по порядку."""
    assert facts(head).get("titles", []) == titles


def test_a1134_description_charref() -> None:
    """A1134: `&amp;` в description раскрыт."""
    assert facts('<meta name="description" content="Раз &amp; два">')["descriptions"] == [
        "Раз & два"
    ]


@pytest.mark.parametrize(
    ("body", "headings"),
    [
        ("<h1>Раз <b>два</b></h1>", [[1, "Раз два"]]),
        ("<h1></h1>", [[1, ""]]),
        ("<template><h1>скрыт</h1></template>", []),
    ],
)
def test_a1135_headings(body: str, headings: list[list[object]]) -> None:
    """A1135: текст заголовка с вложенными тегами, пустой, из `template` не взят."""
    assert facts(body).get("headings", []) == headings


def test_a1135_heading_limits() -> None:
    """A1135: 250 заголовков — первые 200; заголовок в 900 знаков — 300; оба признака."""
    f = facts("<h2>" + "я" * 900 + "</h2>" + "<h3>з</h3>" * 249)
    assert (len(f["headings"]), len(f["headings"][0][1])) == (200, 300)
    assert {"заголовки", "текст заголовка"} <= set(f["cut"])


@pytest.mark.parametrize(
    ("body", "words", "numbers"),
    [
        ("<script>раз</script><style>два</style><noscript>три</noscript>", 0, 0),
        ("<template>раз</template><svg><text>два</text></svg>", 0, 0),
        ("раз&nbsp;два", 2, 0),
        ("Цена 1&nbsp;200 за 3 шт.", 3, 2),
        ("2,5 кг, 7 и 12", 2, 3),
        ("из-за", 1, 0),
    ],
)
def test_a1138_words_and_numbers(body: str, words: int, numbers: int) -> None:
    """A1138: скрытые контейнеры вне счёта; неразрывный пробел; числа с разрядами и дробью."""
    f = facts(body)
    assert (f.get("words", 0), f.get("numbers", 0)) == (words, numbers)


def test_a1138_digest_ignores_case_and_spaces() -> None:
    """A1138: один текст в разном регистре и с разными пробелами — один `text_digest`."""
    assert facts("<p>Раз  Два</p>")["text_digest"] == facts("<p>раз\nдва </p>")["text_digest"]


@pytest.mark.parametrize(
    ("body", "count", "no_alt"),
    [
        ('<img src="a">', 1, 1),
        ('<img src="a" alt="">', 1, 0),
        ('<img src="a" alt="  ">', 1, 0),
        ('<img srcset="a 1x">', 1, 1),
        ('<noscript><img src="px"></noscript><template><img src="px"></template>', 0, 0),
    ],
)
def test_a1139_images(body: str, count: int, no_alt: int) -> None:
    """A1139: `alt=""` — с `alt`; без `src` — тоже картинка; `noscript` и `template` — вне счёта."""
    images = facts(body).get("images", {})
    assert (images.get("count", 0), images.get("no_alt", 0)) == (count, no_alt)


def test_a1139_image_limits() -> None:
    """A1139: адрес без `alt` — в списке; 150 без `alt` — 100 адресов и признак «картинки»."""
    assert facts('<img src="a">')["images"]["no_alt_src"] == ["https://site.example/a"]
    f = facts("".join(f'<img src="/{i}">' for i in range(150)))
    assert (f["images"]["no_alt"], len(f["images"]["no_alt_src"])) == (150, 100)
    assert "картинки" in f["cut"]


def test_svg_foreign_object_image_counts() -> None:
    """`<img>` в `<svg><foreignObject>` браузер рисует: своя проверка двух тегов, не текстовая."""
    body = '<svg><foreignObject><img src="f"></foreignObject></svg>'
    assert facts(body)["images"]["no_alt"] == 1


def test_a1140_links() -> None:
    """A1140: внутренние пути по порядку `page_links`, внешний хост, `nofollow` и меню."""
    f = facts(
        '<a href="/a">1</a><a href="/a#x">2</a><a href="https://www.site.example/b">3</a>'
        '<a href="https://other.example/">4</a><a href="mailto:x@site.example">5</a>'
        '<a rel="nofollow ugc" href="/c">6</a><nav><a href="/m">7</a></nav>'
    )
    links = f["links"]
    assert links["internal"] == ["/a", "/b", "/c", "/m"]
    assert links["external"] == {"count": 1, "hosts": ["other.example"]}
    assert (links["nofollow"], links["menu"]) == (1, ["/m"])
