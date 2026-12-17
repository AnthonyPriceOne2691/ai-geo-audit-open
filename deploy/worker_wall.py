"""Стена worker для скрипта выката (Ч4.1в): правила хоста для пакетов из подсети `out`. Защита
адресов в процессе worker взломанный процесс обходит; правила на машине — нет.

Пакет на адрес самой машины идёт через `INPUT`, пакет к другим — через `FORWARD`, откуда докер
первым делом ведёт в `DOCKER-USER`. Поэтому цепочек две: из `INPUT` закрыто всё, из `DOCKER-USER` —
внутренние диапазоны (порты чужих стеков докер сводит к адресам контейнеров, они в тех же
диапазонах). Ответ — `icmp-admin-prohibited`: он отличим от закрытого порта. Протокол в правилах не
назван — все. IPv6 у сети `out` выключен, второго набора нет.

Набор ставится одним `iptables-restore --noflush`: таблица меняется целиком или никак, свои цепочки
пишутся заново, чужие правила не трогаются. Только стандартная библиотека; отказ и исполнителя даёт
скрипт выката.
"""

from __future__ import annotations

import ipaddress
import json
import shlex
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, NamedTuple

from worker_copies import GROWTH_KEY, RefusedError, owner_number

SUBNET_KEY = "WORKER_SUBNET"
#: Запас адресов сверх предела копий: разовый старт выката и копия на время пересоздания. Сети
#: самой принадлежат ещё три — сети, шлюза и широковещания.
SPARE, TAKEN = 2, 3
#: Что закрыто для подсети worker (К3): частные сети, адреса провайдеров (у части облаков там
#: метаданные), метаданные облака, служебные, испытательные, групповые и резерв.
DENIED = (
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "100.64.0.0/10",
    "169.254.0.0/16",
    "0.0.0.0/8",
    "192.0.0.0/24",
    "198.18.0.0/15",
    "224.0.0.0/4",
    "240.0.0.0/4",
)
TO_MACHINE, TO_RANGES, DOCKER = "AIGEO-WORKER-IN", "AIGEO-WORKER-FWD", "DOCKER-USER"
REJECT = "-j REJECT --reject-with icmp-admin-prohibited"
SAVE = ("iptables-save", "-t", "filter")
RESTORE = ("iptables-restore", "--noflush", "--wait", "10")
#: Юниты — из клона: загрузка машины и сверка раз в 15 минут.
BOOT, CHECK = "ai-geo-audit-wall.service", "ai-geo-audit-wall-check.service"
TIMER = "ai-geo-audit-wall-check.timer"
#: Запись шага и метка ушедшей тревоги — в каталоге `etc`; сеть, в которой worker работает.
RECORD, MARK = "wall.json", "wall-down"
OUT = "ai-geo-audit_out"
HEAD = "[ai-geo-audit] "
DOWN = f"{HEAD}СБОЙ: правил хоста для worker нет — внутренние адреса сервера ему открыты."
DOWN += " Что делать: от root deploy.py wall, причина — journalctl -u ai-geo-audit-wall-check"
MOVED = f"{HEAD}СБОЙ: правила хоста стоят не для той сети, в которой работает worker, — внутренние"
MOVED += " адреса сервера ему открыты. Что делать: повторить выкат, deploy.py up"
BACK = f"{HEAD}ВОССТАНОВЛЕНО: правила хоста для worker стоят"

#: Цели, после которых пакет идёт по цепочке дальше, возвращается из неё или не проходит вовсе.
HARMLESS = {"", "RETURN", "DROP", "REJECT", "LOG", "NFLOG", "MARK", "CONNMARK", "SET"}
#: Типы маршрутов, у которых назначение — вторым словом `ip route show`.
ROUTE_TYPES = frozenset({"unreachable", "prohibit", "blackhole", "throw"})
#: Флаги команды `wall`.
ARGUMENTS = (
    ("--resolvers", "резолверы DNS на внутренних адресах через запятую: им открыт порт 53"),
    ("--boot", "загрузка машины, до докера: набор по записи шага"),
    ("--off", "снять правила, юниты и запись"),
)

type Chains = dict[str, list[str]]
type IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
#: Сети докера: имя, проект compose, подсети.
type Networks = Iterable[tuple[str, str, Sequence[IPNetwork]]]


