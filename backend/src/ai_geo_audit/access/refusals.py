"""Отказы доступа: вид договора — полем класса, слова для человека — текстом исключения.

`AccessRefusal` — наследник `PermissionError`, а не базы отказа Ч1.3 (`HTTPException` в `api/`):
слой доступа стоит под `api`, вид по HTTP ставит Ч1.9. `SignedOutError` — вид `signed-out` из
таблицы видов Ч1.3; `NoRightError` — вид `permission` строкой: строку таблицы видов и образец
договора ставит Ч1.9. Своего `__str__` нет: `str()` исключения с одним аргументом — его текст.
"""

from __future__ import annotations

from typing import ClassVar


class AccessRefusal(PermissionError):  # noqa: N818 -- имя отказа из спеки (In scope)
    """Отказ доступа: `kind` — вид договора, `str()` — слова для человека."""

    kind: ClassVar[str]

    def __init__(self, text: str) -> None:
        super().__init__(text)


class SignedOutError(AccessRefusal):
    """Нужен вход заново: пропуск просрочен или не принят, у сверки Ч1.7в — не действует."""

    kind = "signed-out"


class NoRightError(AccessRefusal):
    """Учётке это действие не положено; права — Ч1.7в."""

    kind = "permission"
