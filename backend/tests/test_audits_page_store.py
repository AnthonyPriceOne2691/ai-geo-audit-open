"""Запись страниц (A782–A788, A790): `write_page`, `close_page`, `given_up` и `page_counts` в
транзакции вызывающего на настоящих фиксациях. Итоги запроса — значения `PageFetch`, собранные
здесь же так, как их отдаёт запрос страницы: сайт не нужен. Аудит № 1 и попытки шагов ставят
помощники тестов шагов (`ready`, `put`); строки страниц читает новое соединение — то есть
зафиксированное. Номер строки в результате шага сверяется с её номером в базе, а не с числом:
счётчик страниц тратят и откаты. Своя запись вызывающего до вызова и команды на сервер за вызов —
`caller` тестов шагов. Коды ответов — именами `httpx.codes`."""

from __future__ import annotations

import asyncio
import gzip
import json
from dataclasses import asdict, replace
from datetime import timedelta
from typing import Any

import dbtools
import httpx
import pytest
from page_fakes import HTML, SITE
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import execute
from test_audits_steps import (
    AUDIT_NUMBER,
    GONE,
    LETTER,
    NOISE,
    NUL,
    alone,
    call,
    caller,
    put,
    ready,
    stored,
)
from test_sets_create import fetch

from ai_geo_audit.audits import closing, page_store, steps
from ai_geo_audit.crawl.page_fetch import Hop, Outcome, PageFetch
from ai_geo_audit.crawl.robots_read import CERTIFICATE

#: Адреса: корень, цель A771 на `www` с запросом, корень без TLS, чужой сайт.
ROOT = f"{SITE}/"
WWW = SITE.replace("://", "://www.") + "/new?x=1"
PLAIN = SITE.replace("https:", "http:") + "/"
AWAY = "https://other.example/x"
OK, MOVED, FOUND = httpx.codes.OK, httpx.codes.MOVED_PERMANENTLY, httpx.codes.FOUND
NOT_FOUND = httpx.codes.NOT_FOUND
#: Копия тела — gzip без отметки времени, как у запроса страницы.
COPY = gzip.compress(HTML, mtime=0)
HEADERS = (
    ("content-type", "text/html; charset=utf-8"),
    ("x-robots-tag", "noindex"),
    ("link", f'<{ROOT}>; rel="canonical"'),
)
#: Причины строк спеки.
CERT_WORDS = "сертификат не прошёл проверку"
ELSEWHERE = "на другую страницу сайта"
#: Отказы входа: тексты пути, пути шага и источника — этой поставки, номер аудита — Ч3.1в.
PATH = "путь страницы — строка от 1 до 2048 байт UTF-8 без знака NUL"
SOURCE = "источник страницы — crawl или export"
OTHER_PATH = "путь запроса «/» — не путь шага «/x»"
NO_AUDIT = "аудита № 99 нет — перечитайте аудиты"
#: Колонки строки страницы, кроме номера и времени записи.
COLUMNS = (
    "audit_id",
    "path",
    "source",
    "url",
    "final_url",
    "status",
    "outcome",
    "reason",
    "cause",
    "chain",
    "headers",
    "elapsed",
    "body_bytes",
    "truncated",
    "copy",
)
PAGES = f"SELECT id, created_at, {', '.join(COLUMNS)} FROM audit_pages ORDER BY id"
#: Второй и третий аудит — копии № 1 на другом языке: «такой же» их не держит.
COPY_AUDIT = (
    "INSERT INTO audits (domain, language, country, mode, page_limit, priority_pages,"
    " check_set_version_id, reference_revision_id) SELECT domain, $1, country, mode, page_limit,"
    " priority_pages, check_set_version_id, reference_revision_id FROM audits WHERE id = 1"
)


def hop(path: str, status: int, location: str | None = None, *, url: str = "") -> Hop:
    """Ответ цепочки по пути сайта; адрес — свой, если дан; секунды до заголовков — 0,01."""
    return Hop(url or f"{SITE}{path}", path, status, location, 0.01)


