"""Навигация, код 28 (A1479), перелинковка, код 29 (A1480), и профили бренда, код 18.3 (A1481):
правила боевого реестра над фактами страницы. Тексты — литералами спеки, площадки — условные."""

from __future__ import annotations

import logging
from dataclasses import replace
from decimal import Decimal
from typing import Any

import params_sample
import pytest
from checks_sample import StubSupplier, check_row
from content_sample import judged, ld
from pydantic import ValidationError

from ai_geo_audit import config
from ai_geo_audit.checks import navigation
from ai_geo_audit.checks.basis import describe
from ai_geo_audit.checks.content import registry as content
from ai_geo_audit.checks.engine import evaluate
from ai_geo_audit.checks.registry import RULES
from ai_geo_audit.checks.verdict import Basis, Finding, Status
from ai_geo_audit.refusal import invalid_settings

DEAD_END = "тупик: внутренних ссылок нет"
NO_CRUMBS = "хлебных крошек в разметке нет"
NO_PROFILES = "ссылок на профили бренда нет"
CUT = Finding(Status.NO_DATA, Basis.NOT_COLLECTED, detail="факты страницы обрезаны")
EMPTY = Finding(Status.NO_DATA, Basis.EMPTY)
LINKED: dict[str, Any] = {"internal": ["/a", "/b"], "menu": ["/a"]}
CRUMBS = {"@type": "BreadcrumbList"}


def error(detail: str) -> Finding:
    return Finding(Status.ERROR, Basis.FINDING, detail=detail)


def ok(detail: str, value: int | None = None) -> Finding:
    return Finding(
        Status.OK, Basis.FINDING, None if value is None else Decimal(value), detail=detail
    )


def linked(**facts: Any) -> dict[str, Any]:
    """Страница с внутренними ссылками и фактами `facts`."""
    return {"links": LINKED, **facts}


def hosts(*names: str, **facts: Any) -> dict[str, Any]:
    """Страница с внешними хостами `names`."""
    return {"links": {"external": {"count": len(names), "hosts": list(names)}}, **facts}


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"links": {"nofollow": 1}, "depth": 1}, error(DEAD_END)),
        (linked(depth=2), error(NO_CRUMBS)),
        (linked(depth=1), ok("глубина 1, ссылок меню: 1")),
        (linked(), error(NO_CRUMBS)),
        (
            linked(depth=3, microdata=[{"type": "BreadcrumbList"}]),
            ok("глубина 3, ссылок меню: 1"),
        ),
        ({"depth": 2}, error(f"{DEAD_END}; {NO_CRUMBS}")),
    ],
    ids=["dead_end", "no_crumbs", "near", "no_depth", "microdata", "both"],
)
def test_a1479_navigation(facts: dict[str, Any], expected: Finding) -> None:
    """A1479: тупик — «Ошибка»; от глубины 2 и без глубины нужны крошки в разметке; две причины —
    одной «Ошибкой»."""
    assert judged("28", facts) == expected


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"depth": 1, "cut": ["links"]}, CUT),
        ({"depth": 2, "cut": ["JSON-LD"]}, error(DEAD_END)),
        (linked(depth=2, cut=["Microdata"]), CUT),
        (ld(CRUMBS, **linked(depth=2, cut=["JSON-LD"])), ok("глубина 2, ссылок меню: 1")),
        ({"depth": 1, "cut": ["хосты"]}, error(DEAD_END)),
    ],
    ids=["links_dropped", "proven_reason_stays", "crumbs_unknown", "found_anyway", "hosts_cut"],
)
def test_a1479_cut_facts_are_not_an_error(facts: dict[str, Any], expected: Finding) -> None:
    """A1479, обрезанные факты: чего не нашли только в обрезанном — «Нет данных»; доказанная
    причина остаётся «Ошибкой»; найденное — «ОК»; обрезан только список чужих хостов — свои ссылки
    целы, тупик доказан."""
    assert judged("28", facts) == expected


def test_a1479_self_link_is_a_dead_end() -> None:
    """№2725. Выход со страницы должен вести на другой внутренний путь."""
    facts = {"depth": 1, "final_path": "/a", "links": {"internal": ["/a"]}}
    assert judged("28", facts) == error(DEAD_END)
    assert judged("28", linked(depth=1, final_path="/a")) == ok("глубина 1, ссылок меню: 1")
    without_path = {"depth": 1, "links": {"internal": ["/a"]}}
    assert judged("28", without_path) == ok("глубина 1, ссылок меню: 0")


def test_a1479_self_link_and_cut_facts() -> None:
    """Обрезка может скрыть другой путь. Доказанные причины ошибки сохраняются."""
    facts = {"depth": 1, "final_path": "/a", "links": {"internal": ["/a"]}}
    assert judged("28", facts | {"cut": ["ссылки"]}) == CUT
    assert judged("28", facts | {"truncated": True}) == CUT
    assert judged("28", facts | {"cut": ["хосты"]}) == error(DEAD_END)
    deep = facts | {"depth": 2}
    assert judged("28", deep) == error(f"{DEAD_END}; {NO_CRUMBS}")
    assert judged("28", deep | {"cut": ["links"]}) == error(NO_CRUMBS)
    assert judged("28", deep | {"cut": ["JSON-LD"]}) == error(DEAD_END)
    mixed = linked(depth=1, final_path="/a", cut=["ссылки"])
    assert judged("28", mixed) == ok("глубина 1, ссылок меню: 1")


