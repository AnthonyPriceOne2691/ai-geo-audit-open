"""Скрипт выката, шаг правил хоста `deploy.py wall` (Ч4.1в, A538): набор в `INPUT` и `DOCKER-USER`
для подсети worker — целиком или никак, повтор без дублей, чужие правила целы; перезапуск докера и
перезагрузка; исключение резолвера; снятие. Машина — модель таблицы `filter` (`iptables_model`) и
подставной исполнитель; без Docker и без сети.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import deploy_records as rec
import iptables_model as model
import pytest
from deploy_fakes import make_ctx, server_values, tool, write_env

IN, FWD = "AIGEO-WORKER-IN", "AIGEO-WORKER-FWD"
#: Резолвер провайдера на внутреннем адресе и его исключение — только порт 53, UDP и TCP (К7).
RESOLVER = "10.20.30.40"
DNS = [
    f"-d {RESOLVER}/32 -p udp -m udp --dport 53 -j RETURN",
    f"-d {RESOLVER}/32 -p tcp -m tcp --dport 53 -j RETURN",
]


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Сервер до шага правил: файл сервера и каталог `etc` есть, стены нет."""
    made = make_ctx(tmp_path, monkeypatch)
    made.runner.become(rec.server_machine())
    write_env(made, server_values())
    made.paths.etc.mkdir(parents=True)
    return made


def wall(ctx: Any, *argv: str) -> tuple[int, str]:
    """Код `deploy.py wall` и последняя строка хода без времени."""
    code = tool.main(["wall", *argv], ctx)
    logs = sorted(ctx.paths.deploy_dir.glob("*-wall.log"))
    return code, logs[-1].read_text(encoding="utf-8").splitlines()[-1].partition(" ")[2]


def standing(chains: dict[str, list[str]], *, dns: list[str] | None = None) -> None:
    """Стена стоит: набор спеки в своих цепочках, переходы — первыми, чужие правила целы."""
    extra = dns or []
    assert chains[IN] == [*extra, *model.MACHINE]
    assert chains[FWD] == [*extra, *model.RANGES]
    assert chains["INPUT"] == [model.TO_MACHINE, *model.FOREIGN["INPUT"]]
    assert chains["DOCKER-USER"] == [model.TO_RANGES, *model.FOREIGN["DOCKER-USER"]]
    rest = {name: rows for name, rows in model.FOREIGN.items() if name not in standing_bases()}
    assert {name: chains[name] for name in rest} == rest


def standing_bases() -> set[str]:
    return {"INPUT", "DOCKER-USER"}


def test_a538_first_run_sets_the_list_in_input_and_docker_user(ctx: Any) -> None:
    """A538: первый раз — запрет по списку спеки: адреса машины — в `INPUT`, диапазоны — в
    `DOCKER-USER`, источник — подсеть worker, протокол не назван — все; набор — одним вызовом,
    чужие правила ufw, fail2ban и докера целы."""
    assert wall(ctx) == (0, "итог: ок")
    standing(ctx.runner.host.chains)
    assert len(ctx.runner.host.batches) == 1
    assert not re.search(r"^-A AIGEO\S+ .*-p ", ctx.runner.host.batches[0], re.MULTILINE)


def test_a538_second_run_leaves_no_duplicates(ctx: Any) -> None:
    """A538: повтор — та же таблица, без дублей правил и переходов."""
    assert wall(ctx)[0] == 0
    once = json.dumps(ctx.runner.host.chains)
    assert wall(ctx) == (0, "итог: ок")
    assert json.dumps(ctx.runner.host.chains) == once


def test_a538_second_run_puts_the_jump_first_again(ctx: Any) -> None:
    """Чужое разрешение встало раньше стены — повтор шага возвращает её на первое место, а лишний
    переход с прежней подсетью снимает."""
    assert wall(ctx)[0] == 0
    host = ctx.runner.host
    host.chains["INPUT"].insert(0, "-p tcp -m tcp --dport 8080 -j ACCEPT")
    host.chains["DOCKER-USER"].insert(0, f"-s 192.0.2.0/28 -j {FWD}")
    assert wall(ctx) == (0, "итог: ок")
    assert host.chains["INPUT"][0] == model.TO_MACHINE
    assert host.chains["DOCKER-USER"] == [model.TO_RANGES, *model.FOREIGN["DOCKER-USER"]]


