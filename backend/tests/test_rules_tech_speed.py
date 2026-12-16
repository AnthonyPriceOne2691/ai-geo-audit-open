"""Правила скорости, веса и JavaScript (Ч5.4а): A1300–A1309, свои пороги A1349 — `evaluate`
боевого реестра над `StubSupplier` с одной страницей. Пороги — «Обозначения» спеки, тексты
источников и причин — литералами спеки. Сверх примеров — без номера: строка «не измерена» с полем
CrUX судится как без него; исход обхода страницы замеру не мешает; пороги вне смысла у прочих имён
и раньше фактов; факты другой формы — «нет» по части; решающая `9` — по порядку стратегий, `8.4` —
наибольшая; единица вывода каждой метрики; причина длиннее 80 знаков. Знаки вне
ASCII — кодами (L128)."""

from __future__ import annotations

import math
from decimal import Decimal

import pytest
from speed_facts import NO_LAB, failed, judged, measured, speed, speed_row

from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.rules import ORPHAN, reconcile
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.reference.models import Unit

NB = chr(0xA0)
OK, ATTENTION, ERROR, NO_DATA = Status.OK, Status.ATTENTION, Status.ERROR, Status.NO_DATA


def said(finding: Finding) -> tuple[Status, Basis]:
    return finding.status, finding.basis


def test_a1300_page_field_first() -> None:
    """A1300: поле страницы раньше лаборатории; деталь — метрики стратегии и источник."""
    facts = speed(mobile=measured(page={"lcp": 3200, "cls": 0.07, "inp": 270}, lab={"lcp": 4300}))
    found = judged("9", facts)
    assert said(found) == (OK, Basis.MEASURE)
    assert found.detail == (
        f"mobile: LCP 3,2{NB}с — поле страницы; CLS 0,07 — поле страницы;"
        f" INP 270{NB}мс — поле страницы"
    )


def test_a1301_site_field_then_lab() -> None:
    """A1301: нет поля страницы — поле сайта с отметкой; нет полей — лаборатория, INP — только
    поле."""
    site = judged("9", speed(mobile=measured(origin={"lcp": 3400}, lab={"lcp": 2700, "cls": 0.03})))
    assert said(site) == (ERROR, Basis.MEASURE)
    assert (site.value, site.threshold) == (Decimal("3.4"), Decimal("3.3"))
    assert site.detail == (
        f"mobile: LCP 3,4{NB}с — данные сайта; CLS 0,03 — лаборатория; INP нет: только поле"
    )
    lab = judged("9", speed(mobile=measured(lab={"lcp": 2700, "cls": 0.03})))
    assert said(lab) == (OK, Basis.MEASURE)
    assert lab.detail is not None
    assert lab.detail.endswith("INP нет: только поле")


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"lcp": 3300}, OK),
        ({"lcp": 3301}, ERROR),
        ({"cls": 0.15}, OK),
        ({"cls": 0.1501}, ERROR),
    ],
)
def test_a1302_bound_is_still_good(values: dict[str, object], status: Status) -> None:
    """A1302: значение границы — ещё хорошо, шаг за ней — ошибка."""
    assert judged("9", speed(mobile=measured(page=values))).status is status


@pytest.mark.parametrize(
    ("values", "limits"),
    [
        ({"cls": 15 / 100}, {}),
        ({"cls": 55 / 100}, {"cls_error": "0.55"}),
        ({"lcp": 3300.0}, {}),
    ],
)
def test_collected_fractions_on_the_bound_stay_good(
    values: dict[str, object], limits: dict[str, str]
) -> None:
    """Дробь сбора на границе — значением сбора, а не двоичной записью: CLS Ч4.8 —
    `percentile / 100`, и `0.55` в двоичной записи больше 0,55; LCP — `float`."""
    assert judged("9", speed(mobile=measured(page=values)), **limits).status is OK


def test_a1303_decisive_metric_by_order() -> None:
    """A1303: решающая — LCP `desktop`: по порядку «LCP, CLS, INP» LCP раньше CLS `mobile`."""
    facts = speed(
        mobile=measured(page={"lcp": 3200, "cls": 0.3}),
        desktop=measured(page={"lcp": 3900, "cls": 0.01}),
    )
    found = judged("9", facts)
    assert said(found) == (ERROR, Basis.MEASURE)
    assert (found.value, found.threshold, found.unit) == (
        Decimal("3.9"),
        Decimal("3.3"),
        Unit.SECONDS,
    )
    assert found.detail == (
        f"mobile: LCP 3,2{NB}с — поле страницы; CLS 0,3 — поле страницы; INP нет: только поле;"
        f" desktop: LCP 3,9{NB}с — поле страницы; CLS 0,01 — поле страницы;"
        " INP нет: только поле"
    )


