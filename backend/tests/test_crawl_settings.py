"""Настройки обхода Ч4.2 (A448): заголовок `User-Agent` у запроса robots.txt, края восьми настроек с
обеих сторон, проверка настроек у чтения robots.txt; настройки Ч4.1а загружаются при любом значении
своих диапазонов. Тексты — строками спеки, целиком.

Настройки чтения карт сайта Ч4.3б (A581): края трёх настроек с обеих сторон, умолчания без настроек.
Предел разных `href` страницы Ч4.3в — ключ без умолчания: негодная запись — отказ без значения,
годная — целое из цифр ASCII, пустая — не задан.

Сверх примеров — без номера: адрес страницы о роботе, который не разбирает httpx, — отказ; обе
настройки ниже требований RFC разом — обе причины; предел адреса по умолчанию — 60 с, но не меньше
предела ответа, а заданный ниже умолчания предела ответа — отказ; имя из настроек — в `User-Agent`
запроса и в выборе своей группы."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from robots_fakes import ROBOTS, START, Reply, RobotsSite, crawl_env, install_site

from ai_geo_audit import config
from ai_geo_audit.crawl.robots_read import Outcome, bot_headers, check_robots_settings, read_robots
from ai_geo_audit.refusal import invalid_settings

AGENT = "Mozilla/5.0 (compatible; AIGeoAuditBot/1.0)"
NAME = "CRAWL_BOT_NAME — 1–64 знака A–Z, a–z, _, -, а не "
PAGE = "CRAWL_BOT_INFO_URL — пусто или https:// с хостом, а не "
REDIRECTS = "CRAWL_MAX_REDIRECTS — не меньше 5 для robots.txt (RFC 9309, §2.3.1.2), а не 4"
CAP = "CRAWL_MAX_RESPONSE_BYTES — не меньше 524288 для robots.txt (RFC 9309, §2.5), а не 524287"


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> RobotsSite:
    """Сайт с пустым robots.txt и пауза повтора 0,1 с."""
    crawl_env(monkeypatch, ROBOTS_RETRY_SECONDS="0.1")
    fake = install_site(monkeypatch)
    fake.serve(ROBOTS, Reply(200))
    return fake


async def test_a448_robots_request_carries_the_open_name(site: RobotsSite) -> None:
    """A448: запрос robots.txt без настроек — `User-Agent: Mozilla/5.0 (compatible;
    AIGeoAuditBot/1.0)`."""
    await read_robots(START)
    assert site.requests[0].headers["User-Agent"] == AGENT
    assert bot_headers() == {"User-Agent": AGENT}


async def test_a448_info_page_follows_the_name(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A448: с `CRAWL_BOT_INFO_URL=https://agency.example/bot` — `…; +https://agency.example/bot)`."""
    crawl_env(monkeypatch, BOT_INFO_URL="https://agency.example/bot")
    await read_robots(START)
    agent = "Mozilla/5.0 (compatible; AIGeoAuditBot/1.0; +https://agency.example/bot)"
    assert (site.requests[0].headers["User-Agent"], bot_headers()) == (agent, {"User-Agent": agent})


