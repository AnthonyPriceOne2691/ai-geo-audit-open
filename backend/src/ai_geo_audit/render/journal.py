"""Журнал службы браузера: одна запись — одна строка JSON в поток ошибок; время — UTC, как у
журналов сервиса; поля `extra` — полями записи. Пакета журналов сервиса (`ai_geo_audit.logs`) в
образе службы нет; ключа поколения в записи служба не кладёт."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Final, override

#: Поля, которые `logging` кладёт в запись сам; прочие пришли из `extra`.
_STANDARD: Final = frozenset(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {
    "message",
    "asctime",
}


def _utc(record: logging.LogRecord) -> str:
    moment = datetime.fromtimestamp(record.created, tz=UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(record.msecs):03d}+0000"


class Lines(logging.Formatter):
    """Запись — строка JSON: время, уровень, журнал, сообщение, поля `extra`, трассировка."""

    @override
    def format(self, record: logging.LogRecord) -> str:
        fields: dict[str, object] = {
            "ts": _utc(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        fields.update(
            (name, value) for name, value in vars(record).items() if name not in _STANDARD
        )
        if record.exc_info:
            fields["exc"] = self.formatException(record.exc_info)
        return json.dumps(fields, ensure_ascii=False, default=str)


def setup() -> None:
    """Журнал процесса службы: уровень INFO, строки JSON в поток ошибок."""
    handler = logging.StreamHandler()  # поток ошибок — умолчание `StreamHandler`
    handler.setFormatter(Lines())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
