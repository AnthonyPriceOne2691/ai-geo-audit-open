"""Страж ёмкости пулов (A925) и флаг роста правил стека. Рост — `--growth N` за `--prod`, N — предел
одновременных аудитов из файла сервера: правило `db-connections` считает worker не меньше чем в N
копиях. Рост до предела набора помещается в предел базы с запасом; первый рост, что не помещается,
— одно нарушение без чисел счёта. Наборы — условные (`params_sample`); стек — верный слитый
`test_stack_prod.prod()`: api 1 × (5 + 5), migrate 1, здоровье api 1, worker — копии × (2 + 1),
`max_connections=50`, запас 6.
"""

from __future__ import annotations

import json
from dataclasses import replace

import params_sample
import pytest
from test_stack_prod import prod, run_main
from test_stack_rules import put, svc

from ai_geo_audit.ops import stack_pools as pools
from ai_geo_audit.ops import stack_rules as sr

#: Соединения стека без worker и соединения одной копии worker — как в `test_stack_pools.PARTS`.
FIXED = {"api": 10, "migrate": 1, "здоровье": 1}
PER_COPY = 3
ROOM = 50 - pools.RESERVE
#: Первый рост, при котором сумма больше предела базы с запасом.
OVER = (ROOM - sum(FIXED.values())) // PER_COPY + 1
WHY = "сумма пулов больше max_connections минус запас; части: api, worker, migrate, здоровье"
REFUSED = "отказ: флаги — только --prod или --prod --growth N\n"


def tally(growth: int | None, replicas: int | None = None) -> pools.Tally:
    """Счёт верного слитого стека с ростом `growth`; `replicas` — копии worker в наложении."""
    config = prod()
    if replicas is not None:
        put(svc("worker"), "deploy", {"replicas": replicas})(config)
    return pools.tally(replace(sr.parse(config), growth=growth))


@pytest.mark.parametrize("sample", [params_sample.ONE, params_sample.TWO], ids=["ONE", "TWO"])
def test_a925_growth_to_the_ceiling_fits_the_room(sample: params_sample.Sample) -> None:
    """A925: рост до предела одновременных набора — worker в счёте копиями предела, сумма не
    больше 44 (50 − 3 − 3), нарушений нет."""
    found = tally(sample.parallel_max)
    assert found.parts == FIXED | {"worker": sample.parallel_max * PER_COPY}
    assert (found.used <= found.room, found.room) == (True, ROOM)
    assert sr.check(prod(), prod=True, growth=sample.parallel_max) == []


def test_a925_first_growth_beyond_the_room_is_one_violation_without_numbers() -> None:
    """A925: первый рост, при котором сумма больше 44, — одно нарушение `db-connections`: части
    названы, чисел счёта нет (из них выводится рост); на единицу меньше — нарушений нет."""
    assert sr.check(prod(), prod=True, growth=OVER - 1) == []
    found = sr.check(prod(), prod=True, growth=OVER)
    assert found == [sr.Violation("db-connections", None, None, WHY)]


def test_a925_growth_flag_reaches_the_pool_rule(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A925 входом модуля, как зовёт выкат: `--prod --growth N` — рост доходит до правила пулов:
    N, что не помещается, — код 1 и строка нарушения без чисел; на единицу меньше — код 0."""
    text = json.dumps(prod())
    code, out = run_main(monkeypatch, capsys, text, "--prod", "--growth", str(OVER))
    assert (code, out.splitlines()[:-1]) == (1, [f"db-connections: стек — {WHY}"])
    code, out = run_main(monkeypatch, capsys, text, "--prod", "--growth", str(OVER - 1))
    assert (code, out.splitlines()[:-1]) == (0, [])


@pytest.mark.parametrize(
    ("replicas", "growth", "copies"),
    [(OVER - 1, 1, OVER - 1), (1, OVER - 1, OVER - 1), (OVER - 1, None, OVER - 1), (0, None, 0)],
    ids=["копий-больше", "рост-больше", "без-роста", "ноль-копий"],
)
def test_growth_is_the_floor_of_worker_copies_only(
    replicas: int, growth: int | None, copies: int
) -> None:
    """Рост — нижняя граница копий worker: копий в наложении больше — счёт по ним; без роста — как
    было, и ноль копий — ноль; копии api и проверки здоровья от роста не зависят."""
    assert tally(growth, replicas).parts == FIXED | {"worker": copies * PER_COPY}


@pytest.mark.parametrize(
    "argv",
    [
        ["--growth", str(OVER)],
        ["--growth", str(OVER), "--prod"],
        ["--prod", "--growth"],
        ["--prod", "--growth", "0"],
        ["--prod", "--growth", f"0{OVER}"],
        ["--prod", "--growth", f"-{OVER}"],
        ["--prod", "--growth", "два"],
        ["--prod", "--growth", str(OVER), "--prod"],
    ],
    ids=["без-prod", "prod-после", "без-числа", "ноль", "ведущий-ноль", "минус", "слово", "лишний"],
)
def test_growth_flag_of_another_form_is_refused(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    """Рост — только за `--prod`, целым больше нуля цифрами без ведущего нуля; иное — отказ кодом
    2 одной строкой, а не правила без роста."""
    code, out = run_main(monkeypatch, capsys, json.dumps(prod()), *argv)
    assert (code, out) == (2, REFUSED)
