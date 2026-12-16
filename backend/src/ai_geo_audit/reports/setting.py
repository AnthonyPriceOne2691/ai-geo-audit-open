"""Стоп-лист из настройки процесса (Ч5.6в): путь — `REPORT_STOPLIST_FILE`, файл читается при каждой
сборке, правка списка видна без перезапуска.

Негодный список — отказ `StopListError`: у экрана причина одна, `NOT_SET`, подробность после
двоеточия — инженеру: тревоге, журналу и строке старта. Записей и пути в ней нет. `problem` — та же
проверка для старта worker: процесс не останавливается, файлы отчётов просто не выходят.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from ai_geo_audit import config
from ai_geo_audit.reports.stoplist import NOT_SET, StopList, StopListError, parse

NO_PATH: Final = f"{NOT_SET}: путь не задан"
NO_FILE: Final = f"{NOT_SET}: файла нет"
UNREAD: Final = f"{NOT_SET}: файл не читается"
NO_ENTRIES: Final = f"{NOT_SET}: записей нет"


def stoplist() -> StopList:
    """Список из файла настройки; негоден — `StopListError` с причиной для инженера."""
    path = config.reports.stoplist_file
    if not path:
        raise StopListError(NO_PATH)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise StopListError(NO_FILE) from None
    except (OSError, UnicodeDecodeError):
        # Сбой чтения списка — тоже «не задан»: повтор этапа читал бы тот же файл.
        raise StopListError(UNREAD) from None
    try:
        return parse(text)
    except StopListError as refusal:
        raise StopListError(NO_ENTRIES if str(refusal) == NOT_SET else str(refusal)) from None


def problem() -> str | None:
    """Почему список негоден — словами; годен — None."""
    try:
        stoplist()
    except StopListError as refusal:
        return str(refusal)
    return None
