"""Настройки входа (Ч1.8б): окно попыток на почту и на адрес и всплеск неудач входа.

Свой модуль, а не поля `AccessSettings`: `config/domains.py` стоит у предела длины файла.
Каждая настройка — целое не меньше 1: 0 — отказ старта с именем настройки, его текст строит вход
процесса из `errors()` (A635). Окна попыток, паузу отказа и счёт всплеска ведёт
`access/attempts.py`, тревогу всплеска ставит вход — `access/login.py`.
"""

from __future__ import annotations

from pydantic import Field

from ai_geo_audit.config._base import Settings


class LoginSettings(Settings):
    """Вход: сколько попыток за окно на почту и на адрес и само окно в секундах; сколько неудач
    входа за окно всплеска поднимают его тревогу и это окно в секундах."""

    attempts_limit: int = Field(10, ge=1, validation_alias="LOGIN_ATTEMPTS_LIMIT")
    window_seconds: int = Field(60, ge=1, validation_alias="LOGIN_WINDOW_SECONDS")
    burst_threshold: int = Field(30, ge=1, validation_alias="LOGIN_BURST_THRESHOLD")
    burst_window_seconds: int = Field(60, ge=1, validation_alias="LOGIN_BURST_WINDOW_SECONDS")
