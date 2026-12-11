"""Время окончания и факт работы аудита (Ч3.9а — заготовка): `attach` отдаёт запрос и две колонки
— `finished_at` (время с часовым поясом) и `fact` (целые секунды «в работе»). Журнала смен статуса
ещё нет, обе колонки — NULL своего типа, запрос не меняется. Ч3.9б меняет только тело `attach`:
левое соединение с агрегатом журнала; `listing.py` и `ordering.py` не трогаются. NULL — формой
`null().cast(T)`: тип виден и в SQL, и у колонки.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, Label, Select, null


def attach(
    query: Select[Any],
) -> tuple[Select[Any], Label[datetime], Label[int]]:
    """Запрос и колонки `finished_at` и `fact` к нему; в а — NULL."""
    finished_at = null().cast(DateTime(timezone=True)).label("finished_at")
    fact = null().cast(Integer()).label("fact")
    return query, finished_at, fact
