"""Двадцать синтетических фрагментов типичной разметки сайтов.

Ч5.2а1. Все факты получаем из HTML страницы https://site.example/p.
Ожидания рассчитаны вручную. Правила Ч5.5 получают тот же словарь без дополнений.
Индексируемость по Ч5.2б проверяется для прочитанной страницы /p.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from content_sample import judged
from facts_sample import facts

from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.facts.indexable import reasons
from ai_geo_audit.facts.page import FACTS_VERSION


@pytest.mark.parametrize(
    ("html", "titles", "description", "heading", "expected"),
    [
        # 01. Имена атрибутов без учёта регистра. Все три значения различны.
        pytest.param(
            "<TITLE>Каталог</TITLE><META NAME=DESCRIPTION CONTENT=Новинки><H1>Товары</H1>",
            ["Каталог"],
            "Новинки",
            "Товары",
            Finding(Status.OK, Basis.FINDING),
            id="uppercase-unquoted",
        ),
        # 02. Перенос и отступ в title сводятся к одному пробелу.
        pytest.param(
            "<title>Доставка\n  заказа</title>"
            "<meta name=description content=Условия><h1>Доставка заказа</h1>",
            ["Доставка заказа"],
            "Условия",
            "Доставка заказа",
            Finding(Status.ERROR, Basis.FINDING, detail="title совпадает с h1"),
            id="title-newline",
        ),
        # 03. Неразрывный пробел в описании даёт совпадение с title.
        pytest.param(
            "<title>Новая коллекция</title>"
            '<meta name="description" content="Новая&nbsp;коллекция"><h1>Одежда</h1>',
            ["Новая коллекция"],
            "Новая коллекция",
            "Одежда",
            Finding(Status.ERROR, Basis.FINDING, detail="description повторяет title"),
            id="nonbreaking-space",
        ),
        # 04. Сохраняем текущее поведение для U+00AD. Слова различаются одним знаком.
        pytest.param(
            "<title>Доставка</title><meta name=description content=Условия><h1>До&shy;ставка</h1>",
            ["Доставка"],
            "Условия",
            "До\u00adставка",
            Finding(Status.OK, Basis.FINDING),
            id="soft-hyphen",
        ),
        # 05. С h1 совпадает только второй title. Для сравнения берётся первый.
        pytest.param(
            "<title>Магазин</title><title>Корзина</title>"
            "<meta name=description content=Заказ><h1>Корзина</h1>",
            ["Магазин", "Корзина"],
            "Заказ",
            "Корзина",
            Finding(Status.ERROR, Basis.FINDING, detail="несколько title"),
            id="two-titles",
        ),
    ],
)
def test_meta_from_html(
    html: str,
    titles: list[str],
    description: str,
    heading: str,
    expected: Finding,
) -> None:
    """Ч5.5, п. 4. Состав и порядок тегов до сравнения правилом 13."""
    found = facts(html)
    assert found["titles"] == titles
    assert found["descriptions"] == [description]
    assert found["headings"] == [[1, heading]]
    assert judged("13", found) == expected


def test_open_graph_only() -> None:
    """06. Ч5.5, п. 4. У карточки есть описание Open Graph, обычное отсутствует."""
    html = (
        "<title>Витрина</title>"
        '<meta property="og:description" content="Летние товары">'
        "<h1>Коллекция</h1>"
    )
    found = facts(html)
    assert found["meta"] == {"og:description": "Летние товары"}
    assert "descriptions" not in found
    expected = Finding(Status.ERROR, Basis.FINDING, detail="нет description")
    assert judged("13", found) == expected


def test_decorative_and_unlabelled_images() -> None:
    """07. Ч5.5, п. 6. Пустой alt задан. Без атрибута только вторая картинка."""
    found = facts('<img src="/line.svg" alt=""><img src="/photo.jpg">')
    assert found["images"] == {
        "count": 2,
        "no_alt": 1,
        "no_alt_src": ["https://site.example/photo.jpg"],
    }
    expected = Finding(Status.ERROR, Basis.FINDING, Decimal(1), detail="без alt: 1 из 2")
    assert judged("20.1", found) == expected


def test_noscript_fallback_image() -> None:
    """08. Ч5.2а1 и Ч5.5, п. 6. Единственная картинка внутри noscript исключена."""
    found = facts('<noscript><img src="/fallback.jpg"></noscript>')
    assert found["images"] == {"count": 0, "no_alt": 0}
    assert judged("20.1", found) == Finding(Status.NO_DATA, Basis.EMPTY)


def test_relative_canonical_with_trailing_slash() -> None:
    """09. Ч4.3в, Ч3.1а и Ч5.2б. От /p адрес p/ даёт другой путь /p/."""
    found = facts('<head><link rel="canonical" href="p/"></head>')
    assert found["canonicals"] == [
        {"address": "https://site.example/p/", "path": "/p/", "in_head": True},
    ]
    assert reasons("/p", Outcome.READ, found) == ["canonical на другую страницу: /p/"]


@pytest.mark.parametrize(
    ("html", "raw", "nofollow"),
    [
        # 10. none запрещает и индексирование, и переходы по ссылкам.
        pytest.param('<meta name="robots" content="none">', "none", True, id="robots-none"),
        # 11. Регистр NOINDEX не меняет запрет. Переходы по ссылкам разрешены.
        pytest.param(
            '<meta name="robots" content="NOINDEX">',
            "NOINDEX",
            False,
            id="robots-noindex",
        ),
    ],
)
def test_robots_indexability(html: str, raw: str, nofollow: bool) -> None:
    """Ч5.2а1 A1132 и Ч5.2б A1149. Одна причина исключения в обоих случаях."""
    found = facts(html)
    assert found["robots"]["raw"] == [["robots", raw]]
    assert found["robots"]["noindex"] is True
    assert found["robots"]["nofollow"] is nofollow
    assert found["robots"]["nosnippet"] is False
    assert reasons("/p", Outcome.READ, found) == ["noindex"]


def test_default_language_alternate() -> None:
    """12. Ч5.2а1 и Ч5.2б. Языковая альтернатива не задаёт canonical."""
    found = facts('<link rel="alternate" hreflang="x-default" href="/choose/">')
    assert found["hreflang"] == [["x-default", "https://site.example/choose/"]]
    assert "canonicals" not in found
    assert reasons("/p", Outcome.READ, found) == []


@pytest.mark.parametrize(
    ("scripts", "markup", "expected"),
    [
        # 13. Два объекта массива, из них одна персона.
        pytest.param(
            '<script type="application/ld+json">[{"@type":"Person"},{"@type":"WebPage"}]</script>',
            {
                "items": [{"@type": "Person"}, {"@type": "WebPage"}],
                "types": ["Person", "WebPage"],
                "broken": 0,
            },
            Finding(Status.OK, Basis.FINDING, Decimal(1), detail="персон в JSON-LD: 1"),
            id="json-array",
        ),
        # 14. Обёртка графа снимается. Два разных узла одного типа дают две персоны.
        pytest.param(
            '<script type="application/ld+json">'
            '{"@graph":[{"@type":"Person","@id":"#a"},{"@type":"Person","@id":"#b"}]}'
            "</script>",
            {
                "items": [
                    {"@type": "Person", "@id": "#a"},
                    {"@type": "Person", "@id": "#b"},
                ],
                "types": ["Person"],
                "broken": 0,
            },
            Finding(Status.OK, Basis.FINDING, Decimal(2), detail="персон в JSON-LD: 2"),
            id="json-graph",
        ),
        # 15. Лишняя запятая нарушает JSON. Единственный объект не попадает в факты.
        pytest.param(
            '<script type="application/ld+json">{"@type":"Person",}</script>',
            {"broken": 1},
            Finding(Status.OK, Basis.FINDING, Decimal(0), detail="персон в JSON-LD: 0"),
            id="json-trailing-comma",
        ),
        # 16. Комментарий портит первый скрипт. Из второго остаётся одна персона.
        pytest.param(
            '<script type="application/ld+json">{/* заметка */"@type":"Person"}</script>'
            '<script type="application/ld+json">{"@type":"Person"}</script>',
            {"items": [{"@type": "Person"}], "types": ["Person"], "broken": 1},
            Finding(Status.OK, Basis.FINDING, Decimal(1), detail="персон в JSON-LD: 1"),
            id="json-comment",
        ),
    ],
)
def test_json_ld_persons(scripts: str, markup: dict[str, object], expected: Finding) -> None:
    """Ч5.2а1 A1136 и Ч5.5, п. 3, 12. Правило 13.3 считает объекты Person."""
    found = facts(scripts)
    assert found["json_ld"] == markup
    assert judged("13.3", found) == expected


def test_nofollow_among_rel_words() -> None:
    """17. Ч4.3в и Ч5.5, п. 12. Одна ссылка с nofollow ведёт на политику."""
    html = (
        '<a href="/privacy-policy" rel="noopener nofollow noreferrer">Политика</a>'
        '<a href="/catalog" rel="noopener">Каталог</a>'
    )
    found = facts(html)
    assert found["links"]["nofollow"] == 1
    assert found["links"]["internal"] == ["/privacy-policy", "/catalog"]
    assert found["robots"]["nofollow"] is False
    detail = "ссылок на политики и соглашения: 1"
    assert judged("23", found) == Finding(Status.OK, Basis.FINDING, Decimal(1), detail=detail)


def test_base_resolves_menu_and_canonical() -> None:
    """18. Ч4.3в и Ч5.2б. Первая основа меняет оба адреса, якорь в путь не входит."""
    html = (
        '<base href="/shop/"><base href="/ignored/">'
        '<link rel="canonical" href="item">'
        '<nav><a href="item#price">Цена</a></nav>'
    )
    found = facts(html)
    assert found["links"]["internal"] == ["/shop/item"]
    assert found["links"]["menu"] == ["/shop/item"]
    assert found["canonicals"] == [
        {"address": "https://site.example/shop/item", "path": "/shop/item", "in_head": True},
    ]
    assert reasons("/p", Outcome.READ, found) == ["canonical на другую страницу: /shop/item"]


def test_empty_document() -> None:
    """19. Ч5.2а1 и Ч5.5, п. 4. Пустое тело даёт три причины в порядке тегов."""
    found = facts("")
    assert FACTS_VERSION == 1
    assert found["words"] == 0
    assert {"titles", "descriptions", "headings"}.isdisjoint(found)
    expected = Finding(Status.ERROR, Basis.FINDING, detail="нет title; нет description; нет h1")
    assert judged("13", found) == expected


def test_unclosed_question_heading() -> None:
    """20. Ч5.2а1 и Ч5.5, п. 12. В конце документа остаётся один вопрос без знака «?»."""
    found = facts("<h2>Как<br>оформить заказ")
    assert found["headings"] == [[2, "Как оформить заказ"]]
    assert found["words"] == 3
    expected = Finding(Status.OK, Basis.FINDING, Decimal(1), detail="вопросов среди h2: 1 из 1")
    assert judged("15.1", found) == expected
