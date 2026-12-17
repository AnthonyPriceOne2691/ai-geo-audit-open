"""Создание аудита `POST /api/audits` (Ч3.9в1; A971–A977, A979–A981) с пропусками учёток Ч1.9, на
настоящих Postgres и Redis: приложение — в области запуска (`entrytools.running`), клиента звонка
заводит он. Время строки ключа двигает сырая команда. Ожидания — словами спеки литералом."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

import api_probes as probes
import authtools
import dbtools
import entrytools
import httpx
import params_sample
import pytest
import redistools
from authtools import accounts, hashes  # noqa: F401 -- фикстуры по именам
from params_sample import ONE
from passtools import signing  # noqa: F401 -- фикстура по имени: секрет `S`
from sqlalchemy.ext.asyncio import AsyncEngine
from test_api_audits_list import freeze
from test_audits_create import P, arrange, count, execute
from test_audits_races import holding
from test_request_keys import AGE
from test_sets_create import ARCHIVE, fetch, ids_of, raw_set
from test_sets_models import NAME, OTHER

from ai_geo_audit.access.models import User
from ai_geo_audit.api import audit_create
from ai_geo_audit.audits import create, params, request_keys
from ai_geo_audit.logs import setup as log_setup
from ai_geo_audit.queue.contract import audit_queue
from ai_geo_audit.storage import locks

PATH = "/api/audits"
HEADER = "Idempotency-Key"
K1, K2 = str(uuid.UUID(int=1)), str(uuid.UUID(int=2))
JOURNAL = "SELECT audit_id, from_status, to_status, author_id FROM audit_transitions ORDER BY id"
KEYS = "SELECT user_id, key::text, audit_id FROM request_keys ORDER BY id"
#: Годный ввод с доменом латиницей: вид домена в ответе — он же.
GOOD: dict[str, Any] = P | {"domain": "example.org", "priority_pages": ["https://example.org/"]}


def rings() -> int:
    """Задач в очереди `audits` Redis теста."""
    return len(audit_queue(redistools.client(redistools.session_db())).job_ids)


class Site:
    """Клиент формы: учётки примеров, набор `NAME` и запрос создания."""

    def __init__(self, http: httpx.AsyncClient, people: dict[str, User], set_id: int) -> None:
        self.http, self.accounts, self.set_id = http, people, set_id

    async def post(self, who: str, key: str | None = K1, **changes: Any) -> httpx.Response:
        body = GOOD | {"set_id": self.set_id} | changes
        headers = authtools.pass_of(self.accounts[who])
        headers |= {} if key is None else {HEADER: key}
        return await self.http.post(PATH, json=body, headers=headers)


@pytest.fixture
async def site(
    committed: AsyncEngine,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    redis_url: str,
) -> AsyncIterator[Site]:
    await arrange(committed)
    async with entrytools.running() as http:
        await entrytools.without_watcher()
        yield Site(http, accounts, (await ids_of(NAME))[0])


def told(response: httpx.Response) -> list[tuple[str, str]]:
    """Причины отказа `audit-refused`; `detail` — они же через «; »."""
    body = response.json()
    assert (response.status_code, body["kind"], body["retry"]) == (400, "audit-refused", False)
    assert body["detail"] == "; ".join(reason["text"] for reason in body["reasons"])
    return [(reason["field"], reason["text"]) for reason in body["reasons"]]


def wrong(response: httpx.Response) -> list[dict[str, Any]]:
    """Ошибки 422 `invalid`."""
    assert (response.status_code, response.json()["kind"]) == (422, "invalid")
    return response.json()["errors"]


async def test_a971_the_user_creates_an_audit_and_the_queue_is_rung_once(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A971: 201 и карточка «в очереди» — та же, что у `GET` при одном времени чтения; строка
    журнала «— → в очереди» с автором, строка ключа, ровно одна задача в очереди; `no-store` — от
    сервиса."""
    freeze(monkeypatch)
    before = rings()
    made = await site.post("u", queries=["запрос"], logs_ai_bots="served")
    user = site.accounts["u"].id
    card = made.json()
    read = await site.http.get(f"{PATH}/1", headers=authtools.pass_of(site.accounts["u"]))
    assert (made.status_code, made.headers["cache-control"]) == (201, "no-store")
    assert card == read.json()
    assert (card["id"], card["status"], card["domain"], card["place"]) == (
        1,
        "queued",
        "example.org",
        1,
    )
    assert card["set"] == {"id": site.set_id, "name": NAME, "version": 1}
    assert (card["queries"], card["logs_ai_bots"], card["page_limit"]) == (
        ["запрос"],
        "served",
        ONE.page_limit_default,
    )
    assert await fetch(JOURNAL) == [(1, None, "queued", user)]
    assert await fetch(KEYS) == [(user, K1, 1)]
    assert rings() - before == 1


