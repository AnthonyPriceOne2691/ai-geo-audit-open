"""Спешка обхода по ответам сайта (Ч4.5) — чистый счёт, без сети и базы: ступень и `Retry-After`.

Ступень замедления (К15). Плохой ответ — 429, 5xx или срок: три подряд поднимают ступень. Хороший —
любой другой код, и отказ 404 или 403: сайт отвечает без перегрузки; десять подряд опускают ступень.
Отказ соединения — не ответ: счёт подряд он не меняет. Паузу по ступени считает `pace.pause_for`.
Ступень переживает обрыв в записи обхода, начатый счёт подряд — нет.

`Retry-After` (Р12) — сколько секунд сайт просит подождать до повтора: секунды (только цифры ASCII)
или дата HTTP (RFC 9110, §10.2.3); дата впереди — разница с «сейчас». Прошедшая дата, ноль, негодное
значение и ответ без заголовка — просьбы нет. Потолок ставит обход: просьбу дольше
`CRAWL_MAX_DELAY_SECONDS` он не исполняет.
"""

from __future__ import annotations

import enum
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Final

#: Плохих ответов подряд до ступени вверх и хороших подряд до ступени вниз (Р3).
BAD_IN_ROW: Final = 3
GOOD_IN_ROW: Final = 10
#: Выше ступени нет: на ней и наименьшая пауза (0,05 с) дошла до наибольшего потолка (60 с), а
#: `2.0 ** ступень` без края переполнилось бы на сайте, что тысячи раз подряд ответил 503.
STEP_MAX: Final = 11
#: Секунды: десяти цифр хватает на три века, длиннее — негодное значение, а не разбор без края.
_SECONDS: Final = re.compile("[0-9]{1,10}")


class Answer(enum.Enum):
    """Что сайт ответил на запрос страницы."""

    GOOD = "хороший"
    BAD = "плохой"
    NONE = "не ответ"


class Slowdown:
    """Ступень и счёт ответов подряд одной задачи обхода."""

    def __init__(self, step: int = 0) -> None:
        """`step` — ступень записи обхода; вне краёв — у ближнего края."""
        self.step = min(max(step, 0), STEP_MAX)
        self._bad = 0
        self._good = 0

    def answered(self, answer: Answer) -> None:
        """Учесть ответ; ступень сменилась — счёт подряд заново."""
        if answer is Answer.BAD:
            self._bad, self._good = self._bad + 1, 0
        elif answer is Answer.GOOD:
            self._bad, self._good = 0, self._good + 1
        if self._bad == BAD_IN_ROW:
            self.step, self._bad = min(self.step + 1, STEP_MAX), 0
        elif self._good == GOOD_IN_ROW:
            self.step, self._good = max(self.step - 1, 0), 0


def answer_of(status: int | None, *, late: bool) -> Answer:
    """Ответ по коду последнего ответа; `late` — запрос кончился сроком."""
    if late or status == 429 or (status is not None and 500 <= status <= 599):
        return Answer.BAD
    return Answer.NONE if status is None else Answer.GOOD


def retry_after(headers: Iterable[tuple[str, str]], now: datetime) -> float | None:
    """Секунды до повтора по первому `Retry-After`; просьбы нет — `None`."""
    value = next((text for name, text in headers if name.lower() == "retry-after"), "").strip()
    left = float(value) if _SECONDS.fullmatch(value) else _until(value, now)
    return left if left > 0 else None


def _until(value: str, now: datetime) -> float:
    """Секунды до даты HTTP; не дата — ноль. Дата без пояса — UTC: так её читает RFC 9110."""
    try:
        date = parsedate_to_datetime(value)
    except (ValueError, OverflowError):
        return 0.0
    return (date.replace(tzinfo=date.tzinfo or UTC) - now).total_seconds()
