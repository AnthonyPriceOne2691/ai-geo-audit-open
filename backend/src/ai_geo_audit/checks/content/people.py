"""Признаки автора, код 20, и персон, код 13.3 (спека Ч5.5, п. 12): вход модели Части 6.

Решающих причин здесь нет: вывод — «ОК» со счётом и словами. Имён и адресов страницы в детали нет.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Final

from ai_geo_audit.checks.basis import number
from ai_geo_audit.checks.content.dates import ARTICLES
from ai_geo_audit.checks.content.markup import (
    by_id,
    fold,
    items,
    kinds,
    microdata_types,
    objects,
    texts,
)
from ai_geo_audit.checks.verdict import Basis, Finding, Status

PERSON: Final = "Person"
#: Свойства, в которых разметка называет людей.
ROLES: Final = ("founder", "employee", "member", "author", "worksFor")
#: Имена учётных записей вместо имени автора — сведённые (`fold`).
SERVICE_NAMES: Final = (
    "admin",
    "administrator",
    "author",
    "editor",
    "guest",
    "moderator",
    "root",
    "user",
    "webmaster",
    "автор",
    "админ",
    "администратор",
    "гость",
    "модератор",
    "пользователь",
    "редактор",
)


def author(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Признак кода 20: мест автора — разметка первой статьи, `rel="author"`, `meta`."""
    found = objects(facts, ARTICLES)
    if not found and ARTICLES.isdisjoint(microdata_types(facts)):
        return Finding(Status.NO_DATA, Basis.EMPTY)
    named = _authors(found[0].get("author")) if found else []
    links = len(texts(facts.get("authors")))
    meta = facts.get("meta")
    tagged = any(map(fold, texts([meta.get("author")]))) if isinstance(meta, Mapping) else False
    said = f"автор в JSON-LD — {_said(facts, named)}" if named else "автора в JSON-LD нет"
    detail = f"{said}; rel=author: {number(links)}; meta: {'есть' if tagged else 'нет'}"
    places = sum(map(bool, (named, links, tagged)))
    return Finding(Status.OK, Basis.FINDING, Decimal(places), detail=detail)


def persons(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Признак кода 13.3: объектов `Person` в JSON-LD и в свойствах `ROLES` на уровень вглубь."""
    found = 0
    for item in items(facts):
        values = (item.get(role) for role in ROLES)
        near = [one for value in values for one in (value if isinstance(value, list) else [value])]
        found += sum(isinstance(one, Mapping) and PERSON in kinds(one) for one in (item, *near))
    detail = f"персон в JSON-LD: {number(found)}"
    return Finding(Status.OK, Basis.FINDING, Decimal(found), detail=detail)


def _authors(value: object) -> list[str | Mapping[str, object]]:
    """Авторы статьи по порядку: непустые строки и объекты; иной JSON — не автор."""
    found: list[str | Mapping[str, object]] = []
    for one in value if isinstance(value, list) else [value]:
        if (isinstance(one, str) and fold(one)) or (isinstance(one, Mapping) and one):
            found.append(one)
    return found


def _said(facts: Mapping[str, object], named: list[str | Mapping[str, object]]) -> str:
    """Первый автор словами: вид, имя, профиль; за ним — сколько авторов, если не один."""
    first = named[0]
    if isinstance(first, str):
        words = ["строка", _name(first)]
    else:
        person = by_id(facts, first)
        words = [PERSON if PERSON in kinds(person) else f"не {PERSON}", _name(person.get("name"))]
        same = person.get("sameAs")
        if any(map(fold, texts(same if isinstance(same, list) else [same]))):
            words.append("профиль есть")
    if len(named) > 1:
        words.append(f"всего авторов: {number(len(named))}")
    return ", ".join(words)


def _name(value: object) -> str:
    if not isinstance(value, str):
        return "имени нет"
    name = fold(value)
    if not name:
        return "имя пусто"
    return "служебное имя" if name in SERVICE_NAMES else "имя есть"
