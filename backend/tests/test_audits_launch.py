"""Запуск аудита (Ч3.9в1; A972, A975–A977 — ядро): причины всех полей разом, параметры обхода по
роли, набор номером и повтор раньше проверок. Слова причин — те же, что у `check_params` и
`check_locale`: расхождение двух списков проверок красное."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from params_sample import ONE
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_audits_create import PAIRS, P, arrange, count, execute, second
from test_audits_form import users
from test_sets_create import ARCHIVE, fetch, ids_of, raw_set
from test_sets_models import NAME, OTHER

from ai_geo_audit.access.rights import Role
from ai_geo_audit.audits import create, launch, params
from ai_geo_audit.audits.domain import AuditRefusedError
from ai_geo_audit.audits.launch import LaunchRefusedError, Reason
from ai_geo_audit.audits.request_keys import KeyTakenError, Launch

LIMITS = params.Limits(
    ONE.page_limits, ONE.page_limit_default, ONE.priority_pages_max, ONE.competitors_max
)
OTHER_LIMIT = ONE.page_limits[-1]
#: По негодному значению на каждое поле ввода — в порядке полей.
BAD: dict[str, object] = {
    "domain": "a..b",
    "priority_pages": [],
    "queries": "строка",
    "competitors": [" "],
    "language": "рус",
    "country": "DEU",
    "mode": "fast",
    "page_limit": True,
    "ignore_robots": 1,
    "sc_sitemap_submitted": "да",
    "sc_video_indexed": 0,
    "logs_ai_bots": "all",
}
NO_ROBOTS = "Отключать robots.txt могут только Руководитель и Админ"
NO_LIMIT = "Предел страниц не по умолчанию ставят только Руководитель и Админ"
BAD_LOCALES = "список стран и языков в настройках не годится — его поправит Админ в настройках"


def said(
    role: Role = Role.user, pairs: list[list[str]] | None = PAIRS, **changes: object
) -> list[tuple[str | None, str]]:
    """Причины полей у годного ввода с правками."""
    return [tuple(r) for r in launch.field_reasons(P | changes, LIMITS, role, pairs)]


def test_a975_good_fields_have_no_reasons() -> None:
    """Годный ввод — причин нет: у всех ролей, с полями по умолчанию и с заполненными."""
    filled = {
        "queries": ["q"] * 3,
        "competitors": ["Б"],
        "page_limit": ONE.page_limit_default,
        "ignore_robots": False,
        "sc_sitemap_submitted": True,
        "sc_video_indexed": None,
        "logs_ai_bots": "served",
    }
    assert [said(role, **extra) for role in Role for extra in ({}, filled)] == [[]] * 6


def test_a975_every_bad_field_is_named_at_once_in_the_order_of_fields() -> None:
    """A975: все поля негодны — причина у каждого, по порядку полей ввода, хотя ключи пришли в
    обратном; язык и страна негодны сами — о паре причин нет."""
    given = dict(reversed(BAD.items()))
    found = launch.field_reasons(given, LIMITS, Role.user, PAIRS)
    assert [reason.field for reason in found] == list(params.KEYS) == list(BAD)


@pytest.mark.parametrize("field", list(BAD))
def test_a975_a_reason_says_what_the_creation_says(field: str) -> None:
    """Одно негодное поле — одна причина, и слова те же, что у создания: второго судьи нет."""
    with pytest.raises(AuditRefusedError) as refused:
        params.check_params(P | {field: BAD[field]}, LIMITS)
    assert said(**{field: BAD[field]}) == [(field, str(refused.value))]


def test_a975_pages_are_judged_without_a_good_domain() -> None:
    """A975: домен негоден — о чужом домене страниц речи нет, но лишняя сверх предела и негодный
    адрес названы."""
    most = ONE.priority_pages_max
    pages = [f"https://one.example/{n}" for n in range(most)]
    bad = {"domain": "a..b"}
    domain = ("domain", "домен не разобран: пустая метка — проверьте адрес")
    assert said(**bad, priority_pages=pages) == [domain]
    over = (f"приоритетных страниц — не больше {most} — оставьте {most}",)
    assert said(**bad, priority_pages=[*pages, "https://two.example/x"]) == [
        domain,
        ("priority_pages", *over),
    ]
    port = ("priority_pages", "страница 2: порт — только 80 или 443 — уберите порт")
    assert said(**bad, priority_pages=["https://a.example/", "https://a.example:81/"])[1] == port
    foreign = said(priority_pages=["https://one.example/"])
    text = "страница 1 не на домене аудита — укажите страницу этого сайта"
    assert foreign == [("priority_pages", text)]


CODES = ["UA", "ua", "PL", "DE", "uk", "UK", "en", "pl", "xx"]


@pytest.mark.parametrize("pairs", [PAIRS, [["DE", "de"]], []], ids=["четыре", "одна", "ни одной"])
def test_a975_the_pair_is_judged_like_the_creation_does(pairs: list[list[str]]) -> None:
    """Пара страны и языка: слова те же, что у `check_locale`, на всех сочетаниях; поле — у страны
    не из списка и у языка не для этой страны, у пустого списка поля нет."""
    for country in CODES:
        for language in CODES:
            given = {"country": country, "language": language}
            checked = params.check_params(P | given, LIMITS)
            try:
                params.check_locale(checked, pairs)
                words = []
            except AuditRefusedError as refused:
                words = [str(refused)]
            found = said(pairs=pairs, **given)
            assert [text for _, text in found] == words, given
            fields = {params.NO_COUNTRY: "country", params.NO_LANGUAGE: "language"}
            assert [field for field, _ in found] == [fields.get(text) for text in words]


def test_a975_the_country_is_judged_without_a_good_language() -> None:
    """Язык негоден, страны нет в списке — названы оба; страна есть — только язык. Страна негодна —
    о языке не по паре речи нет."""
    language = ("language", params.LANGUAGE)
    assert said(language="", country="DE") == [language, ("country", params.NO_COUNTRY)]
    assert said(language="", country="UA") == [language]
    assert said(language="xx", country="") == [("country", params.COUNTRY)]


def test_a975_an_unfit_setting_is_a_reason_without_a_field_and_the_last() -> None:
    """Список стран и языков негоден или пуст — причина без поля, после причин полей."""
    assert said(pairs=None) == [(None, BAD_LOCALES)]
    assert said(pairs=[], mode="fast") == [("mode", params.MODE), (None, params.NO_LOCALES)]


def test_a977_crawl_settings_are_for_the_manager_and_the_admin() -> None:
    """A977: «без robots.txt» и предел не по умолчанию у Юзера — причины своих полей, вместе с
    негодным доменом — три разом в порядке полей; у Руководителя и Админа причин нет. Негодный
    предел у Юзера — причина самого поля, а не роли."""
    crawl = {"ignore_robots": True, "page_limit": OTHER_LIMIT}
    limit, robots = ("page_limit", NO_LIMIT), ("ignore_robots", NO_ROBOTS)
    assert said(ignore_robots=True) == [robots]
    assert said(page_limit=OTHER_LIMIT) == [limit]
    assert [field for field, _ in said(**crawl, domain="")] == [
        "domain",
        "page_limit",
        "ignore_robots",
    ]
    assert said(**crawl) == [limit, robots]
    assert [said(role, **crawl) for role in (Role.manager, Role.admin)] == [[], []]
    wrong = [("page_limit", params.LIMIT.format(params.choices(ONE.page_limits)))]
    assert said(page_limit=OTHER_LIMIT + 1) == wrong


def test_the_refusal_says_all_its_reasons() -> None:
    """Текст отказа — причины по порядку через «; »."""
    reasons = [Reason("domain", "раз"), Reason(None, "два")]
    refused = LaunchRefusedError(reasons)
    assert (str(refused), refused.reasons) == ("раз; два", reasons)


async def go(engine: AsyncEngine, set_id: int, request: Launch, **changes: Any) -> Any:
    """Исход запуска Юзера или список причин; сессия после — не в транзакции."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        try:
            return await launch.launch(session, P | changes, set_id, Role.user, request)
        except LaunchRefusedError as refused:
            return [tuple(reason) for reason in refused.reasons]
        finally:
            assert not session.in_transaction()


