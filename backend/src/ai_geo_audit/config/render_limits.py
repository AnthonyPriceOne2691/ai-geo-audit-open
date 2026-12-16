"""Пределы узкого протокола службы браузера (Ч4.7а, К3) у worker: тело первого кадра, тело прочих
кадров, сообщений на отрисовку.

Умолчаний в коде нет: значения задаёт окружение, пустая строка — «не задан» (`env_ignore_empty`),
как у параметров аудита; незаданный ключ сборку не роняет — отказ при чтении (`need`) с именем
ключа. Связи пределов — первый кадр не длиннее прочих, наименьшие значения — судит
`render.protocol.Limits`: она одна у worker и у службы. Служба `browser` читает те же ключи из
своего окружения сама — пакета `config` в её образе нет (`render/config.py`).
"""

from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import SettingsConfigDict

from ai_geo_audit.config._base import Settings
from ai_geo_audit.render.config import limit_problem


class RenderSettings(Settings):
    """Пределы протокола службы браузера; поле — целое больше нуля или «не задан»."""

    model_config = SettingsConfigDict(env_ignore_empty=True)

    #: Тело первого кадра, байт: его длина судится до разбора JSON.
    first_frame_max_bytes: int | None = Field(None, validation_alias="RENDER_FIRST_FRAME_MAX_BYTES")
    #: Тело прочих кадров, байт: JSON, DOM и снимок — каждый своим кадром.
    frame_max_bytes: int | None = Field(None, validation_alias="RENDER_FRAME_MAX_BYTES")
    #: Сообщений на отрисовку — у каждой стороны; сверх — обрыв сессии.
    messages_max: int | None = Field(None, validation_alias="RENDER_MESSAGES_MAX")

    @field_validator("first_frame_max_bytes", "frame_max_bytes", "messages_max", mode="before")
    @classmethod
    def _limit_written(cls, value: object) -> object:
        return written(value)

    @field_validator("first_frame_max_bytes", "frame_max_bytes", "messages_max")
    @classmethod
    def _limit_positive(cls, value: int | None) -> int | None:
        return None if value is None else positive(value)


def written(value: object) -> object:
    """Запись ключа из окружения — правилом службы (`render.config.limit_problem`): только цифры
    0–9 и больше нуля. pydantic взял бы знак, `_`, дробь и пробелы по краям, а служба на той же
    строке не стартует (мелочь 3 r4). Не строка — как есть: её судит `positive`."""
    if isinstance(value, str):
        if (why := limit_problem(value)) is not None:
            raise ValueError(why)
        return int(value)
    return value


def positive(value: int) -> int:
    """Предел — целое больше нуля. Тело — вне декоратора: функцию с декоратором mutmut 3.8.1 не
    портит."""
    if value < 1:
        raise ValueError(f"целое больше нуля, а не {value}")
    return value