#: Переменные окружения и строка отказа: случай ломает ровно одно условие (L225).
BAD = {
    "имя с пробелом": ({"CRAWL_BOT_NAME": "AI Geo"}, NAME + "«AI Geo»"),
    "имя с косой чертой": ({"CRAWL_BOT_NAME": "Bot/1"}, NAME + "«Bot/1»"),
    "имя пустое": ({"CRAWL_BOT_NAME": ""}, NAME + "«»"),
    "имя 65": ({"CRAWL_BOT_NAME": "a" * 65}, NAME + f"«{'a' * 65}»"),
    "страница http": (
        {"CRAWL_BOT_INFO_URL": "http://agency.example/bot"},
        PAGE + "«http://agency.example/bot»",
    ),
    "страница без хоста": ({"CRAWL_BOT_INFO_URL": "https://"}, PAGE + "«https://»"),
    "попыток 0": ({"CRAWL_ROBOTS_ATTEMPTS": "0"}, "CRAWL_ROBOTS_ATTEMPTS — от 1 до 5, а не 0"),
    "попыток 6": ({"CRAWL_ROBOTS_ATTEMPTS": "6"}, "CRAWL_ROBOTS_ATTEMPTS — от 1 до 5, а не 6"),
    "попыток страницы 0": ({"CRAWL_PAGE_ATTEMPTS": "0"}, "CRAWL_PAGE_ATTEMPTS — от 1 до 5, а не 0"),
    "попыток страницы 6": ({"CRAWL_PAGE_ATTEMPTS": "6"}, "CRAWL_PAGE_ATTEMPTS — от 1 до 5, а не 6"),
    "шаг 0,09": (
        {"CRAWL_ROBOTS_RETRY_SECONDS": "0.09"},
        "CRAWL_ROBOTS_RETRY_SECONDS — от 0,1 до 30 с, а не 0,09",
    ),
    "шаг 31": (
        {"CRAWL_ROBOTS_RETRY_SECONDS": "31"},
        "CRAWL_ROBOTS_RETRY_SECONDS — от 0,1 до 30 с, а не 31",
    ),
    "шаг nan": (
        {"CRAWL_ROBOTS_RETRY_SECONDS": "nan"},
        "CRAWL_ROBOTS_RETRY_SECONDS — от 0,1 до 30 с, а не nan",
    ),
    "срочная 0,04": (
        {"CRAWL_URGENT_PAUSE_SECONDS": "0.04"},
        "CRAWL_URGENT_PAUSE_SECONDS — от 0,05 до 5 с, а не 0,04",
    ),
    "срочная 6": (
        {"CRAWL_URGENT_PAUSE_SECONDS": "6", "CRAWL_ECONOMY_PAUSE_SECONDS": "6"},
        "CRAWL_URGENT_PAUSE_SECONDS — от 0,05 до 5 с, а не 6",
    ),
    "экономная 31": (
        {"CRAWL_ECONOMY_PAUSE_SECONDS": "31", "CRAWL_MAX_DELAY_SECONDS": "31"},
        "CRAWL_ECONOMY_PAUSE_SECONDS — до 30 с, а не 31",
    ),
    "экономная меньше срочной": (
        {"CRAWL_URGENT_PAUSE_SECONDS": "0.5", "CRAWL_ECONOMY_PAUSE_SECONDS": "0.4"},
        "CRAWL_ECONOMY_PAUSE_SECONDS — не меньше CRAWL_URGENT_PAUSE_SECONDS (0,5), а не 0,4",
    ),
    "потолок 0,9": (
        {"CRAWL_MAX_DELAY_SECONDS": "0.9", "CRAWL_ECONOMY_PAUSE_SECONDS": "0.5"},
        "CRAWL_MAX_DELAY_SECONDS — от 1 до 60 с, а не 0,9",
    ),
    "потолок 61": (
        {"CRAWL_MAX_DELAY_SECONDS": "61"},
        "CRAWL_MAX_DELAY_SECONDS — от 1 до 60 с, а не 61",
    ),
    "потолок меньше экономной": (
        {"CRAWL_ECONOMY_PAUSE_SECONDS": "20", "CRAWL_MAX_DELAY_SECONDS": "10"},
        "CRAWL_MAX_DELAY_SECONDS — не меньше CRAWL_ECONOMY_PAUSE_SECONDS (20), а не 10",
    ),
    "адрес 601": ({"CRAWL_PAGE_SECONDS": "601"}, "CRAWL_PAGE_SECONDS — до 600 с, а не 601"),
    "бюджет копий 0": (
        {"CRAWL_COPY_BUDGET_MIB": "0"},
        "CRAWL_COPY_BUDGET_MIB — от 1 до 102400 МиБ, а не 0",
    ),
    "бюджет копий 102401": (
        {"CRAWL_COPY_BUDGET_MIB": "102401"},
        "CRAWL_COPY_BUDGET_MIB — от 1 до 102400 МиБ, а не 102401",
    ),
    "бюджет копий меньше ответа": (
        {"CRAWL_COPY_BUDGET_MIB": "1", "CRAWL_MAX_RESPONSE_BYTES": "1048577"},
        "CRAWL_COPY_BUDGET_MIB — не меньше CRAWL_MAX_RESPONSE_BYTES (1048577 байт), а не 1 МиБ",
    ),
}
GOOD = {
    "имя 1": {"CRAWL_BOT_NAME": "a"},
    "бюджет копий 1": {"CRAWL_COPY_BUDGET_MIB": "1", "CRAWL_MAX_RESPONSE_BYTES": "1048576"},
    "бюджет копий 102400": {"CRAWL_COPY_BUDGET_MIB": "102400"},
    "имя 64": {"CRAWL_BOT_NAME": "a" * 64},
    "попыток 1": {"CRAWL_ROBOTS_ATTEMPTS": "1"},
    "попыток 5": {"CRAWL_ROBOTS_ATTEMPTS": "5"},
    "попыток страницы 1": {"CRAWL_PAGE_ATTEMPTS": "1"},
    "попыток страницы 5": {"CRAWL_PAGE_ATTEMPTS": "5"},
    "шаг 0,1": {"CRAWL_ROBOTS_RETRY_SECONDS": "0.1"},
    "шаг 30": {"CRAWL_ROBOTS_RETRY_SECONDS": "30"},
    "срочная 0,05": {"CRAWL_URGENT_PAUSE_SECONDS": "0.05"},
    "срочная 5": {"CRAWL_URGENT_PAUSE_SECONDS": "5", "CRAWL_ECONOMY_PAUSE_SECONDS": "5"},
    "экономная 30": {"CRAWL_ECONOMY_PAUSE_SECONDS": "30", "CRAWL_MAX_DELAY_SECONDS": "30"},
    "потолок 1": {"CRAWL_MAX_DELAY_SECONDS": "1"},
    "потолок 60": {"CRAWL_MAX_DELAY_SECONDS": "60"},
    "адрес 1": {
        "CRAWL_PAGE_SECONDS": "1",
        "CRAWL_TIMEOUT_SECONDS": "1",
        "CRAWL_DEADLINE_SECONDS": "1",
    },
    "адрес 600": {"CRAWL_PAGE_SECONDS": "600"},
}
#: Поле настроек по имени переменной.
FIELDS = {
    str(info.validation_alias): name for name, info in config.CrawlSettings.model_fields.items()
}


