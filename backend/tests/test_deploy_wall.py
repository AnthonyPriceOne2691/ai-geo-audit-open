"""Скрипт выката и подсеть worker (Ч4.1в): `WORKER_SUBNET` в проверке выката (A537), отказ `up` без
правил хоста и сверка таймера с тревогой (A538). Машина — подставной исполнитель и модель таблицы
`filter`; без Docker и без сети.
"""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import deploy_records as rec
import iptables_model as model
import pytest
from deploy_fakes import CURL, CURL_OK, make_ctx, server_values, tool, write_env
from test_deploy_check import check, neighbor_file, refused
from test_deploy_raise import stack_ctx
from test_deploy_up import GOOD, refusal, up

KEY = "WORKER_SUBNET"
NO_WALL = "правил хоста нет: {} — deploy.py wall"


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Сервер перед проверкой выката: файл сервера есть, своего стека нет."""
    made = make_ctx(tmp_path, monkeypatch)
    made.runner.become(rec.server_machine())
    write_env(made, server_values())
    return made


@pytest.fixture
def ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Сервер, готовый к `up`: шаг правил пройден, стена стоит."""
    return stack_ctx(tmp_path, monkeypatch)


def test_a537_good_worker_subnet_is_ok(server: Any) -> None:
    """A537: подсеть worker вне чужих сетей, `front` и маршрутов, предел копий вмещает — «ок»."""
    code, lines = check(server)
    assert (code, lines["подсеть"]) == (0, ["ок"])


def foreign_network(server: Any) -> None:
    server.runner.networks.append(
        rec.network_line("nb-alpha_jobs", "nb-alpha", "203.0.113.0/24"),
    )


def foreign_compose(server: Any) -> None:
    server.runner.answers["find"] = neighbor_file("        - subnet: 203.0.113.0/26")


def host_route(server: Any) -> None:
    route = "203.0.113.3 dev wg0 scope link \n"
    server.runner.answers["ip"] = (0, rec.routes() + route)


@pytest.mark.parametrize(
    ("spoil", "source"),
    [
        (foreign_network, "сетью докера"),
        (foreign_compose, "подсетью из файла compose соседа"),
        (host_route, "маршрутом хоста"),
    ],
    ids=["сеть-докера", "чужой-compose", "маршрут"],
)
def test_a537_worker_subnet_overlap_names_the_key_and_the_source(
    server: Any, spoil: Callable[[Any], None], source: str
) -> None:
    """A537: пересечение с сетью докера, чужим файлом compose, маршрутом хоста — отказ с именем
    ключа и с чем пересечение; значения в выводе нет."""
    spoil(server)
    code, lines = check(server)
    assert (code, lines["подсеть"]) == (1, refused(f"{KEY} пересекается с {source}"))
    assert "203.0.113" not in server.out.getvalue()


def test_a537_worker_subnet_over_front_is_refused(server: Any) -> None:
    """A537: подсеть worker пересекает саму `front` — отказ с обоими именами."""
    write_env(server, server_values(WORKER_SUBNET="198.51.100.0/27"))
    code, lines = check(server)
    assert (code, lines["подсеть"]) == (1, refused(f"{KEY} пересекается с FRONT_SUBNET"))


@pytest.mark.parametrize(
    ("subnet", "most", "fits"),
    [
        ("203.0.113.0/28", "11", True),
        ("203.0.113.0/28", "12", False),
        ("203.0.113.0/27", "12", True),
        ("203.0.113.0/29", "3", True),
        ("203.0.113.0/29", "4", False),
    ],
)
def test_a537_worker_subnet_holds_the_copies_limit_with_room(
    server: Any, subnet: str, most: str, fits: bool
) -> None:
    """A537: подсеть вмещает предел копий и запас — разовый старт и пересоздание копии; адреса
    сети, шлюза и широковещания копиям не достаются. Чисел копий в отказе нет."""
    over = {KEY: subnet, "AUDIT_PARALLEL_MAX": most, "AUDIT_PARALLEL_DEFAULT": "1"}
    write_env(server, server_values(**over))
    code, lines = check(server)
    small = refused(f"{KEY} мала: предел копий AUDIT_PARALLEL_MAX с запасом не вмещает")
    assert (code, lines["подсеть"]) == ((0, ["ок"]) if fits else (1, small))


@pytest.mark.parametrize("subnet", ["203.0.113.1/28", "2001:db8::/64", tool.PLACEHOLDER, "x"])
def test_a537_worker_subnet_spelling(server: Any, subnet: str) -> None:
    """A537: негодная запись подсети — отказ с именем ключа, без значения."""
    write_env(server, server_values(WORKER_SUBNET=subnet))
    code, lines = check(server)
    assert (code, lines["подсеть"]) == (1, refused(f"{KEY}: не подсеть IPv4 вида a.b.c.d/N"))


