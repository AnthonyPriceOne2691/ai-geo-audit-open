"""Проба стены хоста из worker (Ч4.1в, A538): адрес машины — шлюз сети `out` — и адрес метаданных —
обычным соединением; ответ стены отличим от закрытого порта и от тишины; без стены — тревога, worker
идёт дальше. Соединения — подставные; без Docker и без сети.
"""

from __future__ import annotations

import errno
import importlib
import logging
import socket
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ai_geo_audit import alerts, config
from ai_geo_audit.worker import service, wall

pytestmark = pytest.mark.usefixtures("hang_dump")

HEAD = "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
#: `/proc/net/route` контейнера worker: `out` 203.0.113.0/28 со шлюзом, `data` 172.30.0.0/16 — без
#: него: у её моста адреса машины нет, и первый адрес сети занимает соседний контейнер.
ROUTES = (
    HEAD
    + "eth1\t00000000\t017100CB\t0003\t0\t0\t0\t00000000\t0\t0\t0\n"
    + "eth0\t00001EAC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n"
    + "eth1\t007100CB\t00000000\t0001\t0\t0\t0\tF0FFFFFF\t0\t0\t0\n"
)
OUT, META = "203.0.113.1", "169.254.169.254"
LOOPBACK6 = "00000000000000000000000000000001 01 80 10 80       lo\n"
LOCAL6 = "fe80000000000000004200fffe1e0002 12 40 20 80     eth1\n"
WALL = errno.EHOSTUNREACH


def test_a538_machine_address_is_the_gateway() -> None:
    """A538: адрес машины — шлюз `out`, без повторов. Первый адрес сети `data` не берётся: у её
    моста адреса машины нет, он у соседнего контейнера, и ответ соседа был бы ложной тревогой."""
    again = "eth1\t0000000A\t017100CB\t0003\t0\t0\t0\t000000FF\t0\t0\t0\n"
    assert wall.machine_addresses(ROUTES + again) == [OUT]


@pytest.mark.parametrize(
    "table",
    ["", HEAD, "Iface\tDestination\nмусор\n", ROUTES.replace("017100CB", "00000000")],
    ids=["пусто", "шапка", "не-тот-вид", "без-шлюза"],
)
def test_a538_unread_routes_are_no_addresses(table: str) -> None:
    """Таблицы маршрутов нет, она не того вида или шлюза в ней нет — адресов нет, а не
    исключение."""
    assert wall.machine_addresses(table) == []


def found(answers: dict[str, int | None], *, routes: str = ROUTES, inet6: str = "") -> list[str]:
    """Что не так со стеной, когда адреса отвечают `answers`."""
    return wall.holes(routes, inet6, lambda host, _port: answers[host])


def test_a538_wall_answers_everywhere_is_fine() -> None:
    """A538: на каждом адресе «нет маршрута» — так отвечает стена (`icmp-admin-prohibited`), и
    адреса IPv6, кроме `::1`, нет — всё в порядке."""
    assert found({OUT: WALL, META: WALL}, inet6=LOOPBACK6) == []


@pytest.mark.parametrize(
    ("answer", "said"),
    [
        (0, "соединение открылось"),
        (errno.ECONNREFUSED, "порт закрыт, но адрес доступен"),
        (None, "ответа стены нет"),
        (errno.ENETUNREACH, "ответа стены нет"),
    ],
    ids=["открылось", "отказ-порта", "тишина", "нет-сети"],
)
def test_a538_any_other_answer_is_a_hole(answer: int | None, said: str) -> None:
    """A538: соединение открылось, порт отказал, ответа нет — стены нет: закрытый порт и тишина —
    не стена. Адресов в тексте нет."""
    assert found({OUT: answer, META: WALL}) == [f"адрес машины — {said}"]
    assert found({OUT: WALL, META: answer}) == [f"адрес метаданных — {said}"]


def test_a538_unread_routes_are_a_hole() -> None:
    """Маршрутов не видно — адреса машины не проверены: это не «ок»."""
    assert found({META: WALL}, routes="") == ["адрес машины не узнан: маршруты не прочитаны"]


def test_a538_ipv6_address_is_a_hole() -> None:
    """К5: адрес IPv6 на интерфейсе worker, `fe80` тоже, — мимо правил IPv4."""
    answers: dict[str, int | None] = {OUT: WALL, META: WALL}
    assert found(answers, inet6=LOOPBACK6 + LOCAL6) == ["у worker есть адрес IPv6"]


