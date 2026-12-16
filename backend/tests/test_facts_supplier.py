"""Поставщик фактов аудита (A1150–A1154, A1930, A1931): `audit_facts` над записью Ч4.4 и фактами
прохода разбора на настоящих фиксациях; `pages()` — внутри `greenlet_spawn` SQLAlchemy, как у этапа
проверок. Строки — Ф5 тестов движка: `98` — «все страницы», ей правится область."""

from __future__ import annotations

import weakref
from collections.abc import AsyncIterator
from dataclasses import replace
from decimal import Decimal
from typing import Any, cast

import params_sample
import pytest
from checks_sample import check_row
from facts_db import audit_with, gone, moved, read_page, sessions, write_pages
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.util import greenlet_spawn
from test_audits_claim import T0, audit, job
from test_audits_models import fetchval, insert_committed

from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.rows import CheckRow
from ai_geo_audit.checks.rules import Level, PageSet, Rule
from ai_geo_audit.checks.verdict import Basis, Finding, Status, Tally
from ai_geo_audit.crawl.frontier import BOUNDS, EMPTY
from ai_geo_audit.crawl.page_fetch import PageFetch
from ai_geo_audit.facts import supplier as supplier_mod
from ai_geo_audit.facts.graph import GraphBuild
from ai_geo_audit.facts.parse_pass import PassEnd, parse_pages
from ai_geo_audit.facts.store import write_facts
from ai_geo_audit.facts.supplier import AuditFacts, audit_facts

OUTSIDE = "поставщик читает только внутри этапа проверок"
NOINDEX = '<meta name="robots" content="noindex">'
FAILED = "разбор страницы не удался: ValueError"
#: Ссылок страницы в списке — половина ключа набора `ONE`, дальше — признак «ссылки».
LINKS = params_sample.ONE.page_hrefs_max // 2
ALL, PRIORITY, SAMPLE = (check_row("98", scope=scope) for scope in ("pages", "priority", "sample"))


def never() -> bool:
    return False


def page(html: str, *links: str, title: str = "") -> str:
    """Тело страницы: голова `html`, title и ссылки по порядку."""
    anchors = "".join(f'<a href="{link}">{link}</a>' for link in links)
    return f"<head>{html}<title>{title}</title></head><body>{anchors}</body>"


async def supplier(
    engine: AsyncEngine,
    pages: dict[str, PageFetch],
    *,
    later: dict[str, PageFetch] | None = None,
    failed: tuple[str, ...] = (),
    crawl_end: str | None = EMPTY,
    **extra: Any,
) -> AuditFacts:
    """Аудит со страницами `pages` и проходом разбора до конца; `later` — записаны после прохода,
    строки фактов нет; у `failed` строка `raw` заменена строкой сбоя; обход кончился `crawl_end`,
    если не сказано иное — «пусто»."""
    number = await audit_with(engine, pages, **extra)
    assert await parse_pages(sessions(engine), number, job(1), stop=never) is PassEnd.FINISHED
    await write_pages(engine, number, later or {})
    async with AsyncSession(engine) as session:
        for path in failed:
            await write_facts(session, number, path, None, view="raw", failure=FAILED)
        await session.commit()
    return await audit_facts(engine, number, crawl_end=crawl_end)


def _listed(facts: AuditFacts, row: CheckRow, pages: PageSet) -> list[tuple[str, Any]]:
    return list(facts.pages(row, pages))


async def listed(
    facts: AuditFacts, row: CheckRow, pages: PageSet = PageSet.INDEXABLE
) -> list[tuple[str, Any]]:
    """Страницы области — внутри `greenlet_spawn`, как их берёт `evaluate` этапа проверок."""
    return cast(list[tuple[str, Any]], await greenlet_spawn(_listed, facts, row, pages))


def test_pages_outside_the_bridge_refused() -> None:
    """Сверх примеров: `pages()` вне `greenlet_spawn` — отказ словами до чтения; `site()` и
    `priority()` базу не читают и зовутся где угодно."""
    graph = GraphBuild(()).done(priority=(), whole=True)
    empty = AuditFacts(cast(AsyncEngine, None), 1, {}, (), graph, (), frozenset(), ("/",), ())
    with pytest.raises(AuditRefusedError, match=OUTSIDE):
        empty.pages(ALL, PageSet.INDEXABLE)
    assert (empty.site(), empty.priority()) == (None, ("/",))


async def test_a1152_empty_audit(committed: AsyncEngine) -> None:
    """A1152: аудит без записанных страниц — `site()` «ничего», страницы области внутри
    `greenlet_spawn` — пусто."""
    facts = await supplier(committed, {})
    assert (facts.site(), await listed(facts, ALL)) == (None, [])


