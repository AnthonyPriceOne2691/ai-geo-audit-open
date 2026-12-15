"""Маршрут формы создания `GET /api/audit-form` (Ч3.11; A1400–A1402, A1405, A1429): ответ `form`
трём ролям с пропусками учёток Ч1.9, отказ `too-many-sets` — образцом договора, негодные пары —
`null` при 200, без пропуска и с другим методом формы нет, ключ пределов не задан — сбой `internal`,
а не отказ создания. Снимок, счёт наборов и журнал ядра судит `test_audits_form.py`.
"""

from __future__ import annotations

import json

import authtools
import params_sample
import pytest
from api_probes import client
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from params_sample import ONE
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_create import PAIRS, arrange, execute
from test_audits_form import (
    LIST_MOST,
    as_locales,
    builtin,
    expected_limits,
    many_sets,
    three_sets,
)
from test_sets_models import NAME, OTHER

from ai_geo_audit.access.models import User
from ai_geo_audit.api import contract
from ai_geo_audit.api.app import create_app
from ai_geo_audit.audits import form
from ai_geo_audit.logs import setup as log_setup

PATH = "/api/audit-form"


async def test_a1400_the_form_for_every_role(
    committed: AsyncEngine,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1400, A1404: `pu`, `pm`, `pa` — 200 и одна форма: встроенный, «А» версии 2, «Б» версии 1,
    «В» только в архиве — нет; пары по порядку настройки, пределы — из настроек и констант;
    `crawl` — `false` у Юзера, `true` у Руководителя и Админа; `Cache-Control: no-store`. Временный
    пароль — `change-password`."""
    first, second = await three_sets(committed)
    common = {
        "sets": [
            await builtin(),
            {"id": first, "name": NAME, "description": "", "version": 2},
            {"id": second, "name": OTHER, "description": "Сайт целиком", "version": 1},
        ],
        "locales": as_locales(PAIRS),
        "limits": expected_limits(ONE),
    }
    async with client(create_app()) as http:
        flagged = await http.get(PATH, headers=authtools.pass_of(accounts["n"]))
        found = {
            who: await http.get(PATH, headers=authtools.pass_of(accounts[who])) for who in "uma"
        }
    assert authtools.refused(flagged, "change-password") == []
    assert {who: (r.status_code, r.json()) for who, r in found.items()} == {
        "u": (200, common | {"crawl": False}),
        "m": (200, common | {"crawl": True}),
        "a": (200, common | {"crawl": True}),
    }
    assert [r.headers["cache-control"] for r in found.values()] == ["no-store"] * 3


async def test_a1401_too_many_sets_is_the_sample_of_the_contract(
    committed: AsyncEngine,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1401: действующих наборов 201 — 409 `too-many-sets` образцом договора: ни наборов, ни пар в
    ответе; текст вида — слова ядра с числом `FORM_SETS`."""
    await many_sets(committed, LIST_MOST + 1)
    async with client(create_app()) as http:
        found = await http.get(PATH, headers=authtools.pass_of(accounts["u"]))
    assert authtools.refused(found, "too-many-sets") == []
    said = contract.KINDS["too-many-sets"].detail
    assert said == form.TOO_MANY_SETS.format(LIST_MOST)


async def test_a1402_unfit_pairs_are_null_and_the_answer_is_200(
    committed: AsyncEngine,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1402: пар в настройке нет — `[]`; записаны в обход проверки негодным значением — `null`,
    ответ 200, значения в нём нет."""
    await arrange(committed, locales=False)
    raw = "INSERT INTO setting_versions (name, version, value) VALUES ($1, 1, $2::jsonb)"
    sent = authtools.pass_of(accounts["u"])
    async with client(create_app()) as http:
        empty = await http.get(PATH, headers=sent)
        await execute(raw, "audit_locales", json.dumps("НЕ-ДЛЯ-ОТВЕТА"))
        unfit = await http.get(PATH, headers=sent)
    assert (empty.status_code, empty.json()["locales"]) == (200, [])
    assert (unfit.status_code, unfit.json()["locales"]) == (200, None)
    assert "НЕ-ДЛЯ-ОТВЕТА" not in unfit.text


async def test_a1405_no_pass_and_post_are_refused(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
) -> None:
    """A1405: без пропуска — 403 `signed-out`; `POST /api/audit-form` вошедшего — 405. Записей нет —
    обход GET `test_api_walks.py` (A658)."""
    async with client(create_app()) as http:
        out = await http.get(PATH)
        posted = await http.post(PATH, headers=authtools.pass_of(accounts["a"]), json={})
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(posted, "method-not-allowed") == []


async def test_a1429_an_unset_limits_key_is_internal(
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A1429: ключ пределов не задан — сбой `internal` договора, не 400 `audit-refused`: имени ключа
    в ответе нет, в журнале — одна строка `form-limits` с ним."""
    params_sample.unset(monkeypatch, "AUDIT_PAGE_LIMITS")
    app = create_app()
    log_setup.setup_logging(fmt="json")
    async with client(app) as http:
        found = await http.get(PATH, headers=authtools.pass_of(accounts["m"]))
    assert authtools.refused(found, "internal") == []
    assert "AUDIT_PAGE_LIMITS" not in found.text
    records = authtools.json_records(capsys.readouterr().err)
    said = [r["message"] for r in records if r.get("event") == "form-limits"]
    assert said == ["пределы формы: не задан `AUDIT_PAGE_LIMITS`"]
