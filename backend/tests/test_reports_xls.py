"""Книга XLSX Ч5.6а — листы, порядок, продолжение страниц, части архива, без временных файлов.

Примеры: A1000, A1001, A1002, A1003, A1006, A1012.

Судят по XML книги своим чтением (`reports_sample`) и `openpyxl`; слова шапок — по «Виду файла»
спеки, своими строками, а не постоянными писателя.
"""

from __future__ import annotations

import hashlib
import io
import itertools
import tempfile
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree

import openpyxl
import pytest
import reports_sample as sample

from ai_geo_audit.reports.data import Hidden, PageRow
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.reports.xls import SIZE_LIMIT, TooLargeError, build

CHECK_HEAD = [
    "Код", "Блок", "Проверка", "Важность", "Область", "Статус", "Основание", "Значение", "Порог",
    "Единица", "Страниц: Ошибка", "Страниц: Внимание", "Страниц: Нет данных", "Страниц: ОК",
    "Деталь", "Рекомендация",
]  # fmt: skip
PAGE_HEAD = ["Код", "Проверка", "Страница", "Статус", "Основание", "Значение", "Порог", "Деталь"]
NO_SCORE = "Оценки нет: все итоги — «Нет данных»"


def test_a1000_checks_sheet_row_per_check_in_order() -> None:
    """A1000: на «Проверках» — строка на проверку в порядке данных, шапка по виду файла."""
    lines = sample.table(build(sample.full()))["Проверки"]
    assert lines[0] == CHECK_HEAD
    assert len(lines) == 1 + len(sample.CHECKS)
    for found, check in zip(lines[1:], sample.CHECKS, strict=True):
        line = found + [None] * (len(CHECK_HEAD) - len(found))
        words = sample.WORDS
        assert line[:7] == [
            check.code, check.block, check.name, words.importance[check.importance],
            words.scope[check.scope], words.status[check.status], check.basis_text,
        ]  # fmt: skip
        assert line[7:10] == [check.value, check.threshold, check.unit]
        counts = check.pages
        expected = [None] * 4 if counts is None else [
            counts.error, counts.attention, counts.no_data, counts.ok,
        ]  # fmt: skip
        assert line[10:14] == expected
        assert line[14:] == [check.detail, check.recommendation]


def test_a1000_site_scope_has_no_page_counts() -> None:
    """A1000: у проверки уровня сайта ячейки счёта страниц пусты."""
    lines = sample.table(build(sample.full()))["Проверки"]
    site = [line for line in lines[1:] if line[4] == sample.WORDS.scope["site"]]
    assert site
    assert all(len(line) <= 10 or line[10:14] == [None] * 4 for line in site)


def test_a1000_numbers_are_numeric_cells_equal_to_data() -> None:
    """A1000: числа — числовые ячейки, равные данным отчёта."""
    sheet = sample.sheets(build(sample.full()))["Проверки"]
    cells = {cell.get("r"): cell for cell in sheet.iter(f"{sample.MAIN}c")}
    assert cells["H2"].get("t") is None
    assert cells["H2"].findtext(f"{sample.MAIN}v") == "0.8"
    assert cells["I2"].findtext(f"{sample.MAIN}v") == "2.5"
    assert cells["K3"].findtext(f"{sample.MAIN}v") == "12"


def _pairs(lines: list[list[sample.Value | None]]) -> dict[object, object]:
    return {line[0]: line[1] for line in lines if len(line) >= 2}


