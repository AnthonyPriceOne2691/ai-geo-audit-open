"""Путь страницы буквами Ч5.6б (A1014, «Вид файла»): как в адресной строке браузера.

Раскрываются только проценты, что вместе дают верную букву не латинского письма, и
знаки-модификаторы сразу за такой раскрытой буквой. Латиница — и с надстрочными знаками, и полной
ширины, — цифры, служебные знаки адреса, пробел, пунктуация, символы, неверные последовательности,
невидимые знаки и знаки направления письма остаются процентами: иначе путь в файле поведёт на другую
страницу или спрячет знак. Случаи сверх строки A1014 — тестами без номера.
"""

from __future__ import annotations

import pytest

from ai_geo_audit.reports.paths import shown

SHOWN = {
    "кириллица": (
        "/%D0%BA%D0%B0%D1%82%D0%B0%D0%BB%D0%BE%D0%B3/%D0%BE%D0%B1%D1%83%D0%B2%D1%8C"
        "?%D1%86%D0%B2%D0%B5%D1%82=%D0%BA%D1%80%D0%B0%D1%81%D0%BD%D1%8B%D0%B9",
        "/каталог/обувь?цвет=красный",
    ),
    "hex строчными": ("/%d0%ba%d0%be%d1%82", "/кот"),
    "знак-модификатор": ("/%E0%A4%95%E0%A4%BF", "/कि"),
    "четыре байта": ("/%F0%90%8C%B0", "/𐌰"),
    "буквы между служебными": ("/%D0%BA%2F%D0%B0", "/к%2Fа"),
    "пунктуация вне ASCII остаётся": ("/%C2%AB%D0%B0%C2%BB", "/%C2%ABа%C2%BB"),
}

KEPT = {
    "служебные знаки и пробел": "/a%2Fb%3Fc%23d%25e%20f%26g%3Dh%2Bi",
    "латиница процентами": "/%41%62%63",
    "обрывок": "/%D0",
    "обрывок перед ASCII": "/%D0%41",
    "не байт начала": "/%FF%BA",
    "продолжение без начала": "/%BA",
    "длинная запись": "/%C0%AF",
    "суррогат": "/%ED%A0%80",
    "направление письма": "/a%E2%80%AEb",
    "нулевая ширина": "/a%E2%80%8Bb",
    "неразрывный пробел": "/a%C2%A0b",
    "эмодзи": "/%F0%9F%98%80",
    "не hex": "/%G0%ZZ",
    "процент в конце": "/a%",
}


@pytest.mark.parametrize("case", SHOWN)
def test_a1014_path_letters_opened(case: str) -> None:
    path, letters = SHOWN[case]
    assert shown(path) == letters


@pytest.mark.parametrize("case", KEPT)
def test_a1014_path_other_escapes_kept(case: str) -> None:
    assert shown(KEPT[case]) == KEPT[case]


def test_a1014_plain_path_unchanged() -> None:
    assert shown("/a/b?c=d&e=f#g") == "/a/b?c=d&e=f#g"


@pytest.mark.parametrize("path", ["/caf%C3%A9", "/stra%C3%9Fe", "/%EF%BC%A1"], ids=["é", "ß", "Ａ"])
def test_latin_letters_outside_ascii_kept(path: str) -> None:
    assert shown(path) == path


def test_greek_letters_opened() -> None:
    assert shown("/%CE%B1%CE%B2") == "/αβ"


def test_letter_with_combining_mark_opened_whole() -> None:
    assert shown("/%D0%B8%CC%86") == "/и\u0306"


def test_marks_in_a_row_after_letter_opened() -> None:
    assert shown("/%E0%A4%95%E0%A4%BF%E0%A4%82") == "/\u0915\u093f\u0902"


MARKS_KEPT = {
    "знак в начале": ("/%CC%86", "/%CC%86"),
    "за буквой без процентов": ("/и%CC%86", "/и%CC%86"),
    "за латиницей": ("/%C3%A9%CC%81", "/%C3%A9%CC%81"),
    "через служебный знак": ("/%D0%B8%2F%CC%86", "/и%2F%CC%86"),
}


@pytest.mark.parametrize("case", MARKS_KEPT)
def test_mark_not_after_opened_letter_kept(case: str) -> None:
    path, expected = MARKS_KEPT[case]
    assert shown(path) == expected


@pytest.mark.parametrize("path", ["/%D9%A3", "/%EF%BC%91", "/%E2%85%A0"], ids=["٣", "１", "Ⅰ"])
def test_digits_outside_ascii_kept(path: str) -> None:
    assert shown(path) == path
