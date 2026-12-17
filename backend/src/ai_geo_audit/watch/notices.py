"""Сообщения инженеру о жизни аудитов (Ч3.4): тексты — вопрос владельца 3, все здесь.

Данных клиента и класса исключения в текстах нет: номер аудита, этап, счёт. Зовут после фиксации
той транзакции, что сменила статус, и вне цикла событий: постановка синхронная (`alerts.py`).
Время в команде журнала — последняя отметка аудита, до минуты вниз.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Final

from ai_geo_audit.alerts import queue_alert
from ai_geo_audit.audits.models import AuditStatus
from ai_geo_audit.audits.reasons import in_words
from ai_geo_audit.audits.returns import LIMIT
from ai_geo_audit.audits.stage_names import TITLES
from ai_geo_audit.config.watch_limits import LOST_SECONDS

WORKER_LOG: Final = 'journalctl -t ai-geo-audit-worker --since "{} UTC"'
API_LOG: Final = 'journalctl -t ai-geo-audit-api --since "{} UTC"'
RETURNED: Final = "аудит № {} прервался и вернулся в очередь"
STAGE: Final = "Этап: {}"
#: Название у этапа есть всегда — держит страж названий; это слово — на случай сбоя стража.
NO_TITLE: Final = "без названия"
LOST: Final = f"Причина: обработчик пропал — вестей от него нет больше {LOST_SECONDS // 60} минут"
STUCK: Final = (
    "Причина: обработчик застрял — работает, но 15 минут не продвигается; сервис его останавливает"
)
AGAIN: Final = (
    "Продолжение {} из {}: аудит сам пойдёт дальше с этого этапа, сделанное не переделывается"
)
NOTHING_TO_DO: Final = "сейчас ничего. Журнал, если нужен: {}"
LAST_TIME: Final = (
    "посмотрите журнал: {}. Прервётся ещё раз — аудит остановится и будет ждать «Продолжить»"
)
STOPPED: Final = "аудит № {} остановлен"
NO_MORE: Final = "Сам он больше не продолжится"
FIND_WHY: Final = (
    "найдите причину: {}. Затем нажмите «Продолжить» в карточке аудита — он пойдёт с того же этапа"
)
NO_WORKER: Final = "аудиты ждут, а брать их некому"
WAITING: Final = "Ждут в очереди: {}"
NO_COPIES: Final = "Ни одной живой копии воркера нет больше 5 минут"
RESTART: Final = (
    "на сервере посмотрите копии: docker ps -a --filter name=ai-geo-audit-worker."
    " Перезапустите каждую: docker restart <имя>. Аудиты начнутся сами"
)
WATCH_BROKEN: Final = "разбор зависших аудитов не работает"
FIVE_FAILED: Final = (
    "Пять проверок подряд сорвались; зависшие аудиты пока не возвращаются в очередь"
)
SEE_API_LOG: Final = "посмотрите журнал: {}"


def since(command: str, moment: datetime) -> str:
    """Команда журнала с минуты, на которую пришёлся `moment`, — по UTC."""
    return command.format(moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M"))


def returned(number: int, stage: str | None, returns: int, *, stuck: bool, beat: datetime) -> bool:
    """Аудит завис и вернулся в очередь; `returns` — которое это продолжение."""
    log = since(WORKER_LOG, beat)
    lines = [
        STAGE.format(TITLES.get(stage or "", NO_TITLE)),
        STUCK if stuck else LOST,
        AGAIN.format(returns, LIMIT),
    ]
    todo = LAST_TIME if returns >= LIMIT else NOTHING_TO_DO
    return queue_alert("ВНИМАНИЕ", RETURNED.format(number), lines, todo.format(log))


def stopped(number: int, reason: str | None, beat: datetime) -> bool:
    """Сервис остановил аудит; причина — теми же словами, что в карточке."""
    words = in_words(AuditStatus.FAILED, reason) or ""
    todo = FIND_WHY.format(since(WORKER_LOG, beat))
    return queue_alert("СБОЙ", STOPPED.format(number), [words, NO_MORE], todo)


def no_worker(waiting: int) -> bool:
    """Ждущие есть, а живых копий воркера нет."""
    return queue_alert("СБОЙ", NO_WORKER, [WAITING.format(waiting), NO_COPIES], RESTART)


def watch_broken(first: datetime) -> bool:
    """Проходы сторожа срываются подряд; `first` — когда сорвался первый."""
    todo = SEE_API_LOG.format(since(API_LOG, first))
    return queue_alert("СБОЙ", WATCH_BROKEN, [FIVE_FAILED], todo)
