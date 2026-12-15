"""Журнал действий (Ч1.8а): запись — в той же сессии и транзакции, что действие, — сбой действия
после записи не оставляет ни действия, ни записи. Автор — учётка `user:<id>` или консоль одной
постоянной, умолчания нет; форму автора держит и проверка базы. Слова действий — для строк
тревог и вывода команды. Журнал только дописывается: правку и удаление держат триггеры ревизии.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.access.models import AuditRecord, JournalAction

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
}


def account(user_id: int) -> str:
    """Автор или предмет записи — учётка по её id."""
    return f"user:{user_id}"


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