#: Исходы обхода, при которых страницу не прочли: запись о ней есть, фактов разбора нет.
UNREAD = ["redirect", "error", "failed", "not_html"]
NOT_READ = Finding(Status.NO_DATA, Basis.NOT_COLLECTED)


@pytest.mark.parametrize("outcome", UNREAD)
def test_a1479_an_unread_page_is_not_a_dead_end(outcome: str) -> None:
    """A1479, непрочитанная страница: ссылок в записи нет, потому что её никто не читал, — «Нет
    данных», `not_collected`, без детали; у прочитанной та же запись — тупик."""
    assert judged("28", {"outcome": outcome, "depth": 1}) == NOT_READ
    assert judged("28", {"outcome": "read", "depth": 1}) == error(DEAD_END)


@pytest.mark.parametrize("code", [rule.code for rule in (*content.RULES, *navigation.RULES)])
def test_no_rule_speaks_of_an_unread_page(code: str) -> None:
    """Сверх примеров: каждое правило содержания и навигации о непрочитанной странице говорит одно —
    «Нет данных», `not_collected`, — и без фактов, и с ними."""
    facts = ld(CRUMBS, **linked(depth=2, inbound=3))
    for outcome in UNREAD:
        assert judged(code, {"outcome": outcome}) == NOT_READ
        assert judged(code, facts | {"outcome": outcome}) == NOT_READ


@pytest.mark.parametrize("flag", ["ссылки", "links", "текст"])
def test_each_mark_of_cut_links_hides_a_dead_end(flag: str) -> None:
    """Сверх примеров: каждая запись об обрезке ссылок — предел списка, снятый ключ, текст
    страницы — не даёт назвать страницу тупиком."""
    assert judged("28", {"depth": 1, "cut": [flag]}) == CUT


@pytest.mark.parametrize("flag", ["JSON-LD", "json_ld", "Microdata", "microdata", "текст"])
def test_each_mark_of_cut_markup_hides_missing_crumbs(flag: str) -> None:
    """Сверх примеров: каждая запись об обрезке разметки не даёт назвать крошки пропавшими."""
    assert judged("28", linked(depth=2, cut=[flag])) == CUT


@pytest.mark.parametrize(
    ("truncated", "expected"),
    [(True, (CUT, CUT)), (False, (error(DEAD_END), error(NO_PROFILES)))],
    ids=["cut_body", "whole_body"],
)
def test_a_body_cut_by_the_answer_limit_hides_the_end_of_the_page(
    truncated: bool, expected: tuple[Finding, Finding]
) -> None:
    """Сверх примеров: тело срезано пределом ответа — конца страницы нет, хотя в `cut` об этом ни
    записи; целое тело судится как обычно."""
    facts = {"depth": 1, "truncated": truncated}
    assert (judged("28", facts), judged("18.3", facts)) == expected


@pytest.mark.parametrize("flag", ["hreflang", "заголовки", "картинки"])
def test_other_cuts_change_nothing(flag: str) -> None:
    """Сверх примеров: обрезка чужого списка на навигацию и профили не влияет."""
    facts = {"depth": 2, "cut": [flag]}
    assert judged("28", facts) == error(f"{DEAD_END}; {NO_CRUMBS}")
    assert judged("18.3", facts) == error(NO_PROFILES)


@pytest.mark.parametrize(
    "facts",
    [
        ld({"@type": "WebPage", "breadcrumb": CRUMBS}, **linked(depth=2)),
        linked(depth=2, json_ld={"types": ["https://schema.org/BreadcrumbList"], "broken": 0}),
    ],
    ids=["nested", "type_list"],
)
def test_crumbs_are_found_where_markup_keeps_them(facts: dict[str, Any]) -> None:
    """Сверх примеров: крошки — свойство объекта страницы или тип из списка типов: его Ч5.2
    собирает до предела объектов."""
    assert judged("28", facts) == ok("глубина 2, ссылок меню: 1")