def test_a1001_summary_passport_score_counts_blocks() -> None:
    """A1001: «Сводка» — паспорт, оценка, счёт итогов и блоки."""
    lines = sample.table(build(sample.full()))["Сводка"]
    pairs = _pairs(lines)
    assert pairs["Сайт"] == "example.test"
    assert pairs["Номер аудита"] == 42
    assert (pairs["Набор проверок"], pairs["Версия набора"]) == ("Базовый", 3)
    assert (pairs["Редакция справочника"], pairs["Режим"]) == (7, "экономный")
    assert (pairs["Язык"], pairs["Страна"]) == ("ru", "KZ")
    built = pairs["Файл собран (МСК)"]
    assert isinstance(built, Decimal)
    assert float(built) == pytest.approx(46_367 + 13 / 24, abs=1e-9)
    assert pairs["Версия файла"] == 1
    assert pairs["Скрыто ячеек"] == 0
    assert (pairs["Оценка сайта"], pairs["Проверено"], pairs["Всего проверок"]) == (58, 4, 6)
    words = sample.WORDS.status
    assert [pairs[words[s]] for s in ("ok", "attention", "error", "no_data")] == [2, 1, 1, 2]
    head = lines.index(["Блок", "Оценка", "Проверено", "Всего", "Примечание"])
    assert lines[head + 1 :] == [
        ["Скорость", 47, 3, 3], ["Контент", 100, 1, 1], ["Внешние данные", "—", 0, 2, NO_SCORE],
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("moment", "expected", "serial"),
    [
        (
            datetime(2026, 12, 31, 20, 59, 59, 999999, tzinfo=UTC),
            datetime(2026, 12, 31, 23, 59, 59),
            46_388 - 1 / 86_400,
        ),
        (datetime(2026, 12, 31, 21, tzinfo=UTC), datetime(2027, 1, 1), 46_388),
        (
            datetime(2026, 12, 31, 21, 0, 1, tzinfo=UTC),
            datetime(2027, 1, 1, 0, 0, 1),
            46_388 + 1 / 86_400,
        ),
    ],
)
def test_a1001_moscow_midnight_excel_date(
    moment: datetime, expected: datetime, serial: float
) -> None:
    """A1001: числовая дата B9 меняет сутки в московскую полночь, стиль сохраняет секунды."""
    data = sample.full()
    body = build(replace(data, passport=replace(data.passport, built_at=moment)))
    sheet = sample.sheets(body)["Сводка"]
    cell = next(item for item in sheet.iter(f"{sample.MAIN}c") if item.get("r") == "B9")
    assert cell.get("t", "n") == "n"
    assert cell.get("s") == "3"
    value = cell.findtext(f"{sample.MAIN}v")
    assert value is not None
    assert float(value) == pytest.approx(serial, abs=1e-9)
    styles = ElementTree.fromstring(sample.parts(body)["xl/styles.xml"])
    formats = styles.find(f"{sample.MAIN}cellXfs")
    assert formats is not None
    assert len(formats) == int(formats.attrib["count"]) == 4
    assert formats[3].get("numFmtId") == "164"
    assert formats[3].get("applyNumberFormat") == "1"
    book = openpyxl.load_workbook(io.BytesIO(body))
    try:
        summary = book["Сводка"]
        assert summary["A9"].value == "Файл собран (МСК)"
        assert summary["B9"].is_date
        assert summary["B9"].number_format == "dd.mm.yyyy hh:mm:ss"
        assert summary["B9"].value == expected
        assert not summary["B10"].is_date
    finally:
        book.close()


def test_a1001_hidden_count_is_final_after_pages_stream() -> None:
    """A1001: «Скрыто ячеек» — итог после потока страниц, «Сводка» в архиве последней."""
    hidden = Hidden()

    def counted() -> Iterator[PageRow]:
        for row in sample.page_rows():
            hidden.cells += 1
            yield row

    body = build(replace(sample.full(), pages=counted(), hidden=hidden))
    found = sample.table(body)
    assert list(found)[:2] == ["Сводка", "Проверки"]
    assert _pairs(found["Сводка"])["Скрыто ячеек"] == sum(1 for _ in sample.page_rows()) > 0


def test_a1001_site_without_checked_shows_dash_and_words() -> None:
    """A1001: без проверенных итогов оценка сайта — прочерк и слова."""
    data = sample.full()
    score = replace(data.summary.score, value=None, checked=0)
    data = replace(data, summary=replace(data.summary, score=score))
    line = next(line for line in sample.table(build(data))["Сводка"] if line[0] == "Оценка сайта")
    assert line == ["Оценка сайта", "—", NO_SCORE]