async def asked() -> Launch:
    user_id = (await users())[Role.user]
    return Launch(user_id, "POST /api/audits", uuid.UUID(int=1), "a" * 64)


async def test_a976_the_set_goes_by_its_number_and_its_active_version(
    committed: AsyncEngine,
) -> None:
    """A976: номер набора — аудит с его активной версией, а не с первой; набора нет, набор в архиве
    и с одним черновиком — причина `set_id` своими словами, последней."""
    v1 = await arrange(committed)
    request, set_id = await asked(), (await ids_of(NAME))[0]
    archived = await raw_set(OTHER, (1, "archived", 0, ["91"]))
    draft = await raw_set("Набор В", (1, "draft", 0, ["91"]))
    not_now = "набор «{}» сейчас не действует — выберите другой набор"
    assert await go(committed, archived, request) == [("set_id", not_now.format(OTHER))]
    assert await go(committed, draft, request) == [("set_id", not_now.format("Набор В"))]
    missing = "набора № 999 нет — перечитайте наборы и выберите набор снова"
    assert await go(committed, 999, request, mode="fast") == [
        ("mode", params.MODE),
        ("set_id", missing),
    ]
    v2 = await second(set_id, ["91"])
    await execute(ARCHIVE, v1)
    publish = "UPDATE check_set_versions SET status = 'active', published_at = now() WHERE id = $1"
    await execute(publish, v2)
    assert (await go(committed, set_id, request)).written
    assert await fetch("SELECT check_set_version_id FROM audits") == [(v2,)]


