"""Запись обхода аудита `audit_crawls` (Ч4.5): строка на аудит — что обход прочитал до первой
страницы, снимок очереди, отметка прогресса, страница в работе и чем обход кончился. По ней новая
задача продолжает обход после остановки или обрыва.

Записи чтения robots.txt и карт и снимок очереди — байтами (`crawl.stored`), своими колонками:
пачка меняет снимок и счёт, а крупные неизменные значения Postgres при этом не переписывает.
Лимит аудита и отметка «без robots.txt» — в строке аудита, здесь их нет. Падения — по путям: пока
новая задача проходит потерянные страницы, отметка «в работе» стоит на них, а счёт упавшей страницы
остаётся (К10); пачка убирает записанные. Модель — своим модулем, как журнал смен статуса; в
`audits`, а не в `crawl`: ключ — на аудит, а `crawl` слоем ниже.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import CheckConstraint, ForeignKey, Interval, false, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ai_geo_audit.audits.models import Audit
from ai_geo_audit.crawl.ending import EndKind
from ai_geo_audit.storage.models import Base, enum_column


class AuditCrawl(Base):
    """Обход аудита; ключ — аудит: строка у него одна."""

    __tablename__ = "audit_crawls"
    __table_args__ = (
        CheckConstraint("(snapshot IS NULL) = (snapshot_version IS NULL)", name="snapshot"),
        CheckConstraint(
            "issued >= 0 AND written >= 0 AND copy_bytes >= 0 AND slowdown >= 0"
            " AND spent >= '00:00:00'::interval",
            name="counts",
        ),
        CheckConstraint(
            "octet_length(in_work) >= 1 AND octet_length(in_work) <= 2048", name="in_work"
        ),
        CheckConstraint(
            "char_length(end_words) >= 1 AND (end_kind IS NULL) = (end_words IS NULL)"
            " AND (end_detail IS NULL OR end_words IS NOT NULL)",
            name="end",
        ),
    )

    audit_id: Mapped[int] = mapped_column(
        ForeignKey(Audit.id, ondelete="RESTRICT"), primary_key=True
    )
    #: Запись чтения robots.txt и время чтения: старше суток — перечитывается (К16).
    robots: Mapped[bytes]
    robots_at: Mapped[datetime]
    #: Запись чтения карт; robots.txt «не прочитан» — карты не читались, NULL.
    sitemap: Mapped[bytes | None]
    #: Снимок очереди последней пачки и его версия (`stored.SNAPSHOT_VERSION`).
    snapshot: Mapped[bytes | None]
    snapshot_version: Mapped[int | None]
    #: Отметка прогресса: выдано путей, записано строк страниц, байт сохранённых копий (К6, К20).
    issued: Mapped[int] = mapped_column(server_default=text("0"))
    written: Mapped[int] = mapped_column(server_default=text("0"))
    copy_bytes: Mapped[int] = mapped_column(server_default=text("0"))
    #: Ступень замедления (К15).
    slowdown: Mapped[int] = mapped_column(server_default=text("0"))
    #: Путь страницы в работе и число падений по путям, чьих строк ещё нет (К10).
    in_work: Mapped[str | None]
    falls: Mapped[dict[str, int]] = mapped_column(JSONB, server_default=text("'{}'"))
    #: Время обхода «в работе» — для срока режима (Р15).
    spent: Mapped[timedelta] = mapped_column(Interval, server_default=text("'00:00:00'"))
    #: Ссылки записанной страницы не получены после битого снимка (К11).
    links_lost: Mapped[bool] = mapped_column(server_default=false())
    #: Конец обхода (`crawl.ending`): вид — для кода, слова и деталь — для людей; не кончен — NULL.
    end_kind: Mapped[EndKind | None] = mapped_column(enum_column(EndKind, name="end_kind"))
    end_words: Mapped[str | None]
    end_detail: Mapped[str | None]
