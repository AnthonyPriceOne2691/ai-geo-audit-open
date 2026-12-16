"""Пределы и вредная разметка (Ч5.2а1): A1141, A1142, A1932, непарные концы после глубокой стопки
и словарь тяжелее 1 МиБ — урезка ссылок, затем JSON-LD, и снятие самого тяжёлого ключа.

Предел ссылок — половина ключа набора `ONE` (его ставит автофикстура `conftest`)."""

from __future__ import annotations

import itertools
import json
import sys
import time
import tracemalloc

import params_sample
import pytest
from facts_sample import URL, facts, own
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ai_geo_audit.facts.collect import squeezed
from ai_geo_audit.facts.page import DICT_MAX, DIGEST_PIECE, LIMITS, page_facts

LINKS = params_sample.ONE.page_hrefs_max // 2
LD = '<script type="application/ld+json">{}</script>'


def test_a1141_limits_and_dictionary_size() -> None:
    """A1141: текст 3 МиБ, ссылок и скриптов больше пределов, пути по 300 байт — признаки по
    порядку таблицы и словарь ≤ 1 МиБ."""
    links = "".join(f'<a href="/{i:06d}{"x" * 293}">.</a>' for i in range(LINKS + 1))
    scripts = "".join(f'<script src="/{i}.js"></script>' for i in range(LIMITS["scripts"][0] + 1))
    f = facts(scripts + links + "<p>" + "слово " * (3 * 1024 * 1024 // 6) + "</p>")
    assert {"текст", "ссылки", "скрипты"} <= set(f["cut"])
    assert f["cut"].index("текст") < f["cut"].index("ссылки") < f["cut"].index("скрипты")
    assert len(json.dumps(f, ensure_ascii=False).encode()) <= 1024 * 1024


@pytest.mark.parametrize(("hosts", "cut"), [(100, []), (101, ["хосты"])])
def test_a1932_foreign_hosts_do_not_cut_own_links(hosts: int, cut: list[str]) -> None:
    """A1932: чужих хостов больше предела — признак «хосты», а не «ссылки»: свои ссылки за ними
    целы."""
    foreign = "".join(f'<a href="https://h{i}.example/">.</a>' for i in range(hosts))
    f = facts(foreign + '<a href="/a">1</a><nav><a href="/m">2</a></nav>')
    links = f["links"]
    assert f.get("cut", []) == cut
    assert (links["internal"], links["menu"]) == (["/a", "/m"], ["/m"])
    assert (links["external"]["count"], len(links["external"]["hosts"])) == (hosts, 100)


def test_a1142_hostile_markup() -> None:
    """A1142: незакрытые теги, `</title>` в скрипте, NUL, суррогат по ссылке, 100 000 `<div>`."""
    page = (
        '<html><body><p><b><i>раз<script>var s = "</title>";</script>'
        '<title>два\x00три</title><img src="a" alt="x\x00y">&#xD800;' + "<div>" * 100_000
    )
    f = facts(page)
    dumped = json.dumps(f, ensure_ascii=False)
    assert "\x00" not in dumped and "\\u0000" not in dumped
    assert f["titles"] == ["дватри"]
    assert json.loads(dumped) == f
    assert f["words"] >= 1


def test_unmatched_end_tags_stay_linear() -> None:
    """100 000 открытых `<div>`, затем 100 000 непарных `</span>`: разбор быстрее 10 с."""
    started = time.monotonic()
    facts("<div>" * 100_000 + "</span>" * 100_000)
    assert time.monotonic() - started < 10


def size(value: object) -> int:
    """Байт UTF-8 значения в JSON."""
    return len(json.dumps(value, ensure_ascii=False).encode())


def test_heavy_links_cut_from_end() -> None:
    """Ссылок меньше предела, но словарь тяжелее 1 МиБ: внутренние пути урезаны с конца, JSON-LD
    цел, признак «ссылки»."""
    paths = [f"/{i:06d}{'x' * 1400}" for i in range(DICT_MAX // 1400 + 50)]
    assert len(paths) < LINKS
    ld = LD.format('{"@type": "A"}')
    f = facts(ld + "".join(f'<a href="{path}">.</a>' for path in paths))
    kept = f["links"]["internal"]
    assert (kept, f["json_ld"]["types"], f["cut"]) == (paths[: len(kept)], ["A"], ["ссылки"])
    assert 0 < len(kept) < len(paths) and size(f) <= DICT_MAX


def test_links_then_json_ld_cut() -> None:
    """Путей мало: ссылки сняты целиком, затем JSON-LD урезан с конца; признаки — по порядку."""
    paths = [f"/{i:06d}{'x' * 1400}" for i in range(40)]
    per_script = 20
    items = [{"@type": "A", "n": i, "x": "y" * 11_000} for i in range(LIMITS["items"][0])]
    scripts = "".join(
        LD.format(json.dumps(items[i : i + per_script])) for i in range(0, len(items), per_script)
    )
    f = facts(scripts + "".join(f'<a href="{path}">.</a>' for path in paths))
    kept = f["json_ld"]["items"]
    assert "internal" not in f.get("links", {}) and kept == items[: len(kept)]
    assert (0 < len(kept) < len(items), f["cut"]) == (True, ["ссылки", "JSON-LD"])
    assert size(f) <= DICT_MAX


@pytest.mark.parametrize("unit", ["{}", "[[]]"], ids=["пустые объекты", "вложенные списки"])
def test_hostile_json_ld_does_not_outweigh_the_page(unit: str) -> None:
    """Страница в 1 МиБ — четыре скрипта JSON-LD по 255 КиБ из пустых объектов и списков: в памяти
    они в 16–25 раз тяжелее своего JSON. Разбор держит объектов не больше 8 МиБ в памяти, а не все
    скрипты, и без второй копии: пик — меньше 30 МиБ (до правки — вдвое больше). Словарь — не больше
    1 МиБ, объекты — с начала, признак «JSON-LD», типы — всех скриптов."""
    many = ",".join([unit] * (254 * 1024 // (len(unit) + 1)))
    scripts = [f'{{"@type": "T{i}", "a": [{many}]}}' for i in range(4)]
    body = "".join(LD.format(script) for script in scripts)
    tracemalloc.start()
    f = facts(body)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    kept = f["json_ld"]["items"]
    assert [item["@type"] for item in kept] == [f"T{i}" for i in range(len(kept))]
    assert (f["json_ld"]["types"], f["cut"]) == ([f"T{i}" for i in range(4)], ["JSON-LD"])
    assert 0 < len(kept) < 4 and size(f) <= DICT_MAX
    assert peak < 30 * 1024 * 1024, peak / 1024 / 1024


def test_heavy_json_ld_is_dropped_by_its_weight() -> None:
    """Объект, что в памяти тяжелее 8 МиБ, снят вместе со всеми после него — признак «JSON-LD»,
    типы на месте; объекты до него целы. Скрипт длиннее предела следующих не снимает."""
    heavy = '{"@type": "B", "a": [' + ",".join(["{}"] * 60_000) + "]}"
    long = json.dumps({"@type": "L", "x": "y" * 256 * 1024})
    texts = [long, '{"@type": "A"}', heavy, heavy, heavy, '{"@type": "C"}']
    f = facts("".join(LD.format(text) for text in texts))
    kept = [item["@type"] for item in f["json_ld"]["items"]]
    assert (kept, f["json_ld"]["types"], f["cut"]) == (["A", "B"], ["A", "B", "C"], ["JSON-LD"])


def test_plain_catalog_is_kept_whole() -> None:
    """Обычная разметка в памяти легче предела: четыре списка по 500 товаров с предложением и
    оценкой — больше 0,5 МиБ JSON-LD — в фактах целиком, без признака."""
    products = [
        {
            "@type": "Product",
            "name": f"Товар номер {i} с длинным именем",
            "image": [f"https://a.example.org/i/{i}-{n}.jpg" for n in range(2)],
            "offers": {"@type": "Offer", "price": 100 + i, "url": f"https://a.example.org/p/{i}"},
            "aggregateRating": {"@type": "AggregateRating", "ratingValue": 4.5, "reviewCount": i},
        }
        for i in range(2000)
    ]
    lists = [
        {"@type": "ItemList", "itemListElement": products[i : i + 500]} for i in range(0, 2000, 500)
    ]
    f = facts("".join(LD.format(json.dumps(item, ensure_ascii=False)) for item in lists))
    assert (f["json_ld"]["items"], "cut" in f, size(lists) > 512 * 1024) == (lists, False, True)


def names(count: int) -> str:
    """Незакрытые теги с разными именами, перед каждым — слово."""
    letters = "abcdefghijklmnopqrstuvwxyz"
    words = ("".join(name) for name in itertools.product(letters, repeat=4))
    return "".join(f"я<{name}>" for name in itertools.islice(words, count))


@pytest.mark.parametrize(
    ("body", "count", "limit"),
    [
        ("да " * 500_000, 500_000, 20),
        ("я<b>" * 50_000, 50_000, 3),
        ("<h1>" + "я<b>" * 50_000, 50_000, 4),
        ("я<abcd>" * 50_000, 50_000, 3),
        (names(50_000), 50_000, 9),
    ],
    ids=["короткие слова", "узлы", "узлы в заголовке", "имя из четырёх букв", "имена разные"],
)
def test_small_pieces_of_text_do_not_outweigh_the_page(body: str, count: int, limit: int) -> None:
    """Текст из коротких слов или узлов в один знак, все теги без конца: строка на каждый кусок или
    имя весила бы в двадцать раз больше его самого. Пик разбора — меньше `limit` МиБ, слова
    сосчитаны все."""
    tracemalloc.start()
    f = facts(body)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert (f["words"], "текст" in f.get("cut", [])) == (count, False)
    assert peak < limit * 1024 * 1024, peak / 1024 / 1024


def test_spaces_are_squeezed_like_split() -> None:
    """Сведение пробелов — то же, что `split` и склейка: все пробельные знаки Юникода, подряд и по
    краям."""
    spaces = [chr(code) for code in range(sys.maxunicode + 1) if chr(code).isspace()]
    text = "".join(f"{space}а{space * 5}б{space}" for space in spaces) + " " * 1000 + "в"
    for sample in (text, "", " ", "слово", "".join(spaces)):
        assert squeezed(sample) == " ".join(sample.split())


def test_digest_of_a_long_text_reads_it_whole() -> None:
    """Текст длиннее двух кусков дайджеста: другое последнее слово — другой дайджест, тот же текст
    заглавными — прежний."""
    text = "слово " * (DIGEST_PIECE // 2)
    ends = [facts(text + end)["text_digest"] for end in ("раз", "два")]
    assert ends[0] != ends[1]
    assert facts((text + "раз").upper())["text_digest"] == ends[0]


def test_heaviest_key_dropped() -> None:
    """Урезать нечего, а словарь тяжелее 1 МиБ: снят самый тяжёлый ключ, признак — его имя."""
    f = facts('<html lang="' + "x" * DICT_MAX + '"><title>раз</title>')
    assert ("lang" in f, f["titles"], f["cut"]) == (False, ["раз"], ["lang"])


#: Куски разметки для свойства: теги с вложением и без, вредные строки, метки кодировок.
PIECES = st.sampled_from(
    [
        "<html>",
        "<head>",
        "<title>",
        "</title>",
        "<body>",
        "<div>",
        "</div>",
        "<p>",
        '<a href="/a">',
        "</a>",
        '<a href="https://other.example/x">',
        '<img src="/i.png">',
        "<h1>",
        "</h1>",
        '<meta name="robots" content="noindex">',
        '<link rel="canonical" href="/c">',
        '<script type="application/ld+json">',
        "</script>",
        '<div itemscope itemtype="https://schema.org/Thing">',
        '<span itemprop="name">',
        '<meta charset="punycode">',
        '<meta charset="koi8-r">',
        "&#xD800;",
        "\x00",
        '{"@type": [',
        "]}",
        "<template>",
        "<svg>",
        "<!--",
    ]
)
BODIES = st.one_of(
    st.binary(max_size=4096),
    st.lists(st.one_of(PIECES, st.text(max_size=40)), max_size=200).map(
        lambda parts: "".join(parts).encode("utf-8", "surrogatepass")
    ),
)
HEADERS = st.lists(
    st.tuples(
        st.sampled_from(["Content-Type", "X-Robots-Tag", "Link", "Refresh"]),
        st.one_of(
            st.sampled_from(
                [
                    "text/html; charset=utf-7",
                    "text/html; charset=windows-1251",
                    "noindex, nofollow",
                    '</c>; rel="canonical"',
                ]
            ),
            st.text(max_size=60),
        ),
    ),
    max_size=4,
)


@settings(
    max_examples=300, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(body=BODIES, headers=HEADERS)
def test_page_facts_property(body: bytes, headers: list[tuple[str, str]]) -> None:
    """Свойство разбора (сверх примеров спеки, Ч5.2а2): любые байты тела и пары заголовков —
    `page_facts` без исключения, словарь проходит `json.dumps` без NaN и `json.loads` в то же,
    JSON — не больше 1 МиБ."""
    found = page_facts(body, URL, headers, own=own)
    text = json.dumps(found, ensure_ascii=False, allow_nan=False)
    assert json.loads(text) == found
    assert len(text.encode()) <= DICT_MAX
