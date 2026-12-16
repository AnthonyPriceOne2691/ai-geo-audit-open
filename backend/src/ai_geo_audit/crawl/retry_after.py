"""`Retry-After` ответа сайта (Ч4.5, Р12): сколько секунд сайт просит подождать до повтора.

Значение — секунды (только цифры ASCII) или дата HTTP (RFC 9110, §10.2.3); дата впереди — разница с
«сейчас». Прошедшая дата, ноль, негодное значение и ответ без заголовка — просьбы нет. Потолок
ставит обход: просьбу дольше `CRAWL_MAX_DELAY_SECONDS` он не исполняет.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Final

#: Секунды: десяти цифр хватает на три века, длиннее — негодное значение, а не разбор без края.
_SECONDS: Final = re.compile("[0-9]{1,10}")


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