async def test_a1150_same_values_among_indexable(committed: AsyncEngine) -> None:
    """A1150: индексируемые `/a`, `/b` с title «Раз» и «раз », `/c` — «Два»; `/d` с `noindex` и
    title «Раз». `same_title` — 1, 1, 0; у `/d` его нет, и `/d` в счёт других не входит."""
    pages = {
        "/a": read_page("/a", page("", title="Раз")),
        "/b": read_page("/b", page("", title="раз ")),
        "/c": read_page("/c", page("", title="Два")),
        "/d": read_page("/d", page(NOINDEX, title="Раз")),
    }
    found = dict(await listed(await supplier(committed, pages), ALL, PageSet.RECORDED))
    assert [found[path].get("same_title") for path in ("/a", "/b", "/c", "/d")] == [1, 1, 0, None]
    assert (found["/d"]["indexable"], found["/d"]["not_indexable"]) == (False, ["noindex"])


async def test_a1151_page_sets(committed: AsyncEngine) -> None:
    """A1151: `/` ссылается на `/a`; `/x` — 404; `/e` записана после прохода — строки фактов нет;
    у `/f` — строка сбоя; у `/a` есть вид `rendered`. Набор `indexable` — `/`, `/a`, `/e`, `/f` по
    порядку путей; `recorded` — ещё `/x`. `/e` и `/f` — «ничего»; у `/a` — разбор, запись, граф и
    `rendered`; у `/x` — запись и причина без разбора."""
    pages = {
        "/": read_page("/", page("", "/a", title="Главная")),
        "/a": read_page("/a", page("", title="A")),
        "/f": read_page("/f", page("", title="F")),
        "/x": gone("/x"),
    }
    facts = await supplier(
        committed, pages, later={"/e": read_page("/e", page("", title="E"))}, failed=("/f",)
    )
    async with AsyncSession(committed) as session:
        await write_facts(session, facts.audit, "/a", {"words": 5}, view="rendered")
        await session.commit()
    indexable = await listed(facts, ALL)
    recorded = await listed(facts, ALL, PageSet.RECORDED)
    assert [path for path, _ in indexable] == ["/", "/a", "/e", "/f"]
    assert [path for path, _ in recorded] == ["/", "/a", "/e", "/f", "/x"]
    found = dict(recorded)
    assert (found["/e"], found["/f"]) == (None, None)
    a = found["/a"]
    assert (a["titles"], a["rendered"], a["outcome"], a["status"], a["final_path"]) == (
        ["A"],
        {"words": 5},
        "read",
        200,
        "/a",
    )
    assert (a["depth"], a["inbound"], a["orphan"], a["indexable"], a["redirects"]) == (
        1,
        1,
        False,
        True,
        0,
    )
    x = found["/x"]
    assert (x["outcome"], x["status"], x["not_indexable"], "titles" in x) == (
        "error",
        404,
        ["не прочитана: ошибка ответа"],
        False,
    )


async def test_a1152_priority_sample_empty(committed: AsyncEngine) -> None:
    """A1152: приоритетные пути аудита `/b`, `/zz` (`/zz` записи нет), у `/b` — `noindex`.
    `priority()` — `/b`, `/zz`; строка «приоритетные страницы» — `/b` с фактами (набор не
    сужает), `/zz` — «ничего»; «выборка» — пусто. Пустой аудит — `test_a1152_empty_audit`."""
    pages = {"/": read_page("/", page("", "/b")), "/b": read_page("/b", page(NOINDEX, title="B"))}
    facts = await supplier(committed, pages, priority_pages=["/b", "/zz"])
    priority = await listed(facts, PRIORITY)
    assert facts.priority() == ("/b", "/zz")
    assert [(path, None if seen is None else seen["titles"]) for path, seen in priority] == [
        ("/b", ["B"]),
        ("/zz", None),
    ]
    assert await listed(facts, SAMPLE) == []