def test_decisive_strategy_by_order_not_by_size() -> None:
    """У `9` решающая внутри метрики — первая стратегия с худшим статусом, а не наибольшая."""
    facts = speed(mobile=measured(page={"lcp": 3500}), desktop=measured(page={"lcp": 3900}))
    assert judged("9", facts).value == Decimal("3.5")


@pytest.mark.parametrize(
    ("facts", "words"),
    [
        (
            speed(mobile=failed("квота на сутки"), desktop=None),
            "mobile: квота на сутки; desktop: замера нет",
        ),
        (
            speed(mobile=failed("квота на сутки"), desktop=failed("сбой сети")),
            "mobile: квота на сутки; desktop: сбой сети",
        ),
    ],
)
def test_a1304_not_measured(facts: dict[str, object], words: str) -> None:
    """A1304: «не измерена» и нет строки — «Нет данных», `not_collected`, причины по стратегиям."""
    found = judged("9", facts)
    assert said(found) == (NO_DATA, Basis.NOT_COLLECTED)
    assert found.detail == words


def test_a1305_measured_without_values() -> None:
    """A1305: «измерена», но метрик нет — «Нет данных», `empty`, деталь — примечания."""
    found = judged("9", speed(mobile=measured()))
    assert said(found) == (NO_DATA, Basis.EMPTY)
    assert found.detail == f"mobile: LCP нет: {NO_LAB}; CLS нет: {NO_LAB}; INP нет: только поле"


@pytest.mark.parametrize("code", ["9", "10", "11", "8.4"])
def test_not_measured_row_ignores_field(code: str) -> None:
    """«Не измерена» с полем CrUX страницы и сайта — тот же вывод и та же деталь, что без поля."""
    values = {"lcp": 1000, "cls": 0.01, "inp": 100, "ttfb": 100}
    with_field = failed("квота на сутки", page=values, origin=values)
    assert judged(code, speed(mobile=with_field)) == judged(
        code, speed(mobile=failed("квота на сутки"))
    )


@pytest.mark.parametrize("outcome", ["redirect", "error", "failed", "not_html"])
def test_measured_page_is_judged_whatever_the_crawl_outcome(outcome: str) -> None:
    """Замер — запрос Google, а не наш обход: страница с исходом обхода не `read` и строками
    скорости судится так же, как без ключа `outcome`; без строк — «меряется на выборке»."""
    facts = speed(mobile=measured(page={"lcp": 3400, "cls": 0.01, "inp": 100}))
    found = judged("9", facts | {"outcome": outcome})
    assert said(found) == (ERROR, Basis.MEASURE)
    assert found == judged("9", facts)
    assert judged("9", {"outcome": outcome}) == judged("9", {})


@pytest.mark.parametrize(
    ("row", "words"),
    [
        (measured(page={"ttfb": 1000}), f"mobile: TTFB 1{NB}с — поле страницы"),
        (measured(origin={"ttfb": 1250}), f"mobile: TTFB 1,25{NB}с — данные сайта"),
        (measured(lab={"server": 650}), f"mobile: TTFB 0,65{NB}с — лаборатория, ответ сервера"),
    ],
)
def test_a1306_server_response(row: dict[str, object], words: str) -> None:
    """A1306: TTFB поля страницы, поля сайта, ответа сервера лаборатории."""
    found = judged("10", speed(mobile=row))
    expected = ERROR if "1,25" in words else OK
    assert (found.status, found.detail, found.unit) == (expected, words, Unit.SECONDS)


@pytest.mark.parametrize(
    ("size", "status", "value", "threshold"),
    [
        (6_291_456, OK, "6", "9"),
        (6_291_457, ATTENTION, "6.000001", "6"),
        (9_437_183, ATTENTION, "8.999999", "6"),
        (9_437_184, ERROR, "9", "9"),
    ],
)
def test_a1307_page_weight(size: int, status: Status, value: str, threshold: str) -> None:
    """A1307: выше нормы — «Внимание», от порога ошибки — «Ошибка»; МБ — 1 048 576 байт."""
    found = judged("11", speed(mobile=measured(lab={"weight": size})))
    assert (found.status, found.value, found.threshold) == (
        status,
        Decimal(value),
        Decimal(threshold),
    )
    assert found.unit is Unit.MEGABYTES


