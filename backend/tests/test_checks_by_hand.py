"""№2432. Ручной расчёт для четырёх страниц каждого правила Ч5.4а, пп. 4–10.
Для правила 11 дополнительно проверяется превышение нижней нормы на один байт.
Правила содержания 13, 15.1, 18 и 18.3 — по четыре страницы Ч5.5, пп. 1–5, 11–12.
Правила 20.1, 21, 28 и 29 — по четыре страницы Ч5.5, пп. 6–7, 9–10.
Разбор HTML, граф и индексируемость сверяются по Ч5.2а1 и Ч5.2б.
Вывод правила, обработка движком и записанная рекомендация сверяются отдельно.

Ч5.1, A730, A736 — статус и основание страницы. A731–A734 — итог по одной
странице при доле 50 %. A760 — рекомендация редакции только у итогов
«Ошибка» и «Внимание». Каждый пример получает отдельный синтетический аудит.
Пороги взяты из «Обозначений» Ч5.4. Ожидания заданы независимо от движка.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import pytest
from checks_sample import StubSupplier, check_row
from speed_facts import failed, measured, speed, speed_row
from sqlalchemy.ext.asyncio import AsyncEngine
from test_checks_record import JOB_A, audit_a, fetch, write

from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.crawl.page_fetch import Outcome
from ai_geo_audit.facts.graph import GraphBuild, GraphPage, Node
from ai_geo_audit.facts.indexable import reasons
from ai_geo_audit.facts.page import page_facts
from ai_geo_audit.reference.models import Method, Scope, Unit

NB = chr(0xA0)
KB = 1024
MB = 1_048_576
JS = "Сократите объём загружаемых скриптов."
VITALS = "Ускорьте отображение основного содержимого."
RESPONSE = "Сократите время ответа сервера."
WEIGHT = "Уменьшите суммарный вес ресурсов страницы."
ADVICE = {"8.4": JS, "9": VITALS, "10": RESPONSE, "11": WEIGHT}


class Example(NamedTuple):
    """Вход страницы и независимо рассчитанный вывод с советом для итога."""

    code: str
    facts: dict[str, object]
    status: Status
    basis: Basis
    value: Decimal | None
    threshold: Decimal | None
    unit: Unit | None
    words: str
    advice: str | None


CASES = {
    # Ч5.4а, п. 10, A1309. Ошибка при TBT > 370 мс или скриптах > 1 МБ.
    # 1023 КБ = 1 047 552 байта = 0,9990234375 МБ. Показ до тысячных — 0,999.
    "js-below-kb": Example(
        "8.4",
        speed(mobile=measured(lab={"script_weight": 1023 * KB})),
        Status.OK,
        Basis.MEASURE,
        Decimal("0.999"),
        Decimal(1),
        Unit.MEGABYTES,
        f"0,999{NB}МБ; порог — 1{NB}МБ",
        None,
    ),
    # Ч5.4а, п. 10. Обе границы допустимы, при равном статусе первым идёт TBT.
    "js-equal-mb": Example(
        "8.4",
        speed(mobile=measured(lab={"tbt": 370, "script_weight": MB, "long_tasks": 8})),
        Status.OK,
        Basis.MEASURE,
        Decimal(370),
        Decimal(370),
        Unit.MILLISECONDS,
        f"370{NB}мс; порог — 370{NB}мс",
        None,
    ),
    # Ч5.4а, п. 10, вопрос 4. Лишний байт даёт 1,00000095367431640625 МБ.
    "js-above-byte": Example(
        "8.4",
        speed(mobile=measured(lab={"tbt": 369, "script_weight": 1_048_577})),
        Status.ERROR,
        Basis.MEASURE,
        Decimal("1.000001"),
        Decimal(1),
        Unit.MEGABYTES,
        f"1,000001{NB}МБ; порог — 1{NB}МБ",
        JS,
    ),
    # Ч5.4а, пп. 6, 10. Число долгих задач само по себе не даёт оценки.
    "js-empty": Example(
        "8.4",
        speed(mobile=measured(lab={"long_tasks": 12})),
        Status.NO_DATA,
        Basis.EMPTY,
        None,
        None,
        None,
        "у источника нет данных",
        None,
    ),
    # Ч5.4а, пп. 6–7, A1300. Поле страницы раньше лаборатории. 3299 мс = 3,299 с.
    "vitals-below": Example(
        "9",
        speed(mobile=measured(page={"lcp": 3299}, lab={"lcp": 4100})),
        Status.OK,
        Basis.MEASURE,
        Decimal("3.299"),
        Decimal("3.3"),
        Unit.SECONDS,
        f"3,299{NB}с; порог — 3,3{NB}с",
        None,
    ),
    # Ч5.4а, п. 7, A1302–A1303. Все три границы допустимы, первым идёт LCP.
    "vitals-equal": Example(
        "9",
        speed(mobile=measured(page={"lcp": 3300, "cls": 0.15, "inp": 430})),
        Status.OK,
        Basis.MEASURE,
        Decimal("3.3"),
        Decimal("3.3"),
        Unit.SECONDS,
        f"3,3{NB}с; порог — 3,3{NB}с",
        None,
    ),
    # Ч5.4а, п. 7. 3301 мс = 3,301 с > 3,3 с.
    "vitals-above": Example(
        "9",
        speed(mobile=measured(page={"lcp": 3301, "cls": 0.14, "inp": 429})),
        Status.ERROR,
        Basis.MEASURE,
        Decimal("3.301"),
        Decimal("3.3"),
        Unit.SECONDS,
        f"3,301{NB}с; порог — 3,3{NB}с",
        VITALS,
    ),
    # Ч5.4а, пп. 6–7, A1304. Поле у неудавшегося замера не участвует.
    "vitals-not-collected": Example(
        "9",
        speed(mobile=failed("сбой сети", page={"lcp": 3301})),
        Status.NO_DATA,
        Basis.NOT_COLLECTED,
        None,
        None,
        None,
        "данные не собраны",
        None,
    ),
    # Ч5.4а, пп. 6, 8, A1306. TTFB страницы 1099 мс = 1,099 с < 1,1 с.
    "response-below": Example(
        "10",
        speed(mobile=measured(page={"ttfb": 1099}, origin={"ttfb": 1200})),
        Status.OK,
        Basis.MEASURE,
        Decimal("1.099"),
        Decimal("1.1"),
        Unit.SECONDS,
        f"1,099{NB}с; порог — 1,1{NB}с",
        None,
    ),
    # Ч5.4а, пп. 6, 8. Поле сайта 1100 мс = 1,1 с, граница допустима.
    "response-equal": Example(
        "10",
        speed(mobile=measured(origin={"ttfb": 1100}, lab={"server": 1300})),
        Status.OK,
        Basis.MEASURE,
        Decimal("1.1"),
        Decimal("1.1"),
        Unit.SECONDS,
        f"1,1{NB}с; порог — 1,1{NB}с",
        None,
    ),
    # Ч5.4а, пп. 6, 8. Оба поля отсутствуют, ответ сервера 1101 мс > 1100 мс.
    "response-above": Example(
        "10",
        speed(mobile=measured(lab={"server": 1101})),
        Status.ERROR,
        Basis.MEASURE,
        Decimal("1.101"),
        Decimal("1.1"),
        Unit.SECONDS,
        f"1,101{NB}с; порог — 1,1{NB}с",
        RESPONSE,
    ),
    # Ч5.4а, пп. 6, 8, A1305. Замер есть, ни один источник не дал TTFB.
    "response-empty": Example(
        "10",
        speed(mobile=measured()),
        Status.NO_DATA,
        Basis.EMPTY,
        None,
        None,
        None,
        "у источника нет данных",
        None,
    ),
    # Ч5.4а, п. 9, A1307. 6144 КБ = 6 МБ. Максимум на байт выше нормы,
    # но ниже 9 МБ. Для «Внимания» в основании указывается порог 6 МБ.
    "weight-below-error": Example(
        "11",
        speed(
            mobile=measured(lab={"weight": 6144 * KB}),
            desktop=measured(lab={"weight": 6_291_457}),
        ),
        Status.ATTENTION,
        Basis.MEASURE,
        Decimal("6.000001"),
        Decimal(6),
        Unit.MEGABYTES,
        f"6,000001{NB}МБ; порог «Внимание» — 6{NB}МБ",
        WEIGHT,
    ),
    # Ч5.4а, п. 9, A1307. На байт ниже 9 МБ — 8,99999904632568359375 МБ.
    # Выше нормы 6 МБ, поэтому «Внимание» с порогом 6 МБ и советом редакции.
    "weight-one-byte-below-error": Example(
        "11",
        speed(mobile=measured(lab={"weight": 9_437_183})),
        Status.ATTENTION,
        Basis.MEASURE,
        Decimal("8.999999"),
        Decimal(6),
        Unit.MEGABYTES,
        f"8,999999{NB}МБ; порог «Внимание» — 6{NB}МБ",
        WEIGHT,
    ),
    # Ч5.4а, п. 9. 9 МБ = 9216 КБ = 9 437 184 байта. Граница ошибки включена.
    "weight-equal-error": Example(
        "11",
        speed(mobile=measured(lab={"weight": 9 * MB})),
        Status.ERROR,
        Basis.MEASURE,
        Decimal(9),
        Decimal(9),
        Unit.MEGABYTES,
        f"9{NB}МБ; порог — 9{NB}МБ",
        WEIGHT,
    ),
    # Ч5.4а, п. 9, вопрос 4. 9 437 185 байт = 9,00000095367431640625 МБ.
    "weight-above-error": Example(
        "11",
        speed(mobile=measured(lab={"weight": 9_437_185})),
        Status.ERROR,
        Basis.MEASURE,
        Decimal("9.000001"),
        Decimal(9),
        Unit.MEGABYTES,
        f"9,000001{NB}МБ; порог — 9{NB}МБ",
        WEIGHT,
    ),
    # Ч5.4а, пп. 4, 9, A1308. Страница вне выборки, строк замера нет.
    "weight-not-collected": Example(
        "11",
        {},
        Status.NO_DATA,
        Basis.NOT_COLLECTED,
        None,
        None,
        None,
        "данные не собраны",
        None,
    ),
}


@pytest.mark.parametrize("name", list(CASES))
async def test_page_and_recorded_advice_by_hand(committed: AsyncEngine, name: str) -> None:
    """Ч5.1, A730–A736, A760. Сравнить вывод страницы и сохранённый совет с расчётом."""
    case = CASES[name]
    path = f"/{name}"
    row = replace(
        speed_row(case.code),
        scope=Scope.SAMPLE,
        share_percent=Decimal(50),
        recommendation=ADVICE[case.code],
    )
    supplier = StubSupplier([(path, case.facts)])
    verdict = evaluate(row, rules=RULES, facts=supplier, marks={})
    (page,) = verdict.pages
    assert page.page == path
    found = page.finding
    assert (found.status, found.basis) == (case.status, case.basis)
    assert (found.value, found.threshold, found.unit) == (case.value, case.threshold, case.unit)
    assert describe(found, unit=verdict.unit) == case.words

    # Одна страница даёт 0 или 100 % ошибок, при отсутствии оценки знаменатель пуст.
    assert verdict.finding.status is case.status
    number = await audit_a(committed)
    assert number is not None
    written = await write(committed, number, JOB_A, (verdict, row))
    assert written.result_id is not None
    (saved,) = await fetch("SELECT id, audit_id, code, status, recommendation FROM check_results")
    assert tuple(saved) == (written.result_id, number, case.code, case.status.value, case.advice)


# Ч5.5, пп. 1–3. Одна прочитанная страница в выборке, доля строки 50 %.
# Ч5.1, A736, A760. Совет берётся из синтетической строки редакции.
META_ADVICE = "Исправьте заголовок и описание страницы."
QUESTION_ADVICE = "Проверьте формулировки вопросов в заголовках."
TEXT_ADVICE = "Устраните повтор текста на других страницах."
PROFILE_ADVICE = "Добавьте ссылку на профиль бренда."
ALT_ADVICE = "Добавьте атрибут alt к изображениям."
DATE_ADVICE = "Проверьте даты публикации и обновления статьи."
NAVIGATION_ADVICE = "Проверьте внутренние ссылки и хлебные крошки."
INBOUND_ADVICE = "Добавьте ссылки на страницу с других страниц сайта."
CONTENT_ADVICE = {
    "13": META_ADVICE,
    "15.1": QUESTION_ADVICE,
    "18": TEXT_ADVICE,
    "18.3": PROFILE_ADVICE,
    "20.1": ALT_ADVICE,
    "21": DATE_ADVICE,
    "28": NAVIGATION_ADVICE,
    "29": INBOUND_ADVICE,
}
ZERO_WIDTH = chr(0x200B)
RUSSIAN = "Ёжик"
RAW_OK = Finding(Status.OK, Basis.FINDING)
MODEL_PART = Finding(Status.NO_DATA, Basis.MODEL_PART)
MODEL_ERROR = Finding(
    Status.ERROR,
    Basis.FINDING,
    detail=f"ошибка на 1 из 1{NB}страницы (100{NB}%); доля — 50{NB}%",
)
SHARE_OK = Finding(Status.OK, Basis.SHARE, threshold=Decimal(50))
SHARE_ERROR = Finding(Status.ERROR, Basis.SHARE, threshold=Decimal(50))
CUT_PROFILE = Finding(Status.NO_DATA, Basis.NOT_COLLECTED, detail="факты страницы обрезаны")


class ContentExample(NamedTuple):
    """Ручные ожидания для правила, страницы движка, итога и совета."""

    code: str
    facts: dict[str, object]
    raw: Finding
    page: Finding
    result: Finding
    advice: str | None


# Ч5.5, п. 4, A1473–A1474. Причины перечисляются в порядке проверки тегов.
META_FOLDED = Finding(
    Status.ERROR,
    Basis.FINDING,
    detail="несколько h1; title совпадает с h1; description повторяет title",
)
META_EMPTY = Finding(Status.ERROR, Basis.FINDING, detail="нет title; нет description")
META_ABSENT = Finding(Status.ERROR, Basis.FINDING, detail="нет description; нет h1")
TEXT_ONCE = Finding(Status.ERROR, Basis.FINDING, detail="тот же текст у других страниц: 1")
TEXT_MANY = Finding(Status.ERROR, Basis.FINDING, detail="тот же текст у других страниц: 4")
PROFILE_ONE = Finding(Status.OK, Basis.FINDING, Decimal(1), detail="профилей бренда: 1")
PROFILE_TWO = Finding(Status.OK, Basis.FINDING, Decimal(2), detail="профилей бренда: 2")
PROFILE_NONE = Finding(Status.ERROR, Basis.FINDING, detail="ссылок на профили бренда нет")

# Ч5.5, пп. 6–7. При отсутствии изображений у страницы empty, у итога model_part.
EMPTY = Finding(Status.NO_DATA, Basis.EMPTY)
ALT_MISSING = Finding(Status.ERROR, Basis.FINDING, Decimal(1), detail="без alt: 1 из 1")
ALT_EMPTY = Finding(Status.OK, Basis.FINDING, Decimal(0), detail="без alt: 0 из 1")
ALT_MIXED = Finding(Status.ERROR, Basis.FINDING, Decimal(2), detail="без alt: 2 из 4")
DATES_OK = Finding(
    Status.OK,
    Basis.FINDING,
    detail="публикация — разметка; обновление — разметка",
)
DATES_EARLY = Finding(Status.ERROR, Basis.FINDING, detail="обновление раньше публикации")
DATES_APART = Finding(Status.ERROR, Basis.FINDING, detail="даты публикации расходятся")

# Ч5.5, пп. 9–10. Одна ошибка из одной страницы даёт 100 % при доле строки 50 %.
DEAD_END = Finding(Status.ERROR, Basis.FINDING, detail="тупик: внутренних ссылок нет")
NEAR = Finding(Status.OK, Basis.FINDING, detail="глубина 1, ссылок меню: 0")
NO_CRUMBS = Finding(Status.ERROR, Basis.FINDING, detail="хлебных крошек в разметке нет")
WITH_CRUMBS = Finding(Status.OK, Basis.FINDING, detail="глубина 2, ссылок меню: 1")
HOME_ZERO = Finding(Status.OK, Basis.FINDING, Decimal(0), detail="входящих ссылок: 0")
NO_INBOUND = Finding(Status.ERROR, Basis.FINDING, detail="входящих ссылок нет")
ONE_INBOUND = Finding(Status.OK, Basis.FINDING, Decimal(1), detail="входящих ссылок: 1")


def article_dates(modified: str) -> dict[str, object]:
    """Публикация в полдень UTC, обновление в заданный момент накануне."""
    item = {
        "@type": "Article",
        "datePublished": "2026-03-02T15:00:00+03:00",
        "dateModified": modified,
    }
    return {"json_ld": {"items": [item]}}


CONTENT_CASES = {
    # Ч5.5, пп. 3–4, A1472. Четыре кириллических знака занимают восемь байт.
    # U+200B по краям h1 не входит в пробельные символы, совпадения с title нет.
    "meta-russian-invisible": ContentExample(
        "13",
        {
            "titles": [RUSSIAN],
            "descriptions": ["Про лесного зверя"],
            "headings": [[1, f"{ZERO_WIDTH}ёжик{ZERO_WIDTH}"]],
        },
        RAW_OK,
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Ч5.5, п. 4, A1474. Пробелы и регистр сводятся к «ёжик в лесу».
    # Два H1 дают отдельную причину, сравнивается первый непустой H1.
    "meta-folded-two-h1": ContentExample(
        "13",
        {
            "titles": [f" {NB}ЁЖИК  В ЛЕСУ{NB}"],
            "descriptions": ["ёжик в лесу"],
            "headings": [[1, f"Ёжик{NB}в лесу"], [1, "Другой заголовок"]],
        },
        META_FOLDED,
        META_FOLDED,
        MODEL_ERROR,
        META_ADVICE,
    ),
    # Ч5.5, п. 4, A1473. Пустая строка и одни пробелы не дают значений.
    "meta-empty-fields": ContentExample(
        "13",
        {"titles": [""], "descriptions": [f" {NB} "], "headings": [[1, "Звери"]]},
        META_EMPTY,
        META_EMPTY,
        MODEL_ERROR,
        META_ADVICE,
    ),
    # Ч5.5, п. 4, A1473. Ключей descriptions и headings нет вовсе.
    "meta-absent-fields": ContentExample(
        "13",
        {"titles": ["Лесные звери"]},
        META_ABSENT,
        META_ABSENT,
        MODEL_ERROR,
        META_ADVICE,
    ),
    # Ч5.5, п. 12, A1489. Два вопроса из трёх H2. H1 и H3 не входят в счёт.
    "questions-two-of-three": ContentExample(
        "15.1",
        {
            "headings": [
                [1, "Кто здесь?"],
                [2, f"{NB}КАК выбрать "],
                [2, f"Доставка?{NB}"],
                [2, "Цены"],
                [3, "Почему?"],
            ]
        },
        Finding(Status.OK, Basis.FINDING, Decimal(2), detail="вопросов среди h2: 2 из 3"),
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Ч5.5, п. 12. «Какао» не начинается словом «как», вторая строка — не вопрос.
    "questions-whole-word": ContentExample(
        "15.1",
        {"headings": [[2, "Какао"], [2, "Цена и как её узнать"]]},
        Finding(Status.OK, Basis.FINDING, Decimal(0), detail="вопросов среди h2: 0 из 2"),
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Ч5.5, п. 12. Два признака у первого H2 дают один вопрос.
    # У второго после вопросительного знака остаётся U+200B. Пустой H2 входит в итог.
    "questions-invisible-end": ContentExample(
        "15.1",
        {"headings": [[2, "ГДЕ купить?"], [2, f"Доставка?{ZERO_WIDTH}"], [2, ""]]},
        Finding(Status.OK, Basis.FINDING, Decimal(1), detail="вопросов среди h2: 1 из 3"),
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Ч5.5, п. 12, A1489–A1491. Заголовков нет, признак равен нулю.
    "questions-absent": ContentExample(
        "15.1",
        {},
        Finding(Status.OK, Basis.FINDING, Decimal(0), detail="вопросов среди h2: 0 из 0"),
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Ч5.5, п. 5, A1475. Явный ноль означает отсутствие повторов.
    "text-unique": ContentExample(
        "18",
        {"same_text": 0},
        RAW_OK,
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Ч5.5, п. 5. Одна другая страница с тем же текстом уже даёт ошибку.
    "text-one-repeat": ContentExample(
        "18",
        {"same_text": 1},
        TEXT_ONCE,
        TEXT_ONCE,
        MODEL_ERROR,
        TEXT_ADVICE,
    ),
    # Ч5.5, п. 5. В основании четыре другие страницы, сама проверяемая не добавляется.
    "text-four-repeats": ContentExample(
        "18",
        {"same_text": 4},
        TEXT_MANY,
        TEXT_MANY,
        MODEL_ERROR,
        TEXT_ADVICE,
    ),
    # Ч5.5, п. 5, A1475. До решения владельца фиксируем текущее «ОК» правила
    # при отсутствии same_text. Ч5.5а, A1470 — итог движка model_part.
    "text-missing-owner-decision": ContentExample(
        "18",
        {"outcome": "read"},
        RAW_OK,
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Ч5.5, п. 11, A1481. Площадка и её поддомен дают два профиля.
    "profiles-host-and-subdomain": ContentExample(
        "18.3",
        {"links": {"external": {"hosts": ["social.example", "m.social.example"]}}},
        PROFILE_TWO,
        PROFILE_TWO,
        SHARE_OK,
        None,
    ),
    # Ч5.5, п. 11. Чужой суффикс и похожее имя не подходят. Person исключён.
    "profiles-other-hosts": ContentExample(
        "18.3",
        {
            "links": {"external": {"hosts": ["notsocial.example", "social.example.test"]}},
            "json_ld": {"items": [{"@type": "Person", "sameAs": "https://a.test/p"}]},
        },
        PROFILE_NONE,
        PROFILE_NONE,
        SHARE_ERROR,
        PROFILE_ADVICE,
    ),
    # Ч5.5, п. 11. В обрезанном списке отсутствие профиля не доказано.
    "profiles-cut-hosts": ContentExample(
        "18.3",
        {"links": {"external": {"hosts": ["other.test"]}}, "cut": ["хосты"]},
        CUT_PROFILE,
        CUT_PROFILE,
        Finding(Status.NO_DATA, Basis.NOT_COLLECTED),
        None,
    ),
    # Ч5.5, п. 11. При обрезке остаётся один непустой sameAs организации.
    "profiles-found-in-cut": ContentExample(
        "18.3",
        {
            "json_ld": {
                "items": [{"@type": "Organization", "sameAs": [" ", "https://a.test/brand"]}]
            },
            "truncated": True,
        },
        PROFILE_ONE,
        PROFILE_ONE,
        SHARE_OK,
        None,
    ),
    # Ч5.5, п. 6, A1476. У единственной картинки отсутствует атрибут alt.
    "alt-missing": ContentExample(
        "20.1",
        {"images": {"count": 1, "no_alt": 1}},
        ALT_MISSING,
        ALT_MISSING,
        MODEL_ERROR,
        ALT_ADVICE,
    ),
    # Пустой alt присутствует. Ошибок 0 из 1, до ответа модели совета нет.
    "alt-empty": ContentExample(
        "20.1",
        {"images": {"count": 1, "no_alt": 0}},
        ALT_EMPTY,
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Из четырёх изображений у двух нет alt, у двух он есть, включая пустой.
    "alt-mixed": ContentExample(
        "20.1",
        {"images": {"count": 4, "no_alt": 2}},
        ALT_MIXED,
        ALT_MIXED,
        MODEL_ERROR,
        ALT_ADVICE,
    ),
    # Изображений нет. Правило даёт empty, итог комбинированной проверки — model_part.
    "alt-no-images": ContentExample(
        "20.1",
        {"images": {"count": 0, "no_alt": 0}},
        EMPTY,
        EMPTY,
        MODEL_PART,
        None,
    ),
    # Ч5.5, п. 7, A1477–A1478. 15:00 +03:00 = 12:00 UTC.
    # Обновление раньше публикации на 86 399 секунд, на секунду меньше допуска.
    "date-under-day": ContentExample(
        "21",
        article_dates("2026-03-01T12:00:01Z"),
        DATES_OK,
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # Ровно 86 400 секунд допустимы.
    "date-exact-day": ContentExample(
        "21",
        article_dates("2026-03-01T12:00:00Z"),
        DATES_OK,
        MODEL_PART,
        MODEL_PART,
        None,
    ),
    # 86 401 секунда превышает допуск на одну секунду.
    "date-over-day": ContentExample(
        "21",
        article_dates("2026-03-01T11:59:59Z"),
        DATES_EARLY,
        DATES_EARLY,
        MODEL_ERROR,
        DATE_ADVICE,
    ),
    # У дат публикации без времени разница по календарю два дня, больше одного.
    "date-calendar-apart": ContentExample(
        "21",
        {
            "json_ld": {"items": [{"@type": "Article", "datePublished": "2026-03-01"}]},
            "meta": {"article:published_time": "2026-03-03"},
        },
        DATES_APART,
        DATES_APART,
        MODEL_ERROR,
        DATE_ADVICE,
    ),
    # Ч5.5, п. 9, A1479. На глубине 1 отсутствие ссылок даёт только тупик.
    "nav-no-links": ContentExample(
        "28",
        {"depth": 1, "links": {"internal": []}},
        DEAD_END,
        DEAD_END,
        SHARE_ERROR,
        NAVIGATION_ADVICE,
    ),
    # До решения владельца явная ссылка на свой путь предотвращает тупик.
    "nav-self": ContentExample(
        "28",
        {"depth": 1, "links": {"internal": ["/nav-self"]}},
        NEAR,
        NEAR,
        SHARE_OK,
        None,
    ),
    # На глубине 2 даже при наличии ссылки требуются хлебные крошки.
    "nav-depth-two": ContentExample(
        "28",
        {"depth": 2, "links": {"internal": ["/"]}},
        NO_CRUMBS,
        NO_CRUMBS,
        SHARE_ERROR,
        NAVIGATION_ADVICE,
    ),
    # На той же глубине есть BreadcrumbList и одна ссылка меню.
    "nav-depth-two-crumbs": ContentExample(
        "28",
        {
            "depth": 2,
            "links": {"internal": ["/"], "menu": ["/"]},
            "json_ld": {"items": [{"@type": "BreadcrumbList"}]},
        },
        WITH_CRUMBS,
        WITH_CRUMBS,
        SHARE_OK,
        None,
    ),
    # Ч5.5, п. 10, A1480. Главная с глубиной 0 допускает ноль входящих.
    "inbound-home": ContentExample(
        "29",
        {"depth": 0, "inbound": 0},
        HOME_ZERO,
        HOME_ZERO,
        SHARE_OK,
        None,
    ),
    # В полном графе у недостижимой страницы нет входящих.
    "inbound-orphan": ContentExample(
        "29",
        {"inbound": 0, "orphan": True},
        NO_INBOUND,
        NO_INBOUND,
        SHARE_ERROR,
        INBOUND_ADVICE,
    ),
    # Один источник достаточен, повтор адреса с фрагментом не добавляет второй.
    "inbound-one": ContentExample(
        "29",
        {"depth": 1, "inbound": 1},
        ONE_INBOUND,
        ONE_INBOUND,
        SHARE_OK,
        None,
    ),
    # Неизвестный счёт в неполном графе не доказывает ноль входящих.
    "inbound-unknown": ContentExample(
        "29",
        {},
        EMPTY,
        EMPTY,
        EMPTY,
        None,
    ),
}


def test_russian_title_characters_and_utf8_bytes_by_hand() -> None:
    """Ч5.5, пп. 3–4. Вход первого примера — четыре буквы по два байта UTF-8."""
    assert CONTENT_CASES["meta-russian-invisible"].facts["titles"] == ["Ёжик"]
    assert (len(RUSSIAN), len(RUSSIAN.encode("utf-8"))) == (4, 8)
    assert len(f"{ZERO_WIDTH}ёжик{ZERO_WIDTH}") == 6
    assert len(f"{ZERO_WIDTH}ёжик{ZERO_WIDTH}".encode()) == 14


@pytest.mark.parametrize("name", list(CONTENT_CASES))
async def test_content_rule_engine_and_advice_by_hand(committed: AsyncEngine, name: str) -> None:
    """Ч5.5, пп. 1–7, 9–12. Ч5.5а, A1470. Ч5.1, A736 и A760."""
    case = CONTENT_CASES[name]
    path = "/" if name == "inbound-home" else f"/{name}"
    raw = RULES[case.code].judge(case.facts, {})
    assert raw == case.raw
    method = Method.RULES if case.code in {"18.3", "28", "29"} else Method.RULES_MODEL
    row = replace(
        check_row("92", params=[]),
        code=case.code,
        method=method,
        scope=Scope.SAMPLE,
        share_percent=Decimal(50),
        recommendation=CONTENT_ADVICE[case.code],
    )
    supplier = StubSupplier([(path, case.facts)])
    verdict = evaluate(row, rules=RULES, facts=supplier, marks={})
    (page,) = verdict.pages
    assert (page.page, page.finding) == (path, case.page)
    assert verdict.finding == case.result
    if case.result is MODEL_PART:
        assert describe(verdict.finding) == "нет итога ИИ-части проверки"
    if case.raw.detail and case.raw.basis is Basis.FINDING:
        assert describe(raw) == case.raw.detail

    number = await audit_a(committed)
    assert number is not None
    stored = await write(committed, number, JOB_A, (verdict, row))
    assert stored.result_id is not None
    (saved,) = await fetch(
        "SELECT audit_id, code, status, basis, recommendation FROM check_results"
    )
    assert tuple(saved) == (
        number,
        case.code,
        case.result.status.value,
        case.result.basis.value,
        case.advice,
    )


def own_path(address: str) -> str | None:
    """Синтетический сайт с одним хостом и путями без параметров."""
    parts = urlsplit(address)
    return parts.path if parts.hostname == "site.example" else None


def parse_page(path: str, html: str) -> dict[str, Any]:
    """Разобрать синтетическую страницу без запросов к сайту."""
    return page_facts(html.encode(), f"https://site.example{path}", [], own=own_path)


MIXED_IMAGES = '<img src="/a"><img src="/b" alt=""><img src="/c" alt="Лес"><img src="/d">'


@pytest.mark.parametrize(
    ("name", "html"),
    [
        ("alt-missing", '<img src="/one.png">'),
        ("alt-empty", '<img src="/one.png" alt="">'),
        ("alt-mixed", MIXED_IMAGES),
        ("alt-no-images", "<p>Только текст</p>"),
    ],
)
def test_alt_counts(name: str, html: str) -> None:
    """Ч5.2а1 и Ч5.5, п. 6. Счёт из HTML сравнивается с ручным входом правила."""
    case = CONTENT_CASES[name]
    facts = parse_page(f"/{name}", html)
    images = facts["images"]
    counts = {key: images[key] for key in ("count", "no_alt")}
    assert counts == case.facts["images"]
    assert RULES["20.1"].judge(facts, {}) == case.raw


def test_link_graph() -> None:
    """Ч5.2б, A1147, A1149, A1930–A1931. Ч5.5, пп. 9–10."""
    home = """
    <a href="/nav-no-links">Пустая</a>
    <a href="/nav-self">Сама</a>
    <a href="/closed">Закрытая</a>
    <a href="/broken">Ошибка</a>
    <a href="/inbound-one">Цель</a>
    <a href="/inbound-one#part">Раздел</a>
    <a href="/blocked">Закрыта robots.txt</a>
    """
    html = {
        "/": home,
        "/nav-no-links": "<p>Без ссылок</p>",
        "/nav-self": '<a href="/nav-self">На себя</a>',
        "/closed": '<head><meta name="robots" content="noindex"></head>',
        "/inbound-one": '<p id="part">Раздел</p>',
        "/inbound-orphan": '<a href="/inbound-orphan">Только на себя</a>',
    }
    parsed = {path: parse_page(path, body) for path, body in html.items()}

    # Семь ссылок дают шесть разных путей. Фрагмент не создаёт ещё одну цель.
    assert parsed["/"]["links"]["internal"] == [
        "/nav-no-links",
        "/nav-self",
        "/closed",
        "/broken",
        "/inbound-one",
        "/blocked",
    ]
    assert parsed["/nav-no-links"]["links"].get("internal", []) == []
    assert parsed["/nav-self"]["links"]["internal"] == ["/nav-self"]
    assert reasons("/", Outcome.READ, parsed["/"]) == []
    assert reasons("/closed", Outcome.READ, parsed["/closed"]) == ["noindex"]
    assert reasons("/broken", Outcome.ERROR, None) == ["не прочитана: ошибка ответа"]
    assert reasons("/inbound-one", Outcome.READ, parsed["/inbound-one"]) == []

    # Ошибка ответа записана. У закрытого robots.txt пути записи нет.
    build = GraphBuild([*parsed, "/broken"])
    for path, facts in parsed.items():
        links = facts["links"].get("internal", [])
        build.add(GraphPage(path, read=True, target=None, links=links))
    build.add(GraphPage("/broken", read=False, target=None, links=()))
    graph = build.done(priority=(), whole=True)
    assert graph.node("/") == Node(0, 0, False)
    assert (graph.node("/blocked"), graph.uncrawled) == (None, 1)
    assert graph.node("/closed") == Node(1, 1, False)
    assert graph.node("/broken") == Node(1, 1, False)
    assert graph.node("/inbound-one") == Node(1, 1, False)
    assert graph.node("/nav-no-links") == Node(1, 1, False)

    # До решения владельца правило 28 учитывает явную самоссылку как внутреннюю.
    # Граф учитывает у /nav-self только входящую с главной. Сирота остаётся сиротой.
    assert graph.node("/nav-self") == Node(1, 1, False)
    assert graph.node("/inbound-orphan") == Node(None, 0, True)
    assert graph.orphans == 1
    names = (
        "nav-no-links",
        "nav-self",
        "inbound-one",
        "inbound-orphan",
        "inbound-home",
    )
    for name in names:
        path = "/" if name == "inbound-home" else f"/{name}"
        node = graph.node(path)
        assert node is not None
        case = CONTENT_CASES[name]
        facts = {**parsed[path], "depth": node.depth, "inbound": node.inbound}
        assert reasons(path, Outcome.READ, facts) == []
        assert RULES[case.code].judge(facts, {}) == case.raw

    # Неполный обход сохраняет найденную ссылку, ноль входящих уже не доказан.
    partial = build.done(priority=(), whole=False)
    unknown = partial.node("/inbound-orphan")
    assert unknown == Node(None, None, None)
    assert unknown is not None
    assert partial.node("/inbound-one") == Node(1, 1, False)
    assert partial.orphans is None
    assert RULES["29"].judge({"inbound": unknown.inbound}, {}) == EMPTY


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("/article", "/other", []),
        ("/other", "/article", ["canonical на другую страницу: /other"]),
    ],
)
def test_first_canonical(first: str, second: str, expected: list[str]) -> None:
    """Ч5.2б, A1149. До решения владельца индексируемость определяет первый canonical."""
    first_tag = f'<link rel="canonical" href="{first}">'
    second_tag = f'<link rel="canonical" href="{second}">'
    facts = parse_page("/article", f"<head>{first_tag}{second_tag}</head>")
    assert [entry["path"] for entry in facts["canonicals"]] == [first, second]
    assert reasons("/article", Outcome.READ, facts) == expected
