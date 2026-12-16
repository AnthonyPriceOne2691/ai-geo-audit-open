"""Ключи сервисов по HTTP (A1868–A1870, A1872, A1873): состояние без значений, запись, снятие,
отказы значения до пароля и знак правки. Новый ключ берёт следующий `resolve`.

Значения — метки, файлы мастер-ключа — временные; вызовы и учётки — `settings_http_sample`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import authtools
import dbtools
import entrytools
import masterkeys
import pytest
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from reference_http_sample import journal, shaped
from settings_http_sample import (  # noqa: F401 -- фикстуры по именам
    ACTIONS,
    KEYS,
    WORDS,
    WRONG,
    Api,
    accounts,
    api,
    folk,
    hashes,
    held,
    key_rows,
    people,
    resolved,
    seed_key,
    three,
)
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_geo_audit.storage import locks

NOT_SET = {
    "is_set": False,
    "hint": None,
    "fingerprint": None,
    "readable": None,
    "changed_at": None,
    "changed_by": None,
}


async def test_a1868_key_states_come_without_values(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    master_file: masterkeys.MasterFile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A1868: `openai` задан меткой из 51 знака, `pagespeed` зашифрован мастер-ключом, которого в
    файле нет; остальных нет. Чтение с `pa` — 200, по порядку реестра: подсказка — 4 последних
    знака, у негодного `readable` — нет, у незаданных всё, кроме имени и слова, пусто. Ни метки, ни
    шифротекста, ни номера мастер-ключа в теле нет."""
    long, other = masterkeys.marker(51), masterkeys.marker(40)
    gone = masterkeys.write(tmp_path / "gone.key", [masterkeys.line()])
    masterkeys.use(monkeypatch, gone)
    lost = await seed_key(committed, "pagespeed", other)
    masterkeys.use(monkeypatch, master_file.path)
    kept = await seed_key(committed, "openai", long)
    response = await api.get(KEYS, "a")
    assert (response.status_code, set(response.json())) == (200, {"items"})
    assert response.headers["cache-control"] == "no-store"
    items = {item["name"]: item for item in response.json()["items"]}
    assert [(item["name"], item["word"]) for item in response.json()["items"]] == WORDS
    stamp = {"changed_at": None, "changed_by": None}
    opened = {"is_set": True, "hint": long[-4:], "fingerprint": kept, "readable": True}
    closed = {"is_set": True, "hint": other[-4:], "fingerprint": lost, "readable": False}
    words = dict(WORDS)
    assert items.pop("openai") == {"name": "openai", "word": "OpenAI", **opened, **stamp}
    named = {"name": "pagespeed", "word": "PageSpeed Insights"}
    assert items.pop("pagespeed") == named | closed | stamp
    assert items == {name: {"name": name, "word": words[name], **NOT_SET} for name in items}
    secret = [part for row in (await key_rows()).values() for part in (row[0], row[4])]
    assert [part for part in (long, other, *secret) if part in response.text] == []


