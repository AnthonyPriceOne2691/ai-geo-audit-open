"""Правила защиты стека (A86, A87): права Linux, корень только для чтения, постоянный адрес web и
сети. Перечень, порядок и вывод — в `stack_rules`: там коды 17–23 ведут сюда.

Вход — `Stack` правил стека; модуль берёт его только для типов, поэтому `stack_rules` импортирует
отсюда без круга. Здесь же разбор постоянного адреса: его делят `trusted-proxy`,
`web-address` и `trusted-is-web`.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ai_geo_audit.ops.stack_rules import Finding, Stack

#: Единственный доверенный прокси api — адрес web из переменной сервера.
WEB_ADDRESS = "WEB_ADDRESS"
STRICT_REF = re.compile(r"\$\{([A-Za-z_]\w*):\?[^}]+\}")
NO_NEW_PRIVILEGES = "no-new-privileges:true"
#: Корень на запись — поимённо и с причиной (A87). Пуст: у db запись — в tmpfs (слово владельца
#: 2026-11-23T14:12:15Z); механизм остаётся — «не в списке исключений».
WRITABLE_ROOT: dict[str, str] = {}
#: Внутренние сети — без выхода наружу (A86). Обычная сеть — любая другая, по имени; флаг
#: `internal` у сетей судит правило `internal`.
INTERNAL_NETS = frozenset({"data", "front"})
#: Допуск обычных сетей по сервису: web — `edge` под опубликованный порт, worker — `out` для
#: обхода; у прочих — ни одной.
OUTWARD = {"web": frozenset({"edge"}), "worker": frozenset({"out"})}
#: Сеть выхода наружу worker: с `internal: true` выхода у него нет. Правила хоста (Ч4.1в) судят её
#: одну подсеть IPv4 — из ключа сервера.
OUT_NET, OUT_SUBNET = "out", "WORKER_SUBNET"
#: Мост сети `data` — без адреса машины: у worker там второй адрес, и к машине через этот мост он
#: пошёл бы мимо правил хоста, что судят источник из подсети `out`.
DATA_NET, NO_HOST = "data", "com.docker.network.bridge.inhibit_ipv4"


def one_address(text: str) -> bool:
    try:
        ipaddress.ip_address(text.strip())
    except ValueError:
        return False
    return True


def address(value: object) -> str | None:
    """Постоянный адрес: у ссылки `${VAR:?…}` — `$VAR`, один адрес — он сам без пробелов по
    краям; иное — None."""
    text = str(value)
    ref = STRICT_REF.fullmatch(text)
    return f"${ref[1]}" if ref else text.strip() if one_address(text) else None


def trusted(value: object) -> str | None:
    """Доверенный прокси, который принимает `trusted-proxy`: `$WEB_ADDRESS` или один адрес."""
    found = address(value)
    return None if found and found.startswith("$") and found != f"${WEB_ADDRESS}" else found


def cap_drop(stack: Stack) -> Iterator[Finding]:
    for name, service in stack.services.items():
        if "ALL" not in (service.get("cap_drop") or []):
            yield name, None, "нет cap_drop: [ALL]"


def no_new_privileges(stack: Stack) -> Iterator[Finding]:
    for name, service in stack.services.items():
        if NO_NEW_PRIVILEGES not in (service.get("security_opt") or []):
            yield name, None, f"нет {NO_NEW_PRIVILEGES}"


def read_only(stack: Stack) -> Iterator[Finding]:
    for name, service in stack.services.items():
        if name not in WRITABLE_ROOT and service.get("read_only") is not True:
            yield name, None, "корень на запись, а сервиса нет в исключениях"


def _web_address(stack: Stack) -> str | None:
    """Постоянный адрес web в сети front; нет web, сети или адреса — None."""
    nets = (stack.services.get("web") or {}).get("networks")
    front = nets.get("front") if isinstance(nets, dict) else None
    return address(front.get("ipv4_address")) if isinstance(front, dict) else None


def web_address(stack: Stack) -> Iterator[Finding]:
    if _web_address(stack) is None:
        yield "web", None, "нет постоянного адреса в сети front"


def trusted_is_web(stack: Stack) -> Iterator[Finding]:
    var, web = "API_TRUSTED_PROXIES", _web_address(stack)
    for name, values in stack.env.items():
        found = trusted(values.get(var))
        if web and found and found != web:  # нет адреса web — web-address; вид — trusted-proxy
            yield name, var, "доверенный прокси — не постоянный адрес web"


def _nets(service: dict[str, Any]) -> set[str]:
    """Сети сервиса; без поля — сеть default, которую compose даёт сам: она обычная. У
    `network_mode: none` сетей нет совсем (служба браузера, A1430); у прочих `network_mode` —
    как без поля."""
    if service.get("network_mode") == "none":
        return set()
    return set(service.get("networks") or ["default"])


def _listed(names: Iterable[str]) -> str:
    """Имена через запятую по алфавиту; пусто — «нет»."""
    return ", ".join(sorted(names)) or "нет"


def _segment(name: str, nets: set[str]) -> str | None:
    """Находка `segments` сервиса — одна, первая по порядку: web в `data`, worker в `front`,
    обычные сети не по допуску `OUTWARD`. Годно — None."""
    if name == "web" and "data" in nets:
        return "web в сети data: видит базу и очередь"
    if name == "worker" and "front" in nets:
        return "worker в сети front: там web и api"
    ordinary, allowed = nets - INTERNAL_NETS, OUTWARD.get(name, frozenset())
    if ordinary != allowed:
        return f"обычные сети: {_listed(ordinary)}; положено: {_listed(allowed)}"
    return None


def segments(stack: Stack) -> Iterator[Finding]:
    for name, service in stack.services.items():
        found = _segment(name, _nets(service))
        if found:
            yield name, None, found


def internal(stack: Stack) -> Iterator[Finding]:
    for name, service in stack.services.items():
        nets = _nets(service)
        for net in sorted(nets & INTERNAL_NETS):
            if (stack.networks.get(net) or {}).get("internal") is not True:
                yield name, None, f"сеть {net} без internal"
        if OUT_NET in nets and (stack.networks.get(OUT_NET) or {}).get("internal") is True:
            yield name, None, "сеть out с internal: выхода наружу нет"
    for found in _wall(stack, _nets(stack.services.get("worker") or {})):
        yield "worker", None, found


def _wall(stack: Stack, nets: set[str]) -> Iterator[str]:
    """A537: сети worker, которые правила хоста закроют, — `out` с подсетью своего ключа и без
    IPv6, `data` без адреса машины у моста."""
    out, data = (stack.networks.get(name) or {} for name in (OUT_NET, DATA_NET))
    if OUT_NET in nets and out.get("enable_ipv6") is not False:
        yield "сеть out с IPv6: правила хоста — только для IPv4"
    if OUT_NET in nets and _subnet_key(out) != OUT_SUBNET:
        yield f"сеть out без подсети {OUT_SUBNET}: правила хоста её не закроют"
    if DATA_NET in nets and (data.get("driver_opts") or {}).get(NO_HOST) != "true":
        yield "сеть data: у моста есть адрес машины — к ней мимо правил хоста"


def _subnet_key(network: dict[str, Any]) -> str | None:
    """Ключ сервера, из которого единственная подсеть сети; подсетей не одна или не `${VAR:?…}` —
    None."""
    given = (network.get("ipam") or {}).get("config") or []
    only = given[0] if len(given) == 1 and isinstance(given[0], dict) else {}
    ref = STRICT_REF.fullmatch(str(only.get("subnet")))
    return ref[1] if ref else None
