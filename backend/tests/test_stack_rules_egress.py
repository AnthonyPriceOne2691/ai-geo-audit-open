"""Выход наружу у worker в правилах стека (A530, A531): сеть `out`, свой допуск обычных сетей у
сервиса, одна находка на сервис. Стек — верный `test_stack_rules.valid()`."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from test_stack_rules import drop, network, put, svc, valid

from ai_geo_audit.ops import stack_rules as sr

Spoil = Callable[[dict[str, Any]], None]


def join(service: str, net: str) -> Spoil:
    """Сервис — ещё и в сети `net`."""
    return lambda config: config["services"][service]["networks"].__setitem__(net, None)


def leave(service: str, net: str) -> Spoil:
    """Сервис — без сети `net`."""
    return lambda config: config["services"][service]["networks"].pop(net)


def test_a530_worker_in_data_and_out_is_clean() -> None:
    """A530: в верном стеке worker — в `data` и `out`, а `out` — обычная сеть; нарушений нет."""
    config = valid()
    assert set(config["services"]["worker"]["networks"]) == {"data", "out"}
    assert "internal" not in config["networks"]["out"]
    assert sr.check(config) == []


#: A531: поломка, сервис и ровно её нарушение — код и текст.
BREAKS = [
    ("1-out-api", join("api", "out"), "api", "segments", "обычные сети: out; положено: нет"),
    (
        "2-out-migrate",
        join("migrate", "out"),
        "migrate",
        "segments",
        "обычные сети: out; положено: нет",
    ),
    ("3-out-web", join("web", "out"), "web", "segments", "обычные сети: edge, out; положено: edge"),
    (
        "4-worker-edge",
        join("worker", "edge"),
        "worker",
        "segments",
        "обычные сети: edge, out; положено: out",
    ),
    (
        "5-worker-front",
        join("worker", "front"),
        "worker",
        "segments",
        "worker в сети front: там web и api",
    ),
    (
        "6-worker-no-out",
        leave("worker", "out"),
        "worker",
        "segments",
        "обычные сети: нет; положено: out",
    ),
    (
        "7-out-internal",
        put(network("out"), "internal", True),
        "worker",
        "internal",
        "сеть out с internal: выхода наружу нет",
    ),
    (
        "8-worker-default",
        drop(svc("worker"), "networks"),
        "worker",
        "segments",
        "обычные сети: default; положено: out",
    ),
]


@pytest.mark.parametrize(
    ("spoil", "service", "code", "why"),
    [case[1:] for case in BREAKS],
    ids=[case[0] for case in BREAKS],
)
def test_a531_each_network_break_is_one_violation_with_its_text(
    spoil: Spoil, service: str, code: str, why: str
) -> None:
    """A531: на каждую поломку сетей — ровно одно нарушение: код, сервис и текст целиком."""
    config = valid()
    spoil(config)
    assert sr.check(config) == [sr.Violation(code, service, None, why)]


@pytest.mark.parametrize(
    ("first", "second", "fix", "service", "texts"),
    [
        (
            join("web", "data"),
            join("web", "out"),
            leave("web", "data"),
            "web",
            ("web в сети data: видит базу и очередь", "обычные сети: edge, out; положено: edge"),
        ),
        (
            join("worker", "front"),
            leave("worker", "out"),
            leave("worker", "front"),
            "worker",
            ("worker в сети front: там web и api", "обычные сети: нет; положено: out"),
        ),
    ],
    ids=["web-data-then-allowance", "worker-front-then-allowance"],
)
def test_two_breaks_of_one_service_show_one_at_a_time_in_order(
    first: Spoil, second: Spoil, fix: Spoil, service: str, texts: tuple[str, str]
) -> None:
    """Две беды сетей одного сервиса — одна находка, первая по порядку; после правки первой
    выходит вторая."""
    config = valid()
    first(config)
    second(config)
    assert sr.check(config) == [sr.Violation("segments", service, None, texts[0])]
    fix(config)
    assert sr.check(config) == [sr.Violation("segments", service, None, texts[1])]


def test_ordinary_networks_are_named_in_alphabetical_order() -> None:
    """Обычные сети в тексте — по алфавиту через запятую, сколько бы их ни было."""
    config = valid()
    for net in ("zeta", "out", "alpha", "edge", "default"):
        join("api", net)(config)
    why = "обычные сети: alpha, default, edge, out, zeta; положено: нет"
    assert sr.check(config) == [sr.Violation("segments", "api", None, why)]
