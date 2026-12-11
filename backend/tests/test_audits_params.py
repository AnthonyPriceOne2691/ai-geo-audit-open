"""Параметры аудита (A344–A347 и примеры лимита, приоритетных страниц и конкурентов): запросы,
конкуренты, язык и страна, режим, лимит, «без robots.txt» и отметки специалиста, пара против
списка пар аргументом — `check_params` и `check_locale` без базы. Пределы ввода — аргументом
`Limits` из условного набора фикстуры: варианты и умолчание лимита страниц, предел приоритетных
страниц и конкурентов; на каждый — пример «два набора — разный исход». Знаки вне ASCII — кодами
(L128); тексты отказов — целиком (L124, L159), числа в них — от набора."""

from __future__ import annotations

import pytest
from params_sample import ONE, TWO, Sample
from test_audits_domain import limits, valid

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.params import Params, check_locale, check_params

#: Домен П, пары — тем видом, что отдаёт `current`: списками `[страна, язык]`.
P = "\u043f\u0440\u0438\u043a\u043b\u0430\u0434.example"
PAIRS = [["UA", "uk"], ["UA", "en"], ["PL", "uk"], ["PL", "pl"]]
#: «Бренд » и буквы А–Д; «бренд а»; «окна».
BRAND = "\u0411\u0440\u0435\u043d\u0434 "
A, B, V, G, D = "\u0410", "\u0411", "\u0412", "\u0413", "\u0414"
BRAND_A_LOWER = "\u0431\u0440\u0435\u043d\u0434 \u0430"
WINDOWS = "\u043e\u043a\u043d\u0430"
QUERY_CONTROL = "запрос 1: управляющий знак — введите запрос одной строкой"
RIVAL_CONTROL = "конкурент 1: управляющий знак — введите название одной строкой"
LANGUAGE = "язык — две латинские буквы ISO 639-1 — выберите язык из списка"
COUNTRY = "страна — две латинские буквы ISO 3166-1 — выберите страну из списка"
MODE = "режим — срочный или экономный — выберите режим"
#: Длина запроса на знак больше предела (A344): отказ — `OVER` знаков, приём — `OVER - 1`.
OVER = 501
#: Оба набора фикстуры — случаями «one» и «two».
SETS = pytest.mark.parametrize("sample", [ONE, TWO], ids=["one", "two"])


def limit_text(sample: Sample) -> str:
    """Отказ лимита страниц набора: варианты по порядку, слова об их числе нет."""
    low, middle, high = sample.page_limits
    return f"лимит страниц — {low}, {middle} или {high} — выберите один из вариантов"


def many_rivals(sample: Sample) -> str:
    return f"конкурентов — не больше {sample.competitors_max} — уберите лишних"


def case_id(value: object) -> str:
    """Имя случая в ASCII: суррогат в имени не записать в кэш pytest."""
    return ascii(value)[:60]


def params(**fields: object) -> dict[str, object]:
    base: dict[str, object] = {
        "domain": P,
        "language": "uk",
        "country": "UA",
        "mode": "economy",
        "priority_pages": [f"https://{P}/"],
    }
    return base | fields


def without(key: str) -> dict[str, object]:
    raw = params()
    raw.pop(key, None)
    return raw


def refusal(raw: dict[str, object], sample: Sample = ONE) -> str:
    with pytest.raises(AuditRefusedError) as caught:
        check_params(raw, limits(sample))
    return str(caught.value)


def locale_refusal(params_: Params, locales: list[list[str]]) -> str:
    with pytest.raises(AuditRefusedError) as caught:
        check_locale(params_, locales)
    return str(caught.value)


def test_a344_queries_folded_in_order_and_trimmed() -> None:
    """A344: пять разных и повтор первого — пять по порядку; повтор после обрезки свёрнут, пишется
    обрезанный; 500 знаков и 100 разных — проходят; без ключа — запросов нет."""
    five = ["q1", "q2", "q3", "q4", "q5", "q1"]
    assert valid(params(queries=five)).queries == ["q1", "q2", "q3", "q4", "q5"]
    assert valid(params(queries=[WINDOWS, WINDOWS + " "])).queries == [WINDOWS]
    longest = "a" * (OVER - 1)
    assert valid(params(queries=[longest])).queries == [longest]
    hundred = [f"q{n}" for n in range(100)]
    assert valid(params(queries=hundred)).queries == hundred
    assert valid(without("queries")).queries == []


