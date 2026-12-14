"""Параметры аудита из окружения: варианты и умолчание лимита страниц, пределы приоритетных
страниц и конкурентов, предел и умолчание одновременных аудитов.

Значений в коде нет — их задаёт окружение. Ключ хранится строкой как есть, разбор — своей функцией
на ключ; негодная запись роняет сборку конфига отказом «ключ: причина» без введённого значения
(текст — `refusal.invalid_settings`). Связи — умолчание лимита из вариантов, умолчание одновременных
не больше предела — судятся при сборке и только при обоих заданных ключах. Незаданный ключ сборку не
роняет: отказ — при чтении (`need`) с именем ключа.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Literal, overload

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import SettingsConfigDict

from ai_geo_audit.config._base import Settings
from ai_geo_audit.config.domains import CrawlSettings
from ai_geo_audit.config.render_limits import RenderSettings

#: Целое больше нуля — только ASCII-цифры: `int()` взял бы и знак, и подчёркивание, и цифры других
#: письменностей.
_DIGITS = re.compile(r"[0-9]+")
NOT_NUMBER = "не целое больше нуля"
NOT_VARIANTS = "не список целых больше нуля через запятую"
REPEATED = "варианты повторяются"
#: Причины связей — с именами обоих ключей, без чисел.
OUTSIDE_VARIANTS = "не из вариантов `AUDIT_PAGE_LIMITS`"
ABOVE_MAX = "больше предела `AUDIT_PARALLEL_MAX`"


class NotSetError(LookupError):
    """Ключ не задан: отказ в точке чтения — с именем ключа, без значений."""


def _positive(raw: str, reason: str) -> int:
    text = raw.strip()
    if not _DIGITS.fullmatch(text) or int(text) < 1:
        raise ValueError(reason)
    return int(text)


def number(raw: str) -> int:
    """Целое больше нуля из записи ключа; иначе `ValueError` с причиной без значения."""
    return _positive(raw, NOT_NUMBER)


def variants(raw: str) -> tuple[int, ...]:
    """Разные целые больше нуля через запятую — кортежем в порядке записи; иначе `ValueError`."""
    values = tuple(_positive(part, NOT_VARIANTS) for part in raw.split(","))
    if len(set(values)) != len(values):
        raise ValueError(REPEATED)
    return values


def _checked(raw: str | None, read: Callable[[str], object]) -> str | None:
    """Запись ключа годна для разбора `read`; не задан — как есть: умолчание полей проверяется
    (`validate_default` у настроек включён), а незаданный — не ошибка сборки."""
    if raw is not None:
        read(raw)
    return raw


def _default_checked(default: str | None, options: str | None) -> str | None:
    """Умолчание лимита — целое из вариантов; варианты не заданы или негодны — связь не судится."""
    if default is not None and options is not None and number(default) not in variants(options):
        raise ValueError(OUTSIDE_VARIANTS)
    return _checked(default, number)


def _parallel_checked(default: str | None, ceiling: str | None) -> str | None:
    """Умолчание одновременных — не больше предела; предел не задан или негоден — не судится."""
    if default is not None and ceiling is not None and number(default) > number(ceiling):
        raise ValueError(ABOVE_MAX)
    return _checked(default, number)


class AuditSettings(Settings):
    """Параметры аудита. Пустая строка — «не задан» (`env_ignore_empty`), как пустой ключ образца
    окружения. Предел одновременных объявлен до умолчания, варианты — до умолчания лимита: связь
    умолчания судится по уже проверенной паре (поле с ошибкой в `info.data` не попадает)."""

    model_config = SettingsConfigDict(env_ignore_empty=True)

    page_limits: str | None = Field(None, validation_alias="AUDIT_PAGE_LIMITS")
    page_limit_default: str | None = Field(None, validation_alias="AUDIT_PAGE_LIMIT_DEFAULT")
    priority_pages_max: str | None = Field(None, validation_alias="AUDIT_PRIORITY_PAGES_MAX")
    competitors_max: str | None = Field(None, validation_alias="AUDIT_COMPETITORS_MAX")
    parallel_max: str | None = Field(None, validation_alias="AUDIT_PARALLEL_MAX")
    parallel_default: str | None = Field(None, validation_alias="AUDIT_PARALLEL_DEFAULT")

    @field_validator("page_limits")
    @classmethod
    def _variants_valid(cls, value: str | None) -> str | None:
        return _checked(value, variants)

    @field_validator("priority_pages_max", "competitors_max", "parallel_max")
    @classmethod
    def _number_valid(cls, value: str | None) -> str | None:
        return _checked(value, number)

    @field_validator("page_limit_default")
    @classmethod
    def _default_in_variants(cls, value: str | None, info: ValidationInfo) -> str | None:
        return _default_checked(value, info.data.get("page_limits"))

    @field_validator("parallel_default")
    @classmethod
    def _default_within_max(cls, value: str | None, info: ValidationInfo) -> str | None:
        return _parallel_checked(value, info.data.get("parallel_max"))


#: Разбор по полю — одна функция на ключ.
_READ: dict[str, Callable[[str], int | tuple[int, ...]]] = {
    "page_limits": variants,
    "page_limit_default": number,
    "priority_pages_max": number,
    "competitors_max": number,
    "parallel_max": number,
    "parallel_default": number,
}
#: Пределы протокола службы браузера (`RenderSettings`) — целые как есть.
RenderField = Literal["first_frame_max_bytes", "frame_max_bytes", "messages_max"]
NumberField = Literal[
    "page_limit_default",
    "priority_pages_max",
    "competitors_max",
    "parallel_max",
    "parallel_default",
]


@overload
def need(settings: AuditSettings, field: Literal["page_limits"]) -> tuple[int, ...]: ...
@overload
def need(settings: AuditSettings, field: NumberField) -> int: ...
@overload
def need(settings: CrawlSettings, field: Literal["economy_pause_seconds"]) -> float: ...
@overload
def need(settings: RenderSettings, field: RenderField) -> int: ...
def need(settings: Settings, field: str) -> object:
    """Значение ключа в момент вызова, разобранное; не задан — `NotSetError` «не задан `<ключ>`».
    Читатель зовёт `need` там, где значение нужно: модульных копий значений нет."""
    value = getattr(settings, field)
    if value is None:
        raise NotSetError(f"не задан `{type(settings).model_fields[field].validation_alias}`")
    if isinstance(settings, AuditSettings):
        return _READ[field](value)
    return value


#: Поля пределов протокола службы браузера по порядку `render.protocol.Limits`.
RENDER_FIELDS: tuple[RenderField, RenderField, RenderField] = (
    "first_frame_max_bytes",
    "frame_max_bytes",
    "messages_max",
)


def protocol_limits(settings: RenderSettings) -> tuple[int, int, int]:
    """Пределы протокола службы браузера — первый кадр, кадр, сообщений на отрисовку — атрибутами
    настроек; незаданный — отказ `need` «не задан `<ключ>`» с именем ключа."""
    values = (settings.first_frame_max_bytes, settings.frame_max_bytes, settings.messages_max)
    first, frame, messages = (
        need(settings, field) if value is None else value
        for field, value in zip(RENDER_FIELDS, values, strict=True)
    )
    return first, frame, messages