def fetched(path: str, outcome: Outcome, status: int | None, **fields: Any) -> PageFetch:
    """Итог запроса пути без перенаправлений: адрес запроса и последнего запроса — один, цепочка —
    его ответ, если он был; секунды всего и последнего запроса — разные; прочее — как дано."""
    url = f"{SITE}{path}"
    chain = () if status is None else (hop(path, status),)
    values = {"chain": chain, "seconds": 0.05, "final_seconds": 0.04} | fields
    return PageFetch(
        url=url,
        path=path,
        final_url=url,
        final_path=path,
        status=status,
        outcome=outcome,
        **values,
    )


def read_at(path: str) -> PageFetch:
    """A770: «прочитана» с заголовками, телом и копией."""
    return fetched(path, Outcome.READ, OK, headers=HEADERS, body_bytes=len(HTML), copy=COPY)


def missing(path: str) -> PageFetch:
    """A774: «ошибка ответа» 404 — заголовки есть, тела и копии нет."""
    headers = (("content-type", "text/plain"),)
    return fetched(path, Outcome.ERROR, NOT_FOUND, reason="сайт ответил 404", headers=headers)


READ = read_at("/")
#: A777: сбой соединения — «не прочитана», «повтор поможет».
RESET = fetched("/", Outcome.FAILED, None, reason="соединение сброшено", retry=True)
#: Итоги A772 (два), A775 (pdf) и A776 — по своим путям: для счёта A787.
MIXED = {
    "/": READ,
    "/f": fetched(
        "/f", Outcome.REDIRECT, FOUND, reason="на чужой сайт", chain=(hop("/f", FOUND, AWAY),)
    ),
    "/n": fetched("/n", Outcome.REDIRECT, MOVED, reason="без Location"),
    "/x": missing("/x"),
    "/p": fetched(
        "/p",
        Outcome.NOT_HTML,
        OK,
        reason="тип application/pdf — не HTML",
        headers=(("content-type", "application/pdf"),),
    ),
    "/c": fetched("/c", Outcome.FAILED, None, reason=CERT_WORDS, cause=CERTIFICATE),
}
#: A771, первый случай: `/old` — 301 на `/mid`, там 302 на `www` с якорем; цель — «прочитана».
CHAIN = PageFetch(
    url=f"{SITE}/old",
    path="/old",
    final_url=WWW,
    final_path="/new?x=1",
    status=OK,
    outcome=Outcome.READ,
    chain=(
        hop("/old", MOVED, "/mid"),
        hop("/mid", FOUND, f"{WWW}#f"),
        hop("/new?x=1", OK, url=WWW),
    ),
    headers=HEADERS,
    seconds=0.09,
    final_seconds=0.03,
    body_bytes=len(HTML),
    copy=COPY,
)
#: A771, второй случай: корень без TLS — 301 на корень с TLS, там «прочитана»: путь тот же.
SCHEME = replace(READ, url=PLAIN, chain=(hop("/", MOVED, ROOT, url=PLAIN), hop("/", OK)))
#: A790, третий случай: `/old` — 301 на `/mid`, там 302 на чужой сайт.
AWAY_END = PageFetch(
    url=f"{SITE}/old",
    path="/old",
    final_url=f"{SITE}/mid",
    final_path="/mid",
    status=FOUND,
    outcome=Outcome.REDIRECT,
    reason="на чужой сайт",
    chain=(hop("/old", MOVED, "/mid"), hop("/mid", FOUND, AWAY)),
    headers=(("location", AWAY),),
    seconds=0.04,
    final_seconds=0.02,
)
#: A790, пятый случай: `/old` — 301 на `/new`, там ошибка сертификата.
CERT_END = PageFetch(
    url=f"{SITE}/old",
    path="/old",
    final_url=f"{SITE}/new",
    final_path="/new",
    status=None,
    outcome=Outcome.FAILED,
    reason=CERT_WORDS,
    cause=CERTIFICATE,
    chain=(hop("/old", MOVED, "/new"),),
    seconds=0.03,
    final_seconds=0.01,
)