def test_a1307_heaviest_strategy() -> None:
    """A1307: `mobile` 1 300 000 байт и `desktop` 9 500 000 — «Ошибка» по `desktop`."""
    facts = speed(
        mobile=measured(lab={"weight": 1_300_000}), desktop=measured(lab={"weight": 9_500_000})
    )
    found = judged("11", facts)
    assert (found.status, found.value) == (ERROR, Decimal("9.06"))
    assert found.detail == (
        f"mobile: вес 1,24{NB}МБ — лаборатория; desktop: вес 9,06{NB}МБ — лаборатория"
    )


def test_weight_widest_of_one_status() -> None:
    """`11`: статус у стратегий один — значение наибольшее, хоть `mobile` и первая."""
    facts = speed(
        mobile=measured(lab={"weight": 10_485_760}), desktop=measured(lab={"weight": 12_582_912})
    )
    found = judged("11", facts)
    assert (found.status, found.value) == (ERROR, Decimal(12))


def test_detail_value_stays_on_its_side_of_the_limit() -> None:
    """Вес на байт выше нормы: в детали — столько знаков, чтобы число не стало нормой."""
    found = judged("11", speed(mobile=measured(lab={"weight": 6_291_457})))
    assert found.detail == f"mobile: вес 6,000001{NB}МБ — лаборатория"


def test_weight_above_norm_by_less_than_default_context() -> None:
    """Вес выше нормы на долю байта за 28 знаками — «Внимание»: перевод в МБ не округляет."""
    size = Decimal("6291456.0000000000000000000001")
    assert judged("11", speed(mobile=measured(lab={"weight": size}))).status is ATTENTION


@pytest.mark.parametrize("facts", [{}, {"raw": {"words": 10}}])
def test_a1308_page_off_sample(facts: dict[str, object]) -> None:
    """A1308: страница без строк скорости — «Нет данных», `not_collected`, «вес меряется на
    выборке»."""
    found = judged("11", facts)
    assert (found.status, found.basis, found.detail) == (
        NO_DATA,
        Basis.NOT_COLLECTED,
        "вес меряется на выборке",
    )


@pytest.mark.parametrize(
    ("code", "words"),
    [
        ("9", "скорость меряется на выборке"),
        ("10", "время ответа меряется на выборке"),
        ("8.4", "JavaScript меряется на выборке"),
    ],
)
def test_off_sample_words_of_other_rules(code: str, words: str) -> None:
    """Страница без строк скорости — «Нет данных» своими словами у каждого правила."""
    found = judged(code, {})
    assert (said(found), found.detail) == ((NO_DATA, Basis.NOT_COLLECTED), words)


def test_a1309_javascript_ok_with_long_tasks() -> None:
    """A1309: TBT на границе, скрипты 1 МБ — «ОК», долгие задачи — числом в детали."""
    lab = {"tbt": 370, "script_weight": 1_048_576, "long_tasks": 4}
    found = judged("8.4", speed(mobile=measured(lab=lab)))
    assert found.status is OK
    assert found.detail is not None
    assert "долгих задач 4" in found.detail


def test_a1309_javascript_tbt() -> None:
    """A1309: TBT 371 мс — «Ошибка», значение и порог в мс."""
    lab = {"tbt": 371, "script_weight": 1_048_576, "long_tasks": 4}
    found = judged("8.4", speed(mobile=measured(lab=lab)))
    assert (found.status, found.value, found.threshold, found.unit) == (
        ERROR,
        Decimal(371),
        Decimal(370),
        Unit.MILLISECONDS,
    )


def test_a1309_javascript_scripts_in_megabytes() -> None:
    """A1309: скрипты на байт больше 1 МБ — «Ошибка»; `describe` — в МБ, а не в мс строки (П6)."""
    lab = {"tbt": 370, "script_weight": 1_048_577, "long_tasks": 4}
    found = judged("8.4", speed(mobile=measured(lab=lab)))
    assert found.status is ERROR
    row_unit = speed_row("8.4").thresholds["tbt_error_ms"].unit
    assert row_unit is Unit.MILLISECONDS
    assert describe(found, unit=row_unit) == f"1,000001{NB}МБ; порог — 1{NB}МБ"


