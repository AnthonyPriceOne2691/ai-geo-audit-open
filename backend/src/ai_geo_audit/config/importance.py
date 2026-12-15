"""Уровни важности проверок — одно перечисление на весь сервис: по нему судятся веса правила
оценки при сборке конфига (`config/audit_params.py`), его же берёт таблица справочника
(`reference/models.py`). Лежит в слое конфига: справочник — слоем выше.
"""

from __future__ import annotations

from enum import StrEnum


class Importance(StrEnum):
    CRITICAL = "critical"
    IMPORTANT = "important"
    LOW = "low"


# проба: файл в диффе, не сливать
