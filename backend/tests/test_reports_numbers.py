"""Сверка чисел и формул собранной книги Ч5.6б (A1007, A1008, A1024): `verify` без базы.

Данные — `D(full)`; пересчёт по строкам базы — готовый `Recount`: его запрос к таблицам итогов
тестируется с базой отдельно. Порча — правка XML одной части книги; причина — текст из спеки и
место через тире: лист книги и ячейка, без текста ячейки.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from dataclasses import replace

import openpyxl
import pytest
import reports_sample as sample

from ai_geo_audit.reports.data import Counts, Score
from ai_geo_audit.reports.numbers import Recount, verify
from ai_geo_audit.reports.xls import build

SUMMARY = "xl/worksheets/sheet1.xml"
CHECKS = "xl/worksheets/sheet2.xml"
PAGES = "xl/worksheets/sheet3.xml"
STATUSES = ("ok", "attention", "error", "no_data")
#: Тексты причин — из строк спеки, не из модуля: тест держит слова, что увидит человек.
DATA = "числа файла не сошлись с данными"
BASE = "числа файла не сошлись с базой"
FORMULA = "формула в файле"


def _at(sheet: str, ref: str) -> str:
    """Место в причине: лист книги и ячейка, через тире после текста причины."""
    return f" — лист книги «{sheet}», ячейка {ref}"


def _recount() -> Recount:
    """Пересчёт, равный данным `D(full)`."""
    pages = {check.code: check.pages for check in sample.CHECKS if check.pages is not None}
    return Recount(summary=sample.SUMMARY, pages=pages)


def test_a1007_book_from_build_is_good() -> None:
    body = build(sample.full())
    assert verify(body, sample.full()).ok
    assert verify(body, sample.full(), recount=_recount()).ok


def test_a1007_openpyxl_reads_same_numbers_as_data() -> None:
    book = openpyxl.load_workbook(io.BytesIO(build(sample.full())))
    pairs = {row[0]: row[1] for row in book["Сводка"].iter_rows(values_only=True) if row[0]}
    total, words = sample.SUMMARY, sample.WORDS.status
    assert pairs["Оценка сайта"] == total.score.value
    assert (pairs["Проверено"], pairs["Всего проверок"]) == (total.score.checked, total.score.total)
    assert [pairs[words[s]] for s in STATUSES] == [getattr(total.counts, s) for s in STATUSES]
    rows = book["Проверки"].iter_rows(min_row=2, values_only=True)
    for row, check in zip(rows, sample.CHECKS, strict=True):
        assert (row[0], row[5]) == (check.code, words[check.status])
        counts = Counts(ok=row[13], attention=row[11], error=row[10], no_data=row[12])
        assert (None if row[10] is None else counts) == check.pages


def _bumped(ref: str) -> Callable[[bytes], bytes]:
    """Число в ячейке `ref` на единицу больше."""

    def bump(found: re.Match[bytes]) -> bytes:
        return found[1] + str(int(found[2]) + 1).encode() + found[3]

    def change(part: bytes) -> bytes:
        pattern = rf'(<c r="{ref}"[^>]*><v>)([0-9]+)(</v>)'.encode()
        changed, count = re.subn(pattern, bump, part)
        assert count == 1
        return changed

    return change


#: Числа книги, что сверяются: часть, лист книги, ячейка — по «Виду файла» на `D(full)`.
NUMBERS = {
    "оценка сайта": (SUMMARY, "Сводка", "B13"),
    "проверено": (SUMMARY, "Сводка", "B14"),
    "всего проверок": (SUMMARY, "Сводка", "B15"),
    "счёт по статусам": (SUMMARY, "Сводка", "B17"),
    "оценка блока": (SUMMARY, "Сводка", "B23"),
    "проверено в блоке": (SUMMARY, "Сводка", "C23"),
    "всего в блоке": (SUMMARY, "Сводка", "D23"),
    "страниц с ошибкой": (CHECKS, "Проверки", "K3"),
    "страниц с вниманием": (CHECKS, "Проверки", "L3"),
    "страниц без данных": (CHECKS, "Проверки", "M3"),
    "страниц без замечаний": (CHECKS, "Проверки", "N3"),
}


def _status(ref: str, word: str) -> Callable[[bytes], bytes]:
    """Другое слово статуса в ячейке `ref`."""

    def change(part: bytes) -> bytes:
        pattern = rf'(<c r="{ref}"[^>]*><is><t[^>]*>)[^<]*(</t>)'.encode()
        found, count = re.subn(pattern, rb"\g<1>" + word.encode() + rb"\g<2>", part)
        assert count == 1
        return found

    return change


def _dropped(number: int) -> Callable[[bytes], bytes]:
    """Строки `number` нет."""

    def change(part: bytes) -> bytes:
        found, count = re.subn(rf'<row r="{number}">.*?</row>'.encode(), b"", part, flags=re.S)
        assert count == 1
        return found

    return change


def _repeated(number: int) -> Callable[[bytes], bytes]:
    """За строкой `number` — её повтор следующей строкой."""

    def change(part: bytes) -> bytes:
        row = re.search(rf'<row r="{number}">.*?</row>'.encode(), part, flags=re.S)
        assert row is not None
        copy = re.sub(rf'r="([A-Z]+){number}"'.encode(), rf'r="\g<1>{number + 1}"'.encode(), row[0])
        copy = copy.replace(f'<row r="{number}">'.encode(), f'<row r="{number + 1}">'.encode())
        return part[: row.end()] + copy + part[row.end() :]

    return change


def _formula(ref: str) -> Callable[[bytes], bytes]:
    """Элемент формулы в ячейке `ref`; значение — как было."""

    def change(part: bytes) -> bytes:
        found, count = re.subn(
            rf'(<c r="{ref}"[^>]*>)(<v>)'.encode(), rb"\g<1><f>1+1</f>\g<2>", part
        )
        assert count == 1
        return found

    return change


CORRUPTIONS = {
    "выпала строка проверки": (CHECKS, _dropped(3), DATA + _at("Проверки", "A3")),
    "другой статус": (
        CHECKS,
        _status("F3", sample.WORDS.status["ok"]),
        DATA + _at("Проверки", "F3"),
    ),
    "лишняя строка в «Страницах»": (PAGES, _repeated(23), DATA + _at("Страницы", "A24")),
    "элемент формулы": (CHECKS, _formula("H2"), FORMULA + _at("Проверки", "H2")),
    **{
        f"другое число: {name}": (part, _bumped(ref), DATA + _at(sheet, ref))
        for name, (part, sheet, ref) in NUMBERS.items()
    },
}


@pytest.mark.parametrize("corruption", CORRUPTIONS)
def test_a1008_corrupted_book_not_released(corruption: str) -> None:
    part, change, reason = CORRUPTIONS[corruption]
    body = sample.rewritten(build(sample.full()), part, change)
    verdict = verify(body, sample.full(), recount=_recount())
    assert (verdict.ok, verdict.reason) == (False, reason)


def test_formula_in_a_sheet_of_another_name_not_released() -> None:
    """Лист, которого в «Виде файла» нет: чисел от него не ждут, формула в нём — отказ."""
    body = sample.rewritten(
        build(sample.full()),
        "xl/workbook.xml",
        lambda part: part.replace("Страницы".encode(), "Прочее".encode(), 1),
    )
    verdict = verify(sample.rewritten(body, PAGES, _value_to_formula("A2")), sample.full())
    assert (verdict.ok, verdict.reason) == (False, FORMULA + _at("Прочее", "A2"))


def _value_to_formula(ref: str) -> Callable[[bytes], bytes]:
    """Текстовая ячейка `ref` — формулой."""

    def change(part: bytes) -> bytes:
        found, count = re.subn(
            rf'<c r="{ref}"[^>]*>.*?</c>'.encode(), f'<c r="{ref}"><f>1+1</f></c>'.encode(), part
        )
        assert count == 1
        return found

    return change


def _pages_off(recount: Recount) -> Recount:
    pages = dict(recount.pages)
    pages["1.2"] = replace(pages["1.2"], error=pages["1.2"].error - 1)
    return replace(recount, pages=pages)


def _counts_off(recount: Recount) -> Recount:
    counts = replace(recount.summary.counts, ok=recount.summary.counts.ok + 1)
    return replace(recount, summary=replace(recount.summary, counts=counts))


def _less(score: Score) -> Score:
    return replace(score, value=None if score.value is None else score.value - 1)


def _score_off(recount: Recount) -> Recount:
    return replace(recount, summary=replace(recount.summary, score=_less(recount.summary.score)))


def _block_off(recount: Recount) -> Recount:
    blocks = list(recount.summary.blocks)
    blocks[0] = replace(blocks[0], score=_less(blocks[0].score))
    return replace(recount, summary=replace(recount.summary, blocks=tuple(blocks)))


DRIFTS = {
    "счёт страниц итога не равен числу его выводов": (_pages_off, BASE + _at("Проверки", "K3")),
    "счёт итогов по статусам не тот": (_counts_off, BASE + _at("Сводка", "B17")),
    "оценка сайта по строкам другая": (_score_off, BASE + _at("Сводка", "B13")),
    "оценка блока по строкам другая": (_block_off, BASE + _at("Сводка", "B23")),
}


@pytest.mark.parametrize("drift", DRIFTS)
def test_a1024_file_against_recount_not_released(drift: str) -> None:
    shift, reason = DRIFTS[drift]
    verdict = verify(build(sample.full()), sample.full(), recount=shift(_recount()))
    assert (verdict.ok, verdict.reason) == (False, reason)


def test_a1024_data_and_base_both_off_named_by_the_base() -> None:
    """A1024: счёт «Ошибок» строки `1.2` в данных на один больше её выводов в потоке — книга
    расходится и с данными (на «Страницах» недостача строки), и с пересчётом по строкам (ячейка
    счёта на «Проверках»). С пересчётом названа база и ячейка «Проверок», без него — данные и
    строка за последней на «Страницах»."""
    full = sample.full()
    checks = tuple(
        replace(c, pages=replace(c.pages, error=c.pages.error + 1))
        if c.code == "1.2" and c.pages is not None
        else c
        for c in full.checks
    )
    data = replace(full, checks=checks)
    body = build(data)
    pages = [c.pages for c in sample.CHECKS if c.pages is not None]
    last = 1 + sum(p.error + p.attention + p.no_data for p in pages)
    found = (verify(body, data, recount=_recount()).reason, verify(body, data).reason)
    assert found == (BASE + _at("Проверки", "K3"), DATA + _at("Страницы", f"A{last + 1}"))