class Wall(NamedTuple):
    """Что стоит на машине: подсеть worker и резолверы на внутренних адресах."""

    subnet: str
    resolvers: tuple[str, ...]


def host_routes(ctx: Any) -> list[IPNetwork]:
    """Маршруты хоста (`ip route show`): назначение — первое слово, после типа — второе."""
    done = ctx.runner.run(("ip", "route", "show"))
    if done.code:
        raise RefusedError(f"ip route: код {done.code} — запустить руками")
    rows = [row.split() for row in done.out.splitlines() if row.strip()]
    targets = [row[1] if row[0] in ROUTE_TYPES and len(row) > 1 else row[0] for row in rows]
    try:
        return [ipaddress.ip_network(t, strict=False) for t in targets if t != "default"]
    except ValueError:
        raise RefusedError("ответ ip route не разобран — запустить руками") from None


def foreign(
    ctx: Any, nets: Sequence[tuple[bool, Sequence[IPNetwork]]], declared: Sequence[IPNetwork]
) -> dict[str, list[IPNetwork]]:
    """Чужие подсети по источнику: сети докера (пара — своя ли и её подсети), чужие файлы compose,
    маршруты хоста; своя сеть и её маршрут не помеха."""
    ours = [sub for own, subs in nets if own for sub in subs]
    return {
        "сетью докера": [sub for own, subs in nets if not own for sub in subs],
        "подсетью из файла compose соседа": list(declared),
        "маршрутом хоста": [route for route in host_routes(ctx) if route not in ours],
    }


def stack_reasons(
    values: Mapping[str, str], sources: Mapping[str, Iterable[IPNetwork]]
) -> list[str]:
    """Причины отказа обеим подсетям стека: `FRONT_SUBNET` с адресом web в ней и `WORKER_SUBNET`."""
    front, reasons = subnet_reasons("FRONT_SUBNET", values, sources)
    if front is not None:
        try:
            if ipaddress.ip_address(values.get("WEB_ADDRESS", "")) not in front:
                reasons.insert(0, "WEB_ADDRESS вне FRONT_SUBNET")
        except ValueError:
            reasons.insert(0, "WEB_ADDRESS: не адрес IPv4")
    return reasons + worker_reasons(values, front, sources)


def subnet_reasons(
    key: str, values: Mapping[str, str], sources: Mapping[str, Iterable[IPNetwork]]
) -> tuple[ipaddress.IPv4Network | None, list[str]]:
    """Подсеть ключа файла сервера (A185, A537): вид и пересечения с чужими сетями — причины с
    именем ключа, без значений."""
    try:
        net = ipaddress.ip_network(values.get(key, ""))
    except ValueError:
        net = None
    if not isinstance(net, ipaddress.IPv4Network):
        return None, [f"{key}: не подсеть IPv4 вида a.b.c.d/N"]
    return net, [
        f"{key} пересекается с {name}"
        for name, subs in sources.items()
        if any(isinstance(sub, ipaddress.IPv4Network) and net.overlaps(sub) for sub in subs)
    ]


def worker_reasons(
    values: Mapping[str, str],
    front: ipaddress.IPv4Network | None,
    sources: Mapping[str, Iterable[IPNetwork]],
) -> list[str]:
    """`WORKER_SUBNET` (A537): то же, сама `front` и предел копий с запасом. Негодный предел судит
    выкат: здесь о нём молчим — причина не в подсети."""
    net, reasons = subnet_reasons(SUBNET_KEY, values, sources)
    if net is None:
        return reasons
    if front is not None and net.overlaps(front):
        reasons.append(f"{SUBNET_KEY} пересекается с FRONT_SUBNET")
    try:
        most = owner_number(values, GROWTH_KEY)
    except RefusedError:
        return reasons
    if net.num_addresses - TAKEN < most + SPARE:
        reasons.append(f"{SUBNET_KEY} мала: предел копий {GROWTH_KEY} с запасом не вмещает")
    return reasons


def resolvers_of(text: str) -> tuple[str, ...]:
    """Резолверы шага через запятую (К7): адреса IPv4 из закрытых диапазонов; публичному исключение
    не нужно."""
    found = []
    for item in filter(None, text.split(",")):
        try:
            address = ipaddress.IPv4Address(item)
        except ValueError:
            raise RefusedError("резолвер — не адрес IPv4") from None
        if not any(address in ipaddress.IPv4Network(net) for net in DENIED):
            raise RefusedError("резолвер на публичном адресе: исключение не нужно")
        found.append(str(address))
    return tuple(dict.fromkeys(found))


