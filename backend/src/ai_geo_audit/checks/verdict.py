"""Статус проверки и основание: слова, вывод правила, вывод страницы и итог (Ч5.1).

Вид основания — тип записи: решающие — у «ОК», «Внимания» и «Ошибки»,
причины — только у «Нет данных». Слова — одной таблицей `WORDS`.
Значение и порог — конечные `Decimal`: двоичная дробь у границы сдвигает сторону.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final, NamedTuple

from ai_geo_audit.reference.models import Unit

VALUE: Final = "значение — конечное число"
FINDING: Final = (
    "вывод правила — статус и основание одного рода: у «Нет данных» — причина, у прочих —"
    " решающее основание"
)
MARK_KIND: Final = "вывод правила с отметкой — вид «отметка специалиста»"
UNIT_KIND: Final = "единица вывода правила — член перечня единиц или её нет"
#: Деталь — до 1000 знаков; длиннее — обрезка с «…» (A743).
DETAIL_LIMIT: Final = 1000
_SURROGATE: Final = re.compile("[\ud800-\udfff]")


class CheckRefusedError(ValueError):
    """Отказ движка словами: что не так и что делать."""


class Status(StrEnum):
    OK = "ok"
    ATTENTION = "attention"
    ERROR = "error"
    NO_DATA = "no_data"


class Basis(StrEnum):
    MEASURE = "measure"
    FINDING = "finding"
    MARK = "mark"
    SHARE = "share"
    KEY_PAGE = "key_page"
    NO_SOURCE = "no_source"
    MODEL = "model"
    MODEL_PART = "model_part"
    PLATFORMS = "platforms"
    NO_MARK = "no_mark"
    NOT_COLLECTED = "not_collected"
    EMPTY = "empty"
    SETUP = "setup"
    FAILED = "failed"


#: Решающие виды основания; прочие — причины «Нет данных».
DECISIVE: Final = frozenset({Basis.MEASURE, Basis.FINDING, Basis.MARK, Basis.SHARE, Basis.KEY_PAGE})

#: Слова на выходе — одной таблицей: XLS Ч5.6, HTTP Ч5.7 и экран Ч5.8 берут их отсюда.
WORDS: Final[dict[str, str]] = {
    Status.OK: "ОК",
    Status.ATTENTION: "Внимание",
    Status.ERROR: "Ошибка",
    Status.NO_DATA: "Нет данных",
    Basis.MEASURE: "замер",
    Basis.FINDING: "найдено",
    Basis.MARK: "отметка специалиста",
    Basis.SHARE: "доля страниц",
    Basis.KEY_PAGE: "ключевая страница",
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


class Tally(NamedTuple):
    """Счёт страниц по статусам: «ОК», «Внимание», «Ошибка», «Нет данных»."""

    ok: int
    attention: int
    error: int
    no_data: int

    @property
    def judged(self) -> int:
        """Страницы с «ОК», «Внимание» или «Ошибкой» — знаменатель доли."""
        return self.ok + self.attention + self.error


@dataclass(frozen=True, slots=True)
class Finding:
    """Вывод правила или итога: статус, основание, значение, порог, деталь и единица вывода
    (у вывода страницы — своя; нет — единица строки, `Verdict.unit`)."""

    status: Status
    basis: Basis
    value: Decimal | None = None
    threshold: Decimal | None = None
    detail: str | None = None
    unit: Unit | None = None


@dataclass(frozen=True, slots=True)
class PageVerdict:
    """Вывод страницы: страница (выход `page_path` Ч3.1а) и вывод правила по ней."""

    page: str
    finding: Finding


@dataclass(frozen=True, slots=True)
class Verdict:
    """Итог проверки: код, вывод, единица порога, счёт страниц (не у «сайта») и выводы страниц."""

    code: str
    finding: Finding
    unit: Unit | None = None
    tally: Tally | None = None
    pages: tuple[PageVerdict, ...] = ()


def finite(value: object) -> Decimal:
    """Конечное число — `Decimal` или целое, не `bool` (L131); иначе — отказ словами."""
    if type(value) is int:
        return Decimal(value)
    if isinstance(value, Decimal) and value.is_finite():
        return value
    raise CheckRefusedError(VALUE)


def fitting(finding: object, *, mark: bool = False) -> Finding:
    """Вывод правила годен: статус и основание одного рода, у правила с отметкой — вид `mark`,
    единица — член `Unit` или её нет, числа — конечные; иначе — отказ. Единица идёт дальше:
    у вывода страницы она своя."""
    if not isinstance(finding, Finding) or not _same_kind(finding):
        raise CheckRefusedError(FINDING)
    if mark and finding.basis is not Basis.MARK:
        raise CheckRefusedError(MARK_KIND)
    unit: object = finding.unit
    if unit is not None and not isinstance(unit, Unit):
        raise CheckRefusedError(UNIT_KIND)
    pair = (finding.value, finding.threshold)
    value, threshold = (None if number is None else finite(number) for number in pair)
    detail = clean(finding.detail)
    return Finding(finding.status, finding.basis, value, threshold, detail, finding.unit)


def _same_kind(finding: Finding) -> bool:
    """Статус и вид основания — члены своих перечислений и одного рода: правило вне тестов
    типов не держит, строка вместо члена — негодный вывод."""
    status: object = finding.status
    basis: object = finding.basis
    if not isinstance(status, Status) or not isinstance(basis, Basis):
        return False
    return (status is Status.NO_DATA) != (basis in DECISIVE)


def clean(detail: str | None) -> str | None:
    """Деталь без NUL, одиночный суррогат — U+FFFD, до 1000 знаков с «…»; пустая — нет (A743)."""
    if detail is None:
        return None
    text = _SURROGATE.sub("\ufffd", detail.replace("\x00", ""))
    if not text.strip():
        return None
    if len(text) > DETAIL_LIMIT:
        return text[: DETAIL_LIMIT - 1] + "…"
    return text


# проба: файл в диффе, не сливать
