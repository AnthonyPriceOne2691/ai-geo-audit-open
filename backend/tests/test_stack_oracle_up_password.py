"""Третий `up` живого шага 6в-3б — смена пароля роли сервиса (A194, вторая строка; A183): правка
пары, `verify` до `up`, `check`, Id после `up`, вход прежним адресом, канарейка — «нет связи»
(6в-4, A550), `verify` после него; красные строки после смены пары, и `verify --logs` и
`--journal` за ним, — под маской с прежней парой. Машина, фикстуры и прочие `up` — в
`test_stack_oracle_up.py`; тесты третьего `up` — своим файлом по плану 6в-3б (риски, «Длина тестов
шага»)."""

from __future__ import annotations

from collections.abc import Callable
from types import ModuleType

import deploy_records as rec
import pytest
import test_stack_oracle_up as up
from test_stack_oracle_up import (
    API,
    DB,
    MIGRATE,
    MOVED,
    NAME,
    NO_LINK,
    PRIOR,
    REDIS,
    STEP,
    VERIFIED,
    WEB,
    WORKERS,
    Machine,
    compose_mod,
    live,
    put,
    spoil_text,
    spoil_verify,
    state,
)

#: Фикстуры шага — ответы ядра, машина и шаг — те же, что у прочих `up`: pytest берёт их по именам
#: этого модуля.
answers, machine, step = up.answers, up.machine, up.step

PAIRS = "пары «пароль — адрес»: ок"
NOT_DIGEST = "не <путь>@sha256:<64 знака>"
#: Красное окружение `verify` до третьего `up` — строки ядра (A191, первая строка).
UNEQUAL = "не совпадает с файлом сервера — нужен `up`"
#: Отказы `check` третьего `up` сверх меток образов — тексты ядра; красное несёт их строки.
AT, NO_ENV_WHY = "2026-12-02T00:00:00Z", "файла окружения нет — сначала env-init"
NO_ENV = f"{AT} check: начало\n{AT} итог: отказ — {NO_ENV_WHY}\n"
NO_JOURNAL = "journald не принимает записи: сокета нет"
UNPAIRED = "пароль в API_DATABASE_URL не равен POSTGRES_APP_PASSWORD"
#: Число «общих» в снимке `check` — чужие контейнеры машины записей и стек прогона оракула: api,
#: db, redis и web (`real_check`).
CHECK_SHARED = len(rec.server_machine()) + 4
RESTARTED = (
    "перезапусков 1, коды прежние; пропало 0, новых 0 — красное: StartedAt 1, RestartCount 1"
)
DB_RED = f"; у db значение POSTGRES_APP_PASSWORD {UNEQUAL}"


def answer(key: str, code: int, old: str = "", new: str = "") -> Callable[[Machine], None]:
    """Ответ `sudo` по режиму `key` — с другим кодом и заменой строки."""

    def change(machine: Machine) -> None:
        machine.answers[key] = (code, machine.answers[key][1].replace(old, new))

    return change


def test_a183_a194_prior_pair_only_through_the_environment(
    step: ModuleType | None, monkeypatch: pytest.MonkeyPatch, machine: Machine
) -> None:
    """A183, A194 (вторая строка; план, риски): прежняя пара роли сервиса из ответа `pair` — вход
    прежним адресом из контейнера api: в аргументах `docker exec` — имя без значения, адрес —
    окружением; поиск значений — по обеим парам и имени чужого стека (A545), всё — окружением."""
    live(step, monkeypatch, machine)
    login = next(call for call in machine.calls if call[1:2] == ("exec",) and "python" in call)
    assert login[2:6] == ("--env", "PRIOR_API_DATABASE_URL", API, "python")
    assert [(env or {}).get("PRIOR_API_DATABASE_URL") for env in machine.exec_env] == [
        PRIOR["API_DATABASE_URL"]
    ]
    leaks = next(env for argv, env in machine.rooted if argv[1:2] == ("leaks",))
    assert leaks == {f"PRIOR_{name}": value for name, value in PRIOR.items()} | {
        "NEIGHBOR_NAME": NAME
    }


