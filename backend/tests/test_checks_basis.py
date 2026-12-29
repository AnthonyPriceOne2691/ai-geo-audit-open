"""Тексты основания (A736) и деталь вывода правила (A743). Число у порога — с той точностью, при
которой оно по ту же сторону порога; доля страниц — «из N» без «Нет данных» и формой
«страниц»/«страницы»; ключевая страница; слова видов «Нет данных»; разряды, число и единица — через
U+00A0. Деталь — без NUL, одиночный суррогат — U+FFFD, до 1000 знаков с «…», пустая — нет. Сверх
примеров спеки — доля строки с длинной дробью (проба 3 шага 0: подбор точности не кончался),
ноль «-0», доля без счёта страниц или без доли строки, доля ошибок, у которой
наименьшая точность — раньше последнего шага, деталь из одних NUL, слова вида или деталь по виду
основания, хвостовые нули числа и единица вывода правила. Знаки вне ASCII — кодами (L128)."""

from __future__ import annotations

import re
from dataclasses import fields
from decimal import Decimal

import pytest
from checks_sample import share, threshold, unit
from hang_guard import WATCH, no_hang
from reference_sample import SECONDS, SHARE_PAGES

from ai_geo_audit.checks import verdict
from ai_geo_audit.checks.basis import describe, number
from ai_geo_audit.checks.verdict import Basis, CheckRefusedError, Finding, Status, Tally, fitting
from ai_geo_audit.reference.models import Unit

NB = chr(0xA0)
SURROGATE = chr(0xD800)
REPLACEMENT = chr(0xFFFD)
#: На десятитысячную выше порога `92` образца.
ABOVE = SECONDS + Decimal("0.0001")

#: Слова видов «Нет данных» — по таблице видов основания спеки; четыре слова без меток частей —
#: по парам, подписанным владельцем 2026-12-14.
REASONS = {
    Basis.NO_SOURCE: "внешний источник не подключён",
    Basis.MODEL: "нет итога проверки через ИИ",
    Basis.MODEL_PART: "нет итога ИИ-части проверки",
    Basis.PLATFORMS: "ответы ИИ-платформ не собраны",
    Basis.NO_MARK: "нет отметки специалиста",
    Basis.NOT_COLLECTED: "данные не собраны",
    Basis.EMPTY: "у источника нет данных",
    Basis.SETUP: "не настроено в сервисе",
    Basis.FAILED: "сбой проверки",
}


def comma(value: Decimal) -> str:
    """Число образца, как его пишет основание: дробь — через запятую."""
    return str(value).replace(".", ",")


def measured(code: str, status: Status, value: str, name: str) -> str:
    """Основание вывода страницы по порогу `name` строки Ф5 `code`."""
    finding = Finding(status, Basis.MEASURE, Decimal(value), threshold(code, name))
    return describe(finding, unit=unit(code))


def shared(counts: Tally, row_share: Decimal | None = None) -> str:
    """Основание итога `92` по счёту страниц; доля — строки или подменой."""
    finding = Finding(Status.ATTENTION, Basis.SHARE, threshold=row_share or share("92"))
    return describe(finding, tally=counts)


@pytest.mark.parametrize(
    ("code", "status", "value", "name", "expected"),
    [
        (
            "92",
            Status.ERROR,
            str(ABOVE),
            "max_seconds",
            f"{comma(ABOVE)}{NB}с; порог — {comma(SECONDS)}{NB}с",
        ),
        ("92", Status.ERROR, "4.1", "max_seconds", f"4,1{NB}с; порог — {comma(SECONDS)}{NB}с"),
        (
            "98",
            Status.ATTENTION,
            "7.001",
            "attention_mb",
            f"7,001{NB}МБ; порог «Внимание» — 7{NB}МБ",
        ),
        ("98", Status.ERROR, "9", "max_mb", f"9{NB}МБ; порог — 9{NB}МБ"),
    ],
)
def test_a736_measure_against_threshold(
    code: str, status: Status, value: str, name: str, expected: str
) -> None:
    """A736: вывод `/p1` у `92` — на десятитысячную выше порога образца (не сам порог) и 4,1; у
    `98` — 7,001 при пороге «Внимание» и 9 при пороге ошибки; число и единица — через U+00A0."""
    assert measured(code, status, value, name) == expected


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        (
            Tally(7559, 0, 4441, 0),
            f"ошибка на 4441 из 12{NB}000{NB}страниц (37,01{NB}%); доля — {SHARE_PAGES}{NB}%",
        ),
        (
            Tally(7560, 0, 4440, 0),
            f"ошибка на 4440 из 12{NB}000{NB}страниц (37{NB}%); доля — {SHARE_PAGES}{NB}%",
        ),
        (Tally(97, 3, 0, 0), f"ошибок нет; «Внимание» — 3 из 100{NB}страниц"),
        (Tally(100, 0, 0, 0), "ошибок нет"),
        (
            Tally(31, 0, 19, 50),
            f"ошибка на 19 из 50{NB}страниц (38{NB}%); доля — {SHARE_PAGES}{NB}%;"
            " «Нет данных» — 50",
        ),
        (Tally(47, 3, 0, 50), f"ошибок нет; «Внимание» — 3 из 50{NB}страниц; «Нет данных» — 50"),
    ],
)
def test_a736_share_of_pages(counts: Tally, expected: str) -> None:
    """A736: итог `92` при доле строки образца — 4441 ошибка из 12 000 (37,01 %, не «37,0 %») и
    4440 (37 %); без ошибок — 97/3/0/0 и 100/0/0/0; с «Нет данных» — 31/0/19/50 (не «19 из 100
    страниц (19 %)») и 47/3/0/50 (не «3 из 100 страниц»); разряды — через U+00A0."""
    assert shared(counts) == expected


