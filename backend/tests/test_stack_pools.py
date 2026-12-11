"""Правило `db-connections` (A511) над выводом `docker compose config --no-interpolate`: соединения
процессов по копиям против `max_connections` с запасом 6 — 3 суперпользователя и 3 выката.

Конфиги — верный слитый стек `test_stack_prod.prod()` (с наложением, `max_connections=50`) и верный
основной `test_stack_rules.valid()` с одной поломкой; причина и отказ сверяются целиком. Копии
worker — из набора фикстуры (`params_sample`), счёт — от констант; рост до предела одновременных —
страж `test_stack_pools_growth.py`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import params_sample
import pytest
from test_stack_prod import prod
from test_stack_rules import env, put, svc, valid

from ai_geo_audit.ops import stack_pools as pools
from ai_geo_audit.ops import stack_rules as sr

#: Копии worker верного стека — умолчание одновременных набора (`test_stack_rules.WORKER`).
COPIES = params_sample.ONE.parallel_default
#: Счёт верного слитого стека: api 1 × (5 + 5), worker — копии × (2 + 1), migrate 1, здоровье 1.
PARTS = {"api": 10, "worker": COPIES * 3, "migrate": 1, "здоровье": 1}


def tally(config: dict[str, Any]) -> pools.Tally:
    return pools.tally(sr.parse(config))


def test_a511_stack_as_in_the_repository_fits_with_room() -> None:
    """A511 (1): как в репозитории — api 1 × (5 + 5), worker — копии набора × (2 + 1), migrate 1,
    здоровье api 1, `max_connections=50`: нарушений нет, сумма — в пределе 44 (50 − 3 − 3)."""
    config = prod()
    found = tally(config)
    assert (found, found.room) == ((sum(PARTS.values()), 50, PARTS), 44)
    assert sr.check(config, prod=True) == []


@pytest.mark.parametrize("as_list", [False, True], ids=["отображением", "списком"])
def test_a511_pool_above_the_room_is_one_violation_naming_the_parts(as_list: bool) -> None:
    """A511 (2): у api `DB_POOL_SIZE: "60"` — одно нарушение `db-connections`: части названы, чисел
    счёта в строке нет (из них выводятся копии worker); счёт — у `tally`. Окружение списком
    «ИМЯ=…», как в слитом выводе с наложением (L313), — то же."""
    config = prod()
    put(env("api"), "DB_POOL_SIZE", "60")(config)
    if as_list:
        api = config["services"]["api"]
        api["environment"] = [f"{name}={value}" for name, value in api["environment"].items()]
    why = "сумма пулов больше max_connections минус запас; части: api, worker, migrate, здоровье"
    assert sr.check(config, prod=True) == [sr.Violation("db-connections", None, None, why)]
    assert tally(config) == (67 + COPIES * 3, 50, PARTS | {"api": 65})


@pytest.mark.parametrize(("extra", "red"), [(0, False), (1, True)], ids=["44", "45"])
def test_a511_sum_at_the_room_is_not_a_violation(extra: int, red: bool) -> None:
    """A511, граничные случаи (L53): worker — в копиях предела одновременных набора; запас пула api
    доводит сумму ровно до 44 — не нарушение, до 45 — нарушение."""
    config = prod()
    copies = params_sample.ONE.parallel_max
    put(svc("worker"), "deploy", {"replicas": copies})(config)
    put(env("api"), "DB_MAX_OVERFLOW", str(44 - (5 + copies * 3 + 2) + extra))(config)
    assert tally(config).used == 44 + extra
    assert [v.code for v in sr.check(config, prod=True)] == (["db-connections"] if red else [])


def test_a511_without_the_overlay_postgres_default_is_100() -> None:
    """A511 (4): без наложения `max_connections` не задан — по умолчанию Postgres 100: нарушений
    нет."""
    config = valid()
    found = tally(config)
    assert (found.most, found.room) == (100, 94)
    assert sr.check(config) == []


@pytest.mark.parametrize(
    ("change", "parts", "most"),
    [
        (put(svc("db"), "command", "postgres -c max_connections=60"), PARTS, 60),
        (put(svc("api"), "deploy", {"replicas": 2}), PARTS | {"api": 20, "здоровье": 2}, 50),
        (put(env("worker"), "DB_TASK_POOL_SIZE", "4"), PARTS | {"worker": COPIES * 5}, 50),
        (
            put(svc("db"), "command", "postgres -c shared_buffers=128MB -c max_connections=60"),
            PARTS,
            60,
        ),
    ],
    ids=["команда-строкой", "две-копии-api", "пул-задачи", "другой-флаг-c"],
)
def test_a511_counts_follow_the_command_copies_and_the_task_pool(
    change: Callable, parts: dict[str, int], most: int
) -> None:
    """A511, граничные случаи (L53): команда db строкой, как в файле; копии api — и копии проверки
    здоровья; пул задачи worker — из его окружения, запас задачи — `TASK_MAX_OVERFLOW`; другой
    `-c` рядом с пределом — предел тот же (пара `-c` и `max_connections=` — оба условия)."""
    config = prod()
    change(config)
    assert tally(config) == (sum(parts.values()), most, parts)


SHELL = "сервис db: command не делится на слова оболочки"
SHAPE = "сервис db: max_connections незнакомой формы"
REFUSALS = [
    (put(env("api"), "DB_POOL_SIZE", "${X}"), "DB_POOL_SIZE у api — не число"),
    (put(env("worker"), "DB_TASK_POOL_SIZE", "two"), "DB_TASK_POOL_SIZE у worker — не число"),
    (
        put(svc("worker"), "deploy", {"replicas": str(COPIES)}),
        "deploy.replicas у worker — не число",
    ),
    (put(svc("worker"), "deploy", {"replicas": True}), "deploy.replicas у worker — не число"),
    (put(svc("worker"), "deploy", 2), "deploy.replicas у worker — не число"),
    (
        put(svc("db"), "command", ["postgres", "-c", "max_connections=${MAX}"]),
        "max_connections у db — не число",
    ),
    (put(svc("db"), "command", "postgres -c max_connections=50 -c max_connections=60"), SHAPE),
    (put(svc("db"), "command", ["postgres", "--max_connections=50"]), SHAPE),
    (put(svc("db"), "command", 'postgres -c "max_connections=50'), SHELL),
]
REFUSAL_IDS = [
    "пул-ссылкой",
    "пул-задачи-словом",
    "копии-строкой",
    "копии-да",
    "раздел-числом",
    "предел-ссылкой",
    "предел-дважды",
    "предел-флагом",
    "кавычка",
]


@pytest.mark.parametrize(("spoil", "reason"), REFUSALS, ids=REFUSAL_IDS)
def test_a511_number_unknown_until_the_server_is_refused(spoil: Callable, reason: str) -> None:
    """A511 (5): у api `DB_POOL_SIZE: "${X}"` — отказ правила «DB_POOL_SIZE у api — не число», а не
    «нарушений нет» (L52); так же — пул задачи словом, копии не числом, раздел `deploy` не
    словарём, предел ссылкой, дважды, флагом и команда, которую не разделить на слова оболочки:
    строка отказа целиком, код 2."""
    config = prod()
    spoil(config)
    assert sr.run(json.dumps(config), prod=True) == (2, [f"отказ: {reason}"])