async def test_a1869_a_key_is_set_kept_and_replaced(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1869: метка А с `expected` `null` и верным паролем — 200 «задан», автор — почта `a`,
    `resolve` — А; то же тело — «без изменений», время прежнее; метка Б с отпечатком А — «задан»,
    новый отпечаток, следующий `resolve` — Б."""
    first, second = masterkeys.marker(), masterkeys.marker()
    made = await api.set_key(None, first)
    body = made.json()
    assert (made.status_code, set(body)) == (200, {"key", "outcome", "written"})
    assert (body["outcome"], body["written"]) == ("задан", True)
    key = body["key"]
    assert (key["name"], key["word"], key["is_set"], key["readable"]) == (
        "openai",
        "OpenAI",
        True,
        True,
    )
    assert (key["hint"], key["changed_by"]) == (first[-4:], "a@example.test")
    assert key == await api.key()
    assert await resolved(committed) == first
    rows = await key_rows()
    again = await api.set_key(None, first)
    assert (again.status_code, again.json()) == (
        200,
        {"key": key, "outcome": "без изменений", "written": False},
    )
    assert await key_rows() == rows
    replaced = await api.set_key(key["fingerprint"], second)
    assert (replaced.json()["outcome"], replaced.json()["written"]) == ("задан", True)
    assert replaced.json()["key"]["fingerprint"] != key["fingerprint"]
    assert await resolved(committed) == second


VISIBLE = "только видимые знаки ASCII: значение уходит в заголовок запроса"
#: Значения не по правилам Ч1.12а: что прислано и причина.
REFUSED = {
    "empty": ("", "OpenAI — пусто"),
    "5-signs": ("metka", "OpenAI — короче 6 знаков — маска журнала его не спрячет"),
    "513-signs": ("m" * 513, "OpenAI — длиннее 512 байт"),
    "not-ascii": ("metka-ключ", f"OpenAI — {VISIBLE}"),
    "space-inside": ("metka klyucha", "OpenAI — без пробелов и переводов строки"),
    "newline-last": (
        "metka-klyucha\n",
        "OpenAI — в начале или в конце пробел или перевод строки — уберите",
    ),
}


@pytest.mark.parametrize("password", [authtools.P, WRONG], ids=["right", "wrong"])
@pytest.mark.parametrize("case", list(REFUSED))
async def test_a1870_a_bad_value_is_rejected_before_the_password(
    api: Api,  # noqa: F811 -- фикстура
    case: str,
    password: str,
) -> None:
    """A1870: пустое, 5 и 513 знаков, знак не из ASCII, пробел внутри, перевод строки в конце — 400
    `rejected` словами Ч1.12а с полем `value` при любом пароле: сверки не было, место в окне не
    взято, неудача не записана, ключа нет; введённого в ответе нет."""
    value, text = REFUSED[case]
    response = await api.set_key(None, value, password=password)
    assert shaped(response, "rejected") == []
    assert response.json()["reasons"] == [{"field": "value", "text": text}]
    assert not value or value not in response.text
    assert (entrytools.keys(), await journal(*ACTIONS), await key_rows()) == ([], [], {})
    assert (await entrytools.row(api.people["a"].id))["failed_in_row"] == 0


async def test_a1870_a_value_over_the_schema_and_a_foreign_name(
    api: Api,  # noqa: F811 -- фикстура
) -> None:
    """A1870: 1025 знаков — 422 `invalid` об этом поле, без введённого; имя `nope` у записи и у
    снятия — 404 `not-found` до пароля: место в окне не взято."""
    over = masterkeys.marker() + "x" * 995
    assert len(over) == 1025
    long = await api.set_key(None, over, password=WRONG)
    assert (long.status_code, long.json()["kind"]) == (422, "invalid")
    assert long.json()["errors"] == [{"loc": ["body", "value"], "type": "too_long"}]
    assert over[:40] not in long.text
    absent = [
        await api.set_key(None, masterkeys.marker(), name="nope", password=WRONG),
        await api.drop_key(None, name="nope", password=WRONG),
    ]
    assert [authtools.refused(response, "not-found") for response in absent] == [[], []]
    assert (entrytools.keys(), await key_rows()) == ([], {})


async def test_a1872_a_stale_fingerprint_is_a_conflict(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1872: ключ Б на месте; запись В и снятие с отпечатком А, запись В и снятие с `null` — 409
    `conflict`, ключ Б, записей журнала о них нет."""
    a, b, c = (masterkeys.marker() for _ in range(3))
    old = await seed_key(committed, "openai", a)
    await seed_key(committed, "openai", b)
    answers = [
        await api.set_key(old, c),
        await api.drop_key(old),
        await api.set_key(None, c),
        await api.drop_key(None),
    ]
    assert [shaped(answer, "conflict") for answer in answers] == [[], [], [], []]
    assert (await resolved(committed), await journal(*ACTIONS)) == (b, [])


@pytest.mark.parametrize("first", [True, False], ids=["no-row", "row"])
async def test_a1872_of_two_writes_at_once_one_is_written(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
    first: bool,
) -> None:
    """A1872: запись В и Г разом, обе с отпечатком Б, и первая запись Д и Е разом с `null`: замок
    правки держит тест, обе ждут его, затем он снят — одна 200, другая 409; строка одна, записей
    `key_set` — одна."""
    seen = None if first else await seed_key(committed, "openai", masterkeys.marker())
    values = [masterkeys.marker(), masterkeys.marker()]
    async with held(locks.SETTINGS):
        both = asyncio.gather(api.set_key(seen, values[0]), api.set_key(seen, values[1], who="uk"))
        waiting = await dbtools.lock_waiters(locks.SETTINGS, 2, timeout=4)
    answers = await both
    assert waiting == 2
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    winner = values[0] if answers[0].status_code == 200 else values[1]
    assert await resolved(committed) == winner
    assert (len(await key_rows()), len(await journal("key_set"))) == (1, 1)


async def test_a1873_a_key_is_dropped_once(
    api: Api,  # noqa: F811 -- фикстура
    committed: AsyncEngine,
) -> None:
    """A1873: снятие с верным паролем и отпечатком — 200 «снят», ключ не задан, `resolve` —
    `KeyMissing`; повтор с `null` — «не был задан», без записи и без строки журнала."""
    made = (await api.set_key(None, masterkeys.marker())).json()["key"]
    gone = await api.drop_key(made["fingerprint"])
    empty = {"name": "openai", "word": "OpenAI", **NOT_SET}
    assert (gone.status_code, gone.json()) == (
        200,
        {"key": empty, "outcome": "снят", "written": True},
    )
    assert await resolved(committed) is None
    again = await api.drop_key(None)
    assert again.json() == {"key": empty, "outcome": "не был задан", "written": False}
    assert len(await journal("key_dropped")) == 1
