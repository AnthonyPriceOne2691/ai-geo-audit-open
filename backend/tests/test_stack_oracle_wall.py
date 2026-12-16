"""Стена хоста в живом подъёме оракула (Ч4.1в, A538): `scripts/stack_oracle_wall.py` без root и без
Docker. Проба — та же команда образа, что на старте worker; из worker без правил она обязана
увидеть дыру: проба, зелёная всегда, ничего не доказывает. Место вызовов в шаге — по записи машины
шага (`test_stack_oracle_up.py`). Прогон по настоящему iptables — в CI."""

from __future__ import annotations

import importlib
import subprocess
from types import ModuleType

import pytest
import test_stack_oracle_up as up
import wall_fakes
from test_stack_oracle_up import Machine, compose_mod, live

from ai_geo_audit.worker import wall as worker_wall

#: Фикстуры шага — по именам этого модуля.
answers, machine, step = up.answers, up.machine, up.step
BARE = f"{up.NAME}-worker-1"
PROBE = ("python", "-m", "ai_geo_audit.worker.wall")


class Host:
    """`sudo` и `root` машины: ответ пробы — по имени контейнера, команды `wall` — по доводам."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.codes: dict[tuple[str, ...], int] = {}
        self.probes = {
            BARE: (1, "стены хоста нет: шлюз сети out\n"),
            "ai-geo-audit-worker-1": (0, "стена хоста стоит: 5 адресов\n"),
        }

    def sudo(self, *argv: str) -> subprocess.CompletedProcess[str]:
        self.calls.append(argv[1:])
        return subprocess.CompletedProcess(list(argv), self.codes.get(argv[1:], 0), "", "")

    def root(self, *argv: str, limit: float) -> subprocess.CompletedProcess[str]:
        assert argv[:2] == ("docker", "exec") and argv[3:] == PROBE and limit <= 60
        self.calls.append(("probe", argv[2]))
        return subprocess.CompletedProcess(list(argv), *self.probes[argv[2]], "")


@pytest.fixture
def wall() -> ModuleType:
    return importlib.import_module("stack_oracle_wall")


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch, wall: ModuleType) -> Host:
    fake = Host()
    monkeypatch.setattr(wall, "sudo", fake.sudo)
    monkeypatch.setattr(wall, "root", fake.root)
    return fake


def test_a538_rules_are_set_twice_before_the_first_up(wall: ModuleType, host: Host) -> None:
    """A538: правила ставит шаг `wall`, повтор — тот же: он безвреден и на настоящем iptables."""
    wall.wall_raised()
    assert host.calls == [("wall",), ("wall",)]


def test_a538_rules_not_set_are_red_by_name(wall: ModuleType, host: Host) -> None:
    host.codes[("wall",)] = 1
    with pytest.raises(compose_mod.StepError, match=r"^правила хоста: код 1$"):
        wall.wall_raised()
    assert host.calls == [("wall",)]


def test_a538_hole_is_seen_without_rules_then_the_wall_holds(wall: ModuleType, host: Host) -> None:
    """A538: сначала дыра у worker без правил, затем стена у worker выката и зелёная сверка."""
    assert wall.wall_holds(BARE) == wall_fakes.HELD
    assert host.calls == [("probe", BARE), ("probe", "ai-geo-audit-worker-1"), ("wall-check",)]


def test_a538_registry_rehearsal_has_no_worker_without_rules(wall: ModuleType, host: Host) -> None:
    """Репетиция по реестру — без стека прогона: проба без правил там не идёт, и слов о ней нет."""
    assert wall.wall_holds() == "стена хоста стоит"
    assert host.calls == [("probe", "ai-geo-audit-worker-1"), ("wall-check",)]


@pytest.mark.parametrize(
    "seen",
    [(0, "стена хоста стоит: 5 адресов\n"), (1, "Traceback\n"), (0, "стены хоста нет: x\n")],
    ids=["зелёная-без-правил", "упала", "дыра-с-кодом-0"],
)
def test_a538_probe_blind_without_rules_is_red(
    wall: ModuleType, host: Host, seen: tuple[int, str]
) -> None:
    """A538: проба, что без правил дыры не называет, — красное до суда о стене выката."""
    host.probes[BARE] = seen
    why = rf"^проба стены без правил: код {seen[0]}, дыры не видит$"
    with pytest.raises(compose_mod.StepError, match=why):
        wall.wall_holds(BARE)
    assert host.calls == [("probe", BARE)]


@pytest.mark.parametrize(
    "seen",
    [(1, "стены хоста нет: шлюз сети data\n"), (0, "\n"), (1, "стена хоста стоит: 5 адресов\n")],
    ids=["дыра", "молчит", "код-1"],
)
def test_a538_hole_in_the_wall_is_red_with_its_words(
    wall: ModuleType, host: Host, seen: tuple[int, str]
) -> None:
    host.probes["ai-geo-audit-worker-1"] = seen
    with pytest.raises(compose_mod.StepError) as caught:
        wall.wall_holds(BARE)
    assert str(caught.value) == f"стена хоста: код {seen[0]} — {seen[1].strip()}"


def test_a538_timer_check_red_is_named(wall: ModuleType, host: Host) -> None:
    host.codes[("wall-check",)] = 1
    with pytest.raises(compose_mod.StepError, match=r"^wall-check: код 1$"):
        wall.wall_holds()


def test_a538_wall_left_standing_is_named_at_teardown(wall: ModuleType, host: Host) -> None:
    """Снятие — `wall --off`; не снята — имя для строки уборки, а не молчание."""
    assert wall.wall_dropped() == []
    host.codes[("wall", "--off")] = 1
    assert wall.wall_dropped() == ["стена хоста"]
    assert host.calls == [("wall", "--off")] * 2


def test_a538_words_of_the_stand_are_the_words_of_the_probe(wall: ModuleType) -> None:
    """Слова, по которым стенд судит пробу, — те, что она печатает; модуль команды — он же."""
    assert (wall.STANDS, wall.HOLE) == (worker_wall.STANDS, worker_wall.HOLE)
    assert wall.PROBE == PROBE == ("python", "-m", worker_wall.__name__)


def test_a538_wall_goes_after_the_server_file_and_around_the_first_up(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """A538: правила — после файла сервера и до первого `up`; проба — до второго `up`, с worker
    стека прогона без правил. Зелёный шаг стену не снимает: стек остаётся стенду службы browser, её
    снимает уборка."""
    live(step, monkeypatch, machine)
    at = {call[1]: spot for spot, call in enumerate(machine.calls) if call[0] == "wall"}
    modes = [(spot, call[2]) for spot, call in enumerate(machine.calls) if call[0] == "sudo"]
    ups = [spot for spot, mode in modes if mode == "up"]
    spots = {mode: spot for spot, mode in modes}
    assert spots["put-secret"] < at["wall_raised"] < ups[0] < at["wall_holds"] < ups[1]
    assert "wall_dropped" not in at
    assert [call for call in machine.calls if call[:2] == ("wall", "wall_holds")] == [
        ("wall", "wall_holds", BARE)
    ]


def test_a538_teardown_drops_the_wall_before_the_roots(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """A538: снятие стены — после `down -v` и до снятия корней: юниты лежат в клоне. Уборка здесь —
    на красном шаге; та же функция убирает и стек стенда."""
    machine.answers["leaks"] = (2, "")
    with pytest.raises(compose_mod.StepError, match=r"^поиск значений: код 2$"):
        live(step, monkeypatch, machine)
    down = next(spot for spot, call in enumerate(machine.calls) if "down" in call)
    dropped = machine.calls.index(("wall", "wall_dropped"))
    clean = next(
        spot for spot, call in enumerate(machine.calls) if call[0] == "sudo" and call[2] == "clean"
    )
    assert down < dropped < clean