REDS = [
    (answer("pair", 2), "правка пары роли сервиса: код 2"),
    (
        lambda machine: machine.verifies.__setitem__(2, machine.verifies[1]),
        "третий up: verify до up — нет красной у api, db и worker; verify до up — код 0; итог: ок",
    ),
    (spoil_verify(2, DB_RED, ""), "третий up: verify до up — нет красной у api, db и worker"),
    (
        spoil_verify(2, DB_RED, f"; у migrate значение MIGRATE_DATABASE_URL {UNEQUAL}{DB_RED}"),
        "третий up: verify до up — нет красной у api, db и worker",
    ),
    (
        spoil_verify(2, "красная: окружение", "красная: окружение, порты"),
        "третий up: verify до up — код 1; итог: отказ — сверка красная: окружение, порты — нужен "
        "`up` или разбор",
    ),
    (
        lambda machine: machine.answers.__setitem__("check", (1, NO_ENV)),
        f"третий up: check — код 1; итог: отказ — {NO_ENV_WHY}; check — нет «{PAIRS}»",
    ),
    (
        answer("check", 1, "журнал: ок", f"журнал: отказ — {NO_JOURNAL}"),
        f"третий up: check — код 1; журнал: отказ — {NO_JOURNAL}",
    ),
    (
        answer("check", 1, f"; BROWSER_IMAGE: {NOT_DIGEST}", ""),
        f"третий up: check — код 1; образы: отказ — BACKEND_IMAGE: {NOT_DIGEST}"
        f"; WEB_IMAGE: {NOT_DIGEST}",
    ),
    (
        answer("check", 1, "перезапусков 0, коды прежние; пропало 0, новых 0", RESTARTED),
        f"третий up: check — код 1; снимок соседа: общих {CHECK_SHARED}, {RESTARTED}",
    ),
    (
        answer("check", 1, "в строках: образы", "в строках: образы, журнал"),
        "третий up: check — код 1; итог: отказ — отказ в строках: образы, журнал — поправить и "
        "снова deploy.py check",
    ),
    (
        answer("check", 1, PAIRS, f"пары «пароль — адрес»: отказ — {UNPAIRED}"),
        f"третий up: check — код 1; пары «пароль — адрес»: отказ — {UNPAIRED}; check — нет "
        f"«{PAIRS}»",
    ),
    (
        lambda machine: machine.ups.__setitem__(2, (1, machine.ups[2][1])),
        "третий up: код 1; итог: ок",
    ),
    (
        spoil_text(2, "разовый migrate: код 0", "разовый migrate: код 9"),
        "третий up: нет «разовый migrate: код 0»",
    ),
    (
        spoil_text(2, NO_LINK, NO_LINK.replace("нет связи", "ответ 503 без ok")),
        f"третий up: нет «{NO_LINK}»",
    ),
    (
        put("states", 3, state(moved=(API, *WORKERS))),
        "третий up: ai-geo-audit-db-1: Id прежний",
    ),
    (
        put("states", 3, state(moved=(DB, *WORKERS))),
        "третий up: ai-geo-audit-api-1: Id прежний",
    ),
    (
        put("states", 3, state(moved=(API, DB, *WORKERS[:-1]))),
        f"третий up: {WORKERS[-1]}: Id прежний",
    ),
    (
        put("states", 3, state(moved=(*MOVED, MIGRATE))),
        "третий up: ai-geo-audit-migrate-1: Id сменился",
    ),
    (
        put("states", 3, state(moved=(*MOVED, REDIS))),
        "третий up: ai-geo-audit-redis-1: Id сменился",
    ),
    (
        put("states", 3, state(moved=(*MOVED, WEB))),
        "третий up: ai-geo-audit-web-1: Id сменился",
    ),
    (
        put("states", 3, state(moved=MOVED, missing=(MIGRATE,))),
        "третий up: ai-geo-audit-migrate-1: нет контейнера",
    ),
    (
        put("states", 3, state(moved=MOVED, api="starting")),
        "третий up: api не здоров",
    ),
    (
        lambda machine: setattr(machine, "login", "вход есть\n"),
        "третий up: прежним адресом — вход есть",
    ),
    (
        lambda machine: setattr(machine, "login", f"{PRIOR['API_DATABASE_URL']}\n"),
        "третий up: прежним адресом — ответ не разобран",
    ),
    (
        lambda machine: setattr(machine, "login", "3D000\n"),
        "третий up: прежним адресом — 3D000",
    ),
    (
        lambda machine: setattr(machine, "login", "28000\n"),
        "третий up: прежним адресом — 28000",
    ),
    (
        spoil_verify(3, VERIFIED, "сверено строк: 9, красных: 1"),
        f"третий up: verify: нет «{VERIFIED}»",
    ),
]