async def test_a1153_site_counts(committed: AsyncEngine) -> None:
    """A1153: аудит по A1147–A1149. `/` с `noindex`, в меню — `/a`, ссылка на `/old`; `/a` → `/b`
    и на себя, canonical на `/b`; `/b` → `/c`, `/new`; `/c` → `/a`, canonical на себя; `/d` —
    canonical на чужой сайт, ссылок на неё нет; `/q` приоритетный без ссылок; `/old` —
    перенаправление на `/new` (две строки Ч4.4), `/new` → `/z` (записи нет); `/x` — 404. Числа
    `site()` — по записи."""
    canonical = '<link rel="canonical" href="{}">'
    pages = {
        "/": read_page(
            "/", page(NOINDEX, "/old").replace("<body>", '<body><nav><a href="/a">A</a></nav>')
        ),
        "/a": read_page("/a", page(canonical.format("/b"), "/b", "/a")),
        "/b": read_page("/b", page("", "/c", "/new")),
        "/c": read_page("/c", page(canonical.format("/c"), "/a")),
        "/d": read_page("/d", page(canonical.format("https://other.example/"))),
        "/q": read_page("/q", page("")),
        **moved("/old", "/new", page("", "/z")),
        "/x": gone("/x"),
    }
    facts = await supplier(committed, pages, priority_pages=["/q"])
    assert facts.site() == {
        "pages": 9,
        "outcomes": {"read": 7, "error": 1, "redirect": 1},
        "indexable": 4,
        "depth": {0: 1, 1: 3, 2: 1, 3: 1},
        "no_depth": 3,
        "orphans": 1,
        "uncrawled": 1,
        "menu": ["/a"],
    }
    found = dict(await listed(facts, ALL, PageSet.RECORDED))
    assert (found["/old"]["redirects"], found["/old"]["final_path"], found["/new"]["depth"]) == (
        1,
        "/new",
        1,
    )
    assert (found["/a"]["in_menu"], found["/b"]["in_menu"], found["/d"]["orphan"]) == (
        True,
        False,
        True,
    )


async def test_a1148_menu_of_a_redirected_main(committed: AsyncEngine) -> None:
    """A1148, четвёртый аудит: `/` — перенаправление на `/ru/`, на `/ru/` меню со ссылкой на
    `/about`, `/about` — перенаправление на `/about/`, других ссылок нет. `/ru/` — глубина 0, не
    сирота; `menu` — `/about`; `in_menu` — да у `/about` и `/about/`, у `/ru/` — нет."""
    menu = page("", "/about").replace("<body>", "<body><nav>").replace("</body>", "</nav></body>")
    pages = {**moved("/", "/ru/", menu), **moved("/about", "/about/", page(""))}
    facts = await supplier(committed, pages)
    found = dict(await listed(facts, ALL, PageSet.RECORDED))
    site = facts.site()
    assert site is not None
    assert (site["menu"], site["orphans"], site["no_depth"]) == (["/about"], 0, 0)
    assert (found["/ru/"]["depth"], found["/ru/"]["orphan"]) == (0, False)
    assert {path: seen["in_menu"] for path, seen in found.items()} == {
        "/": False,
        "/about": True,
        "/about/": True,
        "/ru/": False,
    }


async def test_main_redirects_in_a_circle(committed: AsyncEngine) -> None:
    """Сверх примеров: `/` и `/r` перенаправляют друг на друга — читать меню не с чего: меню пусто,
    поставщик собран."""
    pages = {**moved("/", "/r", ""), **moved("/r", "/", "")}
    pages["/"] = moved("/", "/r", "")["/"]
    facts = await supplier(committed, pages)
    site = facts.site()
    assert site is not None
    assert (site["outcomes"], site["menu"]) == ({"redirect": 2}, [])


@pytest.mark.parametrize(
    ("crawl_end", "extra"),
    [("лимит 3", 0), (BOUNDS, 0), (None, 0), (EMPTY, LINKS)],
    ids=["лимит", "пределы очереди", "неизвестна", "хвост ссылок"],
)
async def test_a1930_partial_graph_hides_orphans(
    committed: AsyncEngine, crawl_end: str | None, extra: int
) -> None:
    """A1930: `/` → `/a`; `/b` прочитана, ссылок на неё не найдено. Обход кончился лимитом,
    пределами очереди, причина неизвестна — или «пусто», но ссылка на `/b` стоит на `/` за пределом
    списка. Во всех четырёх у `/b` нет ни `inbound`, ни `orphan`; у `/a` `inbound` 1, не сирота; в
    `site()` нет `orphans`, прочие числа на месте."""
    tail = [f"/n{number}" for number in range(extra)]
    root = page("", "/a", *tail, *(["/b"] if extra else []))
    pages = {path: read_page(path, page("")) for path in ("/a", "/b")}
    facts = await supplier(committed, {"/": read_page("/", root), **pages}, crawl_end=crawl_end)
    found = dict(await listed(facts, ALL))
    assert {"inbound", "orphan"}.isdisjoint(found["/b"])
    assert (found["/a"]["inbound"], found["/a"]["orphan"]) == (1, False)
    assert facts.site() == {
        "pages": 3,
        "outcomes": {"read": 3},
        "indexable": 3,
        "depth": {0: 1, 1: 1},
        "no_depth": 1,
        "uncrawled": extra - 1 if extra else 0,
        "menu": [],
    }


