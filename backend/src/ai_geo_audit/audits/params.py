"""Параметры аудита (Ч3.1а): одна проверка ввода на все пути создания и пара страны и языка.

`check_params(raw, limits)` — всё, кроме пары; пределы ввода — варианты и умолчание лимита
страниц, предел приоритетных страниц и конкурентов — передаёт вызывающий (`Limits` из настроек):
модуль зовёт только стандартную библиотеку и модули аудитов (A341). `check_locale(params,
locales)` — пара против списка пар, который передаёт вызывающий, тем видом, что отдаёт `current`:
`[страна, язык]` списками. Отказ — одна причина, первая по порядку полей, с номером позиции во
вводе, до свёртки повторов; числа в тексте отказа — от пределов, одним форматёром.
«Без robots.txt» и отметки специалиста (Ч3.1в) — поля после лимита: да или нет, умолчание «нет»;
да, нет или не отмечено — `None`, умолчание.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Final, NamedTuple

from ai_geo_audit.audits.address import PageRefusal, page_path
from ai_geo_audit.audits.domain import AuditRefusedError, normalize_domain

KEYS: Final = (
    "domain",
    "priority_pages",
    "queries",
    "competitors",
    "language",
    "country",
    "mode",
    "page_limit",
    "ignore_robots",
    "sc_sitemap_submitted",
    "sc_video_indexed",
    "logs_ai_bots",
)
MODES: Final = ("urgent", "economy")
#: «ИИ-боты по логам»: получают страницы или отказ; `None` — не отмечено.
BOTS: Final = ("served", "blocked")
#: Запросов в списке — не больше: свой предел ввода, не из настроек.
QUERIES_MOST: Final = 100
#: Управляющие знаки списков: C0, C1, DEL, U+2028, U+2029 и суррогаты — выгрузка XLS и PDF.
LIST_CONTROL: Final = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]")
LETTERS: Final = re.compile("[A-Za-z]{2}")
NO_FIELD: Final = "такого поля нет — уберите его"
NO_PAGES: Final = "укажите хотя бы одну приоритетную страницу"
PAGES_NOT_LIST: Final = "страницы — списком строк: введите каждую страницу отдельно"
TOO_MANY_PAGES: Final = "приоритетных страниц — не больше {0} — оставьте {0}"
LANGUAGE: Final = "язык — две латинские буквы ISO 639-1 — выберите язык из списка"
COUNTRY: Final = "страна — две латинские буквы ISO 3166-1 — выберите страну из списка"
MODE: Final = "режим — срочный или экономный — выберите режим"
LIMIT: Final = "лимит страниц — {} — выберите один из вариантов"
ROBOTS: Final = "отметка «без robots.txt» — да или нет"
SITEMAP: Final = "отметка «sitemap отправлен» — да, нет или не отмечено"
VIDEO: Final = "отметка «видео индексируется» — да, нет или не отмечено"
AI_BOTS: Final = "ИИ-боты по логам — получают страницы, получают отказ или не отмечено"
NO_LOCALES: Final = "список стран и языков пуст — его задаёт Админ в настройках"
NO_COUNTRY: Final = "страна не из списка настроек — выберите страну из списка"
NO_LANGUAGE: Final = "язык не из списка для этой страны — выберите язык из списка"
STRANGE: Final = "страница {}: знак, который стандарты читают по-разному — "
PAGE_TEXTS: Final = {
    PageRefusal.FOREIGN: "страница {} не на домене аудита — укажите страницу этого сайта",
    PageRefusal.UNPARSED: "страница {} не разобрана — проверьте адрес",
    PageRefusal.CREDENTIALS: "страница {}: адрес с именем и паролем не принимается — уберите их",
    PageRefusal.PORT: "страница {}: порт — только 80 или 443 — уберите порт",
    PageRefusal.SCHEME: "страница {}: только http или https — укажите полный адрес страницы",
    PageRefusal.TOO_LONG: "страница {} длиннее 2048 знаков — сократите адрес",
    PageRefusal.CONTROL: "страница {}: управляющий знак — введите адрес одной строкой",
    PageRefusal.NOT_TEXT: "страница {} — не адрес: введите адрес строкой",
    PageRefusal.DEVIATION: STRANGE + "введите адрес в виде xn--… (punycode)",
    PageRefusal.INVISIBLE: STRANGE + "наберите адрес без него",
}


class Words(NamedTuple):
    """Тексты и предел длины одного списка — запросов или конкурентов; предел числа элементов —
    аргументом `texts`: у конкурентов он из настроек."""

    not_list: str
    not_text: str
    control: str
    empty: str
    too_long: str
    too_many: str
    longest: int


QUERIES: Final = Words(
    "запросы — списком строк: введите каждый запрос отдельно",
    "запрос {} — не текст: введите запрос строкой",
    "запрос {}: управляющий знак — введите запрос одной строкой",
    "запрос {} пустой — уберите его или впишите текст",
    "запрос {} длиннее 500 знаков — сократите запрос",
    "запросов — не больше {} — уберите лишние",
    500,
)
COMPETITORS: Final = Words(
    "конкуренты — списком строк: введите каждого конкурента отдельно",
    "конкурент {} — не текст: введите название строкой",
    "конкурент {}: управляющий знак — введите название одной строкой",
    "конкурент {} пустой — уберите его или впишите название",
    "конкурент {} длиннее 200 знаков — сократите название",
    "конкурентов — не больше {} — уберите лишних",
    200,
)


class Limits(NamedTuple):
    """Пределы ввода из настроек: варианты и умолчание лимита страниц, предел приоритетных страниц
    и предел конкурентов. Собирает вызывающий — модуль настроек не зовёт (A341)."""

    page_limits: tuple[int, ...]
    page_limit_default: int
    priority_pages_max: int
    competitors_max: int


def figure(value: int) -> str:
    """Число в тексте отказа: от пяти знаков — разряды пробелом, короче — слитно."""
    digits = str(value)
    return digits if len(digits) < 5 else f"{value:,}".replace(",", " ")


def choices(values: tuple[int, ...]) -> str:
    """Варианты по порядку: «a, b или c»; один — сам по себе."""
    *head, last = [figure(value) for value in values]
    return f"{', '.join(head)} или {last}" if head else last


class Params(NamedTuple):
    """Проверенные параметры: имена — как ключи ввода и колонки аудита; `notes` — пометки домена."""

    domain: str
    priority_pages: list[str]
    queries: list[str]
    competitors: list[str]
    language: str
    country: str
    mode: str
    page_limit: int
    ignore_robots: bool
    sc_sitemap_submitted: bool | None
    sc_video_indexed: bool | None
    logs_ai_bots: str | None
    notes: tuple[str, ...]


def check_params(raw: Mapping[str, object], limits: Limits) -> Params:
    """Все параметры, кроме пары страны и языка: поле вне списка, затем поля по порядку; пределы
    ввода — из `limits`."""
    if any(key not in KEYS for key in raw):
        raise AuditRefusedError(NO_FIELD)
    domain = normalize_domain(raw.get("domain"))
    return Params(
        domain=domain.canon,
        priority_pages=pages(raw.get("priority_pages", []), domain.canon, limits),
        queries=texts(raw.get("queries", []), QUERIES, str, QUERIES_MOST),
        competitors=texts(
            raw.get("competitors", []), COMPETITORS, str.casefold, limits.competitors_max
        ),
        language=code(raw.get("language"), LANGUAGE).lower(),
        country=code(raw.get("country"), COUNTRY).upper(),
        mode=mode(raw.get("mode")),
        page_limit=limit(raw.get("page_limit", limits.page_limit_default), limits),
        ignore_robots=flag(raw.get("ignore_robots", False)),
        sc_sitemap_submitted=mark(raw.get("sc_sitemap_submitted"), SITEMAP),
        sc_video_indexed=mark(raw.get("sc_video_indexed"), VIDEO),
        logs_ai_bots=bots(raw.get("logs_ai_bots")),
        notes=domain.notes,
    )


def check_locale(params: Params, locales: list[list[str]]) -> Params:
    """Пара страны и языка против списка пар вызывающего; пустой список — отказ."""
    if not locales:
        raise AuditRefusedError(NO_LOCALES)
    if [params.country, params.language] in locales:
        return params
    if all(pair[0] != params.country for pair in locales):
        raise AuditRefusedError(NO_COUNTRY)
    raise AuditRefusedError(NO_LANGUAGE)


def pages(value: object, canon: str | None, limits: Limits) -> list[str]:
    """Страницы — путь с запросом по канону домена, повторы свёрнуты по порядку, от одной до
    предела приоритетных страниц из `limits`; без канона (`None`) домен страниц не судится."""
    if type(value) is not list:
        raise AuditRefusedError(PAGES_NOT_LIST)
    if not value:
        raise AuditRefusedError(NO_PAGES)
    paths = []
    for number, item in enumerate(value, 1):
        path = page_path(item, canon)
        if isinstance(path, PageRefusal):
            raise AuditRefusedError(PAGE_TEXTS[path].format(number))
        paths.append(path)
    unique = list(dict.fromkeys(paths))
    if len(unique) > limits.priority_pages_max:
        raise AuditRefusedError(TOO_MANY_PAGES.format(figure(limits.priority_pages_max)))
    return unique


def texts(value: object, words: Words, fold: Callable[[str], str], most: int) -> list[str]:
    """Запросы или конкуренты: управляющие знаки — по элементу как дан, длина — после обрезки и до
    свёртки, повторы — по `fold` после обрезки, остаётся первое написание; элементов — не больше
    `most`."""
    if type(value) is not list:
        raise AuditRefusedError(words.not_list)
    kept: dict[str, str] = {}
    for number, item in enumerate(value, 1):
        if type(item) is not str:
            raise AuditRefusedError(words.not_text.format(number))
        if LIST_CONTROL.search(item):
            raise AuditRefusedError(words.control.format(number))
        text = item.strip(" \t")
        if not text:
            raise AuditRefusedError(words.empty.format(number))
        if len(text) > words.longest:
            raise AuditRefusedError(words.too_long.format(number))
        kept.setdefault(fold(text), text)
    if len(kept) > most:
        raise AuditRefusedError(words.too_many.format(figure(most)))
    return list(kept.values())


def code(value: object, refusal: str) -> str:
    """Две латинские буквы ASCII — до смены регистра: `str.upper` и `str.lower` делают латиницу из
    `ß`, `ı` и знака кельвина."""
    if type(value) is not str or not LETTERS.fullmatch(value):
        raise AuditRefusedError(refusal)
    return value


def mode(value: object) -> str:
    if type(value) is not str or value not in MODES:
        raise AuditRefusedError(MODE)
    return value


def limit(value: object, limits: Limits) -> int:
    """Лимит страниц — один из вариантов `limits`: проверкой типа, `True` — не число (L131)."""
    if type(value) is not int or value not in limits.page_limits:
        raise AuditRefusedError(LIMIT.format(choices(limits.page_limits)))
    return value


def flag(value: object) -> bool:
    """«Без robots.txt» — да или нет: проверкой типа, `1` и `0` — не флаг (L131)."""
    if type(value) is not bool:
        raise AuditRefusedError(ROBOTS)
    return value


def mark(value: object, refusal: str) -> bool | None:
    """Отметка специалиста — да, нет или не отмечено (`None`)."""
    if value is not None and type(value) is not bool:
        raise AuditRefusedError(refusal)
    return value


def bots(value: object) -> str | None:
    if value is not None and (type(value) is not str or value not in BOTS):
        raise AuditRefusedError(AI_BOTS)
    return value