def test_a344_list_edges_keep_letters_and_spaces_outside_ascii() -> None:
    """A344, сверх строк примера (живые мутанты mutmut у обрезки списков): режется только
    пробел — `X` по краю остаётся, U+3000 по краю — тоже: такой запрос с тем же без него не
    свёрнут (спека, «Чего защита не ловит»)."""
    queries = ["X-ray", WINDOWS + "\u3000", WINDOWS]
    assert valid(params(queries=queries)).queries == queries


@pytest.mark.parametrize(
    ("queries", "text"),
    [
        (["q1", "   "], "запрос 2 пустой — уберите его или впишите текст"),
        (["a", "a", "  "], "запрос 3 пустой — уберите его или впишите текст"),
        (["a" * OVER], f"запрос 1 длиннее {OVER - 1} знаков — сократите запрос"),
        ([f"q{n}" for n in range(101)], "запросов — не больше 100 — уберите лишние"),
        (["a\nb"], QUERY_CONTROL),
        (["ab\n"], QUERY_CONTROL),
        (["a\x00b"], QUERY_CONTROL),
        (["a\x7fb"], QUERY_CONTROL),
        (["a\ud800b"], QUERY_CONTROL),
        (["a\u2028b"], QUERY_CONTROL),
        (["a\u2029b"], QUERY_CONTROL),
        (["a\x85b"], QUERY_CONTROL),
        ([5], "запрос 1 — не текст: введите запрос строкой"),
        (WINDOWS, "запросы — списком строк: введите каждый запрос отдельно"),
        (None, "запросы — списком строк: введите каждый запрос отдельно"),
    ],
    ids=case_id,
)
def test_a344_query_refusals_in_words(queries: object, text: str) -> None:
    """A344: номер — во вводе, до свёртки; управляющие знаки — C0, C1, DEL, U+2028, U+2029
    (сверх строки), суррогат."""
    assert refusal(params(queries=queries)) == text


def test_a345_competitors_folded_by_casefold_first_spelling_kept() -> None:
    """A345: «Бренд А» и «бренд а» — одно, остаётся первое написание; 200 знаков и 200 с U+00DF
    первым (после `casefold` — 201) — проходят: длина — до свёртки; без ключа — конкурентов нет."""
    rivals = [BRAND + A, BRAND_A_LOWER, BRAND + B, BRAND + V, BRAND + G, BRAND + D]
    expected = [BRAND + A, BRAND + B, BRAND + V, BRAND + G, BRAND + D]
    assert valid(params(competitors=rivals)).competitors == expected
    assert valid(params(competitors=["a" * 200])).competitors == ["a" * 200]
    sharp = "\u00df" + "a" * 199
    assert valid(params(competitors=[sharp])).competitors == [sharp]
    assert valid(without("competitors")).competitors == []


@pytest.mark.parametrize(
    ("competitors", "text"),
    [
        ([f"r{n}" for n in range(ONE.competitors_max + 1)], many_rivals(ONE)),
        (["   "], "конкурент 1 пустой — уберите его или впишите название"),
        (["a" * 201], "конкурент 1 длиннее 200 знаков — сократите название"),
        (["a\tb"], RIVAL_CONTROL),
        (["a\x00b"], RIVAL_CONTROL),
        (["a\x7fb"], RIVAL_CONTROL),
        (["a\ud800b"], RIVAL_CONTROL),
        ([5], "конкурент 1 — не текст: введите название строкой"),
        (BRAND + A, "конкуренты — списком строк: введите каждого конкурента отдельно"),
        (None, "конкуренты — списком строк: введите каждого конкурента отдельно"),
    ],
    ids=case_id,
)
def test_a345_competitor_refusals_in_words(competitors: object, text: str) -> None:
    """A345: отказ — текстом целиком, с номером позиции во вводе."""
    assert refusal(params(competitors=competitors)) == text


