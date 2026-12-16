"""Настройки службы браузера из окружения её контейнера (`python -m ai_geo_audit.render.service`):
ключ поколения, путь сокета, UID worker, пределы протокола, исполняемый файл Chromium.

Пакета `ai_geo_audit.config` и pydantic в образе службы нет — свои настройки служба читает здесь,
стандартной библиотекой; ключи пределов — те же, что у worker (`RenderSettings`). Отказ называет
все негодные ключи разом, без значений: значение ключа поколения — секрет. Ключ уходит из окружения
процесса сразу после чтения: драйвер Playwright и Chromium его не наследуют."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, MutableMapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from ai_geo_audit.render import protocol

#: Ключ поколения — hex 16 байт; его задаёт сервер в окружении нового контейнера (К8).
KEY_ENV: Final = "RENDER_GENERATION_KEY"
KEY_BYTES: Final = 16
#: Путь сокета — в корне своего тома: служба чистит том при старте.
SOCKET_ENV: Final = "RENDER_SOCKET_PATH"
#: UID worker: соединение с другим UID пира обрывается до первого кадра.
WORKER_UID_ENV: Final = "RENDER_WORKER_UID"
#: Исполняемый файл Chromium: в образе — пакет Debian; не задан — Chromium самого Playwright.
CHROMIUM_ENV: Final = "RENDER_CHROMIUM_PATH"
#: Ключи пределов — по полю `protocol.Limits`; имена — как у настроек worker.
LIMIT_ENVS: Final = {
    "first": "RENDER_FIRST_FRAME_MAX_BYTES",
    "frame": "RENDER_FRAME_MAX_BYTES",
    "messages": "RENDER_MESSAGES_MAX",
}
_KEY: Final = re.compile(f"[0-9a-fA-F]{{{KEY_BYTES * 2}}}")
_DIGITS: Final = re.compile(r"[0-9]+")
_UNSET: Final = "не задан"


class SettingsError(ValueError):
    """Настроек службы не хватает или они негодны: причины словами, без значений."""


@dataclass(frozen=True, slots=True)
class ServiceSettings:
    """Настройки службы; ключ в `repr` не идёт."""

    key: bytes = field(repr=False)
    socket: Path
    worker_uid: int
    limits: protocol.Limits


def _key_problem(raw: str) -> str | None:
    if not raw:
        return f"{_UNSET}: ключ поколения задаёт сервер в окружении нового контейнера"
    if not _KEY.fullmatch(raw):
        return f"не {KEY_BYTES} байт hex ({KEY_BYTES * 2} знака 0–9, a–f)"
    return None


def _socket_problem(raw: str) -> str | None:
    if not raw:
        return _UNSET
    return None if os.path.isabs(raw) else "путь не от корня"


def _uid_problem(raw: str) -> str | None:
    if not raw:
        return _UNSET
    return None if _DIGITS.fullmatch(raw) else "не целое от 0"


def limit_problem(raw: str) -> str | None:
    """Запись ключа предела: только цифры 0–9 и больше нуля, иначе причина; правило одно у службы
    и у worker (`config.render_limits`)."""
    if not raw:
        return _UNSET
    return None if _DIGITS.fullmatch(raw) and int(raw) > 0 else "не целое больше нуля"


#: Проверка записи каждого ключа: причина или `None`.
_CHECKS: Final[tuple[tuple[str, Callable[[str], str | None]], ...]] = (
    (KEY_ENV, _key_problem),
    (SOCKET_ENV, _socket_problem),
    (WORKER_UID_ENV, _uid_problem),
    *((name, limit_problem) for name in LIMIT_ENVS.values()),
)


def read(environ: MutableMapping[str, str] | None = None) -> ServiceSettings:
    """Настройки из окружения процесса (`environ` — для проверки); ключ поколения из окружения
    снят. Негодные — `SettingsError` со всеми именами разом."""
    env = os.environ if environ is None else environ
    raw = {name: env.get(name) or "" for name, _check in _CHECKS}
    env.pop(KEY_ENV, None)
    problems = [f"{name} — {why}" for name, check in _CHECKS if (why := check(raw[name]))]
    if problems:
        raise SettingsError("служба браузера не стартует: " + "; ".join(problems))
    try:
        limits = protocol.Limits(**{part: int(raw[name]) for part, name in LIMIT_ENVS.items()})
    except ValueError as invalid:
        raise SettingsError(f"служба браузера не стартует: {invalid}") from None
    return ServiceSettings(
        key=bytes.fromhex(raw[KEY_ENV]),
        socket=Path(raw[SOCKET_ENV]),
        worker_uid=int(raw[WORKER_UID_ENV]),
        limits=limits,
    )


def chromium_path() -> str | None:
    """Исполняемый файл Chromium из окружения; не задан — `None`: Chromium ищет сам Playwright."""
    return os.environ.get(CHROMIUM_ENV) or None