def test_a1002_pages_sheet_only_problems_in_order() -> None:
    """A1002: на «Страницах» — только страницы с проблемой, по порядку."""
    lines = sample.table(build(sample.full()))["Страницы"]
    assert lines[0] == PAGE_HEAD
    expected = list(sample.page_rows())
    words = sample.WORDS.status
    assert [line[:4] for line in lines[1:]] == [
        [row.code, row.name, row.path, words[row.status]] for row in expected
    ]
    assert {line[3] for line in lines[1:]} == {words["error"], words["attention"], words["no_data"]}
    rank = {words[s]: i for i, s in enumerate(("error", "attention", "no_data"))}
    codes = [check.code for check in sample.CHECKS]
    key = [
        (codes.index(str(line[0])), rank[str(line[3])], str(line[2]).encode()) for line in lines[1:]
    ]
    assert key == sorted(key)
    for check in sample.CHECKS:
        if check.pages is not None:
            own = sum(1 for line in lines[1:] if line[0] == check.code)
            assert own == check.pages.error + check.pages.attention + check.pages.no_data


def test_a1003_pages_continue_on_next_sheets_with_same_head() -> None:
    """A1003: лист страниц у предела строк продолжается на следующих с той же шапкой."""
    whole = sample.table(build(sample.full()))["Страницы"]
    found = sample.sheets(build(sample.full(), row_limit=10))
    names = [name for name in found if name.startswith("Страницы")]
    assert names == ["Страницы", "Страницы 2", "Страницы 3"]
    numbered = {name: sample.rows(found[name]) for name in names}
    assert [r for r, _ in numbered["Страницы"]] == list(range(1, 11))
    assert numbered["Страницы 2"][1][0] == 2
    joined = []
    for name in names:
        assert numbered[name][0][1] == PAGE_HEAD
        assert len(numbered[name]) <= 10
        joined += [line for _, line in numbered[name][1:]]
    assert joined == whole[1:]


def test_a1002_pages_sheets_head_frozen_with_filter() -> None:
    """A1002: у листов страниц шапка закреплена, фильтр — на всех строках."""
    book = openpyxl.load_workbook(io.BytesIO(build(sample.full(), row_limit=10)))
    for name in ("Страницы", "Страницы 2", "Страницы 3"):
        sheet = book[name]
        assert sheet.freeze_panes == "A2"
        assert sheet.auto_filter.ref == f"A1:H{sheet.max_row}"


def _widths(sheet: ElementTree.Element) -> dict[int, float]:
    """Заданные ширины колонок листа: номер колонки — ширина."""
    return {
        int(str(col.get("min"))): float(str(col.get("width")))
        for col in sheet.iter(f"{sample.MAIN}col")
        if col.get("customWidth") == "1" and col.get("min") == col.get("max")
    }


def test_a1000_every_column_has_width_text_columns_wide() -> None:
    """A1000: у каждой колонки задана ширина, колонки текста шире прочих."""
    found = sample.sheets(build(sample.full()))
    wide = {"Проверка", "Основание", "Деталь", "Рекомендация", "Страница"}
    for name, head in (("Проверки", CHECK_HEAD), ("Страницы", PAGE_HEAD)):
        widths = _widths(found[name])
        assert sorted(widths) == list(range(1, len(head) + 1))
        by_title = dict(zip(head, (widths[i] for i in sorted(widths)), strict=True))
        texts = [width for title, width in by_title.items() if title in wide]
        others = [width for title, width in by_title.items() if title not in wide]
        assert min(texts) > max(others)
    assert sorted(_widths(found["Сводка"])) == [1, 2, 3, 4, 5]


def test_a1000_head_and_list_words_fit_their_columns() -> None:
    """A1000: слова шапки и списков помещаются в ширину своих колонок."""
    found = sample.sheets(build(sample.full()))
    words = sample.WORDS
    lists = {"Важность": words.importance, "Область": words.scope, "Статус": words.status}
    for name, head in (("Проверки", CHECK_HEAD), ("Страницы", PAGE_HEAD)):
        widths = _widths(found[name])
        by_title = dict(zip(head, (widths[i] for i in sorted(widths)), strict=True))
        assert [title for title in head if by_title[title] < len(title)] == []
        for title, listed in lists.items():
            if title in by_title:
                assert by_title[title] >= max(len(word) for word in listed.values()), title