@pytest.mark.parametrize("line", [2, 4, 9, 14, 16])
def test_a538_failure_inside_the_set_changes_nothing(ctx: Any, line: int) -> None:
    """A538: сбой посреди набора — таблица прежняя, отказ словами, запись подсети не легла и юниты
    не включены."""
    ctx.runner.host.break_at = line
    before = json.dumps(ctx.runner.host.chains)
    why = "итог: отказ — правила хоста не встали: iptables-restore, код 1 — прежний набор цел"
    assert wall(ctx) == (1, why)
    assert json.dumps(ctx.runner.host.chains) == before
    assert not (ctx.paths.etc / "wall.json").exists()
    assert ctx.runner.host.enabled == set()


def test_a538_rules_stand_after_docker_restart(ctx: Any) -> None:
    """A538: перезапуск докера — `DOCKER-USER` с нашим переходом цела: правила стоят."""
    assert wall(ctx)[0] == 0
    ctx.runner.host.docker_start()
    standing(ctx.runner.host.chains)


def test_a538_rules_come_back_after_reboot_before_docker(ctx: Any) -> None:
    """A538: перезагрузка — юнит до докера ставит тот же набор по записи подсети, цепочку
    `DOCKER-USER` заводит сам; докер встаёт после, и переход из `FORWARD` ведёт в неё."""
    assert wall(ctx)[0] == 0
    host = ctx.runner.host
    host.reboot()
    write_env(ctx, server_values(WORKER_SUBNET="192.0.2.0/28"))  # ещё не сверена — не берётся
    assert wall(ctx, "--boot") == (0, "итог: ок")
    assert host.chains["INPUT"] == [model.TO_MACHINE, "-j ufw-before-input"]
    assert host.chains["DOCKER-USER"] == [model.TO_RANGES]
    host.docker_start()
    assert host.chains["FORWARD"][0] == "-j DOCKER-USER"
    assert host.chains["DOCKER-USER"] == [model.TO_RANGES]


def test_a538_boot_without_the_record_is_refused(ctx: Any) -> None:
    """Загрузка без записи подсети — отказ словами: шаг правил не запускали."""
    why = "итог: отказ — записи стены wall.json нет — deploy.py wall"
    assert wall(ctx, "--boot") == (1, why)
    assert ctx.runner.host.batches == []


def test_a538_units_are_enabled_from_the_clone(ctx: Any) -> None:
    """A538: юнит загрузки и таймер сверки включены из клона, таймер идёт сразу; при загрузке
    машины юниты не трогаются."""
    assert wall(ctx)[0] == 0
    host = ctx.runner.host
    assert host.enabled == {model.BOOT, model.CHECK, model.TIMER}
    assert host.active == {model.TIMER}
    units = [argv for argv, _env in ctx.runner.calls if argv[0] == "systemctl"]
    folder = f"{ctx.paths.service}/deploy/systemd/"
    assert all(arg.startswith(folder) for argv in units for arg in argv if "/" in arg)
    ctx.runner.calls.clear()
    assert wall(ctx, "--boot")[0] == 0
    assert [argv for argv, _env in ctx.runner.calls if argv[0] == "systemctl"] == []


def test_a538_resolver_is_let_through_on_port_53_only(ctx: Any) -> None:
    """A538, К7: резолвер на внутреннем адресе — исключение только для его адреса и порта 53, UDP
    и TCP, в обеих цепочках; повтор без флага исключение помнит, пустой флаг — снимает."""
    assert wall(ctx, "--resolvers", RESOLVER) == (0, "итог: ок")
    standing(ctx.runner.host.chains, dns=DNS)
    assert wall(ctx)[0] == 0
    standing(ctx.runner.host.chains, dns=DNS)
    assert wall(ctx, "--resolvers", "")[0] == 0
    standing(ctx.runner.host.chains)


