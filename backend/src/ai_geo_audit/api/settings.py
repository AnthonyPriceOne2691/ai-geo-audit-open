"""Основные настройки по HTTP (Ч1.12б): чтение всех трёх и правка каждой своим маршрутом — праву
«Основные настройки». Маршрут на настройку, а не общий с именем: «Пауза для Юзеров» меняется только
своим маршрутом и своей ролью, общего пути к ней нет.

Правка — со знаком `expected`: версией, что видел человек. Форму тела судит схема — 422; пределы,
коды стран и уровни важности — реестр: 400 `rejected` с причиной. Негодное в базе чтение называет
словами, версии у него нет, правка идёт с `null`. У числа рядом — сколько копий воркера задано
выкатом: больше их разом не пойдёт; у правила оценки — уровни важности: по ним экран собирает
форму. Ответ правки читается в той же транзакции, до фиксации. Тела маршрутов — вызов помощника без
декоратора, его видят порчи.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Security
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit import config
from ai_geo_audit.access import journal
from ai_geo_audit.access.models import JournalAction
from ai_geo_audit.access.rights import Right
from ai_geo_audit.api import changes
from ai_geo_audit.api.access import Visitor, needs
from ai_geo_audit.api.contract import Refusal, RequestModel
from ai_geo_audit.api.reference import Text, moment
from ai_geo_audit.config.importance import Importance
from ai_geo_audit.settings import changes as edits
from ai_geo_audit.settings import registry, values

router = APIRouter(prefix="/api/settings")
Settings = Annotated[Visitor, Security(needs(Right.settings))]
PARALLEL, LOCALES, RULE = "audits_parallel", "audit_locales", "score_rule"
#: Знак правки: версия из чтения, у негодного в базе — `null`; поле обязательно.
Expected = Annotated[int, Field(strict=True, ge=0)] | None
Pair = Annotated[list[Text], Field(min_length=2, max_length=2)]


class ParallelBody(RequestModel):
    """Правка числа аудитов разом: только целое JSON; пределы судит реестр."""

    expected: Expected
    value: Annotated[int, Field(strict=True)]


class LocalesBody(RequestModel):
    """Правка списка стран и языков: до 1000 пар строк; коды и предел пар судит реестр."""

    expected: Expected
    value: Annotated[list[Pair], Field(max_length=1000)]


class RuleIn(RequestModel):
    """Правило оценки в теле: веса — целые JSON по уровням важности, доля «Внимания» — строкой, как
    её хранит реестр: число JSON стало бы двоичной дробью."""

    weights: Annotated[dict[Text, Annotated[int, Field(strict=True)]], Field(max_length=16)]
    middle_share: Text


class RuleBody(RequestModel):
    """Правка правила оценки: уровни, веса и долю судит реестр."""

    expected: Expected
    value: RuleIn


class SettingOut(BaseModel):
    """Общее у настроек: слово, версия, беда значения в базе, кто и когда менял."""

    word: str
    version: int | None
    problem: str | None
    changed_at: str | None
    changed_by: str | None


class ParallelOut(SettingOut):
    """Число аудитов разом, пределы записи и число копий воркера, заданное выкатом."""

    value: int | None
    min: int
    max: int
    copies: int


class LocalesOut(SettingOut):
    """Пары «страна — язык» в порядке записи и предел их числа."""

    value: list[list[str]] | None
    max_pairs: int


class RuleValue(BaseModel):
    """Веса уровней важности и доля веса у «Внимания»."""

    weights: dict[str, int]
    middle_share: str


class RuleOut(SettingOut):
    """Правило оценки и уровни важности — по убыванию: они есть и у негодного в базе."""

    value: RuleValue | None
    levels: list[str]


class SettingsOut(BaseModel):
    audits_parallel: ParallelOut
    audit_locales: LocalesOut
    score_rule: RuleOut


class ParallelWritten(BaseModel):
    setting: ParallelOut
    written: bool


class LocalesWritten(BaseModel):
    setting: LocalesOut
    written: bool


class RuleWritten(BaseModel):
    setting: RuleOut
    written: bool


@router.get("")
async def read_settings(_visitor: Settings) -> SettingsOut:
    """Все три настройки: значение, версия, беда, кто и когда менял."""
    return await settings_of()


@router.post("/audits-parallel")
async def write_parallel(body: ParallelBody, visitor: Settings) -> ParallelWritten:
    """Правка числа аудитов разом: действует со следующего захвата."""
    found, written = await edited(PARALLEL, body.value, body.expected, visitor)
    return ParallelWritten(setting=ParallelOut(**found), written=written)


@router.post("/audit-locales")
async def write_locales(body: LocalesBody, visitor: Settings) -> LocalesWritten:
    """Правка списка стран и языков: действует со следующего создания аудита."""
    found, written = await edited(LOCALES, body.value, body.expected, visitor)
    return LocalesWritten(setting=LocalesOut(**found), written=written)


@router.post("/score-rule")
async def write_rule(body: RuleBody, visitor: Settings) -> RuleWritten:
    """Правка правила оценки: действует со следующего чтения сводки аудита."""
    found, written = await edited(RULE, body.value.model_dump(), body.expected, visitor)
    return RuleWritten(setting=RuleOut(**found), written=written)


async def settings_of() -> SettingsOut:
    """Чтение трёх настроек своей сессией."""
    async with changes.fresh_session() as session:
        return SettingsOut(
            audits_parallel=ParallelOut(**await shown(session, PARALLEL)),
            audit_locales=LocalesOut(**await shown(session, LOCALES)),
            score_rule=RuleOut(**await shown(session, RULE)),
        )


async def shown(session: AsyncSession, name: str) -> dict[str, Any]:
    """Поля настройки для ответа. Негодное значение — беда словами, а версии, автора и времени нет:
    пределы и копии остаются, по ним значение чинят."""
    spec = registry.setting(name)
    assert spec is not None
    found: dict[str, Any] = {"word": spec.word, **limits_of(name)}
    found |= dict.fromkeys(("value", "version", "problem", "changed_at", "changed_by"))
    try:
        current = await values.current(session, name)
    except values.SettingInvalid as bad:
        return found | {"problem": str(bad)}
    subject = journal.setting(name)
    last = await journal.last_changes(session, JournalAction.setting_changed, [subject])
    found |= {"value": current.value, "version": current.version}
    if subject in last:
        found |= {"changed_at": moment(last[subject].at), "changed_by": last[subject].author}
    return found


def limits_of(name: str) -> dict[str, object]:
    """Пределы записи; у правила оценки — уровни важности, у числа — ещё копии воркера: одна копия
    ведёт один аудит."""
    if name == LOCALES:
        return {"max_pairs": registry.LOCALES_MAX}
    if name == RULE:
        return {"levels": list(Importance)}
    return {
        "min": registry.PARALLEL_MIN,
        "max": config.need(config.audit, "parallel_max"),
        "copies": config.need(config.audit, "parallel_default"),
    }


async def edited(
    name: str, value: object, expected: int | None, visitor: Visitor
) -> tuple[dict[str, Any], bool]:
    """Правка одной транзакцией: поля настройки после неё и была ли запись; повтор того же значения
    журнала не пишет и в предел не идёт."""

    async def work(session: AsyncSession) -> tuple[dict[str, Any], bool]:
        done = await edits.change_setting(session, name, value, expected=expected)
        if done.written:
            action, subject = JournalAction.setting_changed, journal.setting(name)
            await changes.noted(session, visitor.actor.user_id, action, subject, done.details())
        return await shown(session, name), done.written

    try:
        return await changes.committed(work)
    except values.SettingRefused as refused:
        raise rejected(str(refused)) from refused
    except values.SettingChanged as refused:
        raise Refusal("conflict") from refused


def rejected(text: str) -> Refusal:
    """Отказ правил реестра: одна причина о поле `value`; введённого в тексте нет."""
    return Refusal("rejected", reasons=[{"field": "value", "text": text}])