def test_a537_both_subnets_wrong_are_both_named(server: Any) -> None:
    """Негодны обе подсети — названы обе: правка одной не прячет вторую."""
    write_env(server, server_values(FRONT_SUBNET="x", WORKER_SUBNET="y"))
    code, lines = check(server)
    both = (f"{key}: не подсеть IPv4 вида a.b.c.d/N" for key in ("FRONT_SUBNET", KEY))
    assert (code, lines["подсеть"]) == (1, refused(*both))


def test_a538_up_with_the_wall_goes_on(ready: Any) -> None:
    """A538: правила стоят — выкат идёт, строка хода это говорит."""
    code, log = up(ready, *GOOD)
    assert code == 0
    assert "правила хоста: стоят" in log


def no_record(ready: Any) -> None:
    (ready.paths.etc / "wall.json").unlink()


def other_subnet(ready: Any) -> None:
    write_env(ready, server_values(WORKER_SUBNET="203.0.113.32/28"))


def rebooted(ready: Any) -> None:
    ready.runner.host.reboot()
    ready.runner.host.docker_start()


def hole(ready: Any) -> None:
    ready.runner.host.chains["AIGEO-WORKER-FWD"].remove(model.RANGES[4])


def open_port(ready: Any) -> None:
    ready.runner.host.chains["INPUT"].insert(0, "-p tcp -m tcp --dport 5432 -j ACCEPT")


def skipped(ready: Any) -> None:
    ready.runner.host.chains["DOCKER-USER"].insert(0, "-j RETURN")


def early_ufw(ready: Any) -> None:
    ready.runner.host.chains["INPUT"].insert(0, "-j ufw-before-input")


def detached(ready: Any) -> None:
    ready.runner.host.chains["FORWARD"].remove("-j DOCKER-USER")


def accepted(ready: Any) -> None:
    ready.runner.host.chains["FORWARD"].insert(0, "-s 203.0.113.0/24 -j ACCEPT")


def no_boot(ready: Any) -> None:
    ready.runner.host.enabled.remove(model.BOOT)


def no_timer(ready: Any) -> None:
    ready.runner.host.active.clear()


BREAKS: list[tuple[str, Callable[[Any], None], str]] = [
    ("записи-нет", no_record, "записи стены wall.json нет"),
    ("подсеть-сменена", other_subnet, "WORKER_SUBNET сменилась после шага"),
    (
        "перезагрузка",
        rebooted,
        "цепочка AIGEO-WORKER-IN — не тот набор; цепочка AIGEO-WORKER-FWD — не тот набор; "
        "INPUT: нет перехода в AIGEO-WORKER-IN; DOCKER-USER: нет перехода в AIGEO-WORKER-FWD",
    ),
    ("дыра-в-списке", hole, "цепочка AIGEO-WORKER-FWD — не тот набор"),
    ("разрешение-раньше", open_port, "INPUT: до перехода в AIGEO-WORKER-IN стоит разрешение"),
    (
        "возврат-раньше",
        skipped,
        "DOCKER-USER: до перехода в AIGEO-WORKER-FWD стоит разрешение",
    ),
    (
        "разрешение-в-чужой-цепочке",
        early_ufw,
        "INPUT: до перехода в AIGEO-WORKER-IN стоит разрешение",
    ),
    ("цепочка-не-подключена", detached, "FORWARD: нет перехода в DOCKER-USER"),
    ("разрешение-до-докера", accepted, "FORWARD: до перехода в DOCKER-USER стоит разрешение"),
    ("юнит-загрузки", no_boot, "юнит ai-geo-audit-wall.service не включён"),
    ("таймер", no_timer, "таймер ai-geo-audit-wall-check.timer не идёт"),
]


@pytest.mark.parametrize(
    ("spoil", "why"), [case[1:] for case in BREAKS], ids=[case[0] for case in BREAKS]
)
def test_a538_up_without_the_wall_is_refused_before_the_images(
    ready: Any, spoil: Callable[[Any], None], why: str
) -> None:
    """A538: стена не стоит, стоит не вся или её обходят — `up` отказывает «правил хоста нет» до
    скачивания образов, причина — что именно не так."""
    spoil(ready)
    assert refusal(ready, *GOOD, machine=True) == NO_WALL.format(why)


@pytest.mark.parametrize(
    "rule",
    [
        "-p tcp -m multiport --dports 22 -j f2b-sshd",
        "-s 192.0.2.9/32 -j DROP",
        "-i wg0 -j ACCEPT",
        '-j LOG --log-prefix "new: "',
        "-p tcp -m tcp --dport 22",
    ],
    ids=["fail2ban", "запрет", "чужой-интерфейс", "журнал", "счётчик-без-цели"],
)
def test_a538_foreign_rules_that_open_nothing_to_worker_are_fine(ready: Any, rule: str) -> None:
    """Чужое правило раньше стены, которое worker ничего не открывает — цепочка fail2ban, запрет,
    разрешение другого интерфейса, — выкату не помеха: ложная тревога отучила бы смотреть."""
    ready.runner.host.chains["INPUT"].insert(0, rule)
    ready.runner.host.chains["FORWARD"].insert(0, rule)
    assert up(ready, *GOOD)[0] == 0


