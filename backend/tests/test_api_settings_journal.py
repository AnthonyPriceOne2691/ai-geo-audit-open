"""Журнал и предел правок настроек и ключей (A1875, A1877): каждая записанная правка — одна строка
журнала с автором в той же транзакции; нет строки — нет правки. Предел 60 правок в час — один на
справочник, наборы, настройки и ключи; повтор без записи и неверный пароль в счёт не идут.
"""

from __future__ import annotations

from typing import Any

import asyncpg
import authtools
import dbtools
import httpx
import masterkeys
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import journal, shaped
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    ACTIONS,
    WRONG,
    Api,
    accounts,
    api,
    folk,
    forget_windows,
    hashes,
    people,
    raw_version,
    resolved,
    seed_key,
    three,
    versions,
)
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_api_change_journal import failing_journal
from test_api_change_limit import LIMIT, seed
from test_api_reference_write import CommitFails

from ai_geo_audit.access import journal as journal_module
from ai_geo_audit.api import changes
from ai_geo_audit.settings import changes as edits


async def test_a1875_each_written_edit_is_one_entry_with_its_author(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1875: правки числа, списка дважды, запись ключа дважды и снятие — по одной строке: у числа —
    версии и «было → стало», у списка — прибыло и убыло, у ключа — отпечатки, у первого прежнего
    нет. Повторы и отказы — устарело, не по правилу, неверный пароль — строк правок не пишут."""
    m, a = (f"user:{api.people[who].id}" for who in ("m", "a"))
    await api.parallel(0, 5)
    await api.parallel(0, 5)
    await api.parallel(0, 6)
    await api.parallel(1, 11)
    await api.locales(0, [["DE", "de"], ["US", "en"]])
    await api.locales(1, [["US", "en"], ["UA", "uk"]])
    first, second = masterkeys.marker(), masterkeys.marker()
    one = (await api.set_key(None, first)).json()["key"]["fingerprint"]
    await api.set_key(one, first)
    await api.set_key(None, second)
    await api.set_key(one, second, password=WRONG)
    two = (await api.set_key(one, second)).json()["key"]["fingerprint"]
    await api.drop_key(two)
    await api.drop_key(None)
    number, pairs = "setting:audits_parallel", "setting:audit_locales"
    start = [["DE", "de"], ["US", "en"]]
    assert await journal(*ACTIONS[:4]) == [
        (m, "setting_changed", number, {"from": 0, "to": 1, "was": 3, "now": 5}),
        (m, "setting_changed", pairs, {"from": 0, "to": 1, "added": start, "removed": []}),
        (
            m,
            "setting_changed",
            pairs,
            {"from": 1, "to": 2, "added": [["UA", "uk"]], "removed": [["DE", "de"]]},
        ),
        (a, "key_set", "key:openai", {"from": None, "to": one}),
        (a, "key_set", "key:openai", {"from": one, "to": two}),
        (a, "key_dropped", "key:openai", {"from": two}),
    ]


async def test_a1875_a_list_after_a_bad_value_is_all_added(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1875, A1864: в базе негодный список; правка с `null` — в журнале прежней версии нет,
    прибыл весь новый список."""
    await raw_version("audit_locales", 1, [["DE"]])
    response = await api.locales(None, [["DE", "de"]])
    assert response.status_code == 200, response.text
    [(_, _, _, details)] = await journal("setting_changed")
    assert details == {"from": None, "to": 2, "added": [["DE", "de"]], "removed": []}


async def broken(api: Api, seen: str) -> list[httpx.Response]:  # noqa: F811
    """Правка числа, запись и снятие ключа — три ответа."""
    return [
        await api.parallel(0, 5),
        await api.set_key(seen, masterkeys.marker()),
        await api.drop_key(seen),
    ]


async def test_a1875_without_its_entry_there_is_no_edit(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1875: запись журнала падает внутри правки (подмена) — 500 `internal`; версий нет, ключ
    прежний, строк правок нет."""
    kept = masterkeys.marker()
    seen = await seed_key(committed, "openai", kept)
    monkeypatch.setattr(journal_module, "write", failing_journal)
    answers = await broken(api, seen)
    assert [authtools.refused(answer, "internal") for answer in answers] == [[], [], []]
    left = (await versions(), await resolved(committed), await journal(*ACTIONS))
    assert left == ([], kept, [])


async def test_a1875_a_failure_at_commit_is_unavailable(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1875: фиксация бросает (подмена сессии записи) — 503 `unavailable`, `retry` — да: запись
    могла пройти, повтор того же значения безопасен."""
    seen = await seed_key(committed, "openai", masterkeys.marker())
    real = changes.fresh_session

    def failing() -> AsyncSession:
        return CommitFails(real().bind, expire_on_commit=False)

    monkeypatch.setattr(changes, "fresh_session", failing)
    answers = await broken(api, seen)
    assert [shaped(answer, "unavailable") for answer in answers[:2]] == [[], []]
    assert [answer.json()["retry"] for answer in answers[:2]] == [True, True]


async def test_the_account_row_held_past_the_wait_is_busy_for_every_edit(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """К5, «503: busy»: предел ожидания действует на всю транзакцию — строку учётки держат дольше
    него (в тесте — 1 с): настройку она ждёт в пределе правок, ключ — в допуске; все три правки —
    503 `busy`, ничего не записано. Примера спеки у этого случая нет."""
    kept = masterkeys.marker()
    seen = await seed_key(committed, "openai", kept)
    monkeypatch.setattr(edits, "LOCK_WAIT_SECONDS", 1)
    holder = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        async with holder.transaction():
            await holder.execute("SELECT id FROM users FOR NO KEY UPDATE")
            answers = await broken(api, seen)
    finally:
        await holder.close()
    assert [shaped(answer, "busy") for answer in answers] == [[], [], []]
    left = (await versions(), await resolved(committed), await journal(*ACTIONS))
    assert left == ([], kept, [])


async def limited(api: Api, seen: str) -> dict[str, Any]:  # noqa: F811
    """Ответы у предела: запись ключа и настройки, повторы тех же значений и неверный пароль."""
    forget_windows()
    return {
        "key": await api.set_key(seen, masterkeys.marker()),
        "setting": await api.parallel(0, 5, who="a"),
        "wrong": await api.set_key(seen, masterkeys.marker(), password=WRONG),
    }


async def test_a1877_the_61st_edit_of_any_kind_is_refused(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1877: у `a` 60 правок за час — справочник, настройки и ключи вперемешку; 61-я — ключ и 61-я
    — настройка — 429 `too-many-changes` с `Retry-After`, ничего не записано; повтор того же
    значения — 200, неверный пароль — 422; снятие ключа — тоже 61-я правка."""
    a, kept = api.people["a"], masterkeys.marker()
    seen = await seed_key(committed, "openai", kept)
    kinds = ("reference_changed", "set_saved", "setting_changed", "key_set", "key_dropped")
    for kind in kinds:
        await seed(f"user:{a.id}", [100.0] * (LIMIT // len(kinds)), action=kind)
    before = len(await journal())
    found = await limited(api, seen)
    found["drop"] = await api.drop_key(seen)
    for what in ("key", "setting", "drop"):
        assert shaped(found[what], "too-many-changes") == [], what
        assert 3495 <= int(found[what].headers["retry-after"]) <= 3500
    assert found["wrong"].status_code == 422
    same = [await api.parallel(0, 3, who="a"), await api.set_key(seen, kept)]
    assert [(answer.status_code, answer.json()["written"]) for answer in same] == [(200, False)] * 2
    assert (await versions(), await resolved(committed)) == ([], kept)
    assert len(await journal()) == before + 1


async def test_a1877_repeats_and_wrong_passwords_do_not_count(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1877: у `a` 59 правок за час, затем повтор, неверный пароль и 20 прежних неудач — 60-я
    правка проходит, 61-я — 429: в счёт идут только записанные."""
    a, kept = api.people["a"], masterkeys.marker()
    seen = await seed_key(committed, "openai", kept)
    await seed(f"user:{a.id}", [100.0] * (LIMIT - 1), action="key_set")
    await seed(f"user:{a.id}", [100.0] * 20, action="password_confirm_failed")
    await api.set_key(seen, kept)
    await api.set_key(seen, masterkeys.marker(), password=WRONG)
    last = await api.set_key(seen, masterkeys.marker())
    over = await api.parallel(0, 5, who="a")
    assert last.status_code == 200, last.text
    assert shaped(over, "too-many-changes") == []
