"""Запись и чтение фактов (A1146): `write_facts` и `read_facts` в транзакции вызывающего на
настоящих фиксациях. Аудит «a» и строки фактов чужих версий ставят сырые вставки с фиксацией;
строки читает новое соединение — то есть зафиксированное. Отказы до запроса к базе — по пустому
списку команд за вызов и целой записи вызывающего (`caller` тестов шагов)."""

from __future__ import annotations

from typing import Any

from facts_db import facts_rows
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_claim import T0
from test_audits_hold import running
from test_audits_models import insert_committed
from test_audits_steps import LETTER, NOISE, NUL, call, caller

from ai_geo_audit.facts.page import FACTS_VERSION
from ai_geo_audit.facts.store import read_facts, write_facts

#: Отказы входа: путь — как у записи страниц Ч4.4, номер аудита — Ч3.1в, прочие — этой поставки.
PATH = "путь страницы — строка от 1 до 2048 байт UTF-8 без знака NUL"
AUDIT_NUMBER = "номер аудита — целое"
VIEW = "вид фактов — raw или rendered"
ONE_OF = "нужно ровно одно: факты или причина сбоя"
UNFIT = "факты — словарь, что ложится в jsonb: без NUL, одиночных суррогатов, NaN и бесконечностей"
FAILURE = "причина сбоя — строка от 1 до 1000 знаков без знака NUL"
NO_AUDIT = "аудита № 99 нет — перечитайте аудиты"
REASON = "копии тела нет"


def stored(number: int, path: str, version: int, facts: str) -> tuple[str, dict[str, Any]]:
    """Сырая строка фактов вида `raw` с временем записи T0 — версия и факты как даны."""
    row = {"audit_id": number, "path": path, "view": "raw", "version": version, "facts": facts}
    return ("audit_page_facts", row | {"written_at": T0})


async def test_a1146_versions_and_views(committed: AsyncEngine) -> None:
    """A1146: строки `raw` версии 0 у `/b` и версии на одну новее нынешней у `/c` (сырые, время
    T0). `write_facts`: `/` — `raw` и `rendered`; `/` `raw` ещё раз; `/b`, `/c`; `/d` — причиной
    сбоя; `/z` и `/я`. Записано всё, кроме `/c`: строка новее нынешней версии не заменяется; у `/`
    две строки — `raw` (второй записью) и `rendered`; `/b` — нынешней версии, время записи новее
    T0. `read_facts` `raw` — пары нынешней версии по порядку путей в байтах, `/d` — «ничего», `/c`
    нет; `rendered` — один `/`."""
    number = await running()
    newer = FACTS_VERSION + 1
    await insert_committed(
        stored(number, "/b", 0, '{"words": 0}'), stored(number, "/c", newer, '{"words": 9}')
    )
    async with AsyncSession(committed, expire_on_commit=False) as session:
        written = [
            await write_facts(session, number, "/", {"words": 1}, view="raw"),
            await write_facts(session, number, "/", {"words": 2}, view="rendered"),
            await write_facts(session, number, "/", {"words": 7}, view="raw"),
            await write_facts(session, number, "/b", {"words": 3}, view="raw"),
            await write_facts(session, number, "/c", {"words": 4}, view="raw"),
            await write_facts(session, number, "/d", None, view="raw", failure=REASON),
            await write_facts(session, number, "/я", {"words": 5}, view="raw"),
            await write_facts(session, number, "/z", {"words": 6}, view="raw"),
        ]
        await session.commit()
        raw = [pair async for pair in read_facts(session, number, view="raw")]
        rendered = [pair async for pair in read_facts(session, number, view="rendered")]
    rows = await facts_rows()
    assert written == [True, True, True, True, False, True, True, True]
    assert raw == [
        ("/", {"words": 7}),
        ("/b", {"words": 3}),
        ("/d", None),
        ("/z", {"words": 6}),
        ("/я", {"words": 5}),
    ]
    assert rendered == [("/", {"words": 2})]
    assert sorted(rows) == [
        ("/", "raw"),
        ("/", "rendered"),
        ("/b", "raw"),
        ("/c", "raw"),
        ("/d", "raw"),
        ("/z", "raw"),
        ("/я", "raw"),
    ]
    assert (rows["/b", "raw"]["version"], rows["/b", "raw"]["written_at"] > T0) == (
        FACTS_VERSION,
        True,
    )
    assert (rows["/c", "raw"]["version"], rows["/c", "raw"]["facts"]) == (newer, {"words": 9})
    assert (rows["/d", "raw"]["facts"], rows["/d", "raw"]["failure"]) == (None, REASON)


