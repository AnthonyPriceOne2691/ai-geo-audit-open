"""Основные настройки по HTTP (A1860–A1865): чтение, правка числа и списка, знак правки, негодное
значение в базе и копии воркера. Новое число берёт следующий захват аудита, новый список —
следующее создание.

Учётки, вызовы и прямые записи — `settings_http_sample`; ожидания — литералами спеки (L317).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

import dbtools
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import journal, shaped
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    DEFAULT_LOCALES,
    DEFAULT_PARALLEL,
    DEFAULT_RULE,
    PARALLEL,
    Api,
    accounts,
    api,
    folk,
    hashes,
    held,
    people,
    raw_version,
    three,
    versions,
)
from sqlalchemy.ext.asyncio import AsyncEngine
from test_audits_claim import T0, audit, job, take, taken
from test_audits_create import arrange, created, run
from test_audits_models import BASE, insert_committed

from ai_geo_audit.settings import changes
from ai_geo_audit.storage import locks

NEED = "Аудитов одновременно — целое от 1 до 10"
MOMENT = "%Y-%m-%dT%H:%M:%SZ"


def said(response: Any) -> list[dict[str, Any]]:
    """Причины `rejected`; форма ответа — по образцу договора."""
    assert shaped(response, "rejected") == []
    return list(response.json()["reasons"])


async def test_a1860_settings_without_rows_read_as_defaults(api: Api) -> None:  # noqa: F811
    """A1860: `GET /api/settings` с `pm`, строк в базе нет — 200: у числа значение 3, версия 0,
    пределы 1 и 10, копий 3; у списка — пусто, версия 0, не больше 300 пар; у «Правила оценки» —
    значение окружения (A1933); беды, времени и автора нет; других ключей нет; ответ не
    кэшируется."""
    response = await api.get("/api/settings", "m")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "audits_parallel": DEFAULT_PARALLEL,
        "audit_locales": DEFAULT_LOCALES,
        "score_rule": DEFAULT_RULE,
    }


async def test_a1861_a_new_number_is_written_and_shown_with_its_author(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1861: правка с `pm` — `expected` 0, `value` 5: 200, `written` — да, версия 1, копий 3;
    чтение отдаёт те же 5, почту `m` и время записи."""
    before = datetime.now(UTC).replace(microsecond=0)
    response = await api.parallel(0, 5)
    after = datetime.now(UTC)
    body = response.json()
    assert (response.status_code, set(body), body["written"]) == (200, {"setting", "written"}, True)
    shown = body["setting"]
    moment = datetime.strptime(shown.pop("changed_at"), MOMENT).replace(tzinfo=UTC)
    assert before <= moment <= after
    expected = DEFAULT_PARALLEL | {"value": 5, "version": 1, "changed_by": "m@example.test"}
    assert shown == {k: v for k, v in expected.items() if k != "changed_at"}
    read = (await api.settings())["audits_parallel"]
    assert read == shown | {"changed_at": moment.strftime(MOMENT)}
    assert await versions() == [("audits_parallel", 1, 5)]