@pytest.mark.parametrize(
    ("code", "limits", "reason"),
    [
        ("11", {"weight_norm_mb": "9"}, "порог weight_norm_mb — меньше weight_error_mb"),
        ("8.4", {"tbt_error_ms": "0"}, "порог tbt_error_ms — больше нуля"),
    ],
)
def test_a1349_limits_out_of_sense(code: str, limits: dict[str, str], reason: str) -> None:
    """A1349 (свои пороги): «Нет данных», `setup`, причина с именем порога; сверка Ч5.1 их
    пропускает — числа конечны."""
    found = judged(code, speed(mobile=measured(lab={"weight": 1, "tbt": 1})), **limits)
    assert (found.status, found.basis, found.detail) == (NO_DATA, Basis.SETUP, reason)
    lines = reconcile([speed_row(code, **limits)], RULES)
    assert [line for line in lines if not line.startswith(ORPHAN)] == []


@pytest.mark.parametrize(
    ("code", "limits", "name"),
    [
        ("9", {"lcp_error_s": "0"}, "lcp_error_s"),
        ("9", {"cls_error": "-0.1"}, "cls_error"),
        ("9", {"inp_error_ms": "0"}, "inp_error_ms"),
        ("10", {"ttfb_error_s": "0"}, "ttfb_error_s"),
        ("11", {"weight_norm_mb": "-1", "weight_error_mb": "0"}, "weight_error_mb"),
        ("8.4", {"scripts_error_mb": "0"}, "scripts_error_mb"),
    ],
)
def test_other_limits_above_zero(code: str, limits: dict[str, str], name: str) -> None:
    """Прочие пороги — больше нуля, и раньше фактов: страница без строк — тоже `setup`."""
    found = judged(code, {}, **limits)
    assert (found.basis, found.detail) == (Basis.SETUP, f"порог {name} — больше нуля")


@pytest.mark.parametrize(
    ("facts", "words"),
    [
        ({"speed": ["mobile"]}, "скорость меряется на выборке"),
        ({"speed": {}}, "скорость меряется на выборке"),
        (speed(mobile="measured"), "mobile: замера нет"),
        (speed(mobile={"outcome": "other"}), "mobile: замера нет"),
        (speed(mobile=failed("")), "mobile: не измерена"),
        (speed(mobile=failed("x" * 81)), "mobile: " + "x" * 79 + "…"),
    ],
)
def test_other_form_is_no_part(facts: dict[str, object], words: str) -> None:
    """Факты другой формы — «Нет данных» по части, не исключение; причина — до 80 знаков."""
    found = judged("9", facts)
    assert (found.status, found.basis, found.detail) == (NO_DATA, Basis.NOT_COLLECTED, words)


@pytest.mark.parametrize("value", [True, "3200", math.nan, math.inf, Decimal("NaN"), None, [3200]])
def test_value_of_other_form_is_none(value: object) -> None:
    """Значение не числом, `bool`, не конечное — «нет»: идёт следующий источник."""
    row = measured(page={"lcp": value}, lab={"lcp": 2000})
    found = judged("9", speed(mobile=row))
    assert found.detail is not None
    assert found.detail.startswith(f"mobile: LCP 2{NB}с — лаборатория")


def test_part_of_other_form_is_next_source() -> None:
    """Часть строки не словарём — следующий источник."""
    row = measured(lab={"lcp": 2000}) | {"page": "нет", "origin": None}
    assert judged("9", speed(mobile=row)).value == Decimal(2)


def test_decimal_value_taken() -> None:
    """Значение `Decimal` — как есть."""
    found = judged("9", speed(mobile=measured(page={"lcp": Decimal("3300.0001")})))
    assert (found.status, found.value) == (ERROR, Decimal("3.3000001"))


@pytest.mark.parametrize(
    "value", [1e300, -1e300, Decimal("1E+300")], ids=["float", "minus", "decimal"]
)
def test_huge_value_is_no_data_without_failure(value: object) -> None:
    """Значение в 10^300 — «нет», а не исключение показа числа: «Нет данных», `empty`, без
    `failed` изоляции движка (п. 3: факты другой формы — не исключение)."""
    found = judged("9", speed(mobile=measured(page={"lcp": value})))
    assert said(found) == (NO_DATA, Basis.EMPTY)


