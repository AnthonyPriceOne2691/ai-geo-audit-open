"""Образцы данных отчёта для тестов книги Ч5.6а — `D(full)` и `D(tricky)` (спека Ч5.6, примеры).

Слова статусов — таблица Ч5.1а, важности и области — таблица справочника, тексты основания —
`describe` Ч5.1а: книга получает их готовыми, образец берёт их из тех же мест, что поставщик (б).
Записи стоп-листа — придуманные, из спеки; тесты не печатают совпавший текст.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from xml.etree import ElementTree

from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.verdict import WORDS as CHECK_WORDS
from ai_geo_audit.checks.verdict import Basis, Finding, Status, Tally
from ai_geo_audit.reference.models import UNIT_WORDS, Importance, Scope, Unit
from ai_geo_audit.reference.models import WORDS as REFERENCE_WORDS
from ai_geo_audit.reports.data import (
    Block,
    CheckRow,
    Counts,
    PageRow,
    Passport,
    ReportData,
    Score,
    Summary,
    Words,
)

WORDS = Words(
    status={str(s): CHECK_WORDS[s] for s in Status},
    importance={str(i): REFERENCE_WORDS[i] for i in Importance},
    scope={str(s): REFERENCE_WORDS[s] for s in Scope},
)
#: Придуманные записи стоп-листа спеки: основа, слова с границей, домен.
STOPLIST = "zzканарейк\n\\bzzрф\\b\n\\bzzдром\n.zzq\n"
#: Предел текста ячейки таблицы — в единицах `utf-16`.
LIMIT = 32_767
#: Начала текста, которые правка в таблице сделала бы формулой; CR — и внутри (CRLF).
TRICKY = ("=1+1", "+7", "-x", "@a", "\tтаб", "\rстрока", "a\r\nb", "_x0041_")
#: Знак вне BMP: две единицы `utf-16`.
ASTRAL = chr(0x1F600)


def _tally(pages: Counts | None) -> Tally | None:
    return None if pages is None else Tally(pages.ok, pages.attention, pages.error, pages.no_data)


def _check(
    head: tuple[str, str, str, Importance, Scope],
    finding: Finding,
    *,
    unit: Unit | None = None,
    pages: Counts | None = None,
    recommendation: str | None = None,
) -> CheckRow:
    code, block, name, importance, scope = head
    return CheckRow(
        code=code,
        block=block,
        name=name,
        importance=str(importance),
        scope=str(scope),
        status=str(finding.status),
        basis_text=describe(finding, unit=unit, tally=_tally(pages)),
        value=finding.value,
        threshold=finding.threshold,
        unit=UNIT_WORDS[unit] if unit is not None else None,
        pages=pages,
        detail=finding.detail,
        recommendation=recommendation,
    )


SPEED, CONTENT, OUTER = "Скорость", "Контент", "Внешние данные"
CHECKS = (
    _check(
        ("1.1", SPEED, "Время ответа главной", Importance.CRITICAL, Scope.SITE),
        Finding(Status.OK, Basis.MEASURE, Decimal("0.8"), Decimal("2.5")),
        unit=Unit.SECONDS,
    ),
    _check(
        ("1.2", SPEED, "Вес страниц", Importance.IMPORTANT, Scope.PAGES),
        Finding(Status.ERROR, Basis.SHARE, threshold=Decimal("10")),
        unit=Unit.PERCENT,
        pages=Counts(ok=40, attention=5, error=12, no_data=3),
        recommendation="Сжать изображения",
    ),
    _check(
        ("1.3", SPEED, "Заголовки кэша", Importance.LOW, Scope.SAMPLE),
        Finding(Status.ATTENTION, Basis.FINDING, detail="нет заголовка у двух страниц"),
        pages=Counts(ok=3, attention=2, error=0, no_data=0),
        recommendation="Добавить заголовки",
    ),
    _check(
        ("2.1", CONTENT, "Заголовок первого уровня", Importance.IMPORTANT, Scope.PRIORITY),
        Finding(Status.OK, Basis.FINDING),
        pages=Counts(ok=5, attention=0, error=0, no_data=0),
    ),
    _check(
        ("3.1", OUTER, "Упоминания бренда", Importance.CRITICAL, Scope.SITE),
        Finding(Status.NO_DATA, Basis.EMPTY),
    ),
    _check(
        ("3.2", OUTER, "Ответы платформ", Importance.LOW, Scope.PAGES),
        Finding(Status.NO_DATA, Basis.NOT_COLLECTED),
    ),
)
SUMMARY = Summary(
    score=Score(value=58, checked=4, total=6),
    counts=Counts(ok=2, attention=1, error=1, no_data=2),
    blocks=(
        Block(SPEED, Score(value=47, checked=3, total=3)),
        Block(CONTENT, Score(value=100, checked=1, total=1)),
        Block(OUTER, Score(value=None, checked=0, total=2)),
    ),
)
PASSPORT = Passport(
    site="example.test",
    audit_id=42,
    check_set="Базовый",
    set_version=3,
    edition=7,
    mode="экономный",
    language="ru",
    country="KZ",
    built_at=datetime(2026, 12, 11, 10, 0, tzinfo=UTC),
    file_version=1,
)


def _paths(count: int, prefix: str, *, first: bool) -> list[str]:
    """Пути побайтно по порядку; у первой группы проверки один путь — в процентной форме.

    Так путь лежит в базе. У страницы в проверке один статус: путь кириллицей — только в первой
    группе.
    """
    numbered = [f"/{prefix}/{i:03d}?q=1" for i in range(1, count + 1)]
    paths = ["/%D0%BA%D0%B0", *numbered[1:]] if first else numbered
    return sorted(paths, key=lambda path: path.encode())


def page_rows(checks: tuple[CheckRow, ...] = CHECKS) -> Iterator[PageRow]:
    """Выводы страниц, кроме «ОК»: проверка — по порядку, внутри — статус, внутри — путь."""
    for check in checks:
        if check.pages is None:
            continue
        first = True
        for status, count in (
            (Status.ERROR, check.pages.error),
            (Status.ATTENTION, check.pages.attention),
            (Status.NO_DATA, check.pages.no_data),
        ):
            finding, unit = _page_finding(check.code, status)
            paths = _paths(count, str(status), first=first) if count else []
            first = first and not paths
            for path in paths:
                yield PageRow(
                    code=check.code,
                    name=check.name,
                    path=path,
                    status=str(status),
                    basis_text=describe(finding, unit=unit),
                    value=finding.value,
                    threshold=finding.threshold,
                    detail=finding.detail,
                )


def _page_finding(code: str, status: Status) -> tuple[Finding, Unit | None]:
    """Вывод страницы своей проверки: вес — замер в зоне своего статуса, кэш — найденное."""
    if status is Status.NO_DATA:
        return Finding(status, Basis.FAILED), None
    if code == "1.3":
        return Finding(status, Basis.FINDING, detail="нет заголовка Cache-Control"), None
    if status is Status.ATTENTION:
        return Finding(status, Basis.MEASURE, Decimal("2.6"), Decimal("2")), Unit.MEGABYTES
    heavy = Finding(status, Basis.MEASURE, Decimal("4.8"), Decimal("4"), "самый тяжёлый — фото")
    return heavy, Unit.MEGABYTES


def full() -> ReportData:
    """`D(full)`: все статусы и области, проверка страниц со счётом больше 50, блок без оценки."""
    return ReportData(PASSPORT, SUMMARY, CHECKS, page_rows(), WORDS)


def tricky() -> ReportData:
    """`D(tricky)`: `D(full)` с опасными началами, знаками вне XML и текстом у предела в имени,
    блоке, детали, пути и рекомендации; `_x0041_` таблица должна показать текстом.

    Вне XML — `\\x01`, одиночный суррогат, U+FFFE и U+FFFF; у предела — кириллица и знаки вне BMP;
    у первой проверки «Значение» и «Порог» — нечисло и бесконечность.
    """
    texts = iter(TRICKY * 2)
    checks = tuple(
        replace(
            check,
            name=next(texts),
            detail=f"-x{chr(1)}{chr(0xD800)}{chr(0xFFFE)}{chr(0xFFFF)}" if i == 0 else check.detail,
            recommendation=next(texts) if check.recommendation else None,
        )
        for i, check in enumerate(CHECKS)
    )
    checks = tuple(
        replace(check, block="+7") if check.block == SPEED else check for check in checks
    )
    first = replace(checks[0], value=Decimal("NaN"), threshold=Decimal("Infinity"))
    long = replace(checks[2], detail="ж" * (LIMIT + 5))
    astral = replace(checks[3], detail=ASTRAL * (LIMIT + 5))
    checks = (first, checks[1], long, astral, *checks[4:])
    summary = replace(SUMMARY, blocks=(replace(SUMMARY.blocks[0], name="+7"), *SUMMARY.blocks[1:]))
    pages = (replace(row, path="@a" + row.path) for row in page_rows(checks))
    return ReportData(PASSPORT, summary, checks, pages, WORDS)


MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_XSTRING = re.compile("_x([0-9A-Fa-f]{4})_")
Value = str | Decimal


def parts(body: bytes) -> dict[str, bytes]:
    """Части архива книги по именам."""
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        return {name: book.read(name) for name in book.namelist()}


def rewritten(body: bytes, name: str, change: Callable[[bytes], bytes]) -> bytes:
    """Книга, где часть `name` переписана `change` (нет такой — добавлена); прочие — как были."""
    source = parts(body)
    source[name] = change(source.get(name, b""))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        for part, data in source.items():
            book.writestr(part, data)
    return buffer.getvalue()


def sheets(body: bytes) -> dict[str, ElementTree.Element]:
    """Листы по именам, в порядке книги: своё чтение `workbook.xml` и связей, без писателя."""
    found = parts(body)
    rels = ElementTree.fromstring(found["xl/_rels/workbook.xml.rels"])
    target = {rel.get("Id"): "xl/" + str(rel.get("Target")) for rel in rels}
    workbook = ElementTree.fromstring(found["xl/workbook.xml"])
    return {
        str(sheet.get("name")): ElementTree.fromstring(found[target[sheet.get(_REL_ID)]])
        for sheet in workbook.iter(f"{MAIN}sheet")
    }


def shown(text: str) -> str:
    """Текст ячейки, как его показывает таблица: `_xHHHH_` — знак с этим кодом (ECMA-376,
    ST_Xstring), слева направо без перекрытий."""
    return _XSTRING.sub(lambda match: chr(int(match.group(1), 16)), text)


def value(cell: ElementTree.Element) -> Value:
    """Текст встроенной строки — как его покажет таблица, число — `Decimal` из `<v>`."""
    if cell.get("t") == "inlineStr":
        return shown("".join(cell.itertext()))
    return Decimal(str(cell.findtext(f"{MAIN}v")))


def rows(sheet: ElementTree.Element) -> list[tuple[int, list[Value | None]]]:
    """Строки листа с номером `r`: значения по колонкам, пропуск — `None`."""
    found = []
    for row in sheet.iter(f"{MAIN}row"):
        line: dict[int, Value] = {}
        for cell in row.iter(f"{MAIN}c"):
            letters = str(cell.get("r")).rstrip("0123456789")
            index = 0
            for letter in letters:
                index = index * 26 + ord(letter) - 64
            line[index] = value(cell)
        found.append((int(str(row.get("r"))), [line.get(i) for i in range(1, max(line) + 1)]))
    return found


def table(body: bytes) -> dict[str, list[list[Value | None]]]:
    """Значения листов без номеров строк."""
    return {name: [line for _, line in rows(sheet)] for name, sheet in sheets(body).items()}