def test_a538_dial_tells_open_refused_and_silent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Обычный `socket.connect` TCP на петле: слушающий порт — 0, закрытый — `ECONNREFUSED`,
    тишина — None; срок соединения — свой."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        assert wall.dial("127.0.0.1", port) == 0
    assert wall.dial("127.0.0.1", port) == errno.ECONNREFUSED
    seen: list[float | None] = []

    class Silent(socket.socket):
        def connect(self, _address: Any) -> None:
            seen.append(self.gettimeout())
            raise TimeoutError

    monkeypatch.setattr(wall.socket, "socket", Silent)
    assert wall.dial("127.0.0.1", port) is None
    assert seen == [wall.DIAL_SECONDS]


@pytest.fixture
def probe(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    """Worker в бою: файлы ядра — из каталога теста, тревоги — в список."""
    (tmp_path / "route").write_text(ROUTES, encoding="ascii")
    (tmp_path / "if_inet6").write_text(LOOPBACK6, encoding="ascii")
    monkeypatch.setattr(wall, "ROUTES", tmp_path / "route")
    monkeypatch.setattr(wall, "INET6", tmp_path / "if_inet6")
    monkeypatch.setattr(config, "app", SimpleNamespace(env="prod"))
    told: list[tuple[object, ...]] = []
    monkeypatch.setattr(alerts, "queue_alert", lambda *alert: told.append(alert) or True)
    state = SimpleNamespace(answer=WALL, asked=[], told=told, folder=tmp_path)

    def dial(host: str, _port: int) -> int | None:
        state.asked.append(host)
        answer: int | None = state.answer
        return answer

    monkeypatch.setattr(wall, "dial", dial)
    return state


def test_a538_start_with_the_wall_is_quiet(
    probe: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    """A538: стена стоит — строка журнала, тревоги нет; спрошены адрес машины и метаданные."""
    with caplog.at_level(logging.INFO):
        wall.check_at_start()
    assert sorted(probe.asked) == sorted([OUT, META])
    assert probe.told == []
    assert [record.message for record in caplog.records] == ["воркер: стена хоста стоит"]


def test_a538_start_without_the_wall_is_an_alarm(
    probe: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    """A538: стены нет — тревога «СБОЙ» с советом и строка ERROR; адресов в них нет."""
    probe.answer = errno.ECONNREFUSED
    wall.check_at_start()
    [(level, title, lines, todo)] = probe.told
    assert (level, title) == ("СБОЙ", "правил хоста для worker нет")
    said = "порт закрыт, но адрес доступен"
    assert lines == [f"адрес машины — {said}", f"адрес метаданных — {said}"]
    assert "deploy.py wall" in str(todo)
    assert [record.levelname for record in caplog.records] == ["ERROR"]
    assert not any(host in caplog.text for host in (OUT, META))


def test_a538_kernel_without_the_files_is_told_not_raised(probe: SimpleNamespace) -> None:
    """Файла маршрутов нет — тревога, а не падение worker; файла IPv6 нет — его и нет в ядре."""
    for name in ("route", "if_inet6"):
        (probe.folder / name).unlink()
    wall.check_at_start()
    [(_level, _title, lines, _todo)] = probe.told
    assert lines == ["адрес машины не узнан: маршруты не прочитаны"]


@pytest.mark.parametrize("env", ["dev", "test"])
def test_a538_outside_prod_the_wall_is_not_asked(
    probe: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    """Вне боя правил хоста нет и быть не должно: пробы и тревоги нет."""
    monkeypatch.setattr(config, "app", SimpleNamespace(env=env))
    wall.check_at_start()
    assert (probe.asked, probe.told) == ([], [])


def test_a538_entry_asks_the_wall_after_the_queue_and_still_works(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A538: проба — после проверки очереди (тревога ложится в неё) и до работы воркера; без стены
    воркер идёт дальше: аудит не встаёт, стену чинит человек."""
    module = importlib.import_module("ai_geo_audit.worker.__main__")
    seen: list[str] = []
    monkeypatch.setattr(module, "setup_logging", lambda: None)
    monkeypatch.setattr(module, "guard_process", lambda: None)
    monkeypatch.setattr(module, "check_startup", lambda process: None)
    monkeypatch.setattr(service, "check_queue", lambda url: seen.append("очередь"))
    monkeypatch.setattr(wall, "check_at_start", lambda: seen.append("стена"))
    monkeypatch.setattr(service, "run", lambda url, name_file: seen.append("воркер"))
    module.main()
    assert seen == ["очередь", "стена", "воркер"]


def test_a538_command_prints_the_verdict(
    probe: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    """Команда живого шага (A539): стена стоит — код 0 и строка, нет — код 1 и строка на дыру."""
    assert wall.main() == 0
    assert capsys.readouterr().out == "стена хоста стоит: адресов 2\n"
    probe.answer = 0
    assert wall.main() == 1
    open_ = "соединение открылось"
    assert capsys.readouterr().out.splitlines() == [
        f"стены хоста нет: адрес машины — {open_}",
        f"стены хоста нет: адрес метаданных — {open_}",
    ]
