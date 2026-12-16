"""Признаки для модели (A1484–A1491): автор и персоны, сведения о компании, прозрачность,
геосущности, вопросы и выводы в заголовках. Вывод всегда «ОК»: решающих причин у признаков нет.
Имена и адреса — условные."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from checks_sample import StubSupplier, check_row
from content_sample import article, judged, ld

from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.content.company import ORGANIZATIONS, POLICY_WORDS, has_words, path_words
from ai_geo_audit.checks.content.headings import QUESTION_WORDS, SUMMARY_WORDS
from ai_geo_audit.checks.content.people import SERVICE_NAMES
from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.reference.models import Method

EMPTY = Finding(Status.NO_DATA, Basis.EMPTY)
PERSON = {"@type": "Person", "name": "Имя Условное"}


def sign(value: int, detail: str) -> Finding:
    return Finding(Status.OK, Basis.FINDING, Decimal(value), detail=detail)


def linked(*paths: str, **facts: Any) -> dict[str, Any]:
    return {"links": {"internal": list(paths)}, **facts}


def heads(*pairs: tuple[int, str]) -> dict[str, Any]:
    return {"headings": [list(pair) for pair in pairs]}


@pytest.mark.parametrize(
    ("facts", "value"),
    [
        (ld({"@type": "Organization", "founder": PERSON, "employee": [PERSON, PERSON]}, PERSON), 4),
        (ld({"@type": "Organization", "founder": "Имя Условное"}), 0),
        ({}, 0),
        (ld({"@type": "Organization", "member": PERSON, "logo": PERSON}), 1),
        (ld(article(author=PERSON), {"@type": "Person", "worksFor": {"@type": "Thing"}}), 2),
        (ld({"@type": "WebPage", "mainEntity": {"@type": "Organization", "founder": PERSON}}), 0),
    ],
    ids=["founder_and_staff", "text", "no_markup", "other_property", "author_works", "two_deep"],
)
def test_a1484_persons(facts: dict[str, Any], value: int) -> None:
    """A1484: `Person` верхнего уровня и в названных свойствах на уровень вглубь; строка не в счёте.
    Сверх примеров: иное свойство и второй уровень — тоже."""
    found = judged("13.3", facts)
    assert found == sign(value, f"персон в JSON-LD: {value}")
    assert describe(found) == f"персон в JSON-LD: {value}"


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"authors": ["/a"]}, EMPTY),
        (
            ld(article(author={**PERSON, "sameAs": "https://a.test/1"})),
            sign(1, "автор в JSON-LD — Person, имя есть, профиль есть; rel=author: 0; meta: нет"),
        ),
        (
            ld(article(author={"@type": "Person", "name": " Admin "})),
            sign(1, "автор в JSON-LD — Person, служебное имя; rel=author: 0; meta: нет"),
        ),
        (
            ld(article(author={"@type": "Organization", "name": "ООО «Пример»"})),
            sign(1, "автор в JSON-LD — не Person, имя есть; rel=author: 0; meta: нет"),
        ),
        (
            ld(article(), authors=["/team/a"], meta={"author": "Имя Условное"}),
            sign(2, "автора в JSON-LD нет; rel=author: 1; meta: есть"),
        ),
        (
            ld(article(author={"@id": "#a"}), {"@id": "#a", **PERSON}),
            sign(1, "автор в JSON-LD — Person, имя есть; rel=author: 0; meta: нет"),
        ),
    ],
    ids=["not_article", "person", "service", "organization", "links_only", "by_id"],
)
def test_a1485_author(facts: dict[str, Any], expected: Finding) -> None:
    """A1485: места автора — разметка, `rel="author"`, `<meta name="author">`; у разметки — вид, имя
    и профиль; неподходящая страница — «Нет данных»."""
    assert judged("20", facts) == expected


@pytest.mark.parametrize(
    ("author", "said"),
    [
        ("Имя Условное", "строка, имя есть"),
        ("редактор", "строка, служебное имя"),
        ({"@type": "Person"}, "Person, имени нет"),
        ({"@type": "Person", "name": "  "}, "Person, имя пусто"),
        ({"@type": "Person", "name": 7}, "Person, имени нет"),
        ({"name": "Имя Условное"}, "не Person, имя есть"),
        ([5, "", PERSON, "Другое Имя"], "Person, имя есть, всего авторов: 2"),
        ({"@id": "#нет"}, "не Person, имени нет"),
        ({**PERSON, "sameAs": ["", " "]}, "Person, имя есть"),
        ({**PERSON, "sameAs": ["", "https://a.test/1"]}, "Person, имя есть, профиль есть"),
    ],
    ids=[
        "text",
        "service_text",
        "no_name",
        "blank_name",
        "number_name",
        "no_type",
        "list",
        "broken_id",
        "blank_profile",
        "profile_in_a_list",
    ],
)
def test_author_of_the_markup_in_words(author: object, said: str) -> None:
    """Сверх примеров: строка вместо объекта, имя числом и пустое, автор без типа, список — первый
    годный и их число, ссылка `@id` в никуда, пустой профиль и профиль списком."""
    expected = f"автор в JSON-LD — {said}; rel=author: 0; meta: нет"
    assert judged("20", ld(article(author=author))) == sign(1, expected)


@pytest.mark.parametrize(
    ("author", "described", "said"),
    [
        ({"@id": "#a", "name": "Имя Условное"}, PERSON, "Person, имя есть"),
        ({"@id": "#a", "name": "Имя Условное"}, {"@type": "Person"}, "Person, имя есть"),
        ({"@id": "#a", "name": "admin"}, PERSON, "Person, имя есть"),
        ({"@id": "#a", "@type": "Organization"}, PERSON, "не Person, имени нет"),
        ({"@id": "#b", "name": "Имя Условное"}, PERSON, "не Person, имя есть"),
    ],
    ids=["named", "name_of_the_link", "name_of_the_object", "own_type", "other_id"],
)
def test_author_without_a_type_is_described_by_its_id(
    author: dict[str, Any], described: dict[str, Any], said: str
) -> None:
    """A1485: автор с `@id` и именем, но без типа — тот, кого страница описала под этим `@id`. Сверх
    примеров: свойства описания сильнее, чего в нём нет — из самого автора; свой тип — без поиска,
    чужой `@id` и одна ссылка на тот же `@id` — не описание."""
    expected = f"автор в JSON-LD — {said}; rel=author: 0; meta: нет"
    facts = ld(article(author=author), {"@id": "#a"}, {"@id": "#a", **described})
    assert judged("20", facts) == sign(1, expected)


@pytest.mark.parametrize("author", [None, "", "  ", [], [5], 5, {}], ids=repr)
def test_nothing_in_the_author_is_no_author(author: object) -> None:
    """Сверх примеров: пустое и не своего вида — автора в разметке нет."""
    found = judged("20", ld(article(author=author)))
    assert found == sign(0, "автора в JSON-LD нет; rel=author: 0; meta: нет")


def test_article_of_microdata_is_judged_by_links_and_meta() -> None:
    """Сверх примеров: статья только в Microdata подходит; её имён свойств в месте автора нет."""
    facts = {
        "microdata": [{"type": "BlogPosting"}],
        "meta": {"author": " "},
        "authors": ["/a", "/b"],
    }
    assert judged("20", facts) == sign(1, "автора в JSON-LD нет; rel=author: 2; meta: нет")


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (
            linked("/about", "/kontakty", "/catalog"),
            sign(2, "ссылок «О компании» и «Контакты»: 2; в JSON-LD: нет"),
        ),
        (
            ld({"@type": "Organization", "telephone": "+7", "contactPoint": {"email": "a@a.test"}}),
            sign(2, "ссылок «О компании» и «Контакты»: 0; в JSON-LD: телефон, контакт"),
        ),
        ({}, sign(0, "ссылок «О компании» и «Контакты»: 0; в JSON-LD: нет")),
    ],
    ids=["links", "markup", "nothing"],
)
def test_a1486_company(facts: dict[str, Any], expected: Finding) -> None:
    """A1486: ссылки по словам пути и поля объекта организации; ничего — «ОК» с нулём."""
    assert judged("22", facts) == expected


@pytest.mark.parametrize("kind", sorted(ORGANIZATIONS))
def test_each_organization_type_gives_its_fields(kind: str) -> None:
    """Сверх примеров: каждый тип списка — организация; пустые поля и поля чужого типа — нет, поле в
    двух объектах — одно."""
    full = {"@type": kind, "email": "a@a.test", "address": "Город", "telephone": " ", "x": 1}
    facts = ld(full, {"@type": kind, "email": "b@b.test"}, {"@type": "Person", "telephone": "+7"})
    detail = "ссылок «О компании» и «Контакты»: 0; в JSON-LD: почта, адрес"
    assert judged("22", facts) == sign(2, detail)


@pytest.mark.parametrize(
    ("paths", "value"),
    [
        (("/privacy-policy", "/cookie", "/oferta"), 3),
        (("/politika-konfidencialnosti",), 1),
        ((), 0),
        (("/foreign-policy", "/special-offer"), 0),
    ],
    ids=["three", "translit", "nothing", "alike"],
)
def test_a1487_policies(paths: tuple[str, ...], value: int) -> None:
    """A1487: число внутренних ссылок на политики и соглашения. Сверх примеров: похожее слово —
    нет."""
    assert judged("23", linked(*paths)) == sign(value, f"ссылок на политики и соглашения: {value}")


@pytest.mark.parametrize("element", POLICY_WORDS)
def test_each_policy_element_is_found_by_its_own_path(element: str) -> None:
    """Сверх примеров: элемент списка записан словами пути."""
    assert has_words(path_words(f"/{element}"), element) is True


POSTAL = {"@type": "PostalAddress", "addressLocality": "Город"}
SHOP = {"@type": "LocalBusiness", "address": POSTAL, "areaServed": "Город", "geo": {"latitude": 1}}


@pytest.mark.parametrize(
    ("facts", "value", "detail"),
    [
        (ld({"@type": "Place", "address": POSTAL, "geo": {"latitude": 1}}), 2, (1, 0, 1, 0)),
        (ld({"@type": "LocalBusiness", "areaServed": "Город"}), 2, (0, 1, 0, 1)),
        (ld({"@type": "Organization", "address": "Город"}), 0, (0, 0, 0, 0)),
        ({}, 0, (0, 0, 0, 0)),
        (ld({"@type": "Organization", "address": ["Город", POSTAL], "geo": ""}), 1, (1, 0, 0, 0)),
        (ld(SHOP, SHOP, {"@type": "Thing"}), 8, (2, 2, 2, 2)),
    ],
    ids=["place", "local", "text_address", "nothing", "list", "two_shops"],
)
def test_a1488_geo(facts: dict[str, Any], value: int, detail: tuple[int, int, int, int]) -> None:
    """A1488: адрес `PostalAddress`, зона, координаты и `LocalBusiness`; адрес строкой — нет. Сверх
    примеров: адрес — в списке, пустые координаты — нет, признаки двух объектов — вместе."""
    said = "в JSON-LD — адресов: {}, зон: {}, координат: {}, LocalBusiness: {}".format(*detail)
    assert judged("34", facts) == sign(value, said)


@pytest.mark.parametrize(
    ("facts", "value", "total"),
    [
        (
            heads((2, "Как выбрать?"), (2, "Почему мы"), (2, "Доставка"), (3, "Как оплатить?")),
            2,
            3,
        ),
        (heads((2, "Доставка — быстро? "), (2, "Сроки: как есть"), (2, "Какао"), (1, "Как")), 1, 3),
        ({}, 0, 0),
    ],
    ids=["example", "mark_at_the_end", "no_headings"],
)
def test_a1489_questions(facts: dict[str, Any], value: int, total: int) -> None:
    """A1489: h2, что кончаются на «?» или начинаются вопросительным словом. Сверх примеров: слово —
    целиком."""
    assert judged("15.1", facts) == sign(value, f"вопросов среди h2: {value} из {total}")


@pytest.mark.parametrize(
    ("facts", "value"),
    [
        (heads((2, "Итоги"), (3, "Коротко о главном"), (2, "Summary"), (2, "Доставка")), 3),
        (heads((2, "TL;DR"), (4, "«В двух словах»"), (2, "Итоговая цена"), (2, "Наши выводы")), 2),
        ({}, 0),
    ],
    ids=["example", "phrase", "no_headings"],
)
def test_a1490_summaries(facts: dict[str, Any], value: int) -> None:
    """A1490: заголовки любого уровня, что начинаются словом или оборотом вывода. Сверх примеров:
    оборот, кавычки; слово — целиком и первое."""
    assert judged("15.2", facts) == sign(value, f"заголовков с выводом: {value}")


def test_the_word_lists_are_folded() -> None:
    """Сверх примеров: элементы словарей записаны уже сведёнными: иначе сравнение их не найдёт."""
    words = [*QUESTION_WORDS, *SUMMARY_WORDS, *SERVICE_NAMES]
    assert words == [" ".join(word.split()).casefold() for word in words]


@pytest.mark.parametrize("code", ["20", "22", "23", "34", "13.3", "15.1", "15.2"])
def test_a1491_signs_give_no_verdict_before_the_model(code: str) -> None:
    """A1491: строка «правила + модель» с признаком — «Нет данных», `model_part`, а правило
    звалось."""
    called = []
    rule = RULES[code]

    def counted(facts: Any, limits: Any) -> Finding:
        called.append(code)
        return rule.judge(facts, limits)

    row = replace(check_row("92"), code=code, method=Method.RULES_MODEL, thresholds={})
    facts = ld(article(author=PERSON), **linked("/about"))
    found = evaluate(
        row,
        rules={code: replace(rule, judge=counted)},
        facts=StubSupplier([("/a", facts)]),
        marks={},
    )
    assert (found.finding.status, found.finding.basis) == (Status.NO_DATA, Basis.MODEL_PART)
    assert [page.finding.basis for page in found.pages] == [Basis.MODEL_PART]
    assert called == [code]
