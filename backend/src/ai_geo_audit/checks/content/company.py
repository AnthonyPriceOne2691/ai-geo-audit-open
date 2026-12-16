"""Признаки компании: сведения о ней, код 22, прозрачность, код 23, геосущности, код 34 (спека
Ч5.5, п. 12). Решающих причин нет: вывод — «ОК» со счётом и словами.

`ABOUT_WORDS`, `CONTACT_WORDS`, `path_words` и `has_words` — договор двух спек: вид страницы Ч5.4
судит по ним же, переименование — парой к обеим. Элемент списка — слово или слова через дефис,
латиницей и транслитом. Сравнение — словами целиком: `/aboutblank` — не «О компании».
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Final

from ai_geo_audit.checks.basis import number
from ai_geo_audit.checks.content.markup import fold, kinds, objects, texts, typed
from ai_geo_audit.checks.verdict import Basis, Finding, Status

ABOUT_WORDS: Final = ("about", "company", "o-nas", "o-kompanii", "kompaniya", "who-we-are")
CONTACT_WORDS: Final = (
    "contact",
    "contacts",
    "kontakt",
    "kontakty",
    "svyazatsya",
    "svyaz-s-nami",
    "kak-nas-nayti",
)
POLICY_WORDS: Final = (
    "cookie",
    "cookies",
    "editorial-policy",
    "konfidencialnost",
    "konfidencialnosti",
    "konfidentsialnosti",
    "legal",
    "oferta",
    "personal-data",
    "personalnye-dannye",
    "personalnyh-dannyh",
    "privacy",
    "public-offer",
    "redakcionnaya-politika",
    "redaktsionnaya-politika",
    "soglashenie",
    "terms",
)
#: Типы организации — те же, что у семьи «организация» Ч5.4.
ORGANIZATIONS: Final = frozenset(
    {
        "Organization",
        "Corporation",
        "LocalBusiness",
        "MedicalOrganization",
        "EducationalOrganization",
        "NGO",
        "Store",
        "OnlineStore",
        "ProfessionalService",
    }
)
#: Поля организации и их слова в детали.
FIELDS: Final = {
    "telephone": "телефон",
    "email": "почта",
    "address": "адрес",
    "contactPoint": "контакт",
}
_BORDER: Final = re.compile(r"[/\-_.]")


def path_words(path: str) -> tuple[str, ...]:
    """Слова пути по порядку: части между `/`, `-`, `_` и `.`, регистр сведён, пустых нет; запрос
    после `?` — не путь."""
    parts = _BORDER.split(path.partition("?")[0].casefold())
    return tuple(part for part in parts if part)


def has_words(words: Sequence[str], element: str, *, start: bool = False) -> bool:
    """Слова элемента идут подряд среди слов пути; `start` — с первого слова."""
    return _in_a_row(words, path_words(element), 1 if start else len(words))


def _in_a_row(words: Sequence[str], wanted: tuple[str, ...], starts: int) -> bool:
    """`wanted` подряд в `words` с одного из первых `starts` мест."""
    return bool(wanted) and any(
        tuple(words[at : at + len(wanted)]) == wanted for at in range(starts)
    )


def contacts(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Признак кода 22: ссылки на «О компании» и «Контакты» и поля организации в JSON-LD."""
    links = _linked(facts, ABOUT_WORDS + CONTACT_WORDS)
    owners = objects(facts, ORGANIZATIONS)
    given = [word for name, word in FIELDS.items() if any(_filled(one.get(name)) for one in owners)]
    said = ", ".join(given) or "нет"
    detail = f"ссылок «О компании» и «Контакты»: {number(links)}; в JSON-LD: {said}"
    return Finding(Status.OK, Basis.FINDING, Decimal(links + len(given)), detail=detail)


def policies(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Признак кода 23: внутренние ссылки на политики и соглашения."""
    found = _linked(facts, POLICY_WORDS)
    detail = f"ссылок на политики и соглашения: {number(found)}"
    return Finding(Status.OK, Basis.FINDING, Decimal(found), detail=detail)


def places(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Признак кода 34: адреса `PostalAddress`, зоны, координаты и объекты `LocalBusiness`."""
    found = dict.fromkeys(("адресов", "зон", "координат", "LocalBusiness"), 0)
    for names, item in typed(facts):
        found["адресов"] += _postal(item.get("address"))
        found["зон"] += _filled(item.get("areaServed"))
        found["координат"] += _filled(item.get("geo"))
        found["LocalBusiness"] += "LocalBusiness" in names
    said = ", ".join(f"{word}: {number(times)}" for word, times in found.items())
    detail = f"в JSON-LD — {said}"
    return Finding(Status.OK, Basis.FINDING, Decimal(sum(found.values())), detail=detail)


def _linked(facts: Mapping[str, object], elements: Sequence[str]) -> int:
    """Внутренних ссылок, в пути которых есть элемент списка. Ссылок у страницы тысячи: полная
    сверка — только у пути, где есть первое слово какого-нибудь элемента."""
    links = facts.get("links")
    paths = texts(links.get("internal")) if isinstance(links, Mapping) else []
    wanted = [path_words(one) for one in elements]
    firsts = {one[0] for one in wanted}
    near = [words for words in map(path_words, paths) if not firsts.isdisjoint(words)]
    return sum(any(_in_a_row(words, one, len(words)) for one in wanted) for words in near)


def _filled(value: object) -> bool:
    """Значение свойства есть: строка не из одних пробелов, иное — не пусто."""
    return bool(fold(value)) if isinstance(value, str) else bool(value)


def _postal(value: object) -> bool:
    """Адрес — объект `PostalAddress`, сам или в списке."""
    found = value if isinstance(value, list) else [value]
    return any(isinstance(one, Mapping) and "PostalAddress" in kinds(one) for one in found)
