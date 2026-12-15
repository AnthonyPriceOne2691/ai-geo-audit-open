"""Ячейки книги Ч5.6а — опасные начала и знаки вне XML (A1004, A1005) и края текста: CR, предел
в единицах `utf-16`, `_xHHHH_`, числа без степени."""

from __future__ import annotations

import io
from collections.abc import Iterator
from decimal import Decimal
from xml.etree import ElementTree

import openpyxl
import pytest
import reports_sample as sample
from hang_guard import no_hang, watch_of

from ai_geo_audit.reports import cells
from ai_geo_audit.reports.xls import build

DANGER = ("=", "+", "-", "@", "\t", "\r")
SMILE = chr(0x1F600)
LIMIT = sample.LIMIT


@pytest.fixture(autouse=True)
def watched(request: pytest.FixtureRequest) -> Iterator[None]:
    """Каждый тест — под сторожем `WATCH` с: порча цикла букв колонки падает своей причиной."""
    with no_hang(watch_of(request.function)):
        yield


def _quote_styles(body: bytes) -> set[int]:
    """A1004: номера стилей с `quotePrefix` в `styles.xml` книги."""
    styles = ElementTree.fromstring(sample.parts(body)["xl/styles.xml"])
    xfs = styles.find(f"{sample.MAIN}cellXfs")
    assert xfs is not None
    return {i for i, xf in enumerate(xfs) if xf.get("quotePrefix") == "1"}


def _cells(body: bytes) -> list[ElementTree.Element]:
    found = sample.sheets(body).values()
    return [cell for sheet in found for cell in sheet.iter(f"{sample.MAIN}c")]


def test_a1004_dangerous_starts_are_text_with_quote_prefix() -> None:
    """A1004: опасное начало текста — строка со стилем `quotePrefix`, не формула."""
    body = build(sample.tricky())
    quoted = _quote_styles(body)
    risky = [cell for cell in _cells(body) if str(sample.value(cell))[:1] in DANGER]
    assert {str(sample.value(cell))[:1] for cell in risky} == set(DANGER)
    for cell in risky:
        assert cell.get("t") == "inlineStr"
        assert int(str(cell.get("s"))) in quoted
    assert not [
        name for name, part in sample.parts(body).items() if b"<f>" in part or b"<f " in part
    ]


def test_a1004_openpyxl_reads_same_strings() -> None:
    """A1004: `openpyxl` читает те же строки, что в данных."""
    body = build(sample.tricky())
    book = openpyxl.load_workbook(io.BytesIO(body), read_only=True)
    # `openpyxl` коды знаков `_xHHHH_` в тексте ячейки не раскрывает, таблица — раскрывает.
    read = {
        sample.shown(v) if isinstance(v, str) else v
        for sheet in book.worksheets
        for row in sheet.iter_rows(values_only=True)
        for v in row
    }
    expected = {
        "=1+1",
        "+7",
        "-x\ufffd\ufffd\ufffd\ufffd",
        "\tтаб",
        "\rстрока",
        "a\r\nb",
        "_x0041_",
    }
    assert expected <= read


