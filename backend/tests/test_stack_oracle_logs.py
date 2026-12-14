"""Модуль живого шага 6в-4 — `scripts/stack_oracle_logs.py` (L279; A550; A549; A195, первая
строка; A196; A548): заглушка канарейки на петле — настоящая, против настоящей канарейки ядра и
`curl`; суд строк `verify` по записи канарейки, `--logs` и `--journal` и строки о хранилище
journald; пересоздание api — на подставных `run` и `root` (L217, L278). Вызов модуля шагом — в
`test_stack_oracle_up.py`."""

from __future__ import annotations

import importlib
import socket
import subprocess
import sys
import threading
from collections.abc import Callable
from types import ModuleType, SimpleNamespace
from typing import Any
from urllib.parse import urlencode

import dbtools
import deploy_records as rec
import pytest
import test_deploy_canary as canary
import test_deploy_logs as journal
from deploy_fakes import tool
from test_deploy_logs import BY_CODE

sys.path.insert(0, str(dbtools.ROOT / "scripts"))
compose_mod = importlib.import_module("stack_oracle_compose")
#: Модуль грузится в фикстуре: до кода тесты краснеют на утверждении, а не на импорте при сборе
#: (L199).
LOGS = dbtools.ROOT / "scripts" / "stack_oracle_logs.py"
#: Токен и чат — того вида, что у файла владельца живого шага, выдуманы.
TOKEN, CHAT = "123456789:a550-stub-token", "-1001234567891"
VALUES = {"ALERT_TELEGRAM_BOT_TOKEN": TOKEN, "ALERT_TELEGRAM_CHAT_ID": CHAT}
#: Запрос канарейки ядра: путь с токеном и три поля тела (`curl_settings` ядра).
PATH = f"/bot{TOKEN}/sendMessage"
FORM = {"chat_id": CHAT, "text": canary.TEXT, "disable_notification": "true"}
SHORT = rec.SHA[:12]
#: Голова `docker compose` шага и образы прогона — у пересоздания api.
HEAD = ("docker", "compose", "--project-name", "ai-geo-audit", "--file", "/srv/a/c.yml")
IMAGES = {"BACKEND_IMAGE": "ghcr.io/example/backend:x", "WEB_IMAGE": "ghcr.io/example/web:x"}
API, OLD_ID, NEW_ID = "ai-geo-audit-api-1", "a" * 64, "b" * 64
NO_CLEAN = "нет «журналы: строк просмотрено N, совпадений 0» с N > 0"
#: Хвост stderr `docker … ls` с кодом не 0 — у подставной обёртки docker оракула.
DAEMON = "Error response from daemon: x"


@pytest.fixture
def logs() -> ModuleType | None:
    """Модуль 6в-4; файла нет — `None`: тест краснеет на утверждении (L199)."""
    return importlib.import_module("stack_oracle_logs") if LOGS.is_file() else None


# --- A550: заглушка канарейки ---


def test_a550_stub_answers_the_core_canary_by_request_number(
    logs: ModuleType | None, capfd: pytest.CaptureFixture[str]
) -> None:
    """A550: канарейка ядра — `curl` с настройками через stdin — на заглушку шага по адресу из её
    окружения: запрос 1 — «доставлено», 2 — 401 — «токен не принят», 3 — 503; все три — того
    вида, что ждёт заглушка; снятая — «нет связи» (L257, L261); токена нет в stdout и stderr."""
    assert logs is not None, LOGS
    stub = logs.Stub(TOKEN, CHAT, rec.SHA)
    ctx = SimpleNamespace(runner=tool.Runner())
    try:
        address = stub.start()[tool.STUB_ENV]
        whys = [tool.send_canary(ctx, rec.SHA, VALUES, address) for _ in range(3)]
    finally:
        left = stub.close()
    after = tool.send_canary(ctx, rec.SHA, VALUES, address)
    assert (whys, stub.asked, left) == ([None, "токен не принят", "ответ 503 без ok"], [[]] * 3, [])
    assert after == "нет связи"
    assert TOKEN.partition(":")[2] not in "".join(capfd.readouterr())


