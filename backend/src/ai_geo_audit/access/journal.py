"""Журнал действий (Ч1.8а): запись — в той же сессии и транзакции, что действие, — сбой действия
после записи не оставляет ни действия, ни записи. Автор — учётка `user:<id>` или консоль одной
постоянной, умолчания нет; форму автора держит и проверка базы. Слова действий — для строк
тревог и вывода команды. Журнал только дописывается: правку и удаление держат триггеры ревизии.

Кто и когда менял настройку или ключ — `last_changes` (Ч1.12б): своей колонки автора у них нет.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Final, NamedTuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.models import AuditRecord, JournalAction, User

#: Автор действий команды на сервере — одна постоянная; та же строка — в проверке формы автора.
CONSOLE = "консоль"
#: Слова действий для людей: строки тревог и вывод команды.
WORDS = {
    JournalAction.account_created: "заведение учётки",
    JournalAction.password_reset: "сброс пароля",
    JournalAction.login: "вход",
    JournalAction.login_failed: "неудачный вход",
    JournalAction.password_changed: "смена пароля",
    JournalAction.password_change_failed: "неудачная смена пароля",
    JournalAction.logout: "выход",
    JournalAction.reference_changed: "правка справочника",
    JournalAction.set_created: "создание набора",
    JournalAction.set_saved: "сохранение черновика набора",
    JournalAction.set_discarded: "удаление черновика набора",
    JournalAction.set_published: "публикация набора",
    JournalAction.set_archived: "набор в архив",
    JournalAction.set_described: "описание набора",
    JournalAction.audit_paused: "пауза аудита",
    JournalAction.audit_resumed: "снятие паузы",
    JournalAction.audit_cancelled: "отмена аудита",
    JournalAction.audit_retried: "повтор после сбоя",
    JournalAction.queue_cancelled: "отмена очереди",
    JournalAction.user_pause_changed: "пауза для Юзеров",
    JournalAction.setting_changed: "правка настройки",
    JournalAction.key_set: "запись ключа",
    JournalAction.key_dropped: "снятие ключа",
    JournalAction.keys_rekeyed: "перешифровка ключей",
    JournalAction.password_confirm_failed: "неверный пароль перед сменой ключа",
}
_ACCOUNT: Final = "user:"


class Change(NamedTuple):
    """Последняя запись о предмете: время и автор — почта учётки или «консоль»."""

    at: datetime
    author: str


def account(user_id: int) -> str:
    """Автор или предмет записи — учётка по её id."""
    return f"{_ACCOUNT}{user_id}"


def setting(name: str) -> str:
    """Предмет записи — настройка по имени реестра."""
    return f"setting:{name}"


def key(name: str) -> str:
    """Предмет записи — ключ сервиса по имени реестра."""
    return f"key:{name}"


async def write(
    session: AsyncSession,
    *,
    at: datetime,
    author: str | None,
    action: JournalAction,
    subject: str | None = None,
    details: Mapping[str, object] | None = None,
) -> AuditRecord:
    """Запись журнала в сессии действия: время — явным `at` вызывающего, автор — обязательно (пуст
    только у неудачного входа — это судит база); запись уходит в базу вместе с действием."""
    record = AuditRecord(
        at=at, author=author, action=action, subject=subject, details=dict(details or {})
    )
    session.add(record)
    await session.flush()
    return record


async def last_changes(
    session: AsyncSession, action: JournalAction, subjects: Sequence[str]
) -> dict[str, Change]:
    """Последняя запись действия `action` о каждом предмете; записи нет — нет и предмета."""
    last = (
        select(func.max(AuditRecord.id))
        .where(AuditRecord.action == action, AuditRecord.subject.in_(subjects))
        .group_by(AuditRecord.subject)
    )
    query = select(AuditRecord.subject, AuditRecord.at, AuditRecord.author)
    rows = (await session.execute(query.where(AuditRecord.id.in_(last)))).all()
    ids = [int(row.author.removeprefix(_ACCOUNT)) for row in rows if row.author != CONSOLE]
    users = await session.execute(select(User.id, User.email).where(User.id.in_(ids)))
    emails = {account(row.id): row.email for row in users}
    return {row.subject: Change(row.at, emails.get(row.author, row.author)) for row in rows}