def row(path: str, value: PageFetch, source: str = "crawl") -> dict[str, Any]:
    """Строка пути без строки цели аудита № 1: поля значения как есть, причины нет — NULL,
    цепочка и заголовки — как их отдаёт JSON, секунды всего — интервалом."""
    return {
        "audit_id": 1,
        "path": path,
        "source": source,
        "url": value.url,
        "final_url": value.final_url,
        "status": value.status,
        "outcome": str(value.outcome),
        "reason": value.reason or None,
        "cause": value.cause,
        "chain": [asdict(step) for step in value.chain],
        "headers": [list(pair) for pair in value.headers],
        "elapsed": timedelta(seconds=value.seconds),
        "body_bytes": value.body_bytes,
        "truncated": value.truncated,
        "copy": value.copy,
    }


async def rows() -> dict[str, dict[str, Any]]:
    """Строки страниц новым соединением — по пути: номер, время записи и `COLUMNS`; цепочка и
    заголовки — разобранным JSON."""
    found = {}
    for number, written_at, *values in await fetch(PAGES):
        page = dict(zip(COLUMNS, values, strict=True))
        page["chain"], page["headers"] = json.loads(page["chain"]), json.loads(page["headers"])
        found[page["path"]] = {"id": number, "created_at": written_at, **page}
    return found


def content(page: dict[str, Any]) -> dict[str, Any]:
    """Строка без номера и времени записи."""
    return {name: page[name] for name in COLUMNS}


def done(page: dict[str, Any], outcome: str, status: int | None) -> dict[str, object]:
    """Результат сделанного шага страницы — итог строки `page`."""
    return {"page": page["id"], "outcome": outcome, "status": status}