async def test_a972_the_same_key_is_the_same_audit(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A972: тот же запрос ещё раз — 201 с той же карточкой при одном времени чтения, записей и
    звонка нет; порядок ключей тела и запись UUID другие — всё тот же запрос; тот же ключ с другим
    телом — 422 `key_reused`; у другой учётки тот же ключ — свой запрос."""
    freeze(monkeypatch)
    first = await site.post("u")
    before = rings()
    again = await site.post("u")
    body = dict(reversed((GOOD | {"set_id": site.set_id}).items()))
    headers = authtools.pass_of(site.accounts["u"]) | {HEADER: uuid.UUID(K1).hex.upper()}
    other = await site.http.post(PATH, json=body, headers=headers)
    for reply in (again, other):
        assert (reply.status_code, reply.json()) == (201, first.json())
    reused = await site.post("u", mode="urgent")
    assert wrong(reused) == [{"loc": ["header", HEADER], "type": "key_reused"}]
    assert (await count(), len(await fetch(KEYS)), rings() - before) == (1, 1, 0)
    assert (await site.post("m", country="PL")).json()["id"] == 2


@pytest.mark.parametrize(("key", "kind"), [(None, "missing"), ("abc", "uuid_parsing")])
async def test_a972_a_key_is_needed_and_is_a_uuid(site: Site, key: str | None, kind: str) -> None:
    """A972: без ключа и с ключом не UUID — 422 у заголовка, записей нет."""
    assert wrong(await site.post("u", key)) == [{"loc": ["header", HEADER], "type": kind}]
    assert await count() == 0


BODIES: dict[str, tuple[dict[str, Any], list[str], str]] = {
    "незнакомое поле": ({"pages": 5}, ["body", "pages"], "extra_forbidden"),
    "набор — ноль": ({"set_id": 0}, ["body", "set_id"], "greater_than_equal"),
    "набор — за краем": ({"set_id": 2**63}, ["body", "set_id"], "less_than_equal"),
    "набор — текст": ({"set_id": "1"}, ["body", "set_id"], "int_type"),
    "набор — да": ({"set_id": True}, ["body", "set_id"], "int_type"),
}


@pytest.mark.parametrize("case", list(BODIES))
async def test_the_schema_holds_the_names_and_the_set(site: Site, case: str) -> None:
    """Незнакомое поле и `set_id` не целым от 1 — 422 без введённого."""
    changes, loc, kind = BODIES[case]
    assert wrong(await site.post("u", **changes)) == [{"loc": loc, "type": kind}]


async def test_a_body_that_is_not_an_object_is_422(site: Site) -> None:
    """Тело списком и без `set_id` — 422."""
    headers = authtools.pass_of(site.accounts["u"]) | {HEADER: K1}
    listed = await site.http.post(PATH, json=[GOOD], headers=headers)
    bare = await site.http.post(PATH, json=GOOD, headers=headers)
    assert wrong(listed)[0]["loc"] == ["body"]
    assert wrong(bare) == [{"loc": ["body", "set_id"], "type": "missing"}]


def test_the_schema_has_the_fields_of_the_creation() -> None:
    """Поля тела — ровно поля ввода создания и `set_id`, по порядку."""
    assert list(audit_create.CreateBody.model_fields) == [*params.KEYS, "set_id"]


def test_the_fingerprint_is_of_the_meaning_not_of_the_text() -> None:
    """Порядок ключей отпечатка не меняет, значение — меняет; одиночный суррогат не роняет."""
    print_of = audit_create.fingerprint
    assert print_of({"a": 1, "b": [2]}) == print_of({"b": [2], "a": 1})
    texts = [{"a": 1}, {"a": "1"}, {"a": True}, {"a": None}, {}, {"a": json.loads('"\\ud800"')}]
    assert len({print_of(text) for text in texts}) == len(texts)
    assert all(len(print_of(text)) == 64 for text in texts)


async def test_a973_two_at_once(site: Site) -> None:
    """A973: два запроса с одним ключом ждут замок создания — один аудит, оба 201 с одним номером;
    с разными ключами на ту же тройку — 201 и 409 `same-audit`."""
    for keys, codes in (((K1, K1), [201, 201]), ((K1, K2), [201, 409])):
        country = "UA" if codes == [201, 201] else "PL"
        if country == "PL":
            await execute("DELETE FROM request_keys")
        async with holding():
            sent = [asyncio.create_task(site.post("u", key, country=country)) for key in keys]
            assert await dbtools.lock_waiters(locks.AUDIT_START, at_least=2) == 2
        replies = await asyncio.gather(*sent)
        assert sorted(reply.status_code for reply in replies) == codes
        numbers = {r.json().get("id") or r.json()["audit"]["id"] for r in replies}
        assert len(numbers) == 1
    assert await count() == 2


async def test_a974_an_old_key_does_the_work_again(site: Site) -> None:
    """A974: строке ключа больше суток — тройка занята: 409 `same-audit`; свободна: новый аудит."""
    await site.post("u")
    await execute(AGE, -1)
    assert (await site.post("u")).status_code == 409
    await execute("UPDATE audits SET status = 'done'")
    again = await site.post("u")
    assert (again.status_code, again.json()["id"] != 1, await count()) == (201, True, 2)


async def test_a975_all_reasons_come_at_once(site: Site) -> None:
    """A975: негодный домен, лишняя страница, язык `xx`, режим `fast` — причины по порядку полей
    ввода; строк в базе нет. Без домена и с `fast` — образец `audit-refused` договора."""
    most = ONE.priority_pages_max
    pages = [f"https://example.org/{n}" for n in range(most + 1)]
    refused = await site.post("u", domain="a..b", priority_pages=pages, language="xx", mode="fast")
    assert told(refused) == [
        ("domain", "домен не разобран: пустая метка — проверьте адрес"),
        ("priority_pages", f"приоритетных страниц — не больше {most} — оставьте {most}"),
        ("language", "язык не из списка для этой страны — выберите язык из списка"),
        ("mode", "режим — срочный или экономный — выберите режим"),
    ]
    assert (await count(), await fetch(KEYS)) == (0, [])
    assert authtools.refused(await site.post("u", domain=None, mode="fast"), "audit-refused") == []


async def test_a976_the_set_is_refused_in_its_own_words(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A976: набора нет; набор в архиве; версия ушла в архив между выбором и созданием — 400 с
    `set_id`, трижды своими словами."""
    archived = await raw_set(OTHER, (1, "archived", 0, ["91"]))
    found = [await site.post("u", set_id=999), await site.post("u", set_id=archived)]
    version, real = (await ids_of(NAME))[1][0], create.create_audit

    async def archived_then_created(*args: Any, **kwargs: Any) -> Any:
        await execute(ARCHIVE, version)
        return await real(*args, **kwargs)

    monkeypatch.setattr(create, "create_audit", archived_then_created)
    found.append(await site.post("u"))
    assert [told(reply) for reply in found] == [
        [("set_id", "набора № 999 нет — перечитайте наборы и выберите набор снова")],
        [("set_id", f"набор «{OTHER}» сейчас не действует — выберите другой набор")],
        [
            (
                "set_id",
                f"набор «{NAME}», версия 1 уже не активна — перечитайте наборы и выберите набор"
                " снова",
            )
        ],
    ]
    assert await count() == 0


async def test_a977_crawl_settings_follow_the_role_of_the_pass(site: Site) -> None:
    """A977, A1404: «без robots.txt» и предел не по умолчанию от Юзера — причины полей, с негодным
    доменом — три разом; от Руководителя и Админа — 201. Форма показывает поля обхода тем же
    ролям."""
    crawl = {"ignore_robots": True, "page_limit": ONE.page_limits[-1]}
    robots = ("ignore_robots", "Отключать robots.txt могут только Руководитель и Админ")
    limit = ("page_limit", "Предел страниц не по умолчанию ставят только Руководитель и Админ")
    domain = ("domain", "укажите домен")
    assert told(await site.post("u", ignore_robots=True)) == [robots]
    assert told(await site.post("u", page_limit=crawl["page_limit"])) == [limit]
    assert told(await site.post("u", domain="", **crawl)) == [domain, limit, robots]
    made = {"m": await site.post("m", **crawl), "a": await site.post("a", country="PL", **crawl)}
    for who, reply in made.items():
        assert (reply.status_code, reply.json()["ignore_robots"]) == (201, True)
        assert reply.json()["page_limit"] == crawl["page_limit"]
        form = await site.http.get("/api/audit-form", headers=authtools.pass_of(site.accounts[who]))
        assert form.json()["crawl"] is True


async def test_a979_the_same_audit_is_named(site: Site) -> None:
    """A979: такой же идёт — 409 образцом договора: номер, статус и домен того, что идёт; статус —
    нынешний; ключ отказа не занимает. A2034: слова об отмене — только тому, кто вправе отменить."""
    await site.post("u")
    assert authtools.refused(await site.post("m", K2), "same-audit") == []
    await execute("UPDATE audits SET status = 'paused'")
    paused = (await site.post("m", K2)).json()
    said = "Такой же аудит уже идёт — № 1, «на паузе», example.org; дождитесь его конца"
    assert paused["detail"] == said + " или отмените его"
    assert (await site.post("u", K2)).json()["detail"] == said
    assert paused["audit"] == {"id": 1, "status": "paused", "domain": "example.org"}
    assert len(await fetch(KEYS)) == 1


async def test_a980_failures_are_settled_by_the_same_key(
    site: Site, committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A980: сбой записи — 500 `internal`, ни аудита, ни ключа, повтор создаёт; сбой после фиксации
    — 500, повтор тем же ключом — 201 с тем же аудитом, второго нет."""

    async def failing(*_: object) -> None:
        raise RuntimeError("подмена: сбой записи ключа")

    with monkeypatch.context() as patch:
        patch.setattr(request_keys, "keep", failing)
        failed = await site.post("u")
    assert authtools.refused(failed, "internal") == []
    assert (await count(), await fetch(KEYS)) == (0, [])
    assert (await site.post("u")).status_code == 201

    real = create._work

    async def lost_after_commit(session: Any, *args: Any) -> Any:
        await real(session, *args)
        await session.commit()
        raise create.AuditCommitError("подмена: ответ фиксации потерян")

    with monkeypatch.context() as patch:
        patch.setattr(create, "_work", lost_after_commit)
        lost = await site.post("u", K2, country="PL")
    assert authtools.refused(lost, "internal") == []
    again = await site.post("u", K2, country="PL")
    assert (again.status_code, again.json()["country"], await count()) == (201, "PL", 2)


async def test_a980_a_busy_lock_is_503_and_keeps_the_key_free(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A980: замок создания держат дольше предела — 503 `busy` с `Retry-After`, ключ не занят."""
    monkeypatch.setattr(create, "LOCK_WAIT_SECONDS", 1)
    async with holding():
        busy = await site.post("u")
    assert authtools.refused(busy, "busy") == []
    assert (await count(), await fetch(KEYS)) == (0, [])


async def test_an_unset_settings_key_is_internal(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ключ пределов не задан — 500 `internal`, имени ключа в ответе нет."""
    params_sample.unset(monkeypatch, "AUDIT_PAGE_LIMITS")
    failed = await site.post("a")
    assert authtools.refused(failed, "internal") == []
    assert "AUDIT_PAGE_LIMITS" not in failed.text


async def test_a981_an_unreachable_redis_does_not_undo_the_audit(
    committed: AsyncEngine,
    accounts: dict[str, User],  # noqa: F811 -- фикстура
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A981: Redis недоступен — 201, аудит «в очереди»; в журнале — строка о звонке с номером
    аудита, адреса и пароля Redis нет."""
    await arrange(committed)
    mark = "a981-mark"
    nowhere = "redis://:" + mark + "@127.0.0.1:1"
    probes.use_database(monkeypatch, dbtools.own_url(), redis=nowhere)
    app = authtools.app()
    log_setup.setup_logging(fmt="json")
    async with entrytools.running(app) as http:
        made = await Site(http, accounts, (await ids_of(NAME))[0]).post("u")
    assert (made.status_code, made.json()["status"]) == (201, "queued")
    err = capsys.readouterr().err
    said = [r["message"] for r in authtools.json_records(err) if r.get("event") == "ring-not-sent"]
    assert said == ["звонок не ушёл: аудит № 1 ждёт следующего события"]
    assert mark not in err and "127.0.0.1:1" not in err


async def test_a971_the_creation_needs_a_working_user(site: Site) -> None:
    """Без пропуска — `signed-out`, с временным паролем — `change-password`: записей нет."""
    out = await site.http.post(PATH, json=GOOD | {"set_id": site.set_id}, headers={HEADER: K1})
    assert authtools.refused(out, "signed-out") == []
    assert authtools.refused(await site.post("n"), "change-password") == []
    assert await count() == 0