async def test_a1931_robots_closed_link_keeps_orphans(committed: AsyncEngine) -> None:
    """A1931: «пусто», списки ссылок целы; на `/` — ссылка на `/x`, закрытый robots.txt: записи нет.
    У `/b` `inbound` 0 и сирота; `orphans` 1, `uncrawled` 1."""
    pages = {path: read_page(path, page("")) for path in ("/a", "/b")}
    facts = await supplier(committed, {"/": read_page("/", page("", "/a", "/x")), **pages})
    found = dict(await listed(facts, ALL))
    assert (found["/b"]["inbound"], found["/b"]["orphan"]) == (0, True)
    site = facts.site()
    assert site is not None
    assert (site["orphans"], site["uncrawled"]) == (1, 1)


@pytest.mark.parametrize(
    ("limits", "batches"),
    [
        ({}, [["/", "/a", "/b", "/c"]]),
        ({"BATCH": 3}, [["/", "/a", "/b"], ["/c"]]),
        ({"BATCH_BYTES": 1}, [["/"], ["/a"], ["/b"], ["/c"]]),
        ({"BATCH_BYTES": 4000}, [["/"], ["/a"], ["/b", "/c"]]),
    ],
    ids=["одна пачка", "по счёту", "по весу", "тяжёлая страница"],
)
async def test_facts_are_read_in_batches_of_bounded_weight(
    committed: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    limits: dict[str, int],
    batches: list[list[str]],
) -> None:
    """Сверх примеров: оба прохода поставщика читают факты пачками — по счёту путей и по весу
    фактов обоих видов в JSON; страница тяжелее предела идёт одна. У `/a` вид `rendered` — больше
    5000 байт. Ссылки ведут и в следующую пачку, и назад: граф, повторы и факты — те же, что одной
    пачкой."""
    pages = {
        "/": read_page("/", page("", "/c", title="Раз")),
        "/a": read_page("/a", page("", "/", "/b", title="Раз")),
        "/b": read_page("/b", page("", "/z", title="Два")),
        "/c": read_page("/c", page("", "/a", title="Раз")),
    }
    whole = await supplier(committed, pages)
    async with AsyncSession(committed) as session:
        await write_facts(session, whole.audit, "/a", {"text": "я" * 2500}, view="rendered")
        await session.commit()
    expected = (whole.site(), await listed(whole, ALL))
    for name, limit in limits.items():
        monkeypatch.setattr(supplier_mod, name, limit)
    first: list[list[str]] = []
    second: list[list[str]] = []
    first_pass, read_facts = supplier_mod._first_pass, supplier_mod.read_facts

    def spied_first(number: int, batch: list[str]) -> Any:
        first.append(list(batch))
        return first_pass(number, batch)

    def spied_read(*args: Any, view: Any, paths: list[str]) -> Any:
        if view == "raw":
            second.append(list(paths))
        return read_facts(*args, view=view, paths=paths)

    monkeypatch.setattr(supplier_mod, "_first_pass", spied_first)
    monkeypatch.setattr(supplier_mod, "read_facts", spied_read)
    facts = await audit_facts(committed, whole.audit, crawl_end=EMPTY)
    assert (facts.site(), await listed(facts, ALL)) == expected
    assert (first, second) == (batches, batches)
    assert expected[1][3][1]["depth"] == 1 and expected[1][1][1]["same_title"] == 2


class _Read(dict[str, Any]):
    """Прочитанные факты, за которыми следит слабая ссылка: у простого словаря её нет."""


