"""Причина остановки сбоем словами для людей (Ч3.9б; вопрос 3 Ч3.12): `in_words` переводит текст
задачи Ч3.3б из колонки `reason` при чтении, хранение прежнее. Шаблоны — копии констант воркера
под теми же именами: `api` и `audits` не читают `worker` (слои), совпадение держит страж A970.
Разбор — выражением, собранным из шаблона: `{}` — имя этапа или вид сбоя. Имя этапа — в название
из `TITLES`, незнакомое — «Этап сервиса»; вид сбоя (класс исключения) в слова не идёт никогда;
незнакомый текст — общие слова. Слова есть только у «остановлен сбоем».
"""

from __future__ import annotations

import re
from typing import Final

from ai_geo_audit.audits.models import AuditStatus
from ai_geo_audit.audits.stage_names import TITLES

NO_STAGES: Final = "этапов аудита ещё нет"
NOT_LISTED: Final = "этап {}: нет в списке этапов"
SOFT_LATE: Final = "этап {}: мягкий срок вышел"
CEILING: Final = "этап {}: срок задачи вышел"
STAGE_FAILED: Final = "этап {}: сбой {}"
#: Продолжения кончились (Ч3.4): «три» — предел `returns.LIMIT` и ещё один раз, сверяет страж.
HUNG_OUT: Final = "этап {}: обработка прервалась три раза"
GENERAL: Final = "Сбой — подробности в журнале сервиса"
#: Шаблон задачи → слова карточки; `{}` в словах — «Этап «название»» или «Этап сервиса».
WORDS: Final = {
    NO_STAGES: "Этапов аудита ещё нет — сбор данных не подключён",
    NOT_LISTED: "{} больше не выполняется сервисом",
    SOFT_LATE: "{}: вышел срок этапа",
    CEILING: "{}: вышел срок аудита",
    STAGE_FAILED: "{}: сбой — подробности в журнале сервиса",
    HUNG_OUT: "{}: обработка прервалась три раза — аудит остановлен",
}


def _pattern(template: str) -> re.Pattern[str]:
    """Шаблон → выражение: текст — буквально, первое `{}` — имя этапа, второе — вид сбоя."""
    parts = [re.escape(part) for part in template.split("{}")]
    names = iter(("(?P<stage>.+?)", "(?:.+)"))
    return re.compile("".join(part + next(names, "") for part in parts[:-1]) + parts[-1])


PATTERNS: Final = {template: _pattern(template) for template in WORDS}


def in_words(status: AuditStatus, reason: str | None) -> str | None:
    """Слова причины у «остановлен сбоем», у прочих статусов — `None`."""
    if status is not AuditStatus.FAILED:
        return None
    for template, pattern in PATTERNS.items():
        found = pattern.fullmatch(reason or "")
        if found is None:
            continue
        name = found.groupdict().get("stage")
        title = TITLES.get(name) if name is not None else None
        stage = "Этап сервиса" if title is None else f"Этап «{title}»"
        return WORDS[template].format(stage)
    return GENERAL