def test_a346_language_and_country_case_then_pair_from_the_list() -> None:
    """A346: язык `UK` и страна `ua` — `uk` и `UA`; `PL`–`pl` проходит; пары — списками."""
    checked = valid(params(language="UK", country="ua"))
    assert (checked.language, checked.country) == ("uk", "UA")
    assert check_locale(checked, PAIRS) is checked
    polish = valid(params(language="pl", country="PL"))
    assert check_locale(polish, PAIRS) is polish


def test_a346_pair_outside_the_list_is_refused() -> None:
    """A346: язык `pl` при стране `UA`; страна `DE`; пустой список пар аргументом."""
    assert locale_refusal(valid(params(language="pl")), PAIRS) == (
        "язык не из списка для этой страны — выберите язык из списка"
    )
    assert locale_refusal(valid(params(country="DE")), PAIRS) == (
        "страна не из списка настроек — выберите страну из списка"
    )
    assert locale_refusal(valid(params()), []) == (
        "список стран и языков пуст — его задаёт Админ в настройках"
    )


def test_a346_params_carry_the_domain_canon_and_its_notes() -> None:
    """A346, сверх строк примера (живые мутанты mutmut у `check_params`): в параметрах — канон
    домена и его пометки, как у `normalize_domain`."""
    checked = valid(params(domain="https://www." + P + "/"))
    assert (checked.domain, checked.notes) == (
        "xn--80aikifvh.example",
        ("схема отброшена", "www отброшен"),
    )


@pytest.mark.parametrize(
    ("raw", "text"),
    [
        (params(language="u\u212a"), LANGUAGE),
        (params(language=None), LANGUAGE),
        (params(language=5), LANGUAGE),
        (without("language"), LANGUAGE),
        (params(country="\u00df"), COUNTRY),
        (params(country="U\u0410"), COUNTRY),
        (params(country=None), COUNTRY),
        (without("country"), COUNTRY),
        (params(language=None, country=None), LANGUAGE),  # язык раньше страны (порча второй Q07)
        (params(mode="fast"), MODE),
        (without("mode"), MODE),
        (params(mode=None), MODE),
        (params(page_limit=ONE.page_limits[1] + 1), limit_text(ONE)),
        (params(page_limit=float(ONE.page_limit_default)), limit_text(ONE)),
        (params(page_limit=True), limit_text(ONE)),
        (params(page_limit=str(ONE.page_limit_default)), limit_text(ONE)),
        (params(page_limit=None), limit_text(ONE)),
        (params(domain="", sc_magic=True), "такого поля нет — уберите его"),
        (params(domain="", mode="fast"), "укажите домен"),
        (without("domain"), "укажите домен"),
    ],
    ids=case_id,
)
def test_a346_parameter_refusals_in_order_of_fields(raw: dict[str, object], text: str) -> None:
    """A346: формат языка и страны — до смены регистра; режим обязателен; лимит — `type(x) is
    int`; поле вне списка — первым, затем поля по порядку."""
    assert refusal(raw) == text


@SETS
def test_a346_a906_limit_and_mode_as_given_default_from_the_set(sample: Sample) -> None:
    """A346, A906: каждый вариант набора — как дан, среди них и умолчание; верхний — с режимом;
    без лимита — умолчание набора; число сразу за средним вариантом — отказ с вариантами
    набора."""
    low, middle, high = sample.page_limits
    given = [valid(params(page_limit=value), sample).page_limit for value in sample.page_limits]
    assert given == [low, middle, high]
    assert valid(params(page_limit=high, mode="urgent"), sample)[6:8] == ("urgent", high)
    assert valid(params(), sample).page_limit == sample.page_limit_default
    assert refusal(params(page_limit=middle + 1), sample) == limit_text(sample)


