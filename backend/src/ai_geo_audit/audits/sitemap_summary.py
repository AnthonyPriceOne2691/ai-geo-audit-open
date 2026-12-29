"""Итог чтения карты для карточки и книги одного аудита.

Пути уже прошли нормализацию при чтении. Считаем их до ограничения обхода страниц.
Внешние сообщения, адреса файлов и текст ошибок в объяснения не попадают.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import ScalarSelect

from ai_geo_audit.audits.models import AuditPage, AuditStep, StepKind, StepStatus
from ai_geo_audit.crawl.sitemap_parse import TOO_MANY
from ai_geo_audit.crawl.sitemap_record import Outcome, SitemapRecord, Source

_REASONS: Final = {
    "complete": None,
    "absent": "Карта сайта не найдена",
    "files": "Достигнут предел числа файлов карты",
    "urls": "Достигнут предел числа адресов карты",
    "time": "Вышло время чтения карты",
    "size": "Карта превышает допустимый размер",
    "broken": "Файл карты повреждён или имеет неверный формат",
    "closed": "Сайт закрыл доступ к файлу карты",
    "unavailable": "Не удалось получить файл карты",
}
_UNKNOWN: Final = "Сведения о полноте карты не сохранены"
_BROKEN_SIGNS: Final = ("XML не разобран", "сжатый файл", "после сжатых")


@dataclass(frozen=True, slots=True)
class MissingPage:
    path: str
    status: int


@dataclass(frozen=True, slots=True)
class SitemapSummary:
    count: int
    reason: str | None
    missing: tuple[MissingPage, ...]


def reading_status(record: SitemapRecord) -> str:
    """Итог после последнего файла учитывает также остановку перед следующим запросом."""
    if record.complete:
        return "complete"
    if record.end:
        limits = {"файлов": "files", "адресов": "urls", "дольше": "time"}
        for word, code in limits.items():
            if record.end.startswith(f"не дочитан: {word} "):
                return code
        return "size"
    for file in record.files:
        if file.truncated:
            # У оборванного gzip тоже выставлен флаг неполного тела.
            return "broken" if "сжатый файл (gzip) оборван" in file.signs else "size"
        if any(sign.startswith(TOO_MANY) for sign in file.signs):
            return "urls"
        if any(sign.startswith(_BROKEN_SIGNS) for sign in file.signs):
            return "broken"
        if file.outcome is Outcome.NOT_READ:
            return "unavailable"
        if file.source is Source.GUESS and record.found:
            continue
        if file.outcome is Outcome.CLOSED:
            return "closed"
        if file.outcome is Outcome.NOT_MAP:
            return "broken"
    return "absent"


def saved_sitemap(number: int) -> ScalarSelect[dict[str, object] | None]:
    """Подзапрос не размножает строки при подсчёте шагов карточки."""
    return (
        select(AuditStep.result)
        .where(
            AuditStep.audit_id == number,
            AuditStep.kind == StepKind.PAGE,
            AuditStep.target == "sitemaps",
            AuditStep.status == StepStatus.DONE,
        )
        .correlate(None)
        .scalar_subquery()
    )


async def sitemap_summary(
    session: AsyncSession, number: int, result: object
) -> SitemapSummary | None:
    """Сохраняем порядок карты. Ответы по ссылкам вне карты в сводку не входят."""
    if not isinstance(result, dict) or not isinstance(result.get("paths"), list):
        return None
    paths = dict.fromkeys(p for p in result["paths"] if isinstance(p, str) and p.startswith("/"))
    code = result.get("reading")
    reason = _REASONS.get(code, _UNKNOWN) if isinstance(code, str) else _UNKNOWN
    statuses: dict[str, int] = {}
    if paths:
        query = select(AuditPage.path, AuditPage.status).where(
            AuditPage.audit_id == number, AuditPage.status.in_((404, 410))
        )
        statuses = {p: status for p, status in await session.execute(query) if status is not None}
    missing = tuple(MissingPage(p, statuses[p]) for p in paths if p in statuses)
    return SitemapSummary(len(paths), reason, missing)
