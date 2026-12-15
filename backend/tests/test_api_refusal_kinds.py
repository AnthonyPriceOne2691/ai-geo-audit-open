"""Виды отказа Ч2.3 (A1200, A1218): `conflict`, `rejected` и `too-many-changes` — строки `KINDS` и
образцы `contracts/api-refusals.json`; ответ договора несёт `reasons` у `rejected` и свой
`Retry-After` у `too-many-changes`. Ответы сервиса по образцам — A1195, A1196 (справочник) и A1216
(предел); образцы прочих видов судит A43 `test_api_health.py`: вместе — каждый образец файла.
"""

from __future__ import annotations

import json
import re

import api_probes as probes
from fastapi import FastAPI
from reference_http_sample import CONFLICT, REJECTED, TOO_MANY

from ai_geo_audit.api import contract

#: Виды Ч2.3: код, `retry`, текст — литералами спеки.
NEW = {
    "conflict": (409, False, CONFLICT),
    "rejected": (400, False, REJECTED),
    "too-many-changes": (429, True, TOO_MANY),
}


def test_a1200_new_kinds_are_in_code_and_in_the_samples() -> None:
    """A1200, A1218: три вида — в `KINDS` и в разделе `samples` файла договора, кодом, признаком
    повтора и текстом спеки; набор видов кода по-прежнему равен набору образцов (A43)."""
    ids = {s["id"] for s in probes.SAMPLES["samples"]} - {"health-ok"}
    assert set(contract.KINDS) == ids
    in_code = {
        k: (contract.KINDS[k].status, contract.KINDS[k].retry, contract.KINDS[k].detail)
        for k in NEW
    }
    assert in_code == NEW
    samples = {
        k: (
            probes.sample(k)["status"],
            probes.sample(k)["body"]["retry"],
            probes.sample(k)["body"]["detail"],
        )
        for k in NEW
    }
    assert samples == NEW
    assert [probes.sample(k)["body"]["kind"] for k in NEW] == list(NEW)


def test_a1200_rejected_sample_names_its_reasons_and_conflict_is_plain() -> None:
    """A1200: у образца `rejected` — `reasons` с ключами `field` и `text` и `reasons_item_keys`; у
    `conflict` — общая форма без заголовков сверх `content-type`, причин нет."""
    rejected, conflict = probes.sample("rejected"), probes.sample("conflict")
    assert rejected["reasons_item_keys"] == ["field", "text"]
    assert [sorted(item) for item in rejected["body"]["reasons"]] == [["field", "text"]]
    assert conflict["headers"] == {"content-type": "application/json"}
    assert set(conflict["body"]) == {"detail", "kind", "retry"}


def test_a1218_too_many_changes_sample_has_a_retry_after_pattern() -> None:
    """A1218: у образца `too-many-changes` — `retry-after` и шаблон его значения: целые секунды
    от 1; признака доступа нет — это не отказ входа."""
    sample = probes.sample("too-many-changes")
    pattern = sample["header_patterns"]["retry-after"]
    assert "x-access-refusal" not in sample["headers"]
    assert sample["headers"]["retry-after"] == "1800"
    fits = [bool(re.fullmatch(pattern, value)) for value in ("1", "3600", "0", "-1", "1.5", "")]
    assert fits == [True, True, False, False, False, False]


def test_a1200_refusal_response_carries_reasons_in_order() -> None:
    """A1200: ответ `rejected` — общая форма и `reasons` в том порядке, что дал вызывающий; у
    видов без причин ключа `reasons` нет."""
    reasons = [{"field": None, "text": "вторая"}, {"field": None, "text": "первая"}]
    answer = contract.refusal_response("rejected", reasons=reasons)
    plain = contract.refusal_response("conflict")
    assert (answer.status_code, json.loads(answer.body)) == (
        400,
        {"detail": REJECTED, "kind": "rejected", "retry": False, "reasons": reasons},
    )
    assert json.loads(plain.body) == {"detail": CONFLICT, "kind": "conflict", "retry": False}


async def test_a1218_refusal_with_its_own_retry_after_goes_out_as_given() -> None:
    """A1218: `Refusal("too-many-changes")` с заголовком `Retry-After` маршрута — 429, тело
    образца, `Retry-After` — то число, что дал маршрут, а не пауза `busy`; `Refusal("rejected")`
    с причинами — 400 с `reasons`."""
    app = FastAPI()
    app.add_exception_handler(contract.HTTPException, contract.on_http_exception)

    @app.get("/limit")
    async def limit() -> None:
        raise contract.Refusal("too-many-changes", headers={"Retry-After": "17"})

    @app.get("/rejected")
    async def rejected() -> None:
        raise contract.Refusal("rejected", reasons=[{"field": None, "text": "одна"}])

    async with probes.client(app) as http:
        limited = await http.get("/limit")
        refused = await http.get("/rejected")
    assert (limited.status_code, limited.headers["retry-after"]) == (429, "17")
    assert limited.json() == {"detail": TOO_MANY, "kind": "too-many-changes", "retry": True}
    assert (refused.status_code, refused.json()["reasons"]) == (
        400,
        [{"field": None, "text": "одна"}],
    )


def test_a1200_a43_and_this_file_together_judge_every_sample() -> None:
    """A1200: A43 `test_api_health.py` судит образцы, кроме видов Ч2.3; виды Ч2.3 этот файл и
    маршрутные примеры конфликта, причин и предела — вместе каждый образец файла."""
    from test_api_health import CH23_KINDS

    assert set(CH23_KINDS) == set(NEW)