def test_stub_answers_by_request_number(logs: ModuleType | None) -> None:
    """Запрос 1 того вида — 200 и `"ok": true`; запрос 2 — 401 с токеном в описании (ядро его не
    печатает — тесты канарейки ядра); дальше — 503; `asked` — по запросу."""
    assert logs is not None, LOGS
    stub = logs.Stub(TOKEN, CHAT, rec.SHA)
    (first, ok), (second, unauthorized), (third, _) = (
        stub.answer(PATH, urlencode(FORM).encode()) for _ in range(3)
    )
    assert (first, ok["ok"], second, third, stub.asked) == (200, True, 401, 503, [[]] * 3)
    assert TOKEN in str(unauthorized["description"])


@pytest.mark.parametrize(
    ("path", "form", "wrong"),
    [
        (PATH.replace(TOKEN, "1:other"), FORM, ["путь"]),
        (PATH, FORM | {"chat_id": "-1"}, ["chat_id"]),
        (PATH, FORM | {"text": canary.TEXT.replace(SHORT, "0" * 12)}, ["text"]),
        (PATH, FORM | {"disable_notification": "false"}, ["disable_notification"]),
        (PATH, FORM | {"parse_mode": "HTML"}, ["поля сверх"]),
        (PATH, {}, ["chat_id", "text", "disable_notification"]),
    ],
    ids=["путь", "чат", "текст", "звук", "поле-сверх", "пусто"],
)
def test_stub_first_request_not_of_the_core_form_is_400_with_part_names(
    logs: ModuleType | None, path: str, form: dict[str, str], wrong: list[str]
) -> None:
    """Запрос 1 не того вида — 400 без `"ok": true`: ядро скажет «не доставлено», а `asked` — имена
    частей, без значений: настройки `curl` ядра проверены живьём."""
    assert logs is not None, LOGS
    stub = logs.Stub(TOKEN, CHAT, rec.SHA)
    code, body = stub.answer(path, urlencode(form).encode())
    assert (code, body["ok"], stub.asked) == (400, False, [wrong])


def refused(*_args: object, **_kwargs: object) -> Any:
    raise ConnectionRefusedError


def timed_out(*_args: object, **_kwargs: object) -> Any:
    raise TimeoutError


def accepted(*_args: object, **_kwargs: object) -> Any:
    return SimpleNamespace(close=lambda: None)


@pytest.mark.parametrize(
    ("alive", "connect", "left"),
    [
        (False, refused, []),
        (True, refused, ["поток жив"]),
        (False, accepted, ["порт принимает"]),
        (True, accepted, ["поток жив", "порт принимает"]),
        (False, timed_out, ["порт не проверен — TimeoutError"]),
    ],
    ids=["снята", "поток", "порт", "поток-и-порт", "не-проверен"],
)
def test_close_names_what_is_left(
    logs: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    alive: bool,
    connect: Callable[..., Any],
    left: list[str],
) -> None:
    """L257, L261: снятие — цикл остановлен (только у живого потока: иначе `shutdown` ждёт вечно),
    сокет закрыт, поток дождан 5 с; поток жив, порт принимает или не проверен — словами."""
    assert logs is not None, LOGS
    stub, done = logs.Stub(TOKEN, CHAT, rec.SHA), list[str]()
    stub.server = SimpleNamespace(
        server_address=("127.0.0.1", 9),
        shutdown=lambda: done.append("shutdown"),
        server_close=lambda: done.append("server_close"),
    )
    stub.thread = SimpleNamespace(
        is_alive=lambda: alive, join=lambda timeout: done.append(f"join {timeout}")
    )
    monkeypatch.setattr(logs, "socket", SimpleNamespace(create_connection=connect))
    assert (stub.close(), done) == (left, ["shutdown"] * alive + ["server_close", "join 5"])


def test_close_of_a_stub_never_started_and_twice(logs: ModuleType | None) -> None:
    """Снятие не поднятой — пусто: красное до подъёма; повторное — пусто: шаг снимает заглушку и
    после второго `up`, и на выходе (L257)."""
    assert logs is not None, LOGS
    stub = logs.Stub(TOKEN, CHAT, rec.SHA)
    assert stub.close() == []
    stub.start()
    assert (stub.close(), stub.close()) == ([], [])


