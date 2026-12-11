"""Условные значения ключей параметров аудита и паузы экономного режима — два набора.

Наборы заведомо не равны настоящим: настоящие задаёт владелец в файле окружения сервера. Ожидания
тестов строятся от констант набора, а не литералами. `use(monkeypatch, набор)` ставит набор в
окружение (его видят и подпроцессы) и подменяет объекты настроек модуля `config`: код читает
`config.audit` и `config.crawl` в момент вызова, поэтому подмена окружения без подмены объектов до
него не дошла бы.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from ai_geo_audit import config


@dataclass(frozen=True, slots=True)
class Sample:
    """Набор условных значений: по полю на ключ, в разобранном виде."""

    page_limits: tuple[int, ...]
    page_limit_default: int
    priority_pages_max: int
    competitors_max: int
    parallel_default: int
    parallel_max: int
    economy_pause_seconds: float

    def env(self) -> dict[str, str]:
        """Набор как строки окружения — по имени ключа."""
        return {
            "AUDIT_PAGE_LIMITS": ",".join(map(str, self.page_limits)),
            "AUDIT_PAGE_LIMIT_DEFAULT": str(self.page_limit_default),
            "AUDIT_PRIORITY_PAGES_MAX": str(self.priority_pages_max),
            "AUDIT_COMPETITORS_MAX": str(self.competitors_max),
            "AUDIT_PARALLEL_DEFAULT": str(self.parallel_default),
            "AUDIT_PARALLEL_MAX": str(self.parallel_max),
            "CRAWL_ECONOMY_PAUSE_SECONDS": str(self.economy_pause_seconds),
        }


ONE = Sample(
    page_limits=(263, 389, 911),
    page_limit_default=389,
    priority_pages_max=6,
    competitors_max=8,
    parallel_default=2,
    parallel_max=6,
    economy_pause_seconds=0.45,
)
TWO = Sample(
    page_limits=(241, 331, 977),
    page_limit_default=331,
    priority_pages_max=7,
    competitors_max=9,
    parallel_default=4,
    parallel_max=9,
    economy_pause_seconds=2.75,
)
#: Ключи наборов — в порядке полей `Sample`.
KEYS = tuple(ONE.env())
PAUSE = "CRAWL_ECONOMY_PAUSE_SECONDS"


def pause_is_a_key() -> bool:
    """Пауза экономного режима — ключ без умолчания в коде: тогда набор ставит и её. Пока у поля
    есть умолчание, набор паузу не трогает — тесты обхода читают умолчание."""
    return config.CrawlSettings.model_fields["economy_pause_seconds"].default is None


def use(monkeypatch: pytest.MonkeyPatch, sample: Sample = ONE) -> Sample:
    """Поставить набор: все ключи — в окружение (свежий `CrawlSettings()` тестов старта их видит),
    `config.audit` — целиком, собранным из набора, `config.crawl` — копией с полем паузы."""
    for name, value in sample.env().items():
        if name != PAUSE or pause_is_a_key():
            monkeypatch.setenv(name, value)
    monkeypatch.setattr(config, "audit", config.AuditSettings())
    if pause_is_a_key():
        pause = {"economy_pause_seconds": sample.economy_pause_seconds}
        monkeypatch.setattr(config, "crawl", config.crawl.model_copy(update=pause))
    return sample


def unset(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """Снять ключи из окружения и пересобрать `config.audit`, пауза — `None` у `config.crawl`: как
    процесс без этих ключей."""
    for name in names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "audit", config.AuditSettings())
    if PAUSE in names:
        unpaused = config.crawl.model_copy(update={"economy_pause_seconds": None})
        monkeypatch.setattr(config, "crawl", unpaused)
