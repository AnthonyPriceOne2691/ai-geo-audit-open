"""Настройки замера PageSpeed Insights: ключ, срок ответа, стратегии, попытки и пределы этапа.

Свой модуль: `domains.py` у предела гейта длины файла. Границы чисел — объявлением поля, без своих
проверок; отказ pydantic несёт имя переменной, его и пишет отказ старта."""

from __future__ import annotations

from pydantic import Field, SecretStr, field_validator

from ai_geo_audit.config._base import Settings

#: Стратегии PageSpeed в своём порядке: замер идёт по нему, повтор в окружении не удваивает замер.
STRATEGIES = ("mobile", "desktop")


class PsiSettings(Settings):
    """Замер скорости. Ключ — секрет: в `repr` его нет; пустой — этап замера не идёт (Ч4.8б).
    Стратегии — строкой со свойством: список из окружения pydantic-settings разобрал бы как JSON."""

    key: SecretStr = Field(SecretStr(""), validation_alias="PAGESPEED_API_KEY")
    #: Ответ Google целиком: Lighthouse грузит страницу на своей стороне.
    seconds: float = Field(120, ge=10, le=300, validation_alias="PSI_SECONDS")
    strategies_text: str = Field("mobile", validation_alias="PSI_STRATEGIES")
    #: Проходов этапа на страницу, вместе с первым.
    attempts: int = Field(3, ge=1, le=5, validation_alias="PSI_ATTEMPTS")
    #: Пауза между проходами этапа.
    retry_seconds: float = Field(60, ge=1, le=600, validation_alias="PSI_RETRY_SECONDS")
    #: Предел этапа замера в срочном и экономном режиме.
    stage_seconds_urgent: float = Field(
        900, ge=60, le=86400, validation_alias="PSI_STAGE_SECONDS_URGENT"
    )
    stage_seconds_economy: float = Field(
        3600, ge=60, le=86400, validation_alias="PSI_STAGE_SECONDS_ECONOMY"
    )

    @field_validator("strategies_text")
    @classmethod
    def _strategies_known(cls, value: str) -> str:
        return _strategies_checked(value)

    @property
    def strategies(self) -> tuple[str, ...]:
        """Стратегии без повторов в порядке `STRATEGIES`."""
        named = set(_names(self.strategies_text))
        return tuple(strategy for strategy in STRATEGIES if strategy in named)


def _names(text: str) -> list[str]:
    """Имена через запятую, без пробелов по краям и пустых."""
    return [name.strip() for name in text.split(",") if name.strip()]


def _strategies_checked(value: str) -> str:
    """Стратегии — `mobile` и `desktop` через запятую, хотя бы одна; чужое имя — отказ им самим.
    Тело — вне декоратора: функцию с декоратором mutmut 3.8.1 не портит."""
    names = _names(value)
    if not names:
        raise ValueError("пусто — назовите mobile, desktop или обе через запятую")
    unknown = [name for name in names if name not in STRATEGIES]
    if unknown:
        listed = ", ".join(unknown)
        raise ValueError(f"стратегии PageSpeed — mobile и desktop через запятую, а не «{listed}»")
    return value