def test_a538_worker_bridge_accept_before_the_wall_is_a_hole(ready: Any) -> None:
    """Разрешение с моста докера раньше стены открывает worker адреса машины: отказ."""
    ready.runner.host.chains["INPUT"].insert(0, "-i br-0a1b2c3d4e5f -j ACCEPT")
    why = "INPUT: до перехода в AIGEO-WORKER-IN стоит разрешение"
    assert refusal(ready, *GOOD, machine=True) == NO_WALL.format(why)


def test_a538_target_the_step_does_not_know_is_a_hole(ready: Any) -> None:
    """Цель, которой нет ни в цепочках, ни среди безвредных, может увести пакет мимо стены —
    `NFQUEUE` отдаёт его программе: отказ, а не «стоят»."""
    ready.runner.host.chains["INPUT"].insert(0, "-j NFQUEUE --queue-num 0")
    why = "INPUT: до перехода в AIGEO-WORKER-IN стоит разрешение"
    assert refusal(ready, *GOOD, machine=True) == NO_WALL.format(why)


def test_a538_unreadable_rules_are_a_refusal(ready: Any) -> None:
    """`iptables-save` не ответил — отказ: правил не видно, значит, их нет."""
    ready.runner.answers["iptables-save"] = (4, "")
    why = "правила хоста не прочитаны: iptables-save, код 4"
    assert refusal(ready, *GOOD, machine=True) == NO_WALL.format(why)


def watch(ctx: Any) -> tuple[int, str, list[str]]:
    """Сверка таймера: код, строка вывода и тексты тревог, ушедших в Telegram."""
    ctx.out, before = io.StringIO(), len(ctx.runner.calls)
    code = tool.main(["wall-check"], ctx)
    sent = []
    for (argv, _env), data in list(zip(ctx.runner.calls, ctx.runner.stdins, strict=True))[before:]:
        if argv == CURL:
            rows = [r for r in data.decode().splitlines() if r.startswith('data-urlencode = "text')]
            sent.append(rows[0].removeprefix('data-urlencode = "text=').removesuffix('"'))
    return code, ctx.out.getvalue(), sent


def test_a538_timer_is_silent_while_the_wall_stands(ready: Any) -> None:
    """A538: стена стоит — код 0, тревоги нет; журнала хода и замка сверка не берёт."""
    assert watch(ready) == (0, "правила хоста: стоят\n", [])
    assert not ready.paths.deploy_dir.exists()


def test_a538_timer_alarms_once_and_says_when_the_wall_is_back(ready: Any) -> None:
    """A538: стены нет — тревога с советом, одна на пропажу, код 1 каждый раз; вернулась —
    «восстановлено», тоже одна."""
    hole(ready)
    why = "правил хоста нет: цепочка AIGEO-WORKER-FWD — не тот набор\n"
    code, out, sent = watch(ready)
    assert (code, out, len(sent)) == (1, why, 1)
    assert sent[0].startswith("[ai-geo-audit] СБОЙ: правил хоста для worker нет")
    assert "deploy.py wall" in sent[0]
    assert watch(ready) == (1, why, [])
    ready.runner.host.chains["AIGEO-WORKER-FWD"] = list(model.RANGES)
    code, out, sent = watch(ready)
    assert (code, out, len(sent)) == (0, "правила хоста: стоят\n", 1)
    assert sent[0].startswith("[ai-geo-audit] ВОССТАНОВЛЕНО: правила хоста для worker")
    assert watch(ready) == (0, "правила хоста: стоят\n", [])


def test_a538_undelivered_alarm_is_sent_again(ready: Any) -> None:
    """Тревога не дошла — строка с причиной, и следующая сверка шлёт её снова."""
    hole(ready)
    ready.runner.answers["curl"] = (28, "")
    code, out, sent = watch(ready)
    assert (code, len(sent)) == (1, 1)
    assert out.endswith("тревога не доставлена — нет ответа за 10 с\n")
    ready.runner.answers["curl"] = (0, CURL_OK)
    assert len(watch(ready)[2]) == 1
    assert watch(ready)[2] == []


def test_a538_unreadable_rules_are_an_alarm(ready: Any) -> None:
    """Правила не прочитаны — тревога, а не «ок»: стены не видно."""
    ready.runner.answers["iptables-save"] = (4, "")
    code, out, sent = watch(ready)
    assert (code, len(sent)) == (1, 1)
    assert out == "правил хоста нет: правила хоста не прочитаны: iptables-save, код 4\n"