def rules(wall: Wall) -> Chains:
    """Набор своих цепочек в записи `iptables-save`: исключение резолвера — первым и только на порт
    53, UDP и TCP."""
    dns = [
        f"-d {address}/32 -p {kind} -m {kind} --dport 53 -j RETURN"
        for address in wall.resolvers
        for kind in ("udp", "tcp")
    ]
    return {TO_MACHINE: [*dns, REJECT], TO_RANGES: [*dns, *(f"-d {n} {REJECT}" for n in DENIED)]}


def jumps(wall: Wall) -> dict[str, str]:
    """Переходы в свои цепочки — по источнику, подсети worker."""
    return {
        "INPUT": f"-s {wall.subnet} -j {TO_MACHINE}",
        DOCKER: f"-s {wall.subnet} -j {TO_RANGES}",
    }


def parse(saved: str) -> Chains:
    """Цепочки и их правила из ответа `iptables-save -t filter`."""
    chains: Chains = {}
    for row in saved.splitlines():
        if row.startswith(":"):
            chains.setdefault(row[1:].partition(" ")[0], [])
        elif row.startswith("-A "):
            name, _, rule = row[3:].partition(" ")
            chains.setdefault(name, []).append(rule)
    return chains


def words(rule: str) -> list[str]:
    """Слова правила; примечание в кавычках — одно слово, его текст — не переход."""
    try:
        return shlex.split(rule)
    except ValueError:
        return rule.split()


def goal(rule: str) -> tuple[str, str]:
    """Чем кончается правило: ключ `-j` или `-g` и цель; нет цели — пусто."""
    said = words(rule)
    return next(
        ((w, said[at + 1]) for at, w in enumerate(said[:-1]) if w in ("-j", "-g")), ("", "")
    )


def _ours(chains: Chains) -> list[str]:
    """Снятие своих переходов, с какой бы подсетью они ни стояли."""
    return [
        f"-D {base} {rule}"
        for base, rows in chains.items()
        for rule in rows
        if goal(rule)[1] in (TO_MACHINE, TO_RANGES)
    ]


def batch(chains: Chains, wall: Wall) -> bytes:
    """Набор для `iptables-restore --noflush`: свои цепочки заново, прежние переходы сняты, новые —
    первыми. `DOCKER-USER` заводится, только если её нет, — до старта докера: названная в наборе
    цепочка чистится, а в ней чужие правила."""
    rows = [f":{name} - [0:0]" for name in (TO_MACHINE, TO_RANGES)]
    rows += [] if DOCKER in chains else [f":{DOCKER} - [0:0]"]
    rows += [f"-A {name} {rule}" for name, given in rules(wall).items() for rule in given]
    rows += _ours(chains)
    rows += [f"-I {base} 1 {jump}" for base, jump in jumps(wall).items()]
    return "".join(f"{row}\n" for row in ("*filter", *rows, "COMMIT")).encode()


def removal(chains: Chains) -> bytes | None:
    """Снятие стены: переходы и свои цепочки; снимать нечего — None."""
    have = [name for name in (TO_MACHINE, TO_RANGES) if name in chains]
    rows = [*_ours(chains), *(f"{verb} {name}" for verb in ("-F", "-X") for name in have)]
    return "".join(f"{row}\n" for row in ("*filter", *rows, "COMMIT")).encode() if rows else None


def _elsewhere(said: Sequence[str]) -> bool:
    """Правило другого интерфейса: пакет worker приходит с моста докера `br-…`."""
    at = said.index("-i") if "-i" in said[:-1] else -1
    if at < 0 or said[at - 1 : at] == ["!"]:
        return False
    return not said[at + 1].startswith("br-") and not said[at + 1].endswith("+")


def opens(chains: Chains, rows: Iterable[str], seen: tuple[str, ...] = ()) -> bool:
    """Пропустит ли одно из правил пакет worker мимо стены: `ACCEPT` — и в чужой цепочке, куда оно
    ведёт, — `RETURN` в самой общей цепочке, переход без возврата, незнакомая цель: `NFQUEUE` отдаёт
    пакет программе. Запрет и правило чужого интерфейса — нет."""
    for rule in rows:
        key, target = goal(rule)
        if _elsewhere(words(rule)):
            continue
        if key == "-g" or (target == "RETURN" and not seen):
            return True
        if target not in chains and target not in HARMLESS:
            return True
        inner = chains.get(target, []) if target not in seen else []
        if inner and opens(chains, inner, (*seen, target)):
            return True
    return False


