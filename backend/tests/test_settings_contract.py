"""Образцы ответов настроек и ключей — `contracts/api-settings.json` (A1884): экран пишется по ним,
не дожидаясь слияния, поэтому живой ответ обязан совпасть с образцом по форме: те же ключи на
каждом уровне, те же виды значений. Значений ключей в образцах нет: подсказка и отпечаток —
выдуманные.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import dbtools
import masterkeys
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    KEYS,
    LOCALES,
    PARALLEL,
    RULE,
    RULE_TWO,
    SETTINGS,
    WORDS,
    Api,
    accounts,
    api,
    folk,
    hashes,
    people,
    raw_version,
    seed_key,
    three,
)
from sqlalchemy.ext.asyncio import AsyncEngine

SAMPLES = {
    sample["id"]: sample
    for sample in json.loads((dbtools.ROOT / "contracts" / "api-settings.json").read_text("utf-8"))[
        "samples"
    ]
}
#: Образец → метод и путь маршрута.
ROUTES = {
    "settings": ("GET", SETTINGS),
    "settings-invalid": ("GET", SETTINGS),
    "audits-parallel-written": ("POST", PARALLEL),
    "audit-locales-written": ("POST", LOCALES),
    "score-rule-written": ("POST", RULE),
    "keys": ("GET", KEYS),
    "key-set": ("POST", "/api/keys/{name}"),
    "key-dropped": ("POST", "/api/keys/{name}/drop"),
}


def form(value: Any) -> Any:
    """Форма значения: ключи и виды, без самих значений; список — формы элементов без повторов."""
    if isinstance(value, dict):
        return {key: form(item) for key, item in value.items()}
    if isinstance(value, list):
        seen: list[Any] = []
        for item in map(form, value):
            seen += [] if item in seen else [item]
        return seen
    return type(value).__name__


def test_a1884_the_file_names_every_answer_and_no_key_value() -> None:
    """A1884: образцов — ровно по списку, у каждого свой маршрут и код 200; полей `value` и
    `password` у ключей нет; слова ключей и их порядок — реестра."""
    assert {name: (s["method"], s["path"], s["status"]) for name, s in SAMPLES.items()} == {
        name: (*route, 200) for name, route in ROUTES.items()
    }
    items = SAMPLES["keys"]["body"]["items"]
    assert [(item["name"], item["word"]) for item in items] == WORDS
    shown = [*items, SAMPLES["key-set"]["body"]["key"], SAMPLES["key-dropped"]["body"]["key"]]
    assert [item for item in shown if {"value", "password"} & set(item)] == []


async def test_a1884_the_answers_have_the_form_of_the_samples(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    master_file: masterkeys.MasterFile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1884: ответы примеров — чтение настроек с записанными и с негодным числом, правка числа,
    списка и правила оценки, чтение ключей во всех трёх состояниях, запись и снятие — по форме
    своих образцов."""
    gone = masterkeys.write(tmp_path / "gone.key", [masterkeys.line()])
    masterkeys.use(monkeypatch, gone)
    lost = masterkeys.marker()
    await api.set_key(None, lost, name="pagespeed")
    masterkeys.use(monkeypatch, master_file.path)
    found = {
        "audits-parallel-written": await api.parallel(0, 5),
        "audit-locales-written": await api.locales(0, [["DE", "de"], ["US", "en"]]),
        "score-rule-written": await api.rule(0, RULE_TWO),
        "settings": await api.get(SETTINGS, "m"),
        "key-set": await api.set_key(None, masterkeys.marker()),
        "keys": await api.get(KEYS, "a"),
    }
    seen = (await api.key())["fingerprint"]
    found["key-dropped"] = await api.drop_key(seen)
    await raw_version("audits_parallel", 2, 50)
    found["settings-invalid"] = await api.get(SETTINGS, "m")
    assert set(found) == set(SAMPLES)
    assert {name: answer.status_code for name, answer in found.items()} == dict.fromkeys(found, 200)
    for name, answer in found.items():
        assert form(answer.json()) == form(SAMPLES[name]["body"]), name