def test_navigation_without_depth_says_so() -> None:
    """Сверх примеров: глубины нет, крошки есть, меню нет — «ОК», деталь — словами."""
    facts = ld(CRUMBS, links={"internal": ["/a"]})
    assert judged("28", facts) == ok("глубины нет, ссылок меню: 0")


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"inbound": 0, "depth": 2}, error("входящих ссылок нет")),
        ({"inbound": 0, "orphan": True}, error("входящих ссылок нет")),
        ({"inbound": 4, "depth": 1}, ok("входящих ссылок: 4", 4)),
        ({"inbound": 0, "depth": 0}, ok("входящих ссылок: 0", 0)),
        ({"depth": 2}, EMPTY),
    ],
    ids=["priority", "orphan", "linked", "home", "no_key"],
)
def test_a1480_inbound(facts: dict[str, Any], expected: Finding) -> None:
    """A1480: входящих нет — «Ошибка», кроме главной; есть — «ОК» со счётом; ключа нет — «Нет
    данных»; текст `describe` — деталь."""
    found = judged("29", facts)
    assert found == expected
    if expected.value is not None:
        assert describe(found) == expected.detail


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (hosts("social.example"), ok("профилей бренда: 1", 1)),
        (hosts("m.social.example"), ok("профилей бренда: 1", 1)),
        (hosts("notsocial.example"), error(NO_PROFILES)),
        (hosts("social.example.test"), error(NO_PROFILES)),
        (
            ld({"@type": "Organization", "sameAs": ["https://a.test/1", "https://b.test/2"]}),
            ok("профилей бренда: 2", 2),
        ),
        (ld({"@type": "Restaurant", "sameAs": "https://a.test/1"}), ok("профилей бренда: 1", 1)),
        (ld({"@type": "Person", "sameAs": "https://a.test/1"}), error(NO_PROFILES)),
        (ld({"@type": "Organization", "sameAs": ""}), error(NO_PROFILES)),
        (ld({"@type": "Organization", "sameAs": 5}), error(NO_PROFILES)),
        ({"cut": ["ссылки"]}, CUT),
        (ld({"@type": "Organization"}, cut=["json_ld"]), CUT),
        (hosts("social.example", cut=["ссылки"]), ok("профилей бренда: 1", 1)),
        (hosts("x.test", cut=["хосты"]), CUT),
        (hosts("social.example", cut=["хосты"]), ok("профилей бренда: 1", 1)),
    ],
    ids=[
        "host",
        "subdomain",
        "other_name",
        "other_zone",
        "same_as_list",
        "same_as_text",
        "person",
        "same_as_empty",
        "same_as_number",
        "links_cut",
        "markup_cut",
        "found_in_cut",
        "hosts_cut",
        "found_in_cut_hosts",
    ],
)
def test_a1481_profiles(facts: dict[str, Any], expected: Finding) -> None:
    """A1481: хост площадки и его поддомен, `sameAs` объекта кроме `Person` — «ОК» с числом; иначе
    «Ошибка»; не нашли в обрезанном — «Нет данных»; текст `describe` — деталь."""
    found = judged("18.3", facts)
    assert found == expected
    if expected.value is not None:
        assert describe(found) == expected.detail


def test_a1481_without_the_key_the_page_fails_and_the_log_names_the_class(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A1481: ключ не задан — страница «Нет данных», `failed`; строка журнала — с классом
    `NotSetError`."""
    params_sample.unset(monkeypatch, "AUDIT_PROFILE_HOSTS")
    row = replace(check_row("92"), code="18.3", thresholds={})
    with caplog.at_level(logging.WARNING, logger="ai_geo_audit.checks"):
        verdict = evaluate(
            row, rules=RULES, facts=StubSupplier([("/a", hosts("x.test"))]), marks={}
        )
    assert [page.finding for page in verdict.pages] == [Finding(Status.NO_DATA, Basis.FAILED)]
    assert [(r.code, r.failures) for r in caplog.records] == [("18.3", {"NotSetError": 1})]


@pytest.mark.parametrize(
    ("raw", "found"),
    [
        ("social.example", ("social.example",)),
        (" Social.Example , video.example ", ("social.example", "video.example")),
        ("xn--e1afmkfd.example", ("xn--e1afmkfd.example",)),
    ],
    ids=["one", "case_and_spaces", "punycode"],
)
def test_a1481_the_key_reads_hosts(
    monkeypatch: pytest.MonkeyPatch, raw: str, found: tuple[str, ...]
) -> None:
    """A1481: хосты через запятую, регистр сводится, пробелы по краям сняты, порядок — записи."""
    monkeypatch.setenv("AUDIT_PROFILE_HOSTS", raw)
    assert config.need(config.AuditSettings(), "profile_hosts") == found


@pytest.mark.parametrize(
    "raw",
    [
        "social.example,,",
        "https://social.example",
        "social.example/x",
        "social.example:443",
        "social example",
        "social.example,SOCIAL.example",
        "social",
        "social..example",
        "-social.example",
        "social-.example",
        "соц.example",
        "Kelvin.example",
        "a" * 64 + ".example",
        ",",
    ],
)
def test_a1481_a_bad_list_refuses_without_the_value(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """A1481: пустой элемент, схема, путь, порт, пробел, повтор, не имя хоста — отказ сборки
    «ключ: причина» без введённого значения."""
    monkeypatch.setenv("AUDIT_PROFILE_HOSTS", raw)
    with pytest.raises(ValidationError) as refused:
        config.AuditSettings()
    assert invalid_settings("worker", refused.value).splitlines()[1:] == [
        "  AUDIT_PROFILE_HOSTS — не список разных хостов через запятую без схемы, пути и порта"
    ]