#: Отказы записи до запроса к базе: путь, номер аудита, вид, факты и причина, негодные для jsonb.
REFUSED: list[tuple[tuple[object, ...], dict[str, object], str]] = [
    ((1, "", {}), {"view": "raw"}, PATH),
    ((1, NOISE + "x", {}), {"view": "raw"}, PATH),
    ((1, LETTER * 1025, {}), {"view": "raw"}, PATH),
    ((1, "/" + NUL, {}), {"view": "raw"}, PATH),
    (("1", "/", {}), {"view": "raw"}, AUDIT_NUMBER),
    ((1, "/", {}), {"view": "printed"}, VIEW),
    ((1, "/", {}), {"view": "raw", "failure": REASON}, ONE_OF),
    ((1, "/", None), {"view": "raw"}, ONE_OF),
    ((1, "/", []), {"view": "raw"}, UNFIT),
    ((1, "/", {"title": "a" + NUL}), {"view": "raw"}, UNFIT),
    ((1, "/", {"title": "\ud800"}), {"view": "raw"}, UNFIT),
    ((1, "/", {"share": float("nan")}), {"view": "raw"}, UNFIT),
    ((1, "/", {"share": float("inf")}), {"view": "raw"}, UNFIT),
    ((1, "/", {"bad": object()}), {"view": "raw"}, UNFIT),
    ((1, "/", None), {"view": "raw", "failure": ""}, FAILURE),
    ((1, "/", None), {"view": "raw", "failure": "б" * 1001}, FAILURE),
    ((1, "/", None), {"view": "raw", "failure": "a" + NUL}, FAILURE),
]


async def test_a1146_refuses_before_query(committed: AsyncEngine) -> None:
    """A1146: одна транзакция вызывающего. `write_facts` с путём `""`, длиннее 2048 байт, с NUL; с
    номером аудита `"1"`; с видом `printed`; с фактами и причиной сбоя вместе и без того и другого;
    с фактами — списком, с NUL и одиночным суррогатом в строке, с NaN, бесконечностью и объектом
    Python; с причиной пустой, в 1001 знак и с NUL — отказ словами до запроса к базе, запись
    вызывающего цела. Аудит № 99 — «аудита № 99 нет — перечитайте аудиты» после чтения. Затем
    `/` (1 байт) и 2048 случайных знаков с фактами и `/f` с причиной в 1000 знаков — записаны."""
    number = await running()
    refused = [call(write_facts, *args, **kwargs) for args, kwargs, _ in REFUSED]
    absent = call(write_facts, 99, "/", {}, view="raw")
    edges = [call(write_facts, number, path, {"words": 1}, view="raw") for path in ("/", NOISE)]
    longest = call(write_facts, number, "/f", None, view="raw", failure="б" * 1000)
    seen, kept = await caller(committed, *refused, absent, *edges, longest)
    assert [(outcome, sent) for outcome, sent, _ in seen] == [
        *((refusal, False) for _, _, refusal in REFUSED),
        (NO_AUDIT, True),
        (True, True),
        (True, True),
        (True, True),
    ]
    assert (kept, sorted(path for path, _ in await facts_rows())) == (
        len(seen),
        sorted(["/", NOISE, "/f"]),
    )
