"""Пороги сторожа зависших аудитов (Ч3.4) и сверка с ними настроек обхода.

Пороги верны, пока этап не вправе молчать дольше: отметку жизни даёт запись этапа, а старт обхода
(robots.txt с попытками и чтение карт) и один адрес записи не дают. Диапазоны настроек шире
порогов, поэтому проверка старта воркера сверяет действующие значения: `too_silent`. Числа живут
здесь, а не у сторожа: слой `config` — нижний, и проверка старта, и сторож берут одни и те же.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final, NamedTuple

if TYPE_CHECKING:
    from ai_geo_audit.config.crawl import CrawlSettings

#: Предел шага (В4) — самый долгий внешний запрос этапа; договор очереди берёт его отсюда.
LONGEST_STEP_SECONDS: Final = 60
#: Отметка жизни моложе — не переписывается (`audits/hold.py`).
BEAT_SECONDS: Final = 15
#: Отметки нет дольше, а задачи нет ни у одной живой копии — обработчик умер: два самых долгих
#: шага с периодом отметки, вверх до минуты; минуты называет сообщение инженеру.
LOST_SECONDS: Final = math.ceil(2 * (LONGEST_STEP_SECONDS + BEAT_SECONDS) / 60) * 60
#: Отметки нет дольше, а задача у живой копии — обработчик застрял.
STUCK_SECONDS: Final = 900
#: Шаг цикла сторожа.
PASS_EVERY_SECONDS: Final = 60
#: Запас на запись ответа сверх срока запроса: вдвое больше предела ожидания замка действия
#: (Ч3.5а) — ответ у самого срока не проигрывает закрытию попытки новой задачей.
ANSWER_MARGIN_SECONDS: Final = 10
#: Старт обхода молчит не дольше: до «застрял» остаётся один проход сторожа.
START_SILENT_SECONDS: Final = STUCK_SECONDS - PASS_EVERY_SECONDS
#: Адрес с запасом на запись ответа молчит не дольше.
PAGE_SILENT_SECONDS: Final = LOST_SECONDS

START_NAMES: Final = (
    "CRAWL_ROBOTS_ATTEMPTS, CRAWL_PAGE_SECONDS, CRAWL_ROBOTS_RETRY_SECONDS, CRAWL_SITEMAP_SECONDS"
)
PAGE_NAMES: Final = "CRAWL_PAGE_SECONDS"
START_WHY: Final = "старт обхода молчит до {:g} с, предел — {} с: сторож счёл бы его застрявшим"
PAGE_WHY: Final = (
    "адрес с запасом на запись ответа молчит до {:g} с, предел — {} с: сторож счёл бы его умершим"
)


class TooSilent(NamedTuple):
    """Настройки, с которыми этап вправе молчать дольше порога: имена и причина с суммой."""

    names: str
    why: str


def start_silence(crawl: CrawlSettings) -> float:
    """Сколько молчит старт обхода: попытки robots.txt, паузы между ними и чтение карт."""
    attempts = crawl.robots_attempts
    pauses = crawl.robots_retry_seconds * sum(range(1, attempts))
    return attempts * crawl.page_seconds + pauses + crawl.sitemap_seconds


def too_silent(crawl: CrawlSettings) -> list[TooSilent]:
    """Что в действующих настройках обхода длиннее порогов; на пределе — годно."""
    start, page = start_silence(crawl), crawl.page_seconds + ANSWER_MARGIN_SECONDS
    found = []
    if start > START_SILENT_SECONDS:
        found.append(TooSilent(START_NAMES, START_WHY.format(start, START_SILENT_SECONDS)))
    if page > PAGE_SILENT_SECONDS:
        found.append(TooSilent(PAGE_NAMES, PAGE_WHY.format(page, PAGE_SILENT_SECONDS)))
    return found