def faults(chains: Chains, wall: Wall) -> list[str]:
    """Что не так со стеной на машине: набор своих цепочек, переходы в них и то, что стоит раньше, —
    стена, которую обходят, не стоит."""
    found = [
        f"цепочка {name} — не тот набор"
        for name, given in rules(wall).items()
        if chains.get(name) != given
    ]
    for base, jump in {**jumps(wall), "FORWARD": f"-j {DOCKER}"}.items():
        rows, target = chains.get(base, []), goal(jump)[1]
        if jump not in rows:
            found.append(f"{base}: нет перехода в {target}")
        elif opens(chains, rows[: rows.index(jump)]):
            found.append(f"{base}: до перехода в {target} стоит разрешение")
    return found


def live(ctx: Any) -> Chains:
    """Таблица `filter` машины."""
    done = ctx.runner.run(SAVE)
    if done.code:
        raise RefusedError(f"правила хоста не прочитаны: iptables-save, код {done.code}")
    return parse(done.out)


def recorded(ctx: Any) -> Wall | None:
    """Запись шага `wall.json`; нет её — None, не разобрана — отказ."""
    try:
        raw = json.loads(ctx.files.read(ctx.paths.etc / RECORD)[0])
        subnet, resolvers = str(ipaddress.IPv4Network(raw["subnet"])), raw["resolvers"]
        return Wall(subnet, resolvers_of(",".join(resolvers)))
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError, RefusedError):
        raise RefusedError(f"запись стены {RECORD} не разобрана") from None


def known(ctx: Any) -> Wall:
    """Запись шага; нет её — отказ: шаг не запускали."""
    if (wall := recorded(ctx)) is None:
        raise RefusedError(f"записи стены {RECORD} нет")
    return wall


def put(ctx: Any, data: bytes) -> None:
    """Набор — одним вызовом; отказ — таблица прежняя."""
    done = ctx.runner.run(RESTORE, stdin=data)
    if done.code:
        why = f"правила хоста не встали: iptables-restore, код {done.code}"
        raise RefusedError(f"{why} — прежний набор цел")


def systemctl(ctx: Any, *argv: str) -> None:
    done = ctx.runner.run(("systemctl", *argv))
    if done.code:
        raise RefusedError(f"systemctl {argv[0]}: код {done.code} — запустить руками")


def raise_wall(ctx: Any, subnet: str, resolvers: str | None) -> None:
    """Шаг `wall` (A538): набор, запись подсети и резолверов, юниты, затем сверка с машиной. Без
    флага резолверы — прежние. Запись — после набора: загрузка машины ставит то, что уже стояло."""
    before = recorded(ctx) if resolvers is None else None
    wall = Wall(subnet, resolvers_of(resolvers or "") if before is None else before.resolvers)
    put(ctx, batch(live(ctx), wall))
    record = {"resolvers": list(wall.resolvers), "subnet": wall.subnet}
    ctx.files.write(ctx.paths.etc / RECORD, f"{json.dumps(record)}\n".encode())
    folder = ctx.paths.service / "deploy" / "systemd"
    systemctl(ctx, "enable", str(folder / BOOT), str(folder / CHECK))
    systemctl(ctx, "enable", "--now", str(folder / TIMER))
    if found := faults(live(ctx), wall):
        raise RefusedError(f"правила хоста встали не так: {'; '.join(found)}")


def step(
    ctx: Any, args: Any, line: Callable[[str], None], judged: Callable[[], tuple[Any, list[Any]]]
) -> None:
    """Команда `wall` (A538): `--boot` — по записи шага, докера ещё нет; `--off` — снять; иначе — до
    набора подсети против чужих сетей: запрет на чужой подсети лёг бы на чужой стек."""
    if args.boot:
        boot(ctx)
    elif args.off:
        off(ctx)
    else:
        values, verdicts = judged()
        for topic, text, bad in verdicts:
            if bad:
                raise RefusedError(f"{topic}: {text}")
            line(f"{topic}: {text}")
        raise_wall(ctx, values[SUBNET_KEY], args.resolvers)


