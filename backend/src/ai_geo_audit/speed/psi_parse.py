"""Значение замера PageSpeed и разбор ответа: лаборатория Lighthouse, поле CrUX страницы и сайта,
отказ по маркеру ошибки, копия ответа без снимков экрана."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Outcome(StrEnum):
    """Итог замера."""

    MEASURED = "measured"
    FAILED = "failed"


class Kind(StrEnum):
    """Вид отказа «не измерена»."""

    NETWORK = "network"
    TOO_BIG = "too_big"
    API = "api"
    KEY = "key"
    QUOTA = "quota"
    QUOTA_DAY = "quota_day"
    LIGHTHOUSE = "lighthouse"
    FORM = "form"


@dataclass(frozen=True, slots=True)
class Metric:
    """Значение метрики или примечание, почему его нет: ноль — значение, а не «нет»."""

    value: float | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class Lab:
    """Лаборатория Lighthouse: LCP, CLS, ответ сервера, TBT, вес, долгие задачи, вес скриптов."""

    lcp: Metric
    cls: Metric
    server: Metric
    tbt: Metric
    weight: Metric
    long_tasks: Metric
    script_weight: Metric


@dataclass(frozen=True, slots=True)
class Crux:
    """Поле CrUX: p75 четырёх метрик, категория и адрес, к которому Google их отнёс."""

    lcp: Metric
    cls: Metric
    inp: Metric
    ttfb: Metric
    category: str | None = None
    url: str | None = None


@dataclass(frozen=True, slots=True)
class SpeedRead:
    """Замер одной страницы одной стратегией: «измерена» со значениями или «не измерена» с
    причиной, видом отказа и признаками повтора и стопа; копия — сжатый JSON ответа."""

    url: str
    strategy: str
    outcome: Outcome
    reason: str = ""
    kind: Kind | None = None
    retry: bool = False
    stop: bool = False
    final_url: str | None = None
    lab: Lab | None = None
    page: Crux | None = None
    origin: Crux | None = None
    origin_fallback: bool = False
    version: str | None = None
    analyzed_at: str | None = None
    seconds: float = 0.0
    copy: bytes | None = None