def test_a1012_build_and_inspect_leave_no_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1012: сборка и проверка собранного не оставляют файлов."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    assert inspect(build(sample.full()), parse(sample.STOPLIST)).ok

    def broken() -> Iterator[PageRow]:
        yield from itertools.islice(sample.page_rows(), 3)
        raise RuntimeError("сбой посреди потока")

    with pytest.raises(RuntimeError, match="сбой посреди потока"):
        build(replace(sample.full(), pages=broken()))
    assert list(tmp_path.iterdir()) == []


def test_a1003_row_limit_below_two_refused() -> None:
    """A1003: предел строк листа меньше двух — отказ."""
    with pytest.raises(ValueError, match="row_limit"):
        build(sample.full(), row_limit=1)


def test_a1006_no_links_media_macros_or_names_author_is_service() -> None:
    """A1006: в архиве нет ссылок, картинок, макросов и имён; автор — сервис."""
    found = sample.parts(build(sample.full()))
    banned = ("hyperlink", "media", "drawing", "vba", "externallink", "comments", "image")
    assert not [name for name in found if any(word in name.lower() for word in banned)]
    types = found["[Content_Types].xml"].decode()
    assert "spreadsheetml.sheet.main+xml" in types
    assert "macroEnabled" not in types
    assert b"definedName" not in found["xl/workbook.xml"]
    assert not [name for name, part in found.items() if b"hyperlink" in part.lower()]
    core = ElementTree.fromstring(found["docProps/core.xml"])
    assert core.findtext("{http://purl.org/dc/elements/1.1/}creator") == "AI GEO Audit"


@pytest.mark.parametrize("read_only", [True, False])
def test_openpyxl_reads_book_in_both_modes(read_only: bool) -> None:
    book = openpyxl.load_workbook(
        io.BytesIO(build(sample.full(), row_limit=10)), read_only=read_only
    )
    assert book.sheetnames == ["Сводка", "Проверки", "Страницы", "Страницы 2", "Страницы 3"]
    assert len(book.defined_names) == 0
    head = next(book["Проверки"].iter_rows(max_row=1, values_only=True))
    assert list(head) == CHECK_HEAD
    if not read_only:
        assert book["Проверки"].freeze_panes == "A2"
        assert book["Проверки"].auto_filter.ref == f"A1:P{1 + len(sample.CHECKS)}"


TOO_LARGE = "размер больше допустимого — слишком много строк о страницах сайта"


def test_a1810_over_size_limit_refused_at_limit_same_book() -> None:
    """A1810: предел на байт меньше файла — отказ с причиной; равный файлу — та же книга."""
    whole = build(sample.full())
    with pytest.raises(TooLargeError) as refused:
        build(sample.full(), size_limit=len(whole) - 1)
    assert str(refused.value) == TOO_LARGE
    assert sample.parts(build(sample.full(), size_limit=len(whole))) == sample.parts(whole)


def test_a1810_long_stream_refused_before_its_end_no_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A1810: длинный поток, предел — половина его книги: отказ до конца потока, файлов нет."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    row, total = next(sample.page_rows()), 20_000

    def rows(read: list[int]) -> Iterator[PageRow]:
        for number in range(total):
            read[0] += 1
            yield replace(row, path=f"/stranica-{number:06d}")

    size = len(build(replace(sample.full(), pages=rows([0]))))
    read = [0]
    with pytest.raises(TooLargeError) as refused:
        build(replace(sample.full(), pages=rows(read)), size_limit=size // 2)
    assert str(refused.value) == TOO_LARGE
    assert 0 < read[0] < total
    assert list(tmp_path.iterdir()) == []


def test_a1810_default_limit_is_size_limit() -> None:
    """A1810: предел не задан — действует `SIZE_LIMIT`: несжимаемый поток встаёт около него."""
    row, entropy = next(sample.page_rows()), 2_000
    read = [0]

    def rows() -> Iterator[PageRow]:
        for number in range(2 * SIZE_LIMIT // entropy):
            read[0] += 1
            yield replace(row, path="/" + hashlib.shake_256(b"%d" % number).hexdigest(entropy))

    with pytest.raises(TooLargeError):
        build(replace(sample.full(), pages=rows()))
    assert 0.8 < read[0] * entropy / SIZE_LIMIT < 1.1