@pytest.mark.parametrize(
    "value", [10**80, 1e80, -(10**80), Decimal("1E+80")], ids=["int", "float", "minus", "decimal"]
)
def test_value_from_ten_to_eighty_is_other_form(value: object) -> None:
    """Ровно 10^80 по модулю — уже чужая форма: идёт следующий источник."""
    row = measured(page={"lcp": value}, lab={"lcp": 2000})
    found = judged("9", speed(mobile=row))
    assert found.detail is not None
    assert found.detail.startswith(f"mobile: LCP 2{NB}с — лаборатория")


@pytest.mark.parametrize(
    ("code", "lab", "value"),
    [
        ("10", {"server": 9.99e79}, "9.99E+76"),
        ("11", {"weight": 9.99e79}, "9.5272064208984375E+73"),
        ("10", {"server": 10**80 - 1}, "9" * 77 + ".999"),
    ],
    ids=["seconds", "megabytes", "eighty-nines"],
)
def test_value_below_ten_to_eighty_is_shown(code: str, lab: dict[str, object], value: str) -> None:
    """Меньше 10^80 — число: судится и показывается без исключения; 80 девяток — тоже (модуль
    без округления контекста)."""
    found = judged(code, speed(mobile=measured(lab=lab)))
    assert (found.status, found.basis, found.value) == (ERROR, Basis.MEASURE, Decimal(value))
    assert found.detail is not None
    assert found.detail.endswith(
        "— лаборатория" if code == "11" else "— лаборатория, ответ сервера"
    )


@pytest.mark.parametrize(("digits", "shown"), [(80, True), (85, False)], ids=["eighty", "beyond"])
def test_twenty_places_at_bound(digits: int, shown: bool) -> None:
    """У порога из тех же цифр показ ищет 20 знаков дроби: при 80 целых цифрах они входят в 100
    знаков показа; при 85 значение — чужая форма, «Нет данных», `empty`, без `failed`."""
    bound = "9" * digits
    value = Decimal(f"{bound}.{'0' * 19}1")
    found = judged("8.4", speed(mobile=measured(lab={"tbt": value})), tbt_error_ms=bound)
    expected = (ERROR, Basis.MEASURE, value) if shown else (NO_DATA, Basis.EMPTY, None)
    assert (found.status, found.basis, found.value) == expected


@pytest.mark.parametrize(
    ("page", "unit", "value"),
    [
        ({"lcp": 1000, "cls": 0.3}, Unit.NUMBER, "0.3"),
        ({"lcp": 1000, "cls": 0.01, "inp": 500}, Unit.MILLISECONDS, "500"),
    ],
)
def test_unit_of_decisive_metric(page: dict[str, object], unit: Unit, value: str) -> None:
    """Единица вывода — решающей метрики: CLS — число, INP — мс."""
    found = judged("9", speed(mobile=measured(page=page)))
    assert (found.status, found.unit, found.value) == (ERROR, unit, Decimal(value))


@pytest.mark.parametrize(
    ("lab", "value", "unit"),
    [
        ({"tbt": 400, "script_weight": 2_097_152}, "400", Unit.MILLISECONDS),
        ({"tbt": 100, "script_weight": 2_097_152}, "2", Unit.MEGABYTES),
        ({"script_weight": 2_097_152}, "2", Unit.MEGABYTES),
    ],
)
def test_javascript_decisive(lab: dict[str, object], value: str, unit: Unit) -> None:
    """`8.4`: решающая — TBT раньше веса скриптов; нет TBT — судит вес скриптов."""
    found = judged("8.4", speed(mobile=measured(lab=lab)))
    assert (found.status, found.value, found.unit) == (ERROR, Decimal(value), unit)


def test_javascript_widest_strategy() -> None:
    """`8.4`: наибольшее по стратегиям — `desktop`, хоть `mobile` и первая."""
    facts = speed(mobile=measured(lab={"tbt": 380}), desktop=measured(lab={"tbt": 400}))
    assert judged("8.4", facts).value == Decimal(400)


def test_javascript_without_values() -> None:
    """`8.4` без значений — `empty`; долгих задач нет — примечанием."""
    found = judged("8.4", speed(mobile=measured()))
    assert said(found) == (NO_DATA, Basis.EMPTY)
    assert found.detail == (
        f"mobile: TBT нет: {NO_LAB}; скрипты нет: {NO_LAB}; долгих задач нет: {NO_LAB}"
    )


def test_absent_without_note() -> None:
    """Значения нет, примечания нет — «нет» без двоеточия."""
    row = measured(lab={"weight": 1})
    row["lab"] = {"weight": {"value": None, "note": None}}
    found = judged("11", speed(mobile=row))
    assert found.detail == "mobile: вес нет"
