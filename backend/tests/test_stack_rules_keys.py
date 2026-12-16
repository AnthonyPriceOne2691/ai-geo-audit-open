"""Ключи параметров аудита в правилах стека: пустая подстановка `${ИМЯ:-}` у процесса-читателя —
годна (compose не падает без значения, отказ — на старте процесса); ключа читателя нет —
`required-vars`; ключ чужого процесса — `foreign-secret`. Пауза экономного режима у worker —
по тем же правилам. Стек — верный `test_stack_rules.valid()`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import params_sample
import pytest
from test_stack_rules import env, keys, put, valid

from ai_geo_audit.config import startup_checks
from ai_geo_audit.ops import stack_rules as sr

#: Ключи параметров аудита по сервисам-читателям — списки проверки старта процессов.
SERVICES: tuple[startup_checks.Process, ...] = ("api", "worker")
READERS = {
    service: sorted(n for n in startup_checks.required(service) if n.startswith("AUDIT_"))
    for service in SERVICES
}
UNLISTED = "нет переменной из списка проверки старта"
FOREIGN = "переменная из чужого списка проверки старта"


def drop(service: str, name: str) -> Callable[[dict[str, Any]], None]:
    """Снять переменную из environment сервиса."""

    def spoil(config: dict[str, Any]) -> None:
        del config["services"][service]["environment"][name]

    return spoil


def test_keys_of_each_reader_stand_with_an_empty_substitution() -> None:
    """У api — шесть ключей параметров, у worker — три: копии, запас роста и площадки профилей
    бренда; правило оценки и четыре ключа срока (Ч3.7) — у обоих; в верном стеке каждый —
    `${ИМЯ:-}`, и правила нарушений не находят."""
    assert {service: len(names) for service, names in READERS.items()} == {"api": 12, "worker": 9}
    config = valid()
    for service, names in READERS.items():
        given = config["services"][service]["environment"]
        assert {name: given[name] for name in names} == keys(*names)
    assert sr.check(config) == []


SPOILS = [
    (
        "api-без-ключа",
        drop("api", "AUDIT_COMPETITORS_MAX"),
        sr.Violation("required-vars", "api", "AUDIT_COMPETITORS_MAX", UNLISTED),
    ),
    (
        "api-без-одновременных",
        drop("api", "AUDIT_PARALLEL_MAX"),
        sr.Violation("required-vars", "api", "AUDIT_PARALLEL_MAX", UNLISTED),
    ),
    (
        "api-без-правила-оценки",
        drop("api", "AUDIT_SCORE_WEIGHTS"),
        sr.Violation("required-vars", "api", "AUDIT_SCORE_WEIGHTS", UNLISTED),
    ),
    (
        "worker-без-ключа",
        drop("worker", "AUDIT_PARALLEL_MAX"),
        sr.Violation("required-vars", "worker", "AUDIT_PARALLEL_MAX", UNLISTED),
    ),
    (
        "worker-без-паузы",
        drop("worker", params_sample.PAUSE),
        sr.Violation("required-vars", "worker", params_sample.PAUSE, UNLISTED),
    ),
    (
        "worker-без-предела-ссылок",
        drop("worker", params_sample.HREFS),
        sr.Violation("required-vars", "worker", params_sample.HREFS, UNLISTED),
    ),
    (
        "ключ-api-у-worker",
        put(env("worker"), "AUDIT_PAGE_LIMITS", "${AUDIT_PAGE_LIMITS:-}"),
        sr.Violation("foreign-secret", "worker", "AUDIT_PAGE_LIMITS", FOREIGN),
    ),
    (
        "ключ-worker-у-api",
        put(env("api"), params_sample.PAUSE, f"${{{params_sample.PAUSE}:-}}"),
        sr.Violation("foreign-secret", "api", params_sample.PAUSE, FOREIGN),
    ),
]


@pytest.mark.parametrize(
    ("spoil", "violation"), [case[1:] for case in SPOILS], ids=[case[0] for case in SPOILS]
)
def test_key_break_is_one_violation_with_its_rule(
    spoil: Callable[[dict[str, Any]], None], violation: sr.Violation
) -> None:
    """Порча места ключа — ровно одно нарушение: код правила, сервис, имя ключа и причина."""
    config = valid()
    spoil(config)
    assert sr.check(config) == [violation]