@pytest.mark.parametrize(("spoil", "why"), REDS)
def test_a401_a188_a194_a190_red_on_each_judged_line_and_teardown_runs(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    spoil: Callable[[Machine], None],
    why: str,
) -> None:
    """План, «шаг красный, если»: каждое расхождение — красное словами, без значений; уборка —
    и на красном."""
    assert step is not None, STEP
    spoil(machine)
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == why
    assert machine.modes()[-1] == "clean"


#: Прежняя пара в красной строке после её смены: адрес несёт и пароль — маска длинного первым.
SECRET = f"{PRIOR['API_DATABASE_URL']} {PRIOR['POSTGRES_APP_PASSWORD']}"


def secret_result(field: str, at: int | str) -> Callable[[Machine], None]:
    """Строка итога вывода `up` или `verify` с номером или флагом `at` — отказ с прежней парой,
    код 1."""

    def change(machine: Machine) -> None:
        outs = getattr(machine, field)
        rows = outs[at][1].splitlines(keepends=True)
        last = max(i for i, row in enumerate(rows) if " итог: " in row)
        rows[last] = f"{rows[last].split(' ', 1)[0]} итог: отказ — {SECRET}\n"
        outs[at] = (1, "".join(rows))

    return change


def secret_check(machine: Machine) -> None:
    """Ответ `check` третьего `up` — отказ без строк отказа, итог с прежней парой, код 1."""
    machine.answers["check"] = (1, f"{AT} {PAIRS}\n{AT} итог: отказ — {SECRET}\n")


@pytest.mark.parametrize(
    ("spoil", "head"),
    [
        (secret_result("verifies", 2), "третий up: verify до up — код 1"),
        (secret_check, "третий up: check — код 1"),
        (secret_result("ups", 2), "третий up: код 1"),
        (secret_result("verifies", 3), "третий up: verify — код 1"),
        (secret_result("flagged", "--logs"), "verify --logs: verify — код 1"),
        (secret_result("flagged", "--journal"), "verify --journal: verify — код 1"),
        (secret_result("ups", 3), "четвёртый up: код 1, отказа migrate нет"),
        (secret_result("verifies", 4), "четвёртый up: verify — код 1, не красная ревизия"),
    ],
    ids=[
        "verify-до-up",
        "check",
        "третий",
        "verify-третьего",
        "verify-logs",
        "verify-journal",
        "четвёртый",
        "verify-четвёртого",
    ],
)
def test_a183_red_line_after_the_pair_change_masks_the_prior_pair(
    step: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    machine: Machine,
    spoil: Callable[[Machine], None],
    head: str,
) -> None:
    """A183 (приёмка третьей к 6в-3б, [М]1): после смены пары прежних пароля и адреса в файле
    сервера нет, а красная строка может их нести — она идёт в помощник `mask` с прежней парой
    окружением и печатается «<значение>»; так — у каждой красной строки после `pair`."""
    assert step is not None, STEP
    spoil(machine)
    with pytest.raises(compose_mod.StepError) as red:
        live(step, monkeypatch, machine)
    assert str(red.value) == f"{head}; итог: отказ — <значение> <значение>"
    prior = {f"PRIOR_{name}": value for name, value in PRIOR.items()}
    assert [env for argv, env in machine.rooted if argv[1:2] == ("mask",)] == [prior]
