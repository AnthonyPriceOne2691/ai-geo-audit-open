"""Правила техники в реестре: код строки справочника, уровень, суждение и имена порогов (Ч5.4,
п. 1). Набор страниц — умолчание правила, `indexable` (Ч5.2б). Боевой реестр собирает
`checks/registry.py`."""

from __future__ import annotations

from typing import Final

from ai_geo_audit.checks.rules import Level, Rule
from ai_geo_audit.checks.rules_tech import speed

RULES: Final[tuple[Rule, ...]] = (
    Rule("9", Level.PAGE, speed.vitals, ("lcp_error_s", "cls_error", "inp_error_ms")),
    Rule("10", Level.PAGE, speed.response, ("ttfb_error_s",)),
    Rule("11", Level.PAGE, speed.weight, ("weight_norm_mb", "weight_error_mb")),
    Rule("8.4", Level.PAGE, speed.javascript, ("tbt_error_ms", "scripts_error_mb")),
)