@pytest.mark.parametrize(("env", "expected"), BAD.values(), ids=BAD.keys())
def test_a448_bad_edge_is_refused_name_and_reason(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], expected: str
) -> None:
    """A448: негодный край — отказ проверки старта «имя — причина», у `nan` — «…, а не nan»."""
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError) as caught:
        config.CrawlSettings()
    assert invalid_settings("api", caught.value).split("\n")[1:] == [f"  {expected}"]


@pytest.mark.parametrize("env", GOOD.values(), ids=GOOD.keys())
def test_a448_good_edge_passes(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> None:
    """A448: годный край — проходит, значение — из переменной."""
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    settings = config.CrawlSettings()
    read = {name: getattr(settings, FIELDS[name]) for name in env}
    assert read == {name: type(read[name])(value) for name, value in env.items()}


@pytest.mark.parametrize(
    ("env", "problem"),
    [({"MAX_REDIRECTS": "4"}, REDIRECTS), ({"MAX_RESPONSE_BYTES": "524287"}, CAP)],
    ids=["перенаправлений 4", "потолок 524287"],
)
async def test_a448_settings_below_rfc_stop_reading_before_a_request(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch, env: dict[str, str], problem: str
) -> None:
    """A448: `check_robots_settings()` — текст «имя — причина»; чтение — «не прочитан» с тем же
    текстом, без исключения, у Сайта ни одного запроса."""
    crawl_env(monkeypatch, **env)
    assert check_robots_settings() == [problem]
    record = await read_robots(START)
    assert (record.outcome, record.reason) == (
        Outcome.NOT_READ,
        f"не прочитан: {problem} — обход не начат",
    )
    assert site.requests == []


async def test_a448_settings_at_rfc_edges_read(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A448: при 5 и 524 288 — пусто, чтение идёт."""
    crawl_env(monkeypatch, MAX_REDIRECTS="5", MAX_RESPONSE_BYTES="524288")
    assert check_robots_settings() == []
    assert ((await read_robots(START)).outcome, len(site.requests)) == (Outcome.READ, 1)


def test_a448_ch401a_settings_load_below_robots_needs(monkeypatch: pytest.MonkeyPatch) -> None:
    """A448: настройки Ч4.1а загружаются при любом значении своих диапазонов — и ниже требований
    чтения robots.txt."""
    monkeypatch.setenv("CRAWL_MAX_REDIRECTS", "1")
    monkeypatch.setenv("CRAWL_MAX_RESPONSE_BYTES", "65536")
    settings = config.CrawlSettings()
    assert (settings.max_redirects, settings.max_response_bytes) == (1, 65536)


def test_info_page_httpx_cannot_parse_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Без номера: адрес страницы о роботе, который не разбирает httpx (порт не числом), —
    отказ."""
    monkeypatch.setenv("CRAWL_BOT_INFO_URL", "https://agency.example:bot/")
    with pytest.raises(ValidationError) as caught:
        config.CrawlSettings()
    assert invalid_settings("api", caught.value).split("\n")[1:] == [
        f"  {PAGE}«https://agency.example:bot/»"
    ]


async def test_both_settings_below_rfc_give_both_reasons(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: обе настройки ниже требований RFC разом — обе причины через «; »."""
    crawl_env(monkeypatch, MAX_REDIRECTS="4", MAX_RESPONSE_BYTES="524287")
    record = await read_robots(START)
    assert record.reason == f"не прочитан: {REDIRECTS}; {CAP} — обход не начат"


def test_page_limit_default_is_not_below_the_response_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без номера: без `CRAWL_PAGE_SECONDS` предел адреса — 60 с, при пределе ответа 120 с —
    120 с."""
    assert config.CrawlSettings().page_seconds == 60
    monkeypatch.setenv("CRAWL_DEADLINE_SECONDS", "120")
    assert config.CrawlSettings().page_seconds == 120


def test_page_limit_below_the_default_response_limit_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Без номера: `CRAWL_PAGE_SECONDS=20` без `CRAWL_DEADLINE_SECONDS` — отказ по умолчанию предела
    ответа, 30 с: умолчание приходит в перекрёстный край числом с точкой — его проверяет
    `BaseSettings` (заметка третьей 2026-12-04)."""
    monkeypatch.delenv("CRAWL_DEADLINE_SECONDS", raising=False)
    monkeypatch.setenv("CRAWL_PAGE_SECONDS", "20")
    with pytest.raises(ValidationError) as caught:
        config.CrawlSettings()
    assert invalid_settings("api", caught.value).split("\n")[1:] == [
        "  CRAWL_PAGE_SECONDS — не меньше CRAWL_DEADLINE_SECONDS (30), а не 20"
    ]


async def test_name_from_settings_is_sent_and_picks_its_group(
    site: RobotsSite, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Без номера: имя из `CRAWL_BOT_NAME` — в `User-Agent` запроса и в выборе своей группы: при
    `Other_Bot` действует запрет группы `other_bot`, а запрет группы `*` — нет."""
    crawl_env(monkeypatch, BOT_NAME="Other_Bot")
    rules = b"User-agent: other_bot\nDisallow: /own\n\nUser-agent: *\nDisallow: /any\n"
    site.serve(ROBOTS, Reply(200, rules))
    record = await read_robots(START)
    assert site.requests[0].headers["User-Agent"] == "Mozilla/5.0 (compatible; Other_Bot/1.0)"
    assert (record.allows("/own"), record.allows("/any")) == (False, True)


#: Негодные края настроек чтения карт сайта (A581): отказ «имя — причина», у `nan` — «…, а не nan».
SITEMAP_BAD = {
    "файлов 0": ("CRAWL_SITEMAP_MAX_FILES", "0", "от 1 до 1024, а не 0"),
    "файлов 1025": ("CRAWL_SITEMAP_MAX_FILES", "1025", "от 1 до 1024, а не 1025"),
    "адресов 999": ("CRAWL_SITEMAP_MAX_URLS", "999", "от 1000 до 500000, а не 999"),
    "адресов 500001": ("CRAWL_SITEMAP_MAX_URLS", "500001", "от 1000 до 500000, а не 500001"),
    "срок 9,99": ("CRAWL_SITEMAP_SECONDS", "9.99", "от 10 до 3600 с, а не 9,99"),
    "срок 3601": ("CRAWL_SITEMAP_SECONDS", "3601", "от 10 до 3600 с, а не 3601"),
    "срок nan": ("CRAWL_SITEMAP_SECONDS", "nan", "от 10 до 3600 с, а не nan"),
}
#: Годные края: переменная, значение и поле настроек.
SITEMAP_GOOD = {
    "файлов 1": ("CRAWL_SITEMAP_MAX_FILES", "1", "sitemap_max_files", 1),
    "файлов 1024": ("CRAWL_SITEMAP_MAX_FILES", "1024", "sitemap_max_files", 1024),
    "адресов 1000": ("CRAWL_SITEMAP_MAX_URLS", "1000", "sitemap_max_urls", 1000),
    "адресов 500000": ("CRAWL_SITEMAP_MAX_URLS", "500000", "sitemap_max_urls", 500_000),
    "срок 10": ("CRAWL_SITEMAP_SECONDS", "10", "sitemap_seconds", 10),
    "срок 3600": ("CRAWL_SITEMAP_SECONDS", "3600", "sitemap_seconds", 3600),
}


@pytest.mark.parametrize(("name", "raw", "reason"), SITEMAP_BAD.values(), ids=SITEMAP_BAD.keys())
def test_a581_sitemap_bad_edge_is_refused_name_and_reason(
    monkeypatch: pytest.MonkeyPatch, name: str, raw: str, reason: str
) -> None:
    """A581: негодный край одной настройки — отказ проверки старта «имя — причина», у `nan` —
    «…, а не nan»; остальные настройки не названы."""
    monkeypatch.setenv(name, raw)
    with pytest.raises(ValidationError) as caught:
        config.CrawlSettings()
    assert invalid_settings("api", caught.value).split("\n")[1:] == [f"  {name} — {reason}"]


@pytest.mark.parametrize(
    ("name", "raw", "field", "expected"), SITEMAP_GOOD.values(), ids=SITEMAP_GOOD.keys()
)
def test_a581_sitemap_good_edge_passes(
    monkeypatch: pytest.MonkeyPatch, name: str, raw: str, field: str, expected: float
) -> None:
    """A581: годный край проходит, значение — из переменной."""
    monkeypatch.setenv(name, raw)
    assert getattr(config.CrawlSettings(), field) == expected


def test_a581_sitemap_defaults_without_settings() -> None:
    """A581: без настроек — 256 файлов, 50 000 адресов, 300 с."""
    settings = config.CrawlSettings()
    assert (settings.sitemap_max_files, settings.sitemap_max_urls, settings.sitemap_seconds) == (
        256,
        50_000,
        300,
    )


@pytest.mark.parametrize("raw", [None, ""], ids=["no-variable", "empty"])
def test_economy_pause_without_a_value_is_unset_and_the_ceiling_is_not_judged_by_it(
    monkeypatch: pytest.MonkeyPatch, raw: str | None
) -> None:
    """Без номера: паузы экономного режима нет в окружении или она пустая — поле не задано (None),
    а не отказ разбора числа; потолок задержки на своём нижнем краю годен — с незаданной паузой
    его не сравнивают."""
    monkeypatch.delenv("CRAWL_ECONOMY_PAUSE_SECONDS", raising=False)
    if raw is not None:
        monkeypatch.setenv("CRAWL_ECONOMY_PAUSE_SECONDS", raw)
    monkeypatch.setenv("CRAWL_MAX_DELAY_SECONDS", "1")
    settings = config.CrawlSettings()
    assert (settings.economy_pause_seconds, settings.max_delay_seconds) == (None, 1)


#: Негодные записи предела разных `href`: отказ «имя — причина» без введённого значения.
HREFS_BAD = {"один": "1", "ноль": "0", "дробь": "2.5", "знак": "+4", "не ASCII": "١٢", "буква": "x"}
HREFS_REFUSAL = "CRAWL_PAGE_HREFS_MAX — не целое от двух: предел ссылок — половина ключа"


@pytest.mark.parametrize("raw", HREFS_BAD.values(), ids=HREFS_BAD.keys())
def test_bad_hrefs_limit_is_refused_by_name_without_the_value(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    """Без номера: негодная запись предела разных `href` — отказ сборки «имя — причина», значения
    в тексте нет."""
    monkeypatch.setenv("CRAWL_PAGE_HREFS_MAX", raw)
    with pytest.raises(ValidationError) as caught:
        config.CrawlSettings()
    assert invalid_settings("worker", caught.value).split("\n")[1:] == [f"  {HREFS_REFUSAL}"]


@pytest.mark.parametrize(
    ("raw", "expected"), [(" 2 ", 2), ("0012", 12), ("", None)], ids=["края", "нули", "пусто"]
)
def test_hrefs_limit_reads_ascii_digits_and_empty_is_unset(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: int | None
) -> None:
    """Без номера: годная запись — целое от двух, пробелы по краям не мешают; пустая — не задан, а
    не отказ разбора."""
    monkeypatch.setenv("CRAWL_PAGE_HREFS_MAX", raw)
    settings = config.CrawlSettings()
    read = None if settings.page_hrefs_max is None else config.need(settings, "page_hrefs_max")
    assert read == expected
