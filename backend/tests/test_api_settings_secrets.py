"""Значений ключей и паролей нет нигде, кроме тела запроса и шифротекста (A1878): ни в телах и
заголовках ответов, ни в журнале действий, ни в журнале процесса — json и текстом, — ни в `repr`
схем тела, ни в строках мастер-ключа наружу. Путь — удачи, повторы, отказы и сбой внутри правки:
трассировка сбоя — самое вероятное место утечки.
"""

from __future__ import annotations

import json

import authtools
import entrytools
import httpx
import masterkeys
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import journal
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    Api,
    accounts,
    folk,
    forget_windows,
    hashes,
    key_rows,
    people,
    three,
)

from ai_geo_audit.access import journal as journal_module
from ai_geo_audit.access.models import User
from ai_geo_audit.api.keys import DropForm, KeyForm
from ai_geo_audit.logs import setup as log_setup


async def failing(*args: object, **kwargs: object) -> None:
    raise RuntimeError("подмена: журнал")


async def walked(api: Api, marks: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> list:
    """Удачи, повтор, отказы значения, схемы, знака и пароля, сбой журнала, снятие и чтение."""
    first, second, wrong = marks["first"], marks["second"], marks["wrong"]
    answers = [await api.set_key(None, first)]
    seen = answers[0].json()["key"]["fingerprint"]
    answers += [
        await api.set_key(None, first),
        await api.set_key(None, second),
        await api.set_key(seen, second, password=wrong),
        await api.set_key(seen, marks["spaced"]),
        await api.set_key(seen, marks["long"], password=wrong),
        await api.set_key(seen, second, password=marks["long-password"]),
        await api.drop_key(seen, password=wrong),
        await api.set_key(seen, second, name="nope", password=wrong),
    ]
    forget_windows()
    with monkeypatch.context() as broken:
        broken.setattr(journal_module, "write", failing)
        answers.append(await api.set_key(seen, second))
    answers += [
        await api.set_key(seen, second),
        await api.get("/api/keys", "a"),
        await api.parallel(0, 4),
    ]
    latest = (await api.key())["fingerprint"]
    return [*answers, await api.drop_key(latest)]


@pytest.mark.parametrize("fmt", ["json", "text"])
async def test_a1878_no_value_leaves_the_request_body(
    folk: dict[str, User],  # noqa: F811 -- фикстура
    master_file: masterkeys.MasterFile,
    redis_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fmt: str,
) -> None:
    """A1878: метки — в значениях ключей, паролях и строке мастер-ключа; все ответы и журналы пути —
    ни одной метки; журнал процесса при этом не пуст: сбой внутри правки записан."""
    marks = {
        "first": masterkeys.marker(),
        "second": masterkeys.marker(),
        "wrong": masterkeys.marker(24),
        "spaced": f"{masterkeys.marker()} x",
        "long": masterkeys.marker(2000),
        "long-password": masterkeys.marker(1999),
    }
    app = authtools.app()
    log_setup.setup_logging(fmt=fmt)  # type: ignore[arg-type]
    capsys.readouterr()
    async with entrytools.running(app) as http:
        answers: list[httpx.Response] = await walked(Api(http, folk), marks, monkeypatch)
    said, entries = capsys.readouterr().err, repr(await journal())
    codes = [answer.status_code for answer in answers]
    assert codes == [200, 200, 409, 422, 400, 422, 422, 422, 404, 500, 200, 200, 200, 200]
    assert "подмена: журнал" in said
    outside = "\n".join(f"{answer.text} {dict(answer.headers)}" for answer in answers)
    secrets = [*(mark[:30] for mark in marks.values()), authtools.P, *master_file.lines]
    places = {"ответы": outside, "журнал процесса": said, "журнал действий": entries}
    found = {
        where: [n for n, s in enumerate(secrets) if s in text] for where, text in places.items()
    }
    assert found == {"ответы": [], "журнал процесса": [], "журнал действий": []}
    ciphertexts = [row[4] for row in (await key_rows()).values()]
    assert [c for c in ciphertexts if c in outside + said + entries] == []


def test_a1878_the_body_schemas_hide_the_value_and_the_password() -> None:
    """A1878: `repr` и `str` схем тела, их JSON и текст ошибки проверки — без значения и пароля."""
    value, password = masterkeys.marker(), masterkeys.marker(24)
    body = {"expected": None, "value": value, "password": password}
    forms = [KeyForm.model_validate(body), DropForm(expected=None, password=password)]
    shown = " ".join(f"{form!r} {form} {form.model_dump_json()}" for form in forms)
    assert [part for part in (value, password) if part in shown] == []
    assert forms[0].value.get_secret_value() == value  # type: ignore[union-attr]
    assert json.loads(forms[1].model_dump_json())["expected"] is None