async def test_a976_a_refusal_under_the_lock_keeps_its_field(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A976: версия ушла в архив между чтением и созданием — причина `set_id` словами создания;
    отказ создания не о наборе — без поля; отказ в две строки — две причины."""
    v1 = await arrange(committed)
    request, set_id = await asked(), (await ids_of(NAME))[0]
    real = create.create_audit

    async def archived_then_created(*args: Any, **kwargs: Any) -> Any:
        await execute(ARCHIVE, v1)
        return await real(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(create, "create_audit", archived_then_created)
        gone = await go(committed, set_id, request)
    words = f"набор «{NAME}», версия 1 уже не активна — перечитайте наборы и выберите набор снова"
    assert gone == [("set_id", words)]
    ghost = await raw_set(OTHER, (1, "active", 0, ["ghost:metric"]))
    two = await go(committed, ghost, request)
    assert [field for field, _ in two] == ["set_id", "set_id"]
    assert "ghost" in two[0][1]
    await execute("UPDATE reference_revisions SET status = 'archived', archived_at = now()")
    builtin = (await ids_of("Все проверки"))[0]
    assert [field for field, _ in await go(committed, builtin, request)] == [None]
    assert await count() == 0


async def test_a972_the_replay_is_judged_before_the_fields_and_the_set(
    committed: AsyncEngine,
) -> None:
    """A972, К3: аудит создан, набор ушёл в архив, настройка стран снята — повтор того же запроса
    всё равно отвечает своим аудитом; ключ с другим телом — `KeyTakenError`, а не причины."""
    v1 = await arrange(committed)
    request, set_id = await asked(), (await ids_of(NAME))[0]
    first = await go(committed, set_id, request)
    await execute(ARCHIVE, v1)
    again = await go(committed, set_id, request)
    assert (first.written, again.number, again.replay) == (True, first.number, True)
    with pytest.raises(KeyTakenError):
        await go(committed, set_id, request._replace(fingerprint="b" * 64), mode="fast")


async def test_outcomes_that_are_not_reasons_go_up(
    committed: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Замок занят, ключ настроек не задан, ключ запроса занят под замком — своим классом, не
    причинами человеку."""
    await arrange(committed)
    request, set_id = await asked(), (await ids_of(NAME))[0]
    for failure in (create.AuditBusyError, create.AuditUnsetError, KeyTakenError):

        async def refusing(*_: object, kind: type[Exception] = failure, **__: object) -> None:
            raise kind("слова")

        with monkeypatch.context() as patch:
            patch.setattr(create, "create_audit", refusing)
            with pytest.raises(failure):
                await go(committed, set_id, request)