@pytest.mark.parametrize(
    ("counts", "pages"),
    [
        (Tally(18, 3, 0, 0), f"21{NB}страницы"),
        (Tally(8, 3, 0, 0), f"11{NB}страниц"),
        (Tally(108, 3, 0, 0), f"111{NB}страниц"),
    ],
)
def test_a736_pages_word_after_out_of(counts: Tally, pages: str) -> None:
    """A736: после «из N» — «страницы», если N оканчивается на 1, но не на 11: 21 — «страницы»,
    11 и 111 — «страниц»."""
    assert shared(counts) == f"ошибок нет; «Внимание» — 3 из {pages}"


def test_a736_key_page() -> None:
    """A736: `key_page` `/p1` — «ошибка на ключевой странице /p1»."""
    finding = Finding(Status.ERROR, Basis.KEY_PAGE, detail="/p1")
    assert describe(finding) == "ошибка на ключевой странице /p1"


@pytest.mark.parametrize(("basis", "words"), REASONS.items())
def test_a736_reason_words(basis: Basis, words: str) -> None:
    """A736: итог каждого вида «Нет данных» — слова таблицы видов."""
    assert describe(Finding(Status.NO_DATA, basis)) == words


#: Внутренние метки в словах, что видит клиент: номер части, «этап N», «ЧN.N».
INNER = re.compile(r"(?i)част[ьи]\s+\d|этап\s+\d|ч\d+\.\d+")


def test_words_carry_no_inner_marks() -> None:
    """Сверх примеров: ни одно слово таблицы `WORDS` — статусы и виды основания — не несёт номера
    части, «этап N» или «ЧN.N»: слова видит клиент в отчёте и на экране."""
    assert {key: word for key, word in verdict.WORDS.items() if INNER.search(word)} == {}


def test_no_data_with_detail_is_words() -> None:
    """Сверх примеров: у «Нет данных» с деталью итог — слова вида, а не деталь."""
    finding = Finding(Status.NO_DATA, Basis.SETUP, detail="правила проверки в сервисе нет")
    assert describe(finding) == "не настроено в сервисе"


@pytest.mark.parametrize(
    ("finding", "expected"),
    [
        (Finding(Status.OK, Basis.MARK, detail="отмечено: да"), "отмечено: да"),
        (Finding(Status.OK, Basis.FINDING), "найдено"),
    ],
    ids=["mark_detail", "finding_no_detail"],
)
def test_decisive_finding_detail_or_words(finding: Finding, expected: str) -> None:
    """Сверх примеров: у решающего вывода с деталью основание — сама деталь, без детали — слова
    вида."""
    assert describe(finding) == expected


@pytest.mark.parametrize(
    ("detail", "expected"),
    [
        (f"до{chr(0)}после", "допосле"),
        (f"до{SURROGATE}после", f"до{REPLACEMENT}после"),
        ("x" * 1500, "x" * 999 + "…"),
        (" \t\n ", None),
    ],
    ids=["nul", "surrogate", "long", "blank"],
)
def test_a743_rule_detail(detail: str, expected: str | None) -> None:
    """A743: деталь правила с NUL — NUL убран; с одиночным суррогатом D800 — U+FFFD; 1500 знаков —
    1000, последний «…»; из пробелов — детали нет. Имена случаев — ASCII: суррогат в имени теста
    ломает `PYTEST_CURRENT_TEST` окружения."""
    assert fitting(Finding(Status.ERROR, Basis.FINDING, detail=detail)).detail == expected