@pytest.mark.parametrize(
    ("given", "why"),
    [
        ("198.51.100.9", "резолвер на публичном адресе: исключение не нужно"),
        ("10.20.30.0/24", "резолвер — не адрес IPv4"),
        ("fd00::53", "резолвер — не адрес IPv4"),
        ("10.20.30.40;", "резолвер — не адрес IPv4"),
    ],
)
def test_a538_resolver_that_needs_no_exception_is_refused(ctx: Any, given: str, why: str) -> None:
    """К7: исключение — одному внутреннему адресу IPv4; публичный стена не закрывает, сеть и иная
    запись — отказ до набора, без значения."""
    assert wall(ctx, "--resolvers", given) == (1, f"итог: отказ — {why}")
    assert ctx.runner.host.batches == []
    assert given not in ctx.out.getvalue()


def test_a538_subnet_of_a_neighbor_is_refused_before_the_rules(ctx: Any) -> None:
    """Подсеть worker пересекает чужую сеть докера — отказ до набора: запрет лёг бы на чужое."""
    ctx.runner.networks.append(rec.network_line("nb-alpha_jobs", "nb-alpha", "172.30.0.0/16"))
    write_env(ctx, server_values(WORKER_SUBNET="172.30.7.0/28"))
    why = "итог: отказ — подсеть: отказ — WORKER_SUBNET пересекается с сетью докера"
    assert wall(ctx) == (1, why)
    assert ctx.runner.host.batches == []


def test_a538_off_removes_the_wall_and_nothing_else(ctx: Any) -> None:
    """К9: снятие — свои цепочки, переходы, юниты и запись; чужие правила целы, повтор снятия —
    без ошибки."""
    assert wall(ctx)[0] == 0
    assert wall(ctx, "--off") == (0, "итог: ок")
    assert ctx.runner.host.chains == model.FOREIGN
    assert (ctx.runner.host.enabled, ctx.runner.host.active) == (set(), set())
    assert not (ctx.paths.etc / "wall.json").exists()
    assert wall(ctx, "--off") == (0, "итог: ок")


def test_a538_off_after_a_reboot(ctx: Any) -> None:
    """К9: юнит загрузки после своей работы остаётся `active` — снятие останавливает и его."""
    assert wall(ctx)[0] == 0
    ctx.runner.host.reboot()
    assert wall(ctx, "--boot")[0] == 0
    assert ctx.runner.host.active == {model.BOOT, model.TIMER}
    assert wall(ctx, "--off") == (0, "итог: ок")
    assert (ctx.runner.host.enabled, ctx.runner.host.active) == (set(), set())


@pytest.mark.parametrize("unit", [model.BOOT, model.TIMER])
def test_a538_step_broken_at_the_units_is_rolled_back(ctx: Any, unit: str) -> None:
    """К9: шаг сорвался на юнитах, набор уже стоит — откат снимает правила и запись, хотя systemctl
    отказывает юниту, которого не знает."""
    ctx.runner.host.stuck = {("enable", unit)}
    why = "итог: отказ — systemctl enable: код 1 — запустить руками"
    assert wall(ctx) == (1, why)
    standing(ctx.runner.host.chains)
    assert wall(ctx, "--off") == (0, "итог: ок")
    assert ctx.runner.host.chains == model.FOREIGN
    assert (ctx.runner.host.enabled, ctx.runner.host.active) == (set(), set())
    assert not (ctx.paths.etc / "wall.json").exists()


@pytest.mark.parametrize("unit", [model.BOOT, model.TIMER])
def test_a538_unit_that_stays_after_off_is_named(ctx: Any, unit: str) -> None:
    """К9: systemctl не снял юнит — правила и запись сняты всё равно, отказ — в конце и по имени."""
    assert wall(ctx)[0] == 0
    ctx.runner.host.stuck = {("disable", unit)}
    why = f"правила сняты, юниты остались: {unit} — systemctl disable --now"
    assert wall(ctx, "--off") == (1, f"итог: отказ — {why}")
    assert ctx.runner.host.chains == model.FOREIGN
    assert ctx.runner.host.enabled == {unit}
    assert not (ctx.paths.etc / "wall.json").exists()


def test_rules_text_with_a_jump_inside_a_comment_is_not_a_jump(ctx: Any) -> None:
    """Имя нашей цепочки в примечании чужого правила — не переход: чужое не снимается."""
    note = f'-p tcp -m comment --comment "see -j {IN}" -j DROP'
    ctx.runner.host.chains["INPUT"].append(note)
    assert wall(ctx)[0] == 0
    assert ctx.runner.host.chains["INPUT"][-1] == note