async def closed_step(
    engine: AsyncEngine, path: str, value: PageFetch, *, last: bool = False
) -> tuple[object, ...]:
    """`claim_step(№ 1, page, path)` и `close_page` с итогом `value` одной транзакцией, затем
    фиксация; исход закрытия — значением."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        claim = await steps.claim_step(session, 1, "page", path)
        closed = await page_store.close_page(session, claim.number, 1, path, value, last=last)
        await session.commit()
    return tuple(closed)


async def attempts(engine: AsyncEngine, *ends: tuple[PageFetch, bool]) -> list[tuple[object, ...]]:
    """Попытки шага `/` по порядку: первая — `claim_step`, следующие — `next_attempt` с пределом
    2; каждая закрывается `close_page` с итогом и признаком последней, со своей фиксацией. Исходы
    закрытий — значениями."""
    closed = []
    async with AsyncSession(engine, expire_on_commit=False) as session:
        for attempt, (value, last) in enumerate(ends, 1):
            if attempt == 1:
                claim = await steps.claim_step(session, 1, "page", "/")
            else:
                claim = await steps.next_attempt(session, 1, "page", "/", max_attempts=2)
            end = await page_store.close_page(session, claim.number, 1, "/", value, last=last)
            closed.append(tuple(end))
            await session.commit()
    return closed


def counted(counts: dict[Any, int]) -> dict[str, int]:
    """Счёт по исходам — ключи строками."""
    return {str(outcome): number for outcome, number in counts.items()}


async def test_a782_a_page_is_written_whole_and_an_export_row_has_no_copy(
    committed: AsyncEngine,
) -> None:
    """A782: `write_page(№ 1, "/", итог A770)` — строка: источник `crawl`, адрес и адрес
    последнего запроса, код, исход `read`, причин нет, цепочка и заголовки — как в значении,
    секунды, байт тела, «обрезана» — нет, копия — те же байты и распаковывается в тело; время
    записи — время базы (`now()` транзакции записи). Затем `write_page(№ 1, "/x", итог A774
    (404), source="export")` — источник `export`, исход `error`, копии нет. Обе записи —
    «записана» с номером своей строки, исходом и кодом."""
    await ready(committed)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        root = await page_store.write_page(session, 1, "/", READ)
        export = await page_store.write_page(session, 1, "/x", missing("/x"), source="export")
        now = (await session.execute(text("SELECT now()"))).scalar_one()
        await session.commit()
    found = await rows()
    assert content(found["/"]) == row("/", READ)
    assert content(found["/x"]) == row("/x", missing("/x"), "export")
    assert gzip.decompress(found["/"]["copy"]) == HTML
    assert [page["created_at"] for page in found.values()] == [now, now]
    assert tuple(root) == (found["/"]["id"], "read", OK, True)
    assert tuple(export) == (found["/x"]["id"], "error", NOT_FOUND, True)


async def test_a783_a_written_path_is_not_written_again(committed: AsyncEngine) -> None:
    """A783: путь `/` записан итогом A770; второй `write_page` пути `/` с итогом A774 (404) —
    «уже есть»: номер, исход и код записанной строки без записи; строка `/` прежняя (200)."""
    await ready(committed)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        first = await page_store.write_page(session, 1, "/", READ)
        await session.commit()
        again = await page_store.write_page(session, 1, "/", missing("/"))
        await session.commit()
    found = await rows()
    assert tuple(again) == (*tuple(first)[:3], False)
    assert (list(found), content(found["/"])) == (["/"], row("/", READ))


@pytest.mark.parametrize(("commit", "written"), [(True, False), (False, True)])
async def test_a783_two_writes_of_one_path_at_once_make_one_row(
    committed: AsyncEngine, commit: bool, written: bool
) -> None:
    """A783: две сессии пишут путь `/y`: первая без фиксации, вторая ждёт её (видна в
    `pg_locks`); первая фиксирует — у второй «уже есть» без ошибки, строка одна — первой записи.
    Отдельно — первая откатывает: вторая пишет свою строку."""
    await ready(committed)
    mine, theirs = read_at("/y"), missing("/y")
    async with AsyncSession(committed, expire_on_commit=False) as one:
        took = await page_store.write_page(one, 1, "/y", mine)
        second = asyncio.create_task(alone(committed, call(page_store.write_page, 1, "/y", theirs)))
        waiting = await dbtools.row_waiters()
        await (one.commit() if commit else one.rollback())
    outcome = await second
    kept = mine if commit else theirs
    found = await rows()
    assert (tuple(took)[1:], waiting) == (("read", OK, True), 1)
    assert tuple(outcome)[1:] == (str(kept.outcome), kept.status, written)
    assert (list(found), content(found["/y"])) == (["/y"], row("/y", kept))


async def test_a784_a_closed_page_step_is_done_with_its_row(committed: AsyncEngine) -> None:
    """A784: `claim_step(№ 1, page, "/")`, затем `close_page` с итогом A770 и `last` — нет в той
    же транзакции, фиксация: шаг «сделан» с результатом `{"page": номер строки, "outcome":
    "read", "status": 200}`, строка одна; снова `claim_step` — «сделан» с тем же результатом,
    без записи: вызывающему качать нечего."""
    await ready(committed)
    closed = await closed_step(committed, "/", READ)
    again = await alone(committed, call(steps.claim_step, 1, "page", "/"))
    found = await rows()
    result = done(found["/"], "read", OK)
    made = "сделан: шаг № 1, попытка 1"
    assert closed == (1, 1, "done", made, True)
    assert again == (1, 1, "done", result, made, False)
    assert (list(found), content(found["/"])) == (["/"], row("/", READ))


async def test_a784_a_step_of_a_written_path_is_done_with_the_written_row(
    committed: AsyncEngine,
) -> None:
    """A784: путь `/x` записан — `write_page(№ 1, "/x", итог A774 (404), source="export")`; затем
    `claim_step(№ 1, page, "/x")` и `close_page` с итогом запроса `/x` — «прочитана». Строка `/x`
    прежняя (`export`, 404), шаг «сделан» её итогом: `{"page": её номер, "outcome": "error",
    "status": 404}`."""
    await ready(committed)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await page_store.write_page(session, 1, "/x", missing("/x"), source="export")
        await session.commit()
    closed = await closed_step(committed, "/x", read_at("/x"))
    found = await rows()
    assert closed == (1, 1, "done", "сделан: шаг № 1, попытка 1", True)
    assert (list(found), content(found["/x"])) == (["/x"], row("/x", missing("/x"), "export"))
    assert await stored() == [(1, 1, "done", done(found["/x"], "error", NOT_FOUND), None, None)]


async def test_a785_a_failure_worth_a_retry_leaves_no_row_until_the_next_attempt(
    committed: AsyncEngine,
) -> None:
    """A785: попытка 1 — итог A777 «соединение сброшено», `last` — нет: «не удался (повтор
    поможет)», строки нет; `next_attempt(…, max_attempts=2)`, попытка 2 — итог A770: строка
    «прочитана», шаг «сделан»."""
    await ready(committed)
    closed = await attempts(committed, (RESET, False), (READ, False))
    found = await rows()
    failed = "не удался: шаг № 1, попытка 1 — соединение сброшено (повтор поможет)"
    assert closed == [
        (1, 1, "failed", failed, True),
        (2, 2, "done", "сделан: шаг № 2, попытка 2", True),
    ]
    assert (list(found), content(found["/"])) == (["/"], row("/", READ))
    assert (await stored())[1][3] == done(found["/"], "read", OK)


async def test_a785_the_last_attempt_writes_its_failure(committed: AsyncEngine) -> None:
    """A785: попытка 2 — снова сбой, `last` — да: строка «не прочитана: соединение сброшено»,
    шаг «сделан» её итогом без кода."""
    await ready(committed)
    closed = await attempts(committed, (RESET, False), (RESET, True))
    found = await rows()
    assert closed[1] == (2, 2, "done", "сделан: шаг № 2, попытка 2", True)
    assert (list(found), content(found["/"])) == (["/"], row("/", RESET))
    assert (await stored())[1][3] == done(found["/"], "failed", None)


async def test_a786_a_close_rolled_back_leaves_nothing_and_the_next_attempt_writes_once(
    committed: AsyncEngine,
) -> None:
    """A786: `close_page` и исключение до фиксации — откат: строки нет, попытка «в работе».
    Брошенную попытку закрывает `fail_step` с видом «повтор поможет» (как это сделает Ч3.4), затем
    `next_attempt` и `close_page` — одна строка, шаг № 2 «сделан»."""
    await ready(committed)
    await put(committed, "/", "running")
    with pytest.raises(RuntimeError, match="обрыв"):
        async with AsyncSession(committed, expire_on_commit=False) as session:
            await page_store.close_page(session, 1, 1, "/", READ, last=False)
            raise RuntimeError("обрыв до фиксации")
    after = (await rows(), await stored())
    await alone(committed, call(closing.fail_step, 1, GONE, failure="retry"))
    async with AsyncSession(committed, expire_on_commit=False) as session:
        again = await steps.next_attempt(session, 1, "page", "/", max_attempts=3)
        await page_store.close_page(session, again.number, 1, "/", READ, last=False)
        await session.commit()
    found = await rows()
    assert after == ({}, [(1, 1, "running", None, None, None)])
    assert (list(found), content(found["/"])) == (["/"], row("/", READ))
    assert [step[:3] for step in await stored()] == [(1, 1, "failed"), (2, 2, "done")]


async def test_a786_a_given_up_page_is_written_failed_with_the_words(
    committed: AsyncEngine,
) -> None:
    """A786: попытки `/z` исчерпаны — три «не удался (повтор поможет)», `next_attempt` с пределом
    3 — «попытки исчерпаны…»; `write_page` значения `given_up(адрес, слова исхода)` — строка «не
    прочитана», причина — слова исхода, кода, цепочки и копии нет."""
    await ready(committed)
    await put(committed, "/z", "retry", "retry", "retry")
    url = f"{SITE}/z"
    async with AsyncSession(committed, expire_on_commit=False) as session:
        claim = await steps.next_attempt(session, 1, "page", "/z", max_attempts=3)
        value = page_store.given_up(url, claim.words)
        await page_store.write_page(session, 1, "/z", value)
        await session.commit()
    found = (await rows())["/z"]
    assert (claim.state, claim.words.startswith("попытки исчерпаны")) == ("exhausted", True)
    assert (value.url, value.outcome, value.reason, value.retry) == (
        url,
        "failed",
        claim.words,
        False,
    )
    assert (found["outcome"], found["reason"], found["status"]) == ("failed", claim.words, None)
    assert (found["chain"], found["copy"]) == ([], None)


async def test_a787_pages_are_counted_by_outcome_for_their_audit(committed: AsyncEngine) -> None:
    """A787: у № 1 записи итогов A770, A772 (две), A774 (404), A775 (pdf), A776; у № 2 — одна;
    у № 3 — ни одной. `page_counts`: у № 1 `read` — 1, `redirect` — 2, `error` — 1, `not_html` —
    1, `failed` — 1; у № 2 — только его запись; у № 3 — пусто."""
    await ready(committed)
    for language in ("en", "pl"):
        await execute(COPY_AUDIT, language)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        for path, value in MIXED.items():
            await page_store.write_page(session, 1, path, value)
        await page_store.write_page(session, 2, "/", READ)
        await session.commit()
        counts = [counted(await page_store.page_counts(session, audit)) for audit in (1, 2, 3)]
    mixed = {"read": 1, "redirect": 2, "error": 1, "not_html": 1, "failed": 1}
    assert counts == [mixed, {"read": 1}, {}]


#: Отказы записи: путь пустой, 2049 знаков ASCII, 1025 знаков кириллицы (2050 байт), с NUL;
#: номер аудита строкой — до запроса к базе.
WRITES: list[tuple[tuple[object, ...], str]] = [
    ((1, "", READ), PATH),
    ((1, NOISE + "x", READ), PATH),
    ((1, LETTER * 1025, READ), PATH),
    ((1, "/" + NUL, READ), PATH),
    (("1", "/", READ), AUDIT_NUMBER),
]


async def test_a788_unfit_input_is_refused_and_the_caller_goes_on(committed: AsyncEngine) -> None:
    """A788: одна транзакция вызывающего. `write_page` с путём `""`, длиннее 2048 байт, с NUL, с
    номером аудита `"1"`, сверх строки спеки — с источником `import`, и `close_page` шага `/x` с
    итогом A770 (путь запроса — `/`) — отказ словами до запроса к базе; аудит № 99 — «аудита
    № 99 нет — перечитайте аудиты» после чтения. У каждого отказа запись вызывающего цела (Z),
    следующий запрос в его транзакции проходит, шаг `/x` «в работе». Затем пути `/` (1 байт) и
    2048 случайных знаков — «записана»."""
    await ready(committed)
    await put(committed, "/x", "running")
    refused = [call(page_store.write_page, *args) for args, _ in WRITES]
    refused.append(call(page_store.write_page, 1, "/", READ, source="import"))
    other = call(page_store.close_page, 1, 1, "/x", READ, last=False)
    absent = call(page_store.write_page, 99, "/", READ)
    edges = [call(page_store.write_page, 1, path, READ) for path in ("/", NOISE)]
    seen, kept = await caller(committed, *refused, other, absent, *edges)
    texts = [*(refusal for _, refusal in WRITES), SOURCE]
    before_base = [(refusal, False, [(1, "running")]) for refusal in texts]
    assert seen[:-2] == [
        *before_base,
        (OTHER_PATH, False, [(1, "running")]),
        (NO_AUDIT, True, [(1, "running")]),
    ]
    assert [tuple(outcome)[1:] for outcome, _, _ in seen[-2:]] == [("read", OK, True)] * 2
    assert (kept, sorted(await rows())) == (len(seen), sorted(["/", NOISE]))


async def test_a790_a_redirect_to_another_page_of_the_site_makes_two_rows(
    committed: AsyncEngine,
) -> None:
    """A790: `close_page` шага `/old` с итогом A771 (первый случай) — две строки. `/old` —
    «перенаправление», «на другую страницу сайта», код 301, адрес последнего запроса — цели,
    цепочка — три ответа, заголовков, тела и копии нет, секунды всего. `/new?x=1` — «прочитана»,
    код 200, адрес запроса и последнего запроса — цели, цепочка — один её ответ, заголовки, байт
    тела и копия — из итога, секунды — последнего запроса. Шаг «сделан» итогом строки `/old`:
    `redirect`, 301; `page_counts` — `redirect` 1, `read` 1."""
    await ready(committed)
    closed = await closed_step(committed, "/old", CHAIN)
    found = await rows()
    async with AsyncSession(committed) as session:
        counts = counted(await page_store.page_counts(session, 1))
    step = row("/old", CHAIN) | {
        "status": MOVED,
        "outcome": "redirect",
        "reason": ELSEWHERE,
        "headers": [],
        "body_bytes": 0,
        "copy": None,
    }
    target = row("/new?x=1", CHAIN) | {
        "url": WWW,
        "chain": [asdict(CHAIN.chain[-1])],
        "elapsed": timedelta(seconds=CHAIN.final_seconds),
    }
    assert closed == (1, 1, "done", "сделан: шаг № 1, попытка 1", True)
    assert sorted(found) == ["/new?x=1", "/old"]
    assert (content(found["/old"]), content(found["/new?x=1"])) == (step, target)
    assert await stored() == [(1, 1, "done", done(found["/old"], "redirect", MOVED), None, None)]
    assert counts == {"redirect": 1, "read": 1}


async def test_a790_a_redirect_on_the_same_path_makes_one_row(committed: AsyncEngine) -> None:
    """A790: `close_page` шага `/` с итогом второго случая A771 (смена схемы) — одна строка `/`,
    «прочитана», цепочка — два ответа."""
    await ready(committed)
    await closed_step(committed, "/", SCHEME)
    found = await rows()
    assert (list(found), content(found["/"])) == (["/"], row("/", SCHEME))
    assert await stored() == [(1, 1, "done", done(found["/"], "read", OK), None, None)]


async def test_a790_a_redirect_that_ends_away_makes_one_row(committed: AsyncEngine) -> None:
    """A790: `close_page` шага `/old` с итогом запроса: `/old` — 301 на `/mid`, `/mid` — 302 на
    чужой сайт — одна строка `/old`: «перенаправление», «на чужой сайт», код 301 — последнего
    ответа на её пути, цепочка — два ответа; строки `/mid` нет."""
    await ready(committed)
    await closed_step(committed, "/old", AWAY_END)
    found = await rows()
    old = found["/old"]
    assert list(found) == ["/old"]
    assert (old["outcome"], old["reason"], old["status"]) == ("redirect", "на чужой сайт", MOVED)
    assert old["chain"] == [asdict(step) for step in AWAY_END.chain]
    assert await stored() == [(1, 1, "done", done(old, "redirect", MOVED), None, None)]


async def test_a790_a_written_target_gets_no_second_row(committed: AsyncEngine) -> None:
    """A790: путь `/new?x=1` уже записан (итог A774 (404), `export`), затем `close_page` шага
    `/old` с итогом A771 — строка `/old` записана, строка `/new?x=1` прежняя (`export`, 404),
    второй нет."""
    await ready(committed)
    async with AsyncSession(committed, expire_on_commit=False) as session:
        await page_store.write_page(session, 1, "/new?x=1", missing("/new?x=1"), source="export")
        await session.commit()
    await closed_step(committed, "/old", CHAIN)
    found = await rows()
    kept = row("/new?x=1", missing("/new?x=1"), "export")
    assert sorted(found) == ["/new?x=1", "/old"]
    assert (content(found["/new?x=1"]), found["/old"]["outcome"]) == (kept, "redirect")


async def test_a790_a_failed_target_gets_its_own_failed_row(committed: AsyncEngine) -> None:
    """A790: `close_page` шага `/old` с итогом запроса: `/old` — 301 на `/new`, там ошибка
    сертификата, как в A776 — две строки: `/old` — «перенаправление», код 301; `/new` — «не
    прочитана», `cause` «сертификат», кода и цепочки нет."""
    await ready(committed)
    await closed_step(committed, "/old", CERT_END)
    found = await rows()
    old, new = found["/old"], found["/new"]
    assert sorted(found) == ["/new", "/old"]
    assert (old["outcome"], old["reason"], old["status"]) == ("redirect", ELSEWHERE, MOVED)
    assert (old["cause"], new["cause"]) == (None, CERTIFICATE)
    assert (new["outcome"], new["reason"]) == ("failed", CERT_WORDS)
    assert (new["status"], new["chain"], new["url"]) == (None, [], f"{SITE}/new")


async def test_a_path_whose_last_request_has_no_answer_has_no_code(committed: AsyncEngine) -> None:
    """Второй случай A776 (решение ведущей 2026-12-11): `http://site.example/` — 301 на
    `https://site.example/`, там ошибка сертификата — одна строка `/`: «не прочитана», кода нет —
    у последнего запроса на её пути ответа нет; 301 — в цепочке."""
    await ready(committed)
    value = PageFetch(
        url=PLAIN,
        path="/",
        final_url=ROOT,
        final_path="/",
        status=None,
        outcome=Outcome.FAILED,
        reason=CERT_WORDS,
        cause=CERTIFICATE,
        chain=(hop("/", MOVED, ROOT, url=PLAIN),),
        seconds=0.03,
        final_seconds=0.01,
    )
    await closed_step(committed, "/", value)
    found = await rows()
    assert (list(found), content(found["/"])) == (["/"], row("/", value))
    assert await stored() == [(1, 1, "done", done(found["/"], "failed", None), None, None)]


async def test_the_step_row_takes_the_last_answer_on_its_path_and_no_mark(
    committed: AsyncEngine,
) -> None:
    """Строка пути шага — код последнего ответа на её пути и без отметки «обрезана»:
    `http://site.example/old` — 301 на `https://site.example/old`, там 302 на `/new`, там
    «прочитана», тело обрезано потолком. Строка `/old` — код 302, «обрезана» — нет; строка `/new` —
    код цели, «обрезана» — да."""
    await ready(committed)
    plain_old = f"{PLAIN}old"
    chain = (hop("/old", MOVED, f"{SITE}/old", url=plain_old), hop("/old", FOUND, "/new"))
    value = PageFetch(
        url=plain_old,
        path="/old",
        final_url=f"{SITE}/new",
        final_path="/new",
        status=OK,
        outcome=Outcome.READ,
        chain=(*chain, hop("/new", OK)),
        headers=HEADERS,
        seconds=0.06,
        final_seconds=0.02,
        body_bytes=len(HTML),
        truncated=True,
        copy=COPY,
    )
    await closed_step(committed, "/old", value)
    found = await rows()
    old, new = found["/old"], found["/new"]
    assert (old["status"], old["truncated"], len(old["chain"])) == (FOUND, False, 3)
    assert (new["status"], new["truncated"], new["copy"]) == (OK, True, COPY)


async def test_a_failure_on_the_target_worth_a_retry_retries_the_whole_step(
    committed: AsyncEngine,
) -> None:
    """Сбой на цели — как сбой страницы: `/old` — 301 на `/new`, там сбой соединения («повтор
    поможет»), попытка не последняя — «не удался (повтор поможет)», ни одной строки."""
    await ready(committed)
    value = replace(CERT_END, reason="соединение сброшено", cause=None, retry=True)
    closed = await closed_step(committed, "/old", value)
    failed = "не удался: шаг № 1, попытка 1 — соединение сброшено (повтор поможет)"
    assert (closed, await rows()) == ((1, 1, "failed", failed, True), {})


async def test_a_second_close_of_a_closed_step_changes_nothing(committed: AsyncEngine) -> None:
    """Шаг `/` закрыт итогом A770; второй `close_page` того же шага с итогом A774 (404) — шаг
    «сделан» прежде, без записи; строка `/` прежняя."""
    await ready(committed)
    await closed_step(committed, "/", READ)
    again = await alone(committed, call(page_store.close_page, 1, 1, "/", missing("/"), last=True))
    found = await rows()
    assert again == (1, 1, "done", "шаг № 1 уже «сделан» — не перезаписан", False)
    assert (list(found), content(found["/"])) == (["/"], row("/", READ))
