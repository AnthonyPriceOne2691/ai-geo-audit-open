"""Строки скорости Ч4.8 словарями и пороги «Обозначений» спеки Ч5.4 — для тестов правил `9`, `10`,
`11`, `8.4`. Без утверждений: строки, пороги и вызов движка берут тесты.

Форма — поля `SpeedRead` Ч4.8а (пара П1 спеки Ч5.4): исход, причина, лаборатория, поле страницы
и сайта; у метрики — значение и примечание. Примечания — слова-заглушки, не тексты Ч4.8.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from typing import Any

from checks_sample import StubSupplier, check_row

from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.verdict import Finding

Facts = Mapping[str, object]

FIELD_KEYS = ("lcp", "cls", "inp", "ttfb")
LAB_KEYS = ("lcp", "cls", "server", "tbt", "weight", "long_tasks", "script_weight")
#: Примечания «нет значения» — заглушки.
NO_PAGE = "заглушка: нет поля страницы"
NO_SITE = "заглушка: нет поля сайта"
NO_LAB = "заглушка: нет лаборатории"
#: Пороги теста — «Обозначения» спеки Ч5.4: значение и единица; не нормы.
LIMITS: dict[str, tuple[str, str]] = {
    "lcp_error_s": ("3.3", "s"),
    "cls_error": ("0.15", "number"),
    "inp_error_ms": ("430", "ms"),
    "ttfb_error_s": ("1.1", "s"),
    "weight_norm_mb": ("6", "mb"),
    "weight_error_mb": ("9", "mb"),
    "tbt_error_ms": ("370", "ms"),
    "scripts_error_mb": ("1", "mb"),
}
#: Имена порогов правил — по таблице «Правила» спеки.
NAMES: dict[str, tuple[str, ...]] = {
    "9": ("lcp_error_s", "cls_error", "inp_error_ms"),
    "10": ("ttfb_error_s",),
    "11": ("weight_norm_mb", "weight_error_mb"),
    "8.4": ("tbt_error_ms", "scripts_error_mb"),
}


def metric(value: object = None, note: str = "") -> dict[str, object]:
    """Метрика строки: значение или «нет» с примечанием."""
    return {"value": value, "note": note}


def _part(keys: tuple[str, ...], values: Mapping[str, object], note: str) -> dict[str, object]:
    return {key: metric(values[key]) if key in values else metric(note=note) for key in keys}


def measured(
    page: Mapping[str, object] | None = None,
    origin: Mapping[str, object] | None = None,
    lab: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """С(…): строка «измерена» с перечисленными значениями, прочие — «нет» с примечанием."""
    return {
        "outcome": "measured",
        "reason": "",
        "page": _part(FIELD_KEYS, page or {}, NO_PAGE),
        "origin": _part(FIELD_KEYS, origin or {}, NO_SITE),
        "lab": _part(LAB_KEYS, lab or {}, NO_LAB),
        "origin_fallback": False,
    }


def failed(
    reason: str,
    page: Mapping[str, object] | None = None,
    origin: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """НИ(причина): строка «не измерена»; поле CrUX — если дано (у Ч4.8 оно бывает и тут)."""
    return {
        "outcome": "failed",
        "reason": reason,
        "page": None if page is None else _part(FIELD_KEYS, page, NO_PAGE),
        "origin": None if origin is None else _part(FIELD_KEYS, origin, NO_SITE),
        "lab": None,
        "origin_fallback": False,
    }


def speed(**strategies: object) -> dict[str, object]:
    """Факты страницы с ключом `speed`: стратегии по порядку аргументов."""
    return {"speed": strategies}


def speed_row(code: str, **limits: str) -> CheckRow:
    """Строка `code` с порогами теста — строка `92` Ф5 с иным кодом; `limits` — свои значения по
    имени."""
    params: list[dict[str, Any]] = [
        {"name": name, "value": Decimal(limits.get(name, LIMITS[name][0])), "unit": LIMITS[name][1]}
        for name in NAMES[code]
    ]
    return replace(check_row("92", params=params), code=code)


def judged(code: str, facts: Facts | None, **limits: str) -> Finding:
    """Вывод страницы `/p` по правилу `code` боевого реестра: `evaluate` над `StubSupplier`."""
    row = speed_row(code, **limits)
    verdict = evaluate(row, rules=RULES, facts=StubSupplier([("/p", facts)]), marks={})
    return verdict.pages[0].finding
