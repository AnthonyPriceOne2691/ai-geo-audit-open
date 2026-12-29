"""Навигация, код 28, перелинковка, код 29, и профили бренда, код 18.3 (спека Ч5.5, п. 9–11).

Правила судят и по отсутствию: нет ссылок, крошек, профилей. Факты страницы ограничены, и обрезка
названа в их ключах `cut` и `truncated`: чего не нашли в обрезанном, того нельзя назвать пропавшим,
— «Нет данных». Найденное — «ОК» и при обрезке. О непрочитанной странице правила молчат — `on_read`.
Площадки профилей — ключ `AUDIT_PROFILE_HOSTS`.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from functools import partial
from typing import Final

from ai_geo_audit import config
from ai_geo_audit.checks.basis import number
from ai_geo_audit.checks.content.markup import (
    count,
    fold,
    ld_types,
    microdata_types,
    texts,
    typed,
)
from ai_geo_audit.checks.rules import Judge, Level, Rule, on_read
from ai_geo_audit.checks.verdict import Basis, Finding, Status

#: Записи `cut` фактов Ч5.2 об обрезке: предел списка, снятый целиком ключ, текст страницы.
_TEXT: Final = "текст"
LINKS_CUT: Final = frozenset({"ссылки", "links", _TEXT})
#: Предел только у списка чужих хостов: свои ссылки целы, и тупик кода 28 судится.
HOSTS_CUT: Final = LINKS_CUT | {"хосты"}
LD_CUT: Final = frozenset({"JSON-LD", "json_ld", _TEXT})
MARKUP_CUT: Final = LD_CUT | {"Microdata", "microdata"}
UNKNOWN: Final = Finding(Status.NO_DATA, Basis.NOT_COLLECTED, detail="факты страницы обрезаны")
CRUMBS: Final = "BreadcrumbList"
#: С этой глубины странице нужны хлебные крошки.
CRUMBS_FROM: Final = 2


def navigation(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Правило 28. Ссылка на свой путь не выводит из тупика. Доказанная причина сильнее обрезки."""
    depth, cut = count(facts.get("depth")), _cut(facts)
    reasons, missing = [], False
    final_path = facts.get("final_path")
    if not any(path != final_path for path in _paths(facts, "internal")):
        missing = not cut.isdisjoint(LINKS_CUT)
        reasons += [] if missing else ["тупик: внутренних ссылок нет"]
    deep = depth is None or depth >= CRUMBS_FROM
    if deep and CRUMBS not in ld_types(facts) | microdata_types(facts):
        hidden = not cut.isdisjoint(MARKUP_CUT)
        reasons += [] if hidden else ["хлебных крошек в разметке нет"]
        missing = missing or hidden
    if reasons:
        return Finding(Status.ERROR, Basis.FINDING, detail="; ".join(reasons))
    if missing:
        return UNKNOWN
    place = "глубины нет" if depth is None else f"глубина {number(depth)}"
    menu = number(len(_paths(facts, "menu")))
    return Finding(Status.OK, Basis.FINDING, detail=f"{place}, ссылок меню: {menu}")


def inbound(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Вывод правила 29: входящих нет — «Ошибка», кроме главной; графа нет — «Нет данных»."""
    found = count(facts.get("inbound"))
    if found is None:
        return Finding(Status.NO_DATA, Basis.EMPTY)
    if not found and count(facts.get("depth")) != 0:
        return Finding(Status.ERROR, Basis.FINDING, detail="входящих ссылок нет")
    detail = f"входящих ссылок: {number(found)}"
    return Finding(Status.OK, Basis.FINDING, Decimal(found), detail=detail)


def profiles(facts: Mapping[str, object], limits: Mapping[str, Decimal]) -> Finding:
    """Вывод правила 18.3: внешние хосты площадок и адреса `sameAs` объектов, кроме `Person`."""
    places = config.need(config.audit, "profile_hosts")
    found = sum(_on(host, places) for host in _hosts(facts))
    found += sum(len(_same_as(one)) for kinds, one in typed(facts) if kinds - {"Person"})
    if found:
        detail = f"профилей бренда: {number(found)}"
        return Finding(Status.OK, Basis.FINDING, Decimal(found), detail=detail)
    if not _cut(facts).isdisjoint(HOSTS_CUT | LD_CUT):
        return UNKNOWN
    return Finding(Status.ERROR, Basis.FINDING, detail="ссылок на профили бренда нет")


def _cut(facts: Mapping[str, object]) -> set[str]:
    """Записи об обрезке; тело срезано пределом ответа — нет конца страницы, как у текста."""
    found = set(texts(facts.get("cut")))
    return found | {_TEXT} if facts.get("truncated") is True else found


def _links(facts: Mapping[str, object]) -> Mapping[str, object]:
    found = facts.get("links")
    return found if isinstance(found, Mapping) else {}


def _paths(facts: Mapping[str, object], name: str) -> list[str]:
    return texts(_links(facts).get(name))


def _hosts(facts: Mapping[str, object]) -> list[str]:
    external = _links(facts).get("external")
    return texts(external.get("hosts")) if isinstance(external, Mapping) else []


def _on(host: str, places: tuple[str, ...]) -> bool:
    """Хост — площадка или её поддомен: граница — точка."""
    return any(host == place or host.endswith(f".{place}") for place in places)


def _same_as(item: Mapping[str, object]) -> list[str]:
    value = item.get("sameAs")
    return [one for one in texts(value if isinstance(value, list) else [value]) if fold(one)]


_JUDGES: Final[tuple[tuple[str, Judge], ...]] = (
    ("18.3", profiles),
    ("28", navigation),
    ("29", inbound),
)
RULES: Final[tuple[Rule, ...]] = tuple(
    Rule(code, Level.PAGE, partial(on_read, judge)) for code, judge in _JUDGES
)
