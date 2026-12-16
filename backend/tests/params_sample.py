"""Условные значения ключей параметров аудита, прогноза срока, паузы экономного режима и предела
разных `href` страницы — два набора.

Наборы заведомо не равны настоящим: настоящие задаёт владелец в файле окружения сервера. Ожидания
тестов строятся от констант набора, а не литералами. `use(monkeypatch, набор)` ставит набор в
окружение (его видят и подпроцессы) и подменяет объекты настроек модуля `config`: код читает
`config.audit` и `config.crawl` в момент вызова, поэтому подмена окружения без подмены объектов до
него не дошла бы.
"""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass, field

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
    page_hrefs_max: int
    #: Веса уровней — словарь: из хеша набора исключены, сравнение — по значению.
    score_weights: dict[str, int] = field(hash=False)
    score_middle_share: str
    forecast_urgent_base_seconds: int
    forecast_urgent_page_ms: int
    forecast_economy_base_seconds: int
    forecast_economy_page_ms: int
    profile_hosts: tuple[str, ...]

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
            "CRAWL_PAGE_HREFS_MAX": str(self.page_hrefs_max),
            "AUDIT_SCORE_WEIGHTS": json.dumps(self.score_weights),
            "AUDIT_SCORE_MIDDLE_SHARE": self.score_middle_share,
            "AUDIT_FORECAST_URGENT_BASE_SECONDS": str(self.forecast_urgent_base_seconds),
            "AUDIT_FORECAST_URGENT_PAGE_MS": str(self.forecast_urgent_page_ms),
            "AUDIT_FORECAST_ECONOMY_BASE_SECONDS": str(self.forecast_economy_base_seconds),
            "AUDIT_FORECAST_ECONOMY_PAGE_MS": str(self.forecast_economy_page_ms),
            "AUDIT_PROFILE_HOSTS": ",".join(self.profile_hosts),
        }


ONE = Sample(
    page_limits=(263, 389, 911),
    page_limit_default=389,
    priority_pages_max=6,
    competitors_max=8,
    parallel_default=2,
    parallel_max=6,
    economy_pause_seconds=0.45,
    page_hrefs_max=3046,
    score_weights={"critical": 9, "important": 5, "low": 4},
    score_middle_share="0.375",
    forecast_urgent_base_seconds=97,
    forecast_urgent_page_ms=13,
    forecast_economy_base_seconds=61,
    forecast_economy_page_ms=211,
    profile_hosts=("social.example", "video.example"),
)
TWO = Sample(
    page_limits=(241, 331, 977),
    page_limit_default=331,
    priority_pages_max=7,
    competitors_max=9,
    parallel_default=4,
    parallel_max=9,
    economy_pause_seconds=2.75,
    page_hrefs_max=2217,
    score_weights={"critical": 8, "important": 7, "low": 5},
    score_middle_share="0.625",
    forecast_urgent_base_seconds=53,
    forecast_urgent_page_ms=29,
    forecast_economy_base_seconds=83,
    forecast_economy_page_ms=157,
    profile_hosts=("video.example", "maps.example"),
)
#: Ключи наборов — в порядке полей `Sample`.
KEYS = tuple(ONE.env())
PAUSE = "CRAWL_ECONOMY_PAUSE_SECONDS"
HREFS = "CRAWL_PAGE_HREFS_MAX"
#: Поле `CrawlSettings` по ключу набора.
CRAWL_FIELDS = {PAUSE: "economy_pause_seconds", HREFS: "page_hrefs_max"}


def pause_is_a_key() -> bool:
    """Пауза экономного режима — ключ без умолчания в коде: тогда набор ставит и её. Пока у поля
    есть умолчание, набор паузу не трогает — тесты обхода читают умолчание."""
    return config.CrawlSettings.model_fields["economy_pause_seconds"].default is None


@functools.cache
def variables() -> tuple[str, ...]:
    """Имена переменных конфига — один раз на процесс, см. `start`."""
    return tuple(config.env_names())


@functools.cache
def _built() -> config.AuditSettings:
    """`config.audit` набора `ONE`: первую сборку зовёт `start`, когда окружение уже из набора."""
    return config.AuditSettings()


def start(monkeypatch: pytest.MonkeyPatch) -> Sample:
    """Набор `ONE` перед каждым тестом — то же, что `use`, но `config.audit` — копия объекта,
    собранного один раз на процесс. Сборка в фикстуре звала бы разбор ключей из каждого теста:
    mutmut считал бы, что порчу разбора судит весь набор, и выжившая шла бы 18 минут."""
    _env(monkeypatch, ONE)
    monkeypatch.setattr(config, "audit", _built().model_copy())
    _crawl(monkeypatch, ONE)
    return ONE


def use(monkeypatch: pytest.MonkeyPatch, sample: Sample = ONE) -> Sample:
    """Поставить набор: все ключи — в окружение (свежий `CrawlSettings()` тестов старта их видит),
    `config.audit` — целиком, собранным из набора, `config.crawl` — копией с полями паузы и
    предела разных `href`: запись предела — строкой, как из окружения."""
    _env(monkeypatch, sample)
    monkeypatch.setattr(config, "audit", config.AuditSettings())
    _crawl(monkeypatch, sample)
    return sample


def _env(monkeypatch: pytest.MonkeyPatch, sample: Sample) -> None:
    for name, value in sample.env().items():
        if name != PAUSE or pause_is_a_key():
            monkeypatch.setenv(name, value)


def _crawl(monkeypatch: pytest.MonkeyPatch, sample: Sample) -> None:
    crawl: dict[str, object] = {"page_hrefs_max": str(sample.page_hrefs_max)}
    if pause_is_a_key():
        crawl["economy_pause_seconds"] = sample.economy_pause_seconds
    monkeypatch.setattr(config, "crawl", config.crawl.model_copy(update=crawl))


def unset(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """Снять ключи из окружения и пересобрать `config.audit`, ключи обхода — `None` у
    `config.crawl`: как процесс без этих ключей."""
    for name in names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "audit", config.AuditSettings())
    unset_fields = {CRAWL_FIELDS[name]: None for name in names if name in CRAWL_FIELDS}
    monkeypatch.setattr(config, "crawl", config.crawl.model_copy(update=unset_fields))