def test_a1005_bad_chars_replaced_tab_and_newlines_kept() -> None:
    """A1005: знаки вне XML заменены, табуляция и переводы строк сохранены."""
    texts = {sample.value(cell) for cell in _cells(build(sample.tricky()))}
    assert "-x\ufffd\ufffd\ufffd\ufffd" in texts
    assert {"\tтаб", "\rстрока", "a\r\nb"} <= texts
    assert {sample.PASSPORT.site, sample.CHECKS[0].basis_text, "ж" * (LIMIT - 1) + "…"} <= texts
    assert sample.ASTRAL * ((LIMIT - 1) // 2) + "…" in texts


def test_a1004_xstring_in_tricky_book_shown_as_text() -> None:
    """A1004: код знака `_xHHHH_` из данных в книге показан текстом."""
    body = build(sample.tricky())
    texts = {sample.value(cell) for cell in _cells(body)}
    assert "_x0041_" in texts
    assert b">_x005F_x0041_</t>" in sample.parts(body)["xl/worksheets/sheet2.xml"]


@pytest.mark.parametrize(
    ("text", "written"),
    [
        ("_x0041_", "_x005F_x0041_"),
        ("a_x00e9_b", "a_x005F_x00e9_b"),
        ("_x0041_x0042_", "_x005F_x0041_x005F_x0042_"),
        ("_x004_", "_x004_"),
        ("_X0041_", "_X0041_"),
        ("_x004a_", "_x005F_x004a_"),
    ],
)
def test_a1004_xstring_code_escaped_so_table_shows_text(text: str, written: str) -> None:
    """A1004: подчёркивание перед кодом знака — `_x005F_`, таблица покажет текст."""
    assert f">{written}</t>" in cells.text("A1", text)
    assert sample.shown(written) == text


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("ж" * LIMIT, "ж" * LIMIT),
        ("ж" * (LIMIT - 2) + SMILE, "ж" * (LIMIT - 2) + SMILE),
        ("ж" * (LIMIT - 1) + SMILE, "ж" * (LIMIT - 1) + "…"),
        ("ж" * (LIMIT + 1), "ж" * (LIMIT - 1) + "…"),
        (SMILE * (LIMIT // 2 + 1), SMILE * (LIMIT // 2) + "…"),
    ],
)
def test_clean_cuts_at_limit_in_utf16_units(text: str, kept: str) -> None:
    cut = cells.clean(text)
    assert cut == kept
    assert len(cut.encode("utf-16-le")) // 2 <= LIMIT


def test_cr_is_char_reference_and_quoted_at_start() -> None:
    xml = cells.text("A1", "\ra\r\nb")
    assert "\r" not in xml
    assert xml.count("&#13;") == 2
    assert ' s="1"' in xml


@pytest.mark.parametrize(
    ("number", "shown"),
    [
        (Decimal("1E+3"), "1000"),
        (Decimal("0.000001"), "0.000001"),
        (Decimal("-2.50"), "-2.50"),
        (7, "7"),
    ],
)
def test_numbers_without_exponent(number: Decimal | int, shown: str) -> None:
    assert cells.number("B2", number) == f'<c r="B2"><v>{shown}</v></c>'


@pytest.mark.parametrize(
    ("index", "letters"), [(1, "A"), (16, "P"), (26, "Z"), (27, "AA"), (703, "AAA")]
)
def test_column_letters(index: int, letters: str) -> None:
    assert cells.column(index) == letters


@pytest.mark.parametrize("value", ["NaN", "sNaN", "Infinity", "-Infinity"])
def test_a1004_non_finite_numbers_write_no_cell(value: str) -> None:
    """A1004: нечисло и бесконечность ячейки не дают."""
    assert cells.cell("H2", Decimal(value)) == ""


def test_a1004_tricky_non_finite_value_and_threshold_left_empty() -> None:
    """A1004: нечисловые значение и порог трудной книги — пустые ячейки."""
    line = sample.table(build(sample.tricky()))["Проверки"][1]
    assert (line[0], line[7], line[8]) == ("1.1", None, None)


def test_limit_counts_text_before_code_escape() -> None:
    value = "_x0041_" * (LIMIT // len("_x0041_") + 1)
    written = cells.text("A1", value)
    shown = sample.shown(written.split('preserve">')[1].split("</t>")[0])
    assert shown == cells.clean(value)
    assert len(shown.encode("utf-16-le")) // 2 <= LIMIT


def test_empty_values_write_no_cell() -> None:
    assert cells.cell("A1", None) == ""
    assert cells.cell("A1", "") == ""


def test_lf_at_start_quoted_inside_not() -> None:
    assert ' s="1"' in cells.text("A1", "\nстрока")
    assert ' s="1"' not in cells.text("A1", "a\nb")


@pytest.mark.parametrize(
    "value", [Decimal("1E+400"), Decimal("-1E+400"), Decimal("1E-400"), 10**400]
)
def test_numbers_outside_double_write_no_cell(value: Decimal | int) -> None:
    assert cells.cell("H2", value) == ""


@pytest.mark.parametrize("value", [Decimal("1E+308"), Decimal("-1E-307"), Decimal(0), 10**300])
def test_numbers_inside_double_write_a_cell(value: Decimal | int) -> None:
    assert cells.cell("H2", value).startswith('<c r="H2"><v>')