def test_a907_limit_inputs_of_one_set_under_the_other_set() -> None:
    """A907: лимит страниц, второй набор: те же вводы, что у первого набора, — умолчание первого,
    число за ним, без лимита — под вторым набором дают отказ с его вариантами, отказ и его
    умолчание."""
    raws = [
        params(page_limit=ONE.page_limit_default),
        params(page_limit=ONE.page_limit_default + 1),
    ]
    assert [refusal(raw, TWO) for raw in raws] == [limit_text(TWO), limit_text(TWO)]
    assert valid(params(), TWO).page_limit == TWO.page_limit_default


@SETS
def test_a908_competitors_up_to_the_set_limit(sample: Sample) -> None:
    """A908, конкуренты: конкурентов столько, сколько предел набора, — приняты; на одного больше —
    отказ с пределом набора."""
    rivals = [f"r{n}" for n in range(sample.competitors_max)]
    assert valid(params(competitors=rivals), sample).competitors == rivals
    assert refusal(params(competitors=[*rivals, "extra"]), sample) == many_rivals(sample)


def test_a908_competitors_over_the_first_limit_pass_under_the_second() -> None:
    """A908, конкуренты, второй набор: на одного больше предела первого набора — под вторым
    набором приняты (его предел выше)."""
    rivals = [f"r{n}" for n in range(ONE.competitors_max + 1)]
    assert TWO.competitors_max > ONE.competitors_max
    assert valid(params(competitors=rivals), TWO).competitors == rivals


ROBOTS = "отметка «без robots.txt» — да или нет"
SITEMAP = "отметка «sitemap отправлен» — да, нет или не отмечено"
VIDEO = "отметка «видео индексируется» — да, нет или не отмечено"
BOTS = "ИИ-боты по логам — получают страницы, получают отказ или не отмечено"
#: Ключи отметок в порядке строки примера: «без robots.txt», sitemap, видео, ИИ-боты.
MARKS = ("ignore_robots", "sc_sitemap_submitted", "sc_video_indexed", "logs_ai_bots")
#: «да» — словом, а не логическим значением.
YES_WORD = "\u0434\u0430"


def marks(checked: Params) -> tuple[object, ...]:
    """Отметки проверенных параметров — в порядке `MARKS`."""
    return tuple(getattr(checked, key) for key in MARKS)


@pytest.mark.parametrize(
    ("key", "value", "text"),
    [
        ("ignore_robots", None, ROBOTS),
        ("ignore_robots", "yes", ROBOTS),
        ("ignore_robots", 1, ROBOTS),
        ("sc_sitemap_submitted", YES_WORD, SITEMAP),
        ("sc_sitemap_submitted", 0, SITEMAP),
        ("sc_video_indexed", 1, VIDEO),
        ("logs_ai_bots", "maybe", BOTS),
        ("logs_ai_bots", "Served", BOTS),
        ("logs_ai_bots", True, BOTS),
    ],
    ids=case_id,
)
def test_a347_a_mark_outside_its_values_is_refused_in_words(
    key: str, value: object, text: str
) -> None:
    """A347: П и каждый ключ отдельно — «без robots.txt» `None`, `"yes"`, `1`; sitemap `"да"`,
    `0`; видео `1`; ИИ-боты `"maybe"`, `"Served"`, `True` — отказ текстом спеки целиком. Флаг —
    проверкой типа: `1` и `0` — не «да» и не «нет» (L131)."""
    assert refusal(params(**{key: value})) == text


def test_a347_marks_default_to_no_and_unmarked_and_are_kept_as_given() -> None:
    """A347: П без ключей отметок — `ignore_robots` ложно, три отметки — `None`; с ключами — в
    `Params` те же значения у тех же полей: `True`, `False`, `None`, `"served"`; `False`, `True`,
    `False`, `"blocked"`; без `ignore_robots` — `False`, `None`, `True`, `None`."""
    given = [(True, False, None, "served"), (False, True, False, "blocked")]
    kept = [marks(valid(params(**dict(zip(MARKS, row, strict=True))))) for row in given]
    unset = params(sc_sitemap_submitted=None, sc_video_indexed=True, logs_ai_bots=None)
    assert marks(valid(params())) == (False, None, None, None)
    assert kept == given
    assert marks(valid(unset)) == (False, None, True, None)