def boot(ctx: Any) -> None:
    """Загрузка машины, до докера: набор по записи шага, а не по файлу сервера — подсеть в нём
    могли сменить, и с чужими сетями её ещё не сверяли."""
    try:
        wall = known(ctx)
    except RefusedError as exc:
        raise RefusedError(f"{exc} — deploy.py wall") from None
    put(ctx, batch(live(ctx), wall))


def holds(ctx: Any, verb: str, unit: str) -> bool:
    """Ответ systemctl «да»: юнит включён (`is-enabled`) или идёт (`is-active`)."""
    return not ctx.runner.run(("systemctl", verb, "--quiet", unit)).code


def off(ctx: Any) -> None:
    """Снятие стены: юниты, правила, запись и метка тревоги; чего нет — мимо. Код `disable` не
    судится — юниту, которого не знает, systemctl отказывает, а шаг мог сорваться до юнитов:
    правила снимаются всё равно, отказ — в конце, если юнит остался."""
    for argv in (("--now", TIMER), ("--now", BOOT), (CHECK,)):
        ctx.runner.run(("systemctl", "disable", *argv))
    if data := removal(live(ctx)):
        put(ctx, data)
    for path in (ctx.paths.etc / RECORD, ctx.paths.etc / MARK):
        if ctx.files.exists(path):
            ctx.files.remove(path)
    left = [u for u in (BOOT, TIMER) if holds(ctx, "is-enabled", u) or holds(ctx, "is-active", u)]
    if left:
        why = f"правила сняты, юниты остались: {', '.join(left)}"
        raise RefusedError(f"{why} — systemctl disable --now")


def troubles(ctx: Any, subnet: str | None = None) -> list[str]:
    """Почему стены нет; пусто — стоит. `subnet` — подсеть файла сервера: с ней выкат поднимет
    сеть, и правила обязаны быть для неё."""
    try:
        wall = known(ctx)
        if subnet is not None and subnet != wall.subnet:
            return [f"{SUBNET_KEY} сменилась после шага"]
        return faults(live(ctx), wall)
    except RefusedError as exc:
        return [str(exc)]


def require(ctx: Any, subnet: str) -> str:
    """Сверка выката (A538): стены нет — отказ до образов; юнит загрузки и таймер — тоже стена."""
    found = troubles(ctx, subnet)
    if not found and not holds(ctx, "is-enabled", BOOT):
        found.append(f"юнит {BOOT} не включён")
    if not found and not holds(ctx, "is-active", TIMER):
        found.append(f"таймер {TIMER} не идёт")
    if found:
        raise RefusedError(f"правил хоста нет: {'; '.join(found)} — deploy.py wall")
    return "правила хоста: стоят"


def moved(ctx: Any, nets: Callable[[], Networks]) -> list[str]:
    """Стоит ли стена для сети, в которой worker работает: `wall` ставит правила для подсети файла
    сервера, а сеть меняет только `up`. Сети нет — стек не поднят, судить нечего. Не для `require`:
    там `up` сеть и сменит."""
    wall = known(ctx)
    for name, _, subs in nets():
        if name == OUT and [str(sub) for sub in subs if sub.version == 4] != [wall.subnet]:
            return [f"у сети {OUT} другая подсеть — deploy.py up"]
    return []


def watch(ctx: Any, tell: Callable[[str], str | None], nets: Callable[[], Networks]) -> int:
    """Сверка таймера (A538): код 1 — стены нет или стоит она для другой сети; докер не ответил —
    строка, а не тревога. Тревога — по смене состояния, метка — файл рядом с записью; не дошла —
    метка прежняя, и следующая сверка шлёт снова."""
    found, text, doubt, mark = troubles(ctx), DOWN, "", ctx.paths.etc / MARK
    if not found:
        try:
            found, text = moved(ctx, nets), MOVED
        except RefusedError as exc:
            doubt = f"; сеть worker не сверена: {exc}"
    said = f"правил хоста нет: {'; '.join(found)}" if found else f"правила хоста: стоят{doubt}"
    print(said, file=ctx.out)
    if not doubt and bool(found) != ctx.files.exists(mark):
        if why := tell(text if found else BACK):
            print(f"тревога не доставлена — {why}", file=ctx.out)
        elif found:
            ctx.files.write(mark, b"")
        else:
            ctx.files.remove(mark)
    return 1 if found else 0
