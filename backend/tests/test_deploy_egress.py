"""Скрипт выката и сеть `out` (Ч4.1б): `up` на файле, где у api сеть `out`, — отказ шага правил
`--prod` в образе до разового старта (A536 (2)). Ответ правил подставному исполнителю — запись
`deploy_records`; что она — настоящий ответ модуля правил на боевой модели стека с этой поломкой,
держит свой тест: запись не отстанет от правила. Машина — подставной исполнитель; без Docker и без
сети."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import deploy_records as rec
import params_sample
import pytest
from test_deploy_raise import stack_ctx
from test_deploy_up import GOOD, RUNS, refusal, starts
from test_stack_prod import prod, run_main
from test_stack_rules_egress import join

#: Строка правила `segments` о сети `out` у api — та, что в записи ответа правил.
OUT_AT_API = "segments: сервис api — обычные сети: out; положено: нет"


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    return stack_ctx(tmp_path, monkeypatch)


def test_a536_up_refuses_out_at_api_at_the_prod_rules_before_the_start(ctx: Any) -> None:
    """A536 (2): в файле у api сеть `out` — `up` отказывает на шаге правил `--prod` строкой правила
    `segments`, до разового старта: стартов нет, машину он только читал, кроме скачивания образов
    и контейнера правил."""
    ctx.runner.answers["rules"] = (1, rec.RULES_OUT_AT_API)
    said = refusal(ctx, *GOOD, machine=True, allow=RUNS)
    assert said == f"правила --prod в образе: {OUT_AT_API}"
    assert starts(ctx) == []


def test_a536_rules_record_is_the_module_answer_on_out_at_api(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A536 (2): запись ответа правил — настоящий вывод модуля с `--prod` и запасом роста выката на
    боевой модели стека, где у api сеть `out`; правило сменит текст или счёт — запись краснеет."""
    config = prod()
    join("api", "out")(config)
    growth = str(params_sample.ONE.parallel_max)
    found = run_main(monkeypatch, capsys, json.dumps(config), "--prod", "--growth", growth)
    assert found == (1, rec.RULES_OUT_AT_API)
    assert rec.RULES_OUT_AT_API.splitlines()[0] == OUT_AT_API
