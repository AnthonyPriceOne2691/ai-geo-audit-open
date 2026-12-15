"""Справочник по HTTP (Ч2.3): чтение активной редакции и карточки проверки — каждому вошедшему;
предпросмотр и запись правки — праву «Основные настройки».

Числа порогов и долей — десятичной строкой в теле и в ответе: число JSON, степень, знак и не-число —
422 `value_format` до слоя данных. Отказы слоя данных переводятся по классу, не по тексту:
«устарело» — 409 `conflict`, «занято» — 503 `busy`, «не загружен» — 400 `rejected` словами
маршрута без команды, прочие — 400 `rejected` со списком причин; предел правок — 429; сбой на
фиксации — 503 `unavailable`; сбой записи уходит наверх — 500 `internal` слоя входа. Журнал и
предел — крючок записи (`api.changes`). Тела маршрутов — вызов помощника без декоратора, его видят
порчи.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any, Final

from fastapi import APIRouter, Security
from pydantic import BaseModel, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from ai_geo_audit.access.rights import Right
from ai_geo_audit.api import changes
from ai_geo_audit.api.access import Visitor, needs, working_user
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.reference import edit, store, view
from ai_geo_audit.reference.file import FileRefusedError
from ai_geo_audit.reference.models import UNIT_WORDS, WORDS, Coverage, Importance, Scope

router = APIRouter(prefix="/api/reference")
Working = Annotated[Visitor, Security(working_user)]
Settings = Annotated[Visitor, Security(needs(Right.settings))]
#: Время в ответах — ISO 8601, UTC, секунды, `Z`.
MOMENT: Final = "%Y-%m-%dT%H:%M:%SZ"
#: Причина «не загружен» — словами маршрута, без команды и пути загрузки.
NOT_LOADED: Final = "Справочник не загружен — его загружает инженер"
#: Длина строки тела — как у маршрутов входа.
TEXT_LIMIT: Final = 1024
#: Десятичная строка: цифры, затем, может быть, точка и цифры; без знака, пробелов и степени.
DECIMAL: Final = re.compile(r"[0-9]+(\.[0-9]+)?")
Text = Annotated[str, Field(max_length=TEXT_LIMIT)]


class Change(RequestModel):
    """Правка: код, поле, значение — строки; у полей кроме важности — десятичная строка."""

    code: Text
    field: Text
    value: Any

    @field_validator("value")
    @classmethod
    def _value_form(cls, value: Any, info: ValidationInfo) -> str:
        return value_form(value, info.data.get("field"))


def value_form(value: object, field: object) -> str:
    """Значение правки: строка; у полей кроме важности — десятичная строка, иначе `value_format`."""
    if not isinstance(value, str) or len(value) > TEXT_LIMIT:
        if field == "importance":
            raise PydanticCustomError("string_type", "значение — строка до 1024 знаков")
        raise PydanticCustomError("value_format", "значение — десятичная строка")
    if field != "importance" and not DECIMAL.fullmatch(value):
        raise PydanticCustomError("value_format", "значение — десятичная строка")
    return value


class EditBody(RequestModel):
    """Тело правки: номер увиденной редакции и от 1 до 1000 правок."""

    expected: Annotated[int, Field(strict=True, ge=1)]
    changes: Annotated[list[Change], Field(min_length=1, max_length=1000)]


class Report(BaseModel):
    lines: list[str]
    number: int


class ParamOut(BaseModel):
    name: str
    value: str
    unit: str
    min: str
    max: str


class CheckOut(BaseModel):
    code: str
    position: int
    block: str
    name: str
    method: str
    coverage: str
    importance: str
    scope: str
    share_percent: str | None
    params: list[ParamOut]


class CardOut(CheckOut):
    norm: str
    error: str
    recommendation: str


class RevisionOut(BaseModel):
    number: int
    source: str
    created_at: str
    source_date: str | None


class ReferenceOut(BaseModel):
    revision: RevisionOut | None
    checks: list[CheckOut]  # unbounded-ok: строк в редакции не больше предела файла справочника
    words: dict[str, dict[str, str]]


@router.get("")
async def read_reference(_visitor: Working) -> ReferenceOut:
    """Активная редакция строками без текстов и слова кодов; не загружен — пусто."""
    return await reference_of()


@router.get("/checks/{code}")
async def read_check(code: str, _visitor: Working) -> CardOut:
    """Строка активной редакции с текстами; нет кода — 404."""
    return await card_of(code)


@router.post("/preview")
async def preview(body: EditBody, visitor: Settings) -> Report:
    """«Было — станет» и номер, которым станет редакция; ничего не пишет."""
    return await edited(body, visitor, apply=False)


@router.post("/changes")
async def write_changes(body: EditBody, visitor: Settings) -> Report:
    """Правка новой редакцией: отчёт и номер, которым она стала."""
    return await edited(body, visitor, apply=True)


def moment(value: datetime | None) -> str | None:
    """Время ответа: UTC, секунды, `Z`; нет времени — None."""
    return None if value is None else value.astimezone(UTC).strftime(MOMENT)


def number_text(value: Decimal) -> str:
    """Десятичная строка числа без хвостовых нулей и степени."""
    return format(value.normalize(), "f")


def check_out(row: view.Row) -> dict[str, Any]:
    """Поля строки договора."""
    share = None if row.share_percent is None else number_text(row.share_percent)
    params = [
        ParamOut(
            name=p.name,
            value=number_text(p.value),
            unit=p.unit,
            min=number_text(p.low),
            max=number_text(p.high),
        )
        for p in row.params
    ]
    return row._asdict() | {"share_percent": share, "params": params}


def words() -> dict[str, dict[str, str]]:
    """Слова кодов — из той же таблицы, что у XLS."""
    return {
        "importance": {code.value: WORDS[code] for code in Importance},
        "coverage": {code.value: WORDS[code] for code in Coverage},
        "scope": {code.value: WORDS[code] for code in Scope},
        "unit": {str(code): word for code, word in UNIT_WORDS.items()},
    }


async def reference_of() -> ReferenceOut:
    """Чтение активной редакции своей сессией."""
    async with changes.fresh_session() as session:
        found = await view.active_view(session)
    revision = None
    if found.revision is not None:
        head = found.revision
        revision = RevisionOut(
            number=head.number,
            source=head.source,
            created_at=moment(head.created_at) or "",
            source_date=None if head.source_date is None else head.source_date.isoformat(),
        )
    checks = [CheckOut(**check_out(row)) for row in found.rows]
    return ReferenceOut(revision=revision, checks=checks, words=words())


async def card_of(code: str) -> CardOut:
    """Карточка проверки своей сессией; нет кода — `not-found`."""
    async with changes.fresh_session() as session:
        found = await view.check_card(session, code)
    if found is None:
        raise Refusal("not-found")
    return CardOut(
        **check_out(found.row),
        norm=found.norm,
        error=found.error,
        recommendation=found.recommendation,
    )


def parsed(field: str, value: str) -> object:
    """Значение для слоя данных: у важности — код строкой, у прочих — точное число."""
    return value if field == "importance" else Decimal(value)


def reasons_of(texts: list[str]) -> list[dict[str, object]]:
    """Причины `rejected`: поле слой данных не называет — `null`."""
    return [{"field": None, "text": text} for text in texts]


async def edited(body: EditBody, visitor: Visitor, *, apply: bool) -> Report:
    """Предпросмотр или запись правки свежей сессией; отказы — по классу."""
    found = [(c.code, c.field, parsed(c.field, c.value)) for c in body.changes]
    user_id = visitor.actor.user_id
    keys = [f"{c.code}:{c.field}" for c in body.changes]
    hook = changes.reference_hook(user_id, body.expected, keys) if apply else None
    try:
        async with changes.fresh_session() as session:
            done = await edit.change_thresholds(
                session, expected=body.expected, changes=found, apply=apply, after=hook
            )
    except store.StaleRevisionError as refused:
        raise Refusal("conflict") from refused
    except store.ReferenceBusyError as refused:
        raise Refusal("busy") from refused
    except store.NotLoadedRefusedError as refused:
        raise Refusal("rejected", reasons=reasons_of([NOT_LOADED])) from refused
    except FileRefusedError as refused:
        raise Refusal("rejected", reasons=reasons_of(refused.reasons)) from refused
    except changes.TooManyChangesError as limit:
        headers = {"Retry-After": str(limit.retry_after)}
        raise Refusal("too-many-changes", headers=headers) from limit
    except store.CommitFailedError as failure:
        raise Refusal("unavailable") from failure
    return Report(lines=done.lines, number=done.number)
