"""Настройки замера PageSpeed Insights: ключ, срок ответа, стратегии, попытки и пределы этапа."""

from __future__ import annotations

from pydantic import Field, SecretStr

from ai_geo_audit.config._base import Settings

#: Стратегии PageSpeed в своём порядке: замер идёт по нему, повтор в окружении не удваивает замер.
STRATEGIES = ("mobile", "desktop")


class PsiSettings(Settings):
    """Замер скорости. Ключ — секрет: в `repr` его нет; пустой — замер не идёт."""

    key: SecretStr = Field(SecretStr(""), validation_alias="PAGESPEED_API_KEY")
    seconds: float = Field(120, validation_alias="PSI_SECONDS")
    strategies_text: str = Field("mobile", validation_alias="PSI_STRATEGIES")
    attempts: int = Field(3, validation_alias="PSI_ATTEMPTS")
    retry_seconds: float = Field(60, validation_alias="PSI_RETRY_SECONDS")
    stage_seconds_urgent: float = Field(900, validation_alias="PSI_STAGE_SECONDS_URGENT")
    stage_seconds_economy: float = Field(3600, validation_alias="PSI_STAGE_SECONDS_ECONOMY")

    @property
    def strategies(self) -> tuple[str, ...]:
        """Стратегии без повторов в порядке `STRATEGIES`."""
        raise NotImplementedError
