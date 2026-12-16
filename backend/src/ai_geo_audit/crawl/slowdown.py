"""Ступень замедления по здоровью сайта (Ч4.5, К15) — чистый счёт ответов подряд, без сети и базы.

Плохой ответ — 429, 5xx или срок: три подряд поднимают ступень. Хороший — любой другой код, и отказ
404 или 403: сайт отвечает без перегрузки; десять подряд опускают ступень. Отказ соединения — не
ответ: счёт подряд он не меняет. Паузу по ступени считает `pace.pause_for`. Ступень переживает
обрыв в записи обхода, начатый счёт подряд — нет.
"""

from __future__ import annotations

import enum
from typing import Final

#: Плохих ответов подряд до ступени вверх и хороших подряд до ступени вниз (Р3).
BAD_IN_ROW: Final = 3
GOOD_IN_ROW: Final = 10
#: Выше ступени нет: на ней и наименьшая пауза (0,05 с) дошла до наибольшего потолка (60 с), а
#: `2.0 ** ступень` без края переполнилось бы на сайте, что тысячи раз подряд ответил 503.
STEP_MAX: Final = 11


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