def test_detail_of_nul_only_is_none() -> None:
    """Сверх примеров: деталь из одних NUL после очистки пуста — детали нет, а не пустая строка."""
    assert fitting(Finding(Status.ERROR, Basis.FINDING, detail=chr(0))).detail is None


def test_the_unit_of_a_rule_finding_is_a_unit_or_none() -> None:
    """Сверх примеров: единица вывода правила проходит как есть; строка вместо члена `Unit` —
    отказ, как строка вместо статуса."""
    measured = Finding(Status.ERROR, Basis.MEASURE, Decimal(2), Decimal(1), unit=Unit.MILLISECONDS)
    assert fitting(measured).unit is Unit.MILLISECONDS
    with pytest.raises(CheckRefusedError) as refused:
        fitting(Finding(Status.ERROR, Basis.MEASURE, unit="ms"))  # type: ignore[arg-type]
    assert refused.value.args == (verdict.UNIT_KIND,)


@pytest.mark.parametrize(
    ("errors", "row_share", "percent"),
    [
        (1, "33." + "3" * 30, "33," + "3" * 31),
        (2, "66." + "6" * 29 + "7", "66," + "6" * 30 + "7"),
    ],
)
def test_long_share_percent(errors: int, row_share: str, percent: str) -> None:
    """Сверх примеров (проба 3 шага 0): доля строки с длинной дробью — доля ошибок с наименьшей
    точностью по ту же сторону, что и точная: у 1 из 3 — на знак длиннее доли строки и выше её, у 2
    из 3 — на знак длиннее и ниже; подбор кончается."""
    with no_hang(WATCH):
        text = shared(Tally(3 - errors, 0, errors, 0), Decimal(row_share))
    printed = row_share.replace(".", ",")
    assert text == f"ошибка на {errors} из 3{NB}страниц ({percent}{NB}%); доля — {printed}{NB}%"


def test_share_percent_stops_at_the_least_precision() -> None:
    """Сверх примеров: доля ошибок — с наименьшей точностью, а не с последним шагом предела: 1 из
    3 при доле строки образца — «33 %», не «33,3 %»."""
    expected = f"ошибка на 1 из 3{NB}страниц (33{NB}%); доля — {SHARE_PAGES}{NB}%"
    assert shared(Tally(2, 0, 1, 0), SHARE_PAGES) == expected


@pytest.mark.parametrize(("value", "expected"), [(Decimal("-0"), "0"), (Decimal("0E-7"), "0")])
def test_zero_in_any_notation(value: Decimal, expected: str) -> None:
    """Сверх примеров: ноль любой записи — «0», без знака и хвоста."""
    assert number(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"), [(Decimal(f"{SECONDS}0"), comma(SECONDS)), (Decimal("86.0"), "86")]
)
def test_number_drops_trailing_zeros(value: Decimal, expected: str) -> None:
    """Сверх примеров: хвостовые нули дроби не печатаются — порог образца с нулём в конце — как
    без него, 86.0 — «86»."""
    assert number(value) == expected


@pytest.mark.parametrize(
    ("tally", "limit"),
    [(None, SHARE_PAGES), (Tally(63, 0, 37, 0), None)],
    ids=["no_tally", "no_row_share"],
)
def test_share_without_tally_or_row_share(tally: Tally | None, limit: Decimal | None) -> None:
    """Сверх примеров: у доли без счёта страниц или без доли строки — слово вида «доля страниц»."""
    finding = Finding(Status.ERROR, Basis.SHARE, threshold=limit)
    assert describe(finding, tally=tally) == "доля страниц"