def test_a550_stub_listens_on_the_loopback_only(logs: ModuleType | None) -> None:
    """A550: заглушка — на петле: сокет слушает 127.0.0.1, а не все адреса машины — в ответе 401
    описание с токеном (разбор третьей, S3-1)."""
    assert logs is not None, LOGS
    stub = logs.Stub(TOKEN, CHAT, rec.SHA)
    try:
        address = stub.start()[tool.STUB_ENV]
        host = stub.server.server_address[0]
    finally:
        stub.close()
    assert (host, address.rpartition(":")[0]) == ("127.0.0.1", "http://127.0.0.1")


def test_close_is_not_held_by_a_silent_client(
    logs: ModuleType | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """L257, L261: клиент без запроса не держит снятие — у обработчика предел чтения: `close`
    кончается и при открытом соединении, заглушка снята (разбор третьей, S3-2). Снятие — после
    входа в обработчик: до приёма соединения `shutdown` кончается и без предела."""
    assert logs is not None, LOGS
    entered = threading.Event()

    class Noted(logs.HTTPServer):
        def finish_request(self, request: Any, address: Any) -> None:
            entered.set()
            super().finish_request(request, address)

    monkeypatch.setattr(logs, "HTTPServer", Noted)
    stub, done = logs.Stub(TOKEN, CHAT, rec.SHA), list[list[str]]()
    port = int(stub.start()[tool.STUB_ENV].rpartition(":")[2])
    closer = threading.Thread(target=lambda: done.append(stub.close()), daemon=True)
    with socket.create_connection(("127.0.0.1", port), timeout=1):
        assert entered.wait(timeout=5)
        closer.start()
        closer.join(timeout=15)
        held = closer.is_alive()
    closer.join(timeout=15)
    assert (held, done) == (False, [[]])


@pytest.mark.parametrize(
    ("asked", "left", "wrong"),
    [
        ([[], []], [], []),
        ([["text"], []], [], ["запрос 1 — не тот: text"]),
        ([[], ["путь", "поля сверх"]], [], ["запрос 2 — не тот: путь, поля сверх"]),
        ([[]], [], ["запросов 1, а не 2"]),
        ([[], [], []], [], ["запросов 3, а не 2"]),
        ([], ["порт принимает"], ["запросов 0, а не 2", "порт принимает"]),
    ],
)
def test_removed_after_two_requests_of_the_form(
    logs: ModuleType | None, asked: list[list[str]], left: list[str], wrong: list[str]
) -> None:
    """После второго `up`: два запроса того вида, затем снятие; не то — словами, по порядку."""
    assert logs is not None, LOGS
    assert logs.removed(SimpleNamespace(asked=asked, close=lambda: list(left))) == wrong


# --- A549: строка `verify` по записи канарейки ---


@pytest.mark.parametrize(
    ("rows", "prior"),
    [([canary.CURRENT], False), ([journal.PERSISTENT, canary.PRIOR, "итог: отказ"], True)],
    ids=["доставлено", "прежнего"],
)
def test_a549_record_line_of_the_verify(
    logs: ModuleType | None, rows: list[str], prior: bool
) -> None:
    """A549: после первого `up` — «доставлено — выкат <SHA>, <время>», после четвёртого —
    «запись прежнего выката <SHA>, <время>»."""
    assert logs is not None, LOGS
    assert logs.record(rows, rec.SHA, prior=prior) == []


@pytest.mark.parametrize(
    ("rows", "prior"),
    [
        ([canary.PRIOR], False),
        ([canary.CURRENT], True),
        ([canary.CURRENT.replace(SHORT, "0" * 12)], False),
        ([f"{canary.CURRENT}; x"], False),
        ([canary.CURRENT.replace("T09:", "T9:")], False),
        ([f"{canary.NOT_DELIVERED}токен не принят; выкат {SHORT}, {canary.SENT}"], False),
        ([canary.NO_RECORD], True),
    ],
    ids=["прежняя", "текущая", "другой-SHA", "хвост", "время", "не-доставлено", "нет"],
)
def test_record_line_not_of_its_form_is_named(
    logs: ModuleType | None, rows: list[str], prior: bool
) -> None:
    """Строки того вида нет — словами, без значений: SHA другой, хвост, время не того вида, иной
    исход или записи нет."""
    assert logs is not None, LOGS
    said = "запись прежнего выката" if prior else "доставлено — выкат"
    assert logs.record(rows, rec.SHA, prior=prior) == [f"нет «канарейка: {said} {SHORT}, …»"]


# --- A195, A196: строки `verify --logs` и `--journal` ---


@pytest.mark.parametrize("n", [1, 9, 10])
def test_a195_clean_line_is_the_row_of_the_step(logs: ModuleType | None, n: int) -> None:
    """A195 (L345): «строк просмотрено N, совпадений 0» с N > 0 — чисто; строка — в строку шага."""
    assert logs is not None, LOGS
    row = journal.CLEAN.format(n=n)
    assert logs.clean_line([journal.PERSISTENT, row, "итог: ок"]) == row


@pytest.mark.parametrize(
    ("rows", "why"),
    [
        ([journal.CLEAN.format(n=0)], NO_CLEAN),
        (["журналы: строк просмотрено 09, совпадений 0"], NO_CLEAN),
        (["журналы: строк просмотрено 9, совпадений 1"], NO_CLEAN),
        ([f"{journal.CLEAN.format(n=9)}0"], NO_CLEAN),
        ([journal.CLEAN.format(n=9), journal.DROPPED.format(n=4)], "есть «журнал неполный»"),
        (
            [journal.CLEAN.format(n=9), journal.NOT_READ.format(k=1) + BY_CODE.format(c=1)],
            "есть «строк журнала не прочитано»",
        ),
        (
            [journal.DROPPED.format(n=4), journal.NOT_READ.format(k=2)],
            f"{NO_CLEAN}; есть «журнал неполный»; есть «строк журнала не прочитано»",
        ),
    ],
    ids=["ноль", "ноль-впереди", "совпадение", "хвост", "неполный", "не-прочитано", "всё"],
)
def test_a195_logs_not_clean_is_red(logs: ModuleType | None, rows: list[str], why: str) -> None:
    """A195 (L345; спека, Acceptance): N = 0, совпадения, «журнал неполный» или «строк журнала не
    прочитано» — красное словами; ядро такие красит само, шаг судит ещё раз."""
    assert logs is not None, LOGS
    with pytest.raises(compose_mod.StepError) as red:
        logs.clean_line(rows)
    assert str(red.value) == f"verify --logs: {why}"


@pytest.mark.parametrize("n", [2, 3, 10])
def test_a196_two_ids_and_more_is_the_row_of_the_step(logs: ModuleType | None, n: int) -> None:
    """A196: «журнал api: Id прежний и новый — N» с N от двух; строка — в строку шага."""
    assert logs is not None, LOGS
    row = journal.TWO_IDS.format(n=n)
    assert logs.ids_line([journal.PERSISTENT, row, "итог: ок"]) == row


@pytest.mark.parametrize(
    "row",
    [
        journal.TWO_IDS.format(n=1),
        journal.TWO_IDS.format(n=0),
        journal.TWO_IDS.format(n="02"),
        journal.TWO_IDS.format(n="2; x"),
        journal.ONE_ID,
        journal.NO_API,
    ],
)
def test_a196_fewer_than_two_ids_is_red(logs: ModuleType | None, row: str) -> None:
    """A196: Id api меньше двух — красное: пересоздание в журнале не видно."""
    assert logs is not None, LOGS
    why = r"^verify --journal: нет «журнал api: Id прежний и новый — N» с N от 2$"
    with pytest.raises(compose_mod.StepError, match=why):
        logs.ids_line([row])


# --- A548: строка о хранилище journald ---

COUNT, COUNT_RED = "сверено строк: 9, красных: 0", "сверено строк: 9, красных: 1"
NOT_STORED = "без строки того вида — {}"


def told(*rows: str) -> str:
    """Вывод команды ядра шагу — строки со временем."""
    return "".join(f"10:00:00Z {row}\n" for row in rows)


@pytest.mark.parametrize(
    ("kinds", "line"),
    [
        ((journal.PERSISTENT,) * 2, journal.PERSISTENT),
        ((journal.VOLATILE,) * 2, journal.VOLATILE),
        ((journal.PERSISTENT, journal.VOLATILE), f"{journal.PERSISTENT}; {journal.VOLATILE}"),
    ],
    ids=["постоянное", "не-постоянное", "оба"],
)
def test_a548_storage_row_after_each_count_is_the_row_of_the_step(
    logs: ModuleType | None, kinds: tuple[str, str], line: str
) -> None:
    """A548: после каждой «сверено строк: N, красных: K» — строка о хранилище journald одного из
    двух видов, сверок — сколько ждёт шаг; вывод без сверки (отказ `up` до неё) не судится;
    строки — в строку шага, каждая раз."""
    assert logs is not None, LOGS
    said = [told(COUNT, kinds[0], "итог: ок"), told("итог: отказ"), told(COUNT_RED, kinds[1])]
    assert logs.stored(said, 2) == line


@pytest.mark.parametrize(
    ("said", "why"),
    [
        (
            [told(COUNT, "хранилище journald: да"), told(COUNT_RED, journal.PERSISTENT)],
            NOT_STORED.format(1),
        ),
        ([told(COUNT, "итог: ок"), told(COUNT, journal.PERSISTENT)], NOT_STORED.format(1)),
        (
            [told(COUNT, journal.PERSISTENT, "x"), told(journal.VOLATILE, COUNT)],
            NOT_STORED.format(1),
        ),
        (
            [told(COUNT, f"{journal.PERSISTENT}; x"), told(COUNT, "x", journal.VOLATILE)],
            NOT_STORED.format(2),
        ),
        ([told(COUNT, journal.PERSISTENT)], "сверок 1, а не 2"),
        ([told("итог: ок", journal.PERSISTENT)], "сверок 0, а не 2"),
        ([told(COUNT, journal.VOLATILE)] * 3, "сверок 3, а не 2"),
        ([told(COUNT, "x")], f"сверок 1, а не 2; {NOT_STORED.format(1)}"),
    ],
    ids=["вид", "нет", "до-сверки", "хвост-и-не-следом", "меньше", "ни-одной", "больше", "всё"],
)
def test_a548_storage_row_missing_or_not_of_its_form_is_red(
    logs: ModuleType | None, said: list[str], why: str
) -> None:
    """A548: строки о хранилище нет сразу после «сверено строк», она не того вида или сверок не
    столько, сколько у шага, — красное числами: шаг судит строку, а не только печатает."""
    assert logs is not None, LOGS
    with pytest.raises(compose_mod.StepError) as red:
        logs.stored(said, 2)
    assert str(red.value) == f"хранилище journald: {why}"


# --- A196: пересоздание api ---


class Docker:
    """Подставной `run.docker` (L217): `ls -q` томов и сетей — по очереди своего вида, код `ls` —
    из `codes` (не 0 — как обёртка docker оракула: с `check` — красное хвостом stderr, без —
    пустой stdout); `inspect` — Id api; вызовы — в `calls`, вызов `root` — меткой."""

    def __init__(self, ident: str = NEW_ID) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.lists = {"volume": [["v1"], ["v1"]], "network": [["n1"], ["n1"]]}
        self.codes = {"volume": [0, 0], "network": [0, 0]}
        self.ident = ident

    def __call__(self, *args: str, limit: str, check: bool = True) -> str:
        self.calls.append(args)
        if args[1:] == ("ls", "-q"):
            names, code = self.lists[args[0]].pop(0), self.codes[args[0]].pop(0)
            if code and check:
                raise compose_mod.StepError(f"docker {args[0]} — код {code}: {DAEMON}")
            return "" if code else "".join(f"{name}\n" for name in names)
        return f"{self.ident}\n"


def recreated(
    logs: ModuleType, monkeypatch: pytest.MonkeyPatch, docker: Docker, code: int = 0
) -> tuple[str, list[tuple[tuple[str, ...], dict[str, str] | None]]]:
    """`recreate` на подставных `run` и `root`: новый Id и команды от root с окружением."""
    rooted: list[tuple[tuple[str, ...], dict[str, str] | None]] = []

    def root(*argv: str, env: dict[str, str] | None = None, **_kw: Any) -> Any:
        rooted.append((argv, env))
        docker.calls.append(("root",))
        return subprocess.CompletedProcess(list(argv), code, "", "")

    monkeypatch.setattr(logs, "root", root)
    return logs.recreate(SimpleNamespace(docker=docker), HEAD, IMAGES, (API, OLD_ID)), rooted


def test_a196_recreate_api_by_compose_and_return_its_new_id(
    logs: ModuleType | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A196 (L220, L273): `up -d --no-build --wait --force-recreate api` от root головой шага —
    без `run`; образы — окружением; тома и сети — до и после; Id api — новый, он и возвращается."""
    assert logs is not None, LOGS
    docker = Docker()
    ident, rooted = recreated(logs, monkeypatch, docker)
    argv = (*HEAD, "up", "-d", "--no-build", "--wait", "--force-recreate", "api")
    assert (ident, rooted) == (NEW_ID, [(argv, IMAGES)])
    lists = [("volume", "ls", "-q"), ("network", "ls", "-q")]
    assert docker.calls == [*lists, ("root",), *lists, ("inspect", "--format", "{{.Id}}", API)]


def test_recreate_code_first_without_further_calls(
    logs: ModuleType | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """L275: код пересоздания не 0 — красное кодом первым, без списков после и без `inspect`."""
    assert logs is not None, LOGS
    docker = Docker()
    with pytest.raises(compose_mod.StepError, match=r"^пересоздание api: код 3$"):
        recreated(logs, monkeypatch, docker, code=3)
    assert docker.calls[-1] == ("root",)


@pytest.mark.parametrize(
    ("after", "ident", "why"),
    [
        ({"volume": ["v1", "v2"]}, NEW_ID, "новых томов 1"),
        ({"network": ["n1", "n2", "n3"]}, NEW_ID, "новых сетей 2"),
        ({}, OLD_ID, "Id api прежний"),
        (
            {"volume": ["v2"], "network": ["n2"]},
            OLD_ID,
            "новых томов 1; новых сетей 1; Id api прежний",
        ),
    ],
    ids=["том", "сети", "Id", "всё"],
)
def test_recreate_new_volumes_networks_or_same_id_is_red(
    logs: ModuleType | None,
    monkeypatch: pytest.MonkeyPatch,
    after: dict[str, list[str]],
    ident: str,
    why: str,
) -> None:
    """L220, L274: после пересоздания новых томов и сетей нет, Id api новый; иначе — красное
    словами: числа и имена частей, без значений."""
    assert logs is not None, LOGS
    docker = Docker(ident)
    for kind, names in after.items():
        docker.lists[kind][1] = names
    with pytest.raises(compose_mod.StepError) as red:
        recreated(logs, monkeypatch, docker)
    assert str(red.value) == f"пересоздание api: {why}"


@pytest.mark.parametrize(
    ("kind", "at"),
    [("volume", 1), ("network", 1), ("volume", 0)],
    ids=["тома-после", "сети-после", "тома-до"],
)
def test_recreate_failed_list_is_red_not_an_empty_set(
    logs: ModuleType | None, monkeypatch: pytest.MonkeyPatch, kind: str, at: int
) -> None:
    """L220, L274: `docker volume ls` или `network ls` с кодом не 0 — до пересоздания или после —
    красное кодом и хвостом обёртки, а не пустое множество: пустое после — «новых 0», зелёное при
    сбое (разбор третьей, п. 3)."""
    assert logs is not None, LOGS
    docker = Docker()
    docker.codes[kind][at] = 1
    with pytest.raises(compose_mod.StepError) as red:
        recreated(logs, monkeypatch, docker)
    assert str(red.value) == f"пересоздание api: docker {kind} — код 1: {DAEMON}"
