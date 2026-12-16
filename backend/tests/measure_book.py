"""A1012 (Ч5.6а, б) — замер: книга у предела размера и книга верхнего предела страниц аудита, все
выводы страниц не «ОК».

Время сборки и полной проверки собранного — стоп-листом и сверкой чисел и формул с данными и с
пересчётом, — пик памяти процесса (`ru_maxrss`; временных файлов у сборки нет — архив в памяти),
размер файла; строки потока страниц считаются — поток читают один раз: сверка его не читает. Файл
больше предела — отказ: печатаются его причина, время, пик и сколько строк потока прочитано.
Тяжёлое — слотом центра: `.venv/bin/python -B tests/measure_book.py <проверок> <страниц>`, где
проверок — уровня страниц, страниц — наибольший вариант `AUDIT_PAGE_LIMITS` сервера.
"""

from __future__ import annotations

import resource
import sys
import time
from collections.abc import Iterator
from dataclasses import replace

import reports_sample as sample

from ai_geo_audit.checks.verdict import Status
from ai_geo_audit.reports.data import CheckRow, Counts, PageRow, ReportData
from ai_geo_audit.reports.numbers import Recount, verify
from ai_geo_audit.reports.readback import inspect
from ai_geo_audit.reports.stoplist import parse
from ai_geo_audit.reports.xls import TooLargeError, build


def peak() -> int:
    """Пик памяти процесса, МиБ: `ru_maxrss` — байты на macOS, КиБ на Linux."""
    raw = resource.getrusage(resource.RUSAGE_SELF)[2]  # третье поле — `ru_maxrss`
    return raw // (2**20 if sys.platform == "darwin" else 2**10)


def checks(count: int, limit: int) -> tuple[CheckRow, ...]:
    """Проверки уровня страниц с кодами вида справочника; все страницы — не «ОК», по трети."""
    base = next(row for row in sample.CHECKS if row.pages is not None)
    third = limit // 3
    pages = Counts(ok=0, attention=third, error=limit - 2 * third, no_data=third)
    return tuple(
        replace(base, code=f"{n // 99 + 1}.{n % 99 + 1}", name=f"Проверка {n + 1}", pages=pages)
        for n in range(count)
    )


def rows(found: tuple[CheckRow, ...], read: list[int]) -> Iterator[PageRow]:
    """A1012: поток листа книги «Страницы» — проверка, статус, путь; `read[0]` — отдано строк."""
    for row in found:
        assert row.pages is not None
        counts = {
            Status.ERROR: row.pages.error,
            Status.ATTENTION: row.pages.attention,
            Status.NO_DATA: row.pages.no_data,
        }
        for status, count in counts.items():
            for number in range(count):
                read[0] += 1
                yield PageRow(
                    code=row.code,
                    name=row.name,
                    path=f"/katalog/razdel-{row.code}/stranica-{number:05d}?utm_source=zz&q={number}",
                    status=str(status),
                    basis_text="3,5 МБ; порог — 2 МБ",
                    value=None,
                    threshold=None,
                    detail="самый тяжёлый файл — фото на первом экране",
                )


def main(count: int, limit: int) -> None:
    """A1012: замер — время сборки и проверки, пик памяти, размер файла, вердикт или отказ."""
    found, read = checks(count, limit), [0]
    data = ReportData(sample.PASSPORT, sample.SUMMARY, found, rows(found, read), sample.WORDS)
    before, start = peak(), time.perf_counter()
    try:
        body = build(data)
    except TooLargeError as refused:
        assert read[0] < count * limit, read
        print(
            f"A1012: страниц {limit} × проверок {count} — отказ «{refused}»: прочитано строк "
            f"{read[0]} из {count * limit}; {time.perf_counter() - start:.2f} с; "
            f"пик процесса {peak()} МиБ (до сборки {before})"
        )
        return
    built = time.perf_counter()
    verdict = inspect(body, parse(sample.STOPLIST))
    inspected = time.perf_counter()
    pages = {row.code: row.pages for row in found if row.pages is not None}
    numbers = verify(body, data, recount=Recount(data.summary, pages))
    done = time.perf_counter()
    assert read[0] == count * limit, read
    print(
        f"A1012: страниц {limit} × проверок {count} — строк {read[0]}, поток прочитан один раз; "
        f"сборка {built - start:.2f} с, стоп-лист {inspected - built:.2f} с, "
        f"числа и формулы {done - inspected:.2f} с; "
        f"файл {len(body) / 2**20:.1f} МиБ; пик процесса {peak()} МиБ (до сборки {before}); "
        f"вердикт: {'годен' if verdict.ok else verdict.reason}, "
        f"{'годен' if numbers.ok else numbers.reason}"
    )


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