def test_a538_timer_judges_the_subnet_of_the_step_not_of_the_file(ready: Any) -> None:
    """Подсеть в файле сервера сменили, шаг ещё не запускали — сверка судит стену прежней сети, в
    которой worker и работает."""
    other_subnet(ready)
    assert watch(ready) == (0, "правила хоста: стоят\n", [])


def out_network(ctx: Any, subnet: str) -> None:
    """Сеть worker на машине — такой её поднял compose."""
    name = "ai-geo-audit_out"
    ctx.runner.networks = [n for n in ctx.runner.networks if json.loads(n)["name"] != name]
    ctx.runner.networks.append(rec.network_line(name, "ai-geo-audit", subnet))


MOVED = "правил хоста нет: у сети ai-geo-audit_out другая подсеть — deploy.py up\n"


def test_a538_timer_sees_that_the_wall_stands_for_another_network(ready: Any) -> None:
    """A538: подсеть сменили и прошёл только `wall` — правила стоят для новой, а worker работает в
    прежней: тревога, одна, с советом про `up`; сеть пересоздана — «восстановлено»."""
    out_network(ready, model.SUBNET)
    assert watch(ready) == (0, "правила хоста: стоят\n", [])
    other_subnet(ready)
    assert tool.main(["wall"], ready) == 0
    code, out, sent = watch(ready)
    assert (code, out, len(sent)) == (1, MOVED, 1)
    assert sent[0].startswith("[ai-geo-audit] СБОЙ: правила хоста стоят не для той сети")
    assert "deploy.py up" in sent[0]
    assert watch(ready) == (1, MOVED, [])
    out_network(ready, "203.0.113.32/28")
    code, out, sent = watch(ready)
    assert (code, out, len(sent)) == (0, "правила хоста: стоят\n", 1)
    assert sent[0].startswith("[ai-geo-audit] ВОССТАНОВЛЕНО")


def test_a538_silent_docker_is_a_line_and_not_an_alarm(ready: Any) -> None:
    """Докер не ответил — подсеть сети worker не сверена: строка, а не тревога и не
    «восстановлено»: после перезагрузки сверка приходит и раньше докера."""
    ready.runner.answers["docker network ls"] = (1, "")
    why = "docker network ls: код 1 — запустить руками"
    silent = (0, f"правила хоста: стоят; сеть worker не сверена: {why}\n", [])
    assert watch(ready) == silent
    del ready.runner.answers["docker network ls"]
    out_network(ready, "203.0.113.32/28")
    assert watch(ready)[:2] == (1, MOVED)
    ready.runner.answers["docker network ls"] = (1, "")
    assert watch(ready) == silent
    del ready.runner.answers["docker network ls"]
    assert watch(ready) == (1, MOVED, [])


def test_a538_wall_raised_again_after_off_is_not_a_recovery(ready: Any) -> None:
    """Снятие забирает и метку тревоги: стену сняли сами, и «восстановлено» после нового шага было
    бы ответом на тревогу, которой уже нет."""
    hole(ready)
    assert watch(ready)[0] == 1
    assert tool.main(["wall", "--off"], ready) == 0
    assert tool.main(["wall"], ready) == 0
    assert watch(ready) == (0, "правила хоста: стоят\n", [])


def test_wall_record_of_a_wrong_shape_is_no_wall(ready: Any) -> None:
    """Запись стены не разобрана — стены нет, а не сбой скрипта."""
    for text in ("{", "[]", json.dumps({"subnet": "x", "resolvers": []}), '{"subnet": 1}'):
        (ready.paths.etc / "wall.json").write_text(text, encoding="utf-8")
        assert watch(ready)[:2] == (1, "правил хоста нет: запись стены wall.json не разобрана\n")


def test_wall_units_call_the_commands_of_the_script() -> None:
    """Юниты systemd из клона зовут команды скрипта выката с `-I` и полным путём; юнит загрузки —
    до докера, таймер — раз в 15 минут."""
    folder = Path(tool.__file__ or "").parent / "systemd"
    units = {path.name: path.read_text(encoding="utf-8") for path in folder.iterdir()}
    assert set(units) == {model.BOOT, "ai-geo-audit-wall-check.service", model.TIMER}
    run = "ExecStart=/usr/bin/python3 -I /srv/ai-geo-audit/deploy/deploy.py "
    assert f"{run}wall --boot\n" in units[model.BOOT]
    assert "\nBefore=docker.service\n" in units[model.BOOT]
    assert "\nRequiredBy=" not in units[model.BOOT]  # сбой стены не валит докер чужих стеков
    assert f"{run}wall-check\n" in units["ai-geo-audit-wall-check.service"]
    assert "\nOnCalendar=*:0/15\n" in units[model.TIMER]