async def test_judged_batch_is_released(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Сверх примеров: факты отданной пачки отпущены до чтения следующей — в памяти не больше одной
    пачки и страницы у вызывающего. Пачка — один путь; к чтению каждой живых прочитанных нет."""
    pages = {path: read_page(path, page("", title=path)) for path in ("/", "/a", "/b")}
    facts = await supplier(committed, pages)
    monkeypatch.setattr(supplier_mod, "BATCH", 1)
    real = supplier_mod.read_facts
    kept: list[weakref.ref[_Read]] = []
    alive: list[int] = []

    async def read_facts(*args: Any, view: Any, paths: list[str]) -> AsyncIterator[Any]:
        if view == "raw":
            alive.append(sum(1 for item in kept if item() is not None))
        async for path, seen in real(*args, view=view, paths=paths):
            read = _Read(seen or {})
            kept.append(weakref.ref(read))
            yield path, read
            del read

    monkeypatch.setattr(supplier_mod, "read_facts", read_facts)
    found = await listed(facts, ALL)
    assert ([path for path, _ in found], len(kept), alive) == (["/", "/a", "/b"], 3, [0, 0, 0])


def _titled(facts: Any, _: Any) -> Finding:
    """Тестовое правило «title не пуст»: первый title с буквами — «ОК», иначе «Ошибка»."""
    titles = facts.get("titles") or [""]
    return Finding(Status.OK if titles[0].strip() else Status.ERROR, Basis.FINDING)


async def test_a1154_evaluate_over_supplier(committed: AsyncEngine) -> None:
    """A1154: аудит A1147 — `/` → `/a`, `/a` → `/b` и на себя, `/b` → `/c`, `/c` → `/a`; `/d` без
    ссылок на неё; приоритетный `/q`; у `/b` title пуст. `evaluate` Ч5.1 с правилом «title не
    пуст» внутри `greenlet_spawn`: выводы страниц — по фактам, итог области — по доле строки `98`
    (37 %): одна ошибка из шести — «Внимание». Таблицу фактов держит замок другой транзакции, у
    соединений поставщика `lock_timeout` 200 мс: ошибка базы на чтении фактов выходит из
    `evaluate`."""
    pages = {
        "/": read_page("/", page("", "/a", title="Главная")),
        "/a": read_page("/a", page("", "/b", "/a", title="A")),
        "/b": read_page("/b", page("", "/c")),
        "/c": read_page("/c", page("", "/a", title="C")),
        "/d": read_page("/d", page("", title="D")),
        "/q": read_page("/q", page("", title="Q")),
    }
    facts = await supplier(committed, pages, priority_pages=["/q"])
    rules = {"98": Rule("98", Level.PAGE, _titled)}
    verdict = await greenlet_spawn(evaluate, ALL, rules=rules, facts=facts, marks={})
    assert [(seen.page, seen.finding.status) for seen in verdict.pages] == [
        ("/", Status.OK),
        ("/a", Status.OK),
        ("/b", Status.ERROR),
        ("/c", Status.OK),
        ("/d", Status.OK),
        ("/q", Status.OK),
    ]
    assert (verdict.finding, verdict.tally) == (
        Finding(Status.ATTENTION, Basis.SHARE, threshold=Decimal("37")),
        Tally(5, 0, 1, 0),
    )
    impatient = create_async_engine(
        committed.url, connect_args={"server_settings": {"lock_timeout": "200"}}
    )
    try:
        async with AsyncSession(committed) as holder:
            await holder.execute(text("LOCK TABLE audit_page_facts IN ACCESS EXCLUSIVE MODE"))
            with pytest.raises(DBAPIError, match="lock timeout"):
                await greenlet_spawn(
                    evaluate, ALL, rules=rules, facts=replace(facts, engine=impatient), marks={}
                )
    finally:
        await impatient.dispose()


async def test_two_audits_keep_their_own_facts(committed: AsyncEngine) -> None:
    """Сверх примеров: два аудита одного сайта для разных стран с теми же путями. Второй проход
    разбирает свои страницы, хотя у первого факты путей уже есть; у каждого поставщика — свои title,
    входящие и счёт повторов, и после второго аудита первый тот же."""
    first = await supplier(
        committed,
        {
            "/": read_page("/", page("", "/p", title="Раз")),
            "/p": read_page("/p", page("", title="Раз")),
        },
    )
    before = dict(await listed(first, ALL))
    other = {"status": "running", "job_id": job(2), "started_at": T0, "stage": "a"}
    await insert_committed(audit("a", country="KZ", **other))
    number = await fetchval("SELECT max(id) FROM audits")
    await write_pages(
        committed,
        number,
        {
            "/": read_page("/", page("", title="Два")),
            "/p": read_page("/p", page("", title="Три")),
        },
    )
    assert await parse_pages(sessions(committed), number, job(2), stop=never) is PassEnd.FINISHED
    second = dict(await listed(await audit_facts(committed, number, crawl_end=EMPTY), ALL))
    again = dict(await listed(await audit_facts(committed, first.audit, crawl_end=EMPTY), ALL))
    assert [
        (path, seen["titles"], seen["inbound"], seen["same_title"]) for path, seen in second.items()
    ] == [("/", ["Два"], 0, 0), ("/p", ["Три"], 0, 0)]
    assert [(path, seen["titles"], seen["inbound"]) for path, seen in again.items()] == [
        ("/", ["Раз"], 0),
        ("/p", ["Раз"], 1),
    ]
    assert again == before
