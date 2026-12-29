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

_REASONS: Final[dict[str, str | None]] = {
    "complete": None,
    "absent": "Карта сайта не найдена",
    "files": "Достигнут предел числа файлов карты",
    "urls": "Достигнут предел числа адресов карты",
    "time": "Вышло время чтения карты",
    "size": "Карта слишком большая",
    "broken": "Карта повреждена",
    "closed": "Сайт закрыл доступ к файлу карты",
    "unavailable": "Не удалось получить файл карты",
}
_UNKNOWN: Final = "Сведения о полноте карты не сохранены"


@dataclass(frozen=True, slots=True)
class MissingPage:
    path: str
    status: int


@dataclass(frozen=True, slots=True)
class SitemapSummary:
    count: int
    reason: str | None
    missing: tuple[MissingPage, ...]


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
    if not isinstance(result, dict):
        return None
    raw: object = result.get("paths")
    if not isinstance(raw, list):
        return None
    paths: dict[str, None] = dict.fromkeys(
        p for p in raw if isinstance(p, str) and p.startswith("/")
    )
    code: object = result.get("reading")
    reason: str | None = _REASONS.get(code, _UNKNOWN) if isinstance(code, str) else _UNKNOWN
    statuses: dict[str, int] = {}
    if paths:
        query = select(AuditPage.path, AuditPage.status).where(
            AuditPage.audit_id == number, AuditPage.status.in_((404, 410))
        )
        statuses = {p: status for p, status in await session.execute(query) if status is not None}
    missing = tuple(MissingPage(p, statuses[p]) for p in paths if p in statuses)
    return SitemapSummary(len(paths), reason, missing)