@pytest.mark.parametrize(
    ("measure_unit", "value", "limit", "expected"),
    [
        (Unit.CHARS, "1", "2", f"1{NB}знак; порог — 2{NB}знака"),
        (Unit.CHARS, "5", "21", f"5{NB}знаков; порог — 21{NB}знак"),
        (Unit.CHARS, "11", "22", f"11{NB}знаков; порог — 22{NB}знака"),
        (Unit.CHARS, "101", "2.5", f"101{NB}знак; порог — 2,5{NB}знака"),
        (Unit.CHARS, "12", "3", f"12{NB}знаков; порог — 3{NB}знака"),
        (Unit.CHARS, "14", "4", f"14{NB}знаков; порог — 4{NB}знака"),
        (Unit.CHARS, "0", "1.00", f"0{NB}знаков; порог — 1{NB}знак"),
        (Unit.CHARS, "-21", "111", f"-21{NB}знак; порог — 111{NB}знаков"),
        (Unit.CLICKS, "1", "2", f"1{NB}клик; порог — 2{NB}клика"),
        (Unit.CLICKS, "5", "21", f"5{NB}кликов; порог — 21{NB}клик"),
        (Unit.CLICKS, "11", "22", f"11{NB}кликов; порог — 22{NB}клика"),
        (Unit.CLICKS, "2.5", "101", f"2,5{NB}клика; порог — 101{NB}клик"),
        (Unit.CLICKS, "13", "23", f"13{NB}кликов; порог — 23{NB}клика"),
        (Unit.CLICKS, "114", "24", f"114{NB}кликов; порог — 24{NB}клика"),
        (Unit.CLICKS, "10001", "0", f"10{NB}001{NB}клик; порог — 0{NB}кликов"),
        (Unit.CLICKS, "-2", "1.5", f"-2{NB}клика; порог — 1,5{NB}клика"),
    ],
)
def test_measure_unit_agrees_with_value_and_threshold(
    measure_unit: Unit, value: str, limit: str, expected: str
) -> None:
    """К4 и К13. Формы замера и порога выбираются независимо друг от друга."""
    finding = Finding(Status.ERROR, Basis.MEASURE, Decimal(value), Decimal(limit))
    assert describe(finding, unit=measure_unit) == expected


def test_fractional_clicks_keep_precision_and_override_the_row_unit() -> None:
    """Дробная часть за пределами точности контекста влияет на форму слова."""
    fraction = "0" * 30 + "1"
    finding = Finding(
        Status.ATTENTION,
        Basis.MEASURE,
        Decimal(f"1.{fraction}"),
        Decimal("21.000"),
        unit=Unit.CLICKS,
    )
    expected = f"1,{fraction}{NB}клика; порог «Внимание» — 21{NB}клик"
    assert describe(finding, unit=Unit.CHARS) == expected


@pytest.mark.parametrize(
    ("measure_unit", "expected"),
    [
        (Unit.SECONDS, f"1{NB}с; порог — 2{NB}с"),
        (Unit.MILLISECONDS, f"1{NB}мс; порог — 2{NB}мс"),
        (Unit.MEGABYTES, f"1{NB}МБ; порог — 2{NB}МБ"),
        (Unit.PERCENT, f"1{NB}%; порог — 2{NB}%"),
        (Unit.COUNT, f"1{NB}шт.; порог — 2{NB}шт."),
        (Unit.MONTHS, f"1{NB}мес.; порог — 2{NB}мес."),
        (Unit.NUMBER, "1; порог — 2"),
        (None, "1; порог — 2"),
    ],
)
def test_other_measure_units_keep_their_labels(measure_unit: Unit | None, expected: str) -> None:
    finding = Finding(Status.ERROR, Basis.MEASURE, Decimal(1), Decimal(2))
    assert describe(finding, unit=measure_unit) == expected


def test_missing_measure_keeps_the_reference_label() -> None:
    finding = Finding(Status.ERROR, Basis.MEASURE, threshold=Decimal(1))
    assert describe(finding, unit=Unit.CHARS) == f"—{NB}знаков; порог — 1{NB}знак"


def test_unit_of_finding_is_last_field() -> None:
    """Единица вывода — последнее поле, после детали: позиционные выводы прежних правил целы."""
    assert [field.name for field in fields(Finding)][-2:] == ["detail", "unit"]


@pytest.mark.parametrize(
    ("own", "row", "expected"),
    [
        (Unit.MEGABYTES, Unit.MILLISECONDS, f"2{NB}МБ; порог — 1{NB}МБ"),
        (None, Unit.MILLISECONDS, f"2{NB}мс; порог — 1{NB}мс"),
        (Unit.NUMBER, Unit.SECONDS, "2; порог — 1"),
    ],
)
def test_describe_takes_unit_of_finding_first(own: Unit | None, row: Unit, expected: str) -> None:
    """`describe` — единица вывода, если она есть, иначе единица строки."""
    finding = Finding(Status.ERROR, Basis.MEASURE, Decimal(2), Decimal(1), unit=own)
    assert describe(finding, unit=row) == expected