async def test_a1861_the_next_claim_sees_the_new_number(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1861: три аудита «в работе», четвёртый ждёт — при умолчании 3 мест нет; после правки на 5
    следующий захват берёт четвёртый, без перезапуска."""
    busy = [
        audit(f"r{n}", status="running", job_id=job(n), started_at=T0, minute=n) for n in (1, 2, 3)
    ]
    await insert_committed(*BASE, *busy, audit("w4", minute=4))
    full = await take(committed, job(4))
    assert (full.number, full.words) == (None, "слотов нет: в работе 3 из 3")
    assert (await api.parallel(0, 5)).status_code == 200
    done = await take(committed, job(4))
    assert done.number is not None
    assert done == taken(done.number, 4, 5)


@pytest.mark.parametrize("value", [0, 11], ids=["below", "above"])
async def test_a1862_a_number_out_of_range_is_rejected_in_words(
    api: Api,  # noqa: F811 -- фикстура
    value: int,
) -> None:
    """A1862: `value` 0 и 11 — 400 `rejected`, причина — «Аудитов одновременно — целое от 1 до 10» с
    полем `value`; версий в базе нет."""
    response = await api.parallel(0, value)
    assert said(response) == [{"field": "value", "text": NEED}]
    assert (await versions(), await journal("setting_changed")) == ([], [])


#: Тела вне схемы: что прислано и где ошибка.
OUT_OF_SCHEMA = {
    "bool": ({"expected": 0, "value": True}, "value"),
    "string": ({"expected": 0, "value": "3"}, "value"),
    "fraction": ({"expected": 0, "value": 3.5}, "value"),
    "no-expected": ({"value": 4}, "expected"),
    "negative-expected": ({"expected": -1, "value": 4}, "expected"),
    "bool-expected": ({"expected": False, "value": 4}, "expected"),
    "extra": ({"expected": 0, "value": 4, "zz": 1}, "zz"),
}


@pytest.mark.parametrize("case", list(OUT_OF_SCHEMA))
async def test_a1862_a_body_out_of_schema_is_invalid(
    api: Api,  # noqa: F811 -- фикстура
    case: str,
) -> None:
    """A1862: `true`, `"3"`, `3.5`, без `expected`, `expected` -1 и `false`, лишнее поле — 422
    `invalid` об этом поле; версий в базе нет."""
    body, field = OUT_OF_SCHEMA[case]
    response = await api.post(PARALLEL, "m", body)
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    assert [error["loc"] for error in response.json()["errors"]] == [["body", field]]
    assert await versions() == []


async def test_a1863_a_stale_sign_is_a_conflict_and_the_same_value_is_not(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1863: версия 1, значение 5: правка на 4 с `expected` 0 и с `null` — 409 `conflict`; на 5 с
    `expected` 0 — 200 без записи, версия 1."""
    await api.parallel(0, 5)
    stale = [await api.parallel(0, 4), await api.parallel(None, 4)]
    same = await api.parallel(0, 5)
    assert [shaped(response, "conflict") for response in stale] == [[], []]
    assert (same.status_code, same.json()["written"]) == (200, False)
    assert same.json()["setting"] == (await api.settings())["audits_parallel"]
    assert await versions() == [("audits_parallel", 1, 5)]


async def test_a1863_of_two_edits_at_once_one_is_written(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1863: при версии 1 правки на 4 и на 6 разом, обе с `expected` 1: замок правки держит тест,
    обе ждут его, затем замок снят — одна 200, другая 409; версий две, записей журнала две."""
    await api.parallel(0, 5)
    async with held(locks.SETTINGS):
        both = asyncio.gather(api.parallel(1, 4), api.parallel(1, 6, who="a"))
        waiting = await dbtools.lock_waiters(locks.SETTINGS, 2, timeout=4)
    answers = await both
    assert waiting == 2
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    winner = 4 if answers[0].status_code == 200 else 6
    assert await versions() == [("audits_parallel", 1, 5), ("audits_parallel", 2, winner)]
    assert len(await journal("setting_changed")) == 2


async def test_a1863_a_held_lock_is_busy_with_retry_after(
    api: Api,  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1863: замок правки держат дольше предела ожидания (5 с; в тесте — 1 с) — 503 `busy` с
    `Retry-After`, версия прежняя."""
    assert changes.LOCK_WAIT_SECONDS == 5
    monkeypatch.setattr(changes, "LOCK_WAIT_SECONDS", 1)
    async with held(locks.SETTINGS):
        response = await api.parallel(0, 5)
    assert shaped(response, "busy") == []
    assert await versions() == []


async def test_a1864_a_bad_value_in_the_base_is_named_and_repaired(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1864: версия 2 вставлена прямо в базу со значением 50. Чтение — 200: беда словами,
    значения, версии, времени и автора нет, пределы и копии прежние — по ним чинят; список на месте.
    Правка на 4 с `expected` 2 — 409; с `null` — 200, версия 3, в журнале прежних версии и значения
    нет. Правка на 5 с `null` при годном — 409."""
    await raw_version("audits_parallel", 1, 3)
    await raw_version("audits_parallel", 2, 50)
    read = await api.settings()
    problem = "Аудитов одновременно: в базе 50 — вне 1–10"
    nothing = {"value": None, "version": None, "problem": problem}
    assert read["audits_parallel"] == DEFAULT_PARALLEL | nothing
    assert read["audit_locales"] == DEFAULT_LOCALES
    by_number = await api.parallel(2, 4)
    repaired = await api.parallel(None, 4)
    again = await api.parallel(None, 5)
    assert shaped(by_number, "conflict") == []
    assert (repaired.status_code, repaired.json()["written"]) == (200, True)
    shown = repaired.json()["setting"]
    assert (shown["value"], shown["version"], shown["problem"]) == (4, 3, None)
    assert shaped(again, "conflict") == []
    author = f"user:{api.people['m'].id}"
    details = {"from": None, "to": 3, "was": None, "now": 4}
    entry = (author, "setting_changed", "setting:audits_parallel", details)
    assert await journal("setting_changed") == [entry]


async def test_a1864_a_bad_number_for_a_bad_base_is_still_rejected(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1864, соседний случай: в базе негодное; правка на 11 с `null` — 400 словами правила, а не
    запись второго негодного."""
    await raw_version("audits_parallel", 1, 50)
    response = await api.parallel(None, 11)
    assert said(response) == [{"field": "value", "text": NEED}]
    assert len(await versions()) == 1


PAIRS = [["DE", "de"], ["US", "en"]]


async def test_a1865_the_list_is_written_in_order_and_opens_the_audits(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1865: правка с `pm` парами `de`–`DE` и `US`–`en` — 200, страна заглавными, язык строчными, в
    порядке записи, версия 1; аудит парой Германия — немецкий создаётся, парой Франция —
    французский — отказ: страны нет в списке."""
    version = await arrange(committed, locales=False)
    response = await api.locales(0, [["de", "DE"], ["US", "en"]])
    assert response.status_code == 200, response.text
    shown = response.json()["setting"]
    assert (shown["value"], shown["version"], shown["max_pairs"]) == (PAIRS, 1, 300)
    assert (await api.settings())["audit_locales"] == shown
    made = await run(committed, version, country="DE", language="de")
    other = await run(committed, version, country="FR", language="fr")
    assert made[0] == created(1)
    assert other[0] == "страна не из списка настроек — выберите страну из списка"


def pairs(count: int) -> list[list[str]]:
    """`count` разных годных пар."""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    codes = [a + b for a in letters for b in letters]
    return [[codes[n % 676], codes[n // 676].lower()] for n in range(count)]


WORD = "Страны и языки аудита — "
#: Список не по правилам реестра: что прислано и слова причины.
REFUSED_LISTS = {
    "country-3": ([["DEU", "de"]], WORD + "страна — две латинские буквы ISO 3166-1"),
    "language-digit": ([["DE", "d1"]], WORD + "язык — две латинские буквы ISO 639-1"),
    "repeated": ([["DE", "de"], ["de", "DE"]], WORD + "пара повторяется"),
    "301": (pairs(301), WORD + "не больше 300 пар"),
}


@pytest.mark.parametrize("case", list(REFUSED_LISTS))
async def test_a1865_a_list_against_the_rules_is_rejected_in_words(
    api: Api,  # noqa: F811 -- фикстура
    case: str,
) -> None:
    """A1865: страна из трёх букв, язык с цифрой, повтор пары, 301 пара — 400 `rejected` словами
    Ч1.12а, поле — `value`; версий нет."""
    value, text = REFUSED_LISTS[case]
    response = await api.locales(0, value)
    assert said(response) == [{"field": "value", "text": text}]
    assert await versions() == []


@pytest.mark.parametrize(
    "value",
    [[["DE"]], [["DE", "de", "x"]], pairs(1001), [["DE", 1]], "DE-de"],
    ids=["one-string", "three-strings", "1001-pairs", "number", "not-a-list"],
)
async def test_a1865_a_list_out_of_schema_is_invalid(
    api: Api,  # noqa: F811 -- фикстура
    value: object,
) -> None:
    """A1865: пара из одной строки и 1001 пара — 422 `invalid`; так же — пара из трёх строк, число
    вместо строки и не список; версий нет."""
    response = await api.locales(0, value)
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    assert await versions() == []


async def test_a1865_300_pairs_and_an_empty_list_are_written(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1865, соседние случаи: 300 пар проходят; пустой список после них — тоже: аудитов по нему не
    создать, но это выбор того, кто правит."""
    full = await api.locales(0, pairs(300))
    empty = await api.locales(1, [])
    assert (full.status_code, len(full.json()["setting"]["value"])) == (200, 300)
    assert (empty.status_code, empty.json()["setting"]["value"]) == (200, [])
