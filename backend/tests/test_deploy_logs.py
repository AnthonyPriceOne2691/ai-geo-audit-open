"""Журналы `verify` (Ч1.6в-4б, срез 2 подписанной 6в-4). A195, первая строка, — `verify --logs`
за окно от начала выката: значения секретов файла сервера от 6 знаков и мастер-ключ не найдены
ни в журналах наших сервисов, ни в журналах хода окна — «строк просмотрено N, совпадений 0»;
N = 0 — отказ «журнала нет»; `ts` строк JSON api и migrate — на `+0000` (и worker — сверх спеки,
решение ведущей 2026-12-09). A196 — `verify --journal`: два Id api. A546 — подавление journald у
службы строк контейнеров — «журнал неполный»; A547 — `--journal`: один Id и пояснение о
подавлении; A548 — строка о хранилище journald в каждом `verify` и в сверке `up`. Машина —
подставной исполнитель (`deploy_fakes`), `journalctl` — фильтром записей вида проб П1–П2
(`deploy_records`), с того состояния, в котором его зовут (L314, L344)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

import deploy_records as rec
import pytest
from deploy_fakes import tool
from test_deploy_raise import stack_ctx
from test_deploy_up import END, GOOD, rows, up
from test_deploy_verify import GREEN, NO_RECORD, fresh, verify, without

#: «up: начало» последнего `up` — начало окна; `--since` — тот же миг строкой с UTC (П2).
START, SINCE = "2026-12-08T20:00:00Z", "2026-12-08 20:00:00 UTC"
UP_LOG = "20261208T200000000000Z-up.log"
#: Журнал хода в окне — прежний `verify` после выката.
IN_WINDOW = "20261208T200200000000Z-verify.log"
#: Мастер-ключ — выдуман, вид `env-init`: 64 знака hex и перевод строки.
KEY, KEY_NAME = "f6" * 32, "мастер-ключ"
#: Метки journald — по сервисам конфига, вид `TAG` правила `journald` боевых правил.
SERVICES = ("db", "redis", "migrate", "api", "worker", "web", "browser")
#: Слова спеки 6в-4 (`spec.md:98–118`) — слово в слово.
CLEAN = "журналы: строк просмотрено {n}, совпадений 0"
FOUND_LINE = "совпадение: {name} в {source} — строк {k}"
NO_JOURNAL = "журнала нет"
NOT_READ = "строк журнала не прочитано: {k}"
NOT_JSON = "строк не JSON: {k}"
DROPPED = "журнал неполный: journald подавил {n} строк за окно"
TWO_IDS = "журнал api: Id прежний и новый — {n}"
ONE_ID = "журнал api: один Id — пересоздание не видно"
NO_API = "журнала api нет"
PERSISTENT = "хранилище journald: постоянное"
VOLATILE = "хранилище journald: не постоянное — журнал живёт до перезагрузки"
#: Сервисы с `LOG_FORMAT=json` итогового конфига: api и migrate — спека, worker — сверх (ведущая
#: 2026-12-09, пункт 2).
JSON_SERVICES = ("api", "migrate", "worker")
#: Своих слов — в подписанном нет: строки decisions до кода.
TS_RED = "`ts` не на +0000 — строк {k}"
NO_WINDOW = "окна нет: журнала хода `up` нет"
BAD_WINDOW = "окна нет: первая строка {name} — не «up: начало»"
KEY_NOT_READ = "мастер-ключ не прочитан — поиск неполный"
#: Причина сбоя вызова `journalctl` в строке «не прочитано» — «красная строка с кодом, без текста
#: ответа» (`spec.md:249`, прочтение ведущей 2026-12-09): код или предел времени вызова.
BY_CODE = " (journalctl: код {c})"
NO_ANSWER = " (journalctl: нет ответа за 30 с)"


def good(ts: str = "2026-12-08T20:00:01+0000", event: str = "старт") -> str:
    """Строка JSON приложения (`LOG_FORMAT=json`): `ts` на `+0000`."""
    return json.dumps({"ts": ts, "event": event}, ensure_ascii=False)


def said(
    service: str, message: object, at: str = "2026-12-08T20:00:20Z", **over: object
) -> dict[str, object]:
    """Запись journald нашего сервиса в окне."""
    return rec.journal_entry(service, message, at, **over)


def run_log(ctx: Any, name: str, *lines: tuple[str, str]) -> None:
    """Журнал хода в `.deploy/`: имя — время до мкс и команда (L183); строки — (время, текст)."""
    ctx.paths.deploy_dir.mkdir(mode=0o700, exist_ok=True)
    text = "".join(f"{at} {line}\n" for at, line in lines)
    (ctx.paths.deploy_dir / name).write_text(text, encoding="utf-8")


def put_key(ctx: Any, text: str = KEY + "\n") -> None:
    """Мастер-ключ, как его кладёт `env-init`: права 400."""
    ctx.paths.master_key.parent.mkdir(parents=True, exist_ok=True)
    ctx.paths.master_key.write_text(text, encoding="utf-8")
    ctx.paths.master_key.chmod(0o400)


def after_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **over: str) -> Any:
    """Машина после удачного выката: журнал `up` окна (начало, сверка, конец), мастер-ключ, у
    каждого сервиса строка JSON в окне; хранилище — постоянное."""
    made = fresh(tmp_path, monkeypatch, **over)
    run_log(
        made,
        UP_LOG,
        (START, "up: начало"),
        ("2026-12-08T20:00:30Z", "сверено строк: 9, красных: 0"),
        ("2026-12-08T20:01:00Z", "итог: ок"),
    )
    put_key(made)
    made.runner.journal = [said(s, good(), "2026-12-08T20:00:10Z") for s in SERVICES]
    made.storage = lambda: True
    return made


@pytest.fixture
def logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    return after_up(tmp_path, monkeypatch)


def asked(ctx: Any) -> list[tuple[str, ...]]:
    """Вызовы `journalctl` по порядку."""
    return [argv for argv, _env in ctx.runner.calls if argv[:1] == ("journalctl",)]


def value(ctx: Any, name: str) -> str:
    return KEY if name == KEY_NAME else tool.read_env(ctx.files, ctx.paths.env_file).values[name]


def fail_journalctl(monkeypatch: pytest.MonkeyPatch, ctx: Any, how: dict[str, int | None]) -> None:
    """Сбой вызова `journalctl`, чей последний довод начинается с ключа `how` (`""` — любой): число
    — код не 0 при тех же строках ответа, `None` — нет ответа за предел, как `Runner.run`."""
    real = ctx.runner.run

    def failing(argv: Any, **kwargs: Any) -> Any:
        done = real(argv, **kwargs)
        keys = [key for key in how if argv[:1] == ("journalctl",) and argv[-1].startswith(key)]
        if not keys:
            return done
        if how[keys[0]] is None:
            raise tool.TimedOutError("journalctl: не уложилась в 30 с — повторить позже")
        return done._replace(code=how[keys[0]])

    monkeypatch.setattr(ctx.runner, "run", failing)


# --- A195: окно, порядок строк, вызовы ---


def test_a195_clean_counts_journald_and_run_logs_of_the_window(logs: Any) -> None:
    """A195: чисто — строк journald 7 и строк журнала `up` окна 3, N = 10; свой журнал `verify`
    в счёт не идёт — он пишется сейчас."""
    code, log = verify(logs, "--logs")
    assert (code, CLEAN.format(n=10) in rows(log)) == (0, True), log


def test_order_of_lines_with_logs_and_journal(logs: Any) -> None:
    """A195, A196, A548 — план, «Порядок строк»: девять сверок, «сверено строк», хранилище,
    канарейка по записи, затем строки `--logs` и `--journal`."""
    logs.runner.journal.append(said("api", good(), generation=1))
    code, log = verify(logs, "--logs", "--journal")
    want = [*GREEN, PERSISTENT, NO_RECORD, CLEAN.format(n=11), TWO_IDS.format(n=2), "итог: ок"]
    assert (code, rows(log)[1:]) == (0, want), log


def test_a195_window_is_up_start_of_the_last_up_by_name(logs: Any) -> None:
    """A195 (L183, L312): окно — от «up: начало» последнего по имени журнала `up`: запись
    journald и журнал хода до него — не в счёте, хоть и с секретом; запись между началом выката
    и сверкой — в счёте."""
    secret = value(logs, "JWT_SECRET")
    run_log(
        logs,
        "20261208T195900000000Z-up.log",
        ("2026-12-08T19:59:00Z", "up: начало"),
        ("2026-12-08T19:59:30Z", f"x {secret}"),
    )
    logs.runner.journal += [
        said("api", f"x {secret}", "2026-12-08T19:59:59Z"),
        said("api", good(), "2026-12-08T20:00:05Z"),
    ]
    code, log = verify(logs, "--logs")
    sinces = {argv[argv.index("--since") + 1] for argv in asked(logs)}
    assert (code, sinces, CLEAN.format(n=11) in rows(log)) == (0, {SINCE}, True), log


def test_a195_two_up_logs_in_one_second_ordered_by_name(logs: Any) -> None:
    """A195 (L183, L312): два `up` в одну секунду — последний по имени с `%f`; журнал прежнего
    в окно не идёт, хоть время его строк то же: N = 7 строк journald и 2 строки нового `up`."""
    run_log(
        logs,
        "20261208T200000500000Z-up.log",
        (START, "up: начало"),
        (START, "итог: отказ — проба"),
    )
    code, log = verify(logs, "--logs")
    assert (code, CLEAN.format(n=9) in rows(log)) == (0, True), log


def test_a195_journalctl_argv_per_service_and_one_for_drops(logs: Any) -> None:
    """A195, A546: argv — `-o json --all`, окно строкой с UTC; по вызову на сервис конфига
    (L372) и один — записи о подавлении по `MESSAGE_ID` (П1)."""
    verify(logs, "--logs")
    calls = asked(logs)
    assert {argv[1:6] for argv in calls} == {("-o", "json", "--all", "--since", SINCE)}
    want = [("-t", f"ai-geo-audit-{s}") for s in SERVICES] + [(f"MESSAGE_ID={rec.DROPPED_ID}",)]
    assert sorted(argv[6:] for argv in calls) == sorted(want)


def test_journalctl_every_call_has_the_limit_of_the_command(logs: Any) -> None:
    """`spec.md:250` («Потолок») и решение 2026-12-09T23:16Z: каждый вызов `journalctl` — по
    сервисам, записи о подавлении и по имени контейнера api — с пределом 30 с. Число в строке «нет
    ответа за 30 с» — из той же постоянной, поэтому предел самого вызова судится здесь."""
    logs.runner.journal.append(said("api", good(), generation=1))
    code, log = verify(logs, "--logs", "--journal")
    calls = zip(logs.runner.calls, logs.runner.timeouts, strict=True)
    limits = [limit for (argv, _env), limit in calls if argv[:1] == ("journalctl",)]
    assert (code, limits) == (0, [30.0] * 9), log


def test_a195_no_journald_lines_is_refused(logs: Any) -> None:
    """A195: N = 0 — отказ «журнала нет», а не «чисто»: строки журналов хода есть всегда,
    считаются строки journald; подавленные при N = 0 не спрашиваются (план, «Журналы»)."""
    logs.runner.journal = [rec.dropped_entry(7, "2026-12-08T20:00:40Z")]
    code, log = verify(logs, "--logs")
    found = rows(log)
    assert (code, NO_JOURNAL in found, "совпадений" in log, "подавил" in log) == (
        1,
        True,
        False,
        False,
    ), log
    assert [argv for argv in asked(logs) if argv[-1].startswith("MESSAGE_ID=")] == []


@pytest.mark.parametrize(
    ("first", "line"),
    [(None, NO_WINDOW), ("сверено строк: 9, красных: 0", BAD_WINDOW.format(name=UP_LOG))],
)
def test_a195_no_window_no_journalctl(logs: Any, first: str | None, line: str) -> None:
    """A195: окна нет — красное строкой о причине, `journalctl` не зовётся."""
    (logs.paths.deploy_dir / UP_LOG).unlink()
    if first is not None:
        run_log(logs, UP_LOG, (START, first))
    code, log = verify(logs, "--logs")
    assert (code, line in rows(log), asked(logs)) == (1, True, []), log


@pytest.mark.parametrize(
    ("flags", "topics"),
    [
        (("--logs",), "журналы"),
        (("--journal",), "журнал api"),
        (("--logs", "--journal"), "журналы, журнал api"),
    ],
    ids=["--logs", "--journal", "оба флага"],
)
def test_a195_a196_no_window_red_topics_are_those_of_the_flags(
    logs: Any, flags: tuple[str, ...], topics: str
) -> None:
    """A195, A196 (порча C1 третьей): окна нет — строка о причине одна, красные темы итога — тех
    флагов, что даны, у обоих — обе; `journalctl` не зовётся."""
    (logs.paths.deploy_dir / UP_LOG).unlink()
    code, log = verify(logs, *flags)
    found = rows(log)
    want = f"итог: отказ — сверка красная: {topics} — нужен `up` или разбор"
    assert (code, found.count(NO_WINDOW), found[-1], asked(logs)) == (1, 1, want, []), log


# --- A195: поиск значений ---

#: (имя в строке находки, источник, вид значения в строке журнала). Адрес с паролем — значением
#: файла сервера во время теста, не литералом: литерал ловит страж A122 (L80, L371).
FOUND = [
    ("POSTGRES_APP_PASSWORD", "api", "как есть"),
    ("POSTGRES_MIGRATE_PASSWORD", "migrate", "как есть"),
    ("DB_PASSWORD", "db", "как есть"),
    ("JWT_SECRET", "worker", "как есть"),
    ("REDIS_PASSWORD", "redis", "адрес"),  # адрес очереди — находка по паролю, адрес не ищется
    ("ALERT_TELEGRAM_BOT_TOKEN", "api", "как есть"),
    ("ALERT_TELEGRAM_BOT_TOKEN", "web", "%-вид"),  # `:` → `%3A`
    (KEY_NAME, "web", "как есть"),
    ("JWT_SECRET", f".deploy/{IN_WINDOW}", "как есть"),
]


def shown(ctx: Any, name: str, form: str) -> str:
    secret = value(ctx, name)
    if form == "адрес":
        return value(ctx, "API_REDIS_URL")
    return quote(secret, safe="") if form == "%-вид" else secret


@pytest.mark.parametrize(("name", "source", "form"), FOUND)
def test_a195_match_names_source_without_value(
    logs: Any, name: str, source: str, form: str
) -> None:
    """A195: находка — «совпадение: <ИМЯ> в <источник> — строк K», красная; ни значения, ни
    его `%`-вида и краёв, ни строки с ним в выводе нет."""
    secret = value(logs, name)
    line = f"запрос /x?v={shown(logs, name, form)} принят"
    if source.startswith(".deploy/"):
        run_log(
            logs,
            IN_WINDOW,
            ("2026-12-08T20:02:00Z", "verify: начало"),
            ("2026-12-08T20:02:01Z", line),
        )
    else:
        logs.runner.journal.append(said(source, line))
    code, log = verify(logs, "--logs")
    out = log + logs.out.getvalue()
    assert (code, FOUND_LINE.format(name=name, source=source, k=1) in rows(log)) == (1, True)
    pieces = {secret, quote(secret, safe=""), secret[:8], secret[-8:], "принят"}
    assert sorted(piece for piece in pieces if piece in out) == [], out


def test_a195_matches_counted_per_name_and_source(logs: Any) -> None:
    """A195: находки считаются по имени и источнику: K — строк со значением."""
    app, signing = value(logs, "POSTGRES_APP_PASSWORD"), value(logs, "JWT_SECRET")
    logs.runner.journal += [
        said("api", f"{app} и {signing}"),
        said("api", f"снова {app}"),
        said("worker", app),
    ]
    code, log = verify(logs, "--logs")
    found = sorted(row for row in rows(log) if row.startswith("совпадение: "))
    want = [
        FOUND_LINE.format(name="POSTGRES_APP_PASSWORD", source="api", k=2),
        FOUND_LINE.format(name="JWT_SECRET", source="api", k=1),
        FOUND_LINE.format(name="POSTGRES_APP_PASSWORD", source="worker", k=1),
    ]
    assert (code, found, CLEAN.format(n=13) in rows(log)) == (1, sorted(want), False), log


@pytest.mark.parametrize(("token", "searched"), [("1:abc", False), ("1:abcd", True)])
def test_a195_values_from_six_chars_are_searched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, token: str, searched: bool
) -> None:
    """A195: граница спеки — значение от 6 знаков ищется, короче — нет; и в `%`-виде."""
    made = after_up(tmp_path, monkeypatch, ALERT_TELEGRAM_BOT_TOKEN=token)
    made.runner.journal += [said("api", f"x {token} y"), said("api", f"x {quote(token)} y")]
    code, log = verify(made, "--logs")
    hit = FOUND_LINE.format(name="ALERT_TELEGRAM_BOT_TOKEN", source="api", k=2)
    assert (code, hit in rows(log)) == (int(searched), searched), log


@pytest.mark.parametrize("state", ["нет", "пусто", "каталог", "не UTF-8"])
def test_a195_master_key_not_read_is_red(logs: Any, state: str) -> None:
    """A195 обещает «и мастер-ключ не найден»: ключ не прочитан — красное, «совпадений 0» нет;
    случай на каждый вид отказа чтения (L373)."""
    logs.paths.master_key.unlink()
    if state == "пусто":
        put_key(logs, "")
    elif state == "каталог":
        logs.paths.master_key.mkdir()
    elif state == "не UTF-8":
        logs.paths.master_key.write_bytes(b"\xff" * 64)
    code, log = verify(logs, "--logs")
    assert (code, KEY_NOT_READ in rows(log), "совпадений 0" in log) == (1, True, False), log


# --- A195: виды MESSAGE и ответа ---


@pytest.mark.parametrize(
    ("message", "read"),
    [
        ("строка", True),
        ([115, 116], True),  # массив чисел — байты (П2: управляющий знак, не UTF-8)
        ([255, 254], True),  # не UTF-8 — с заменой, строка прочитана
        (["часть 1", "часть 2"], True),  # повторённое поле — по справке (вывод)
        (None, False),  # `null` (П2: без `--all`)
        ([300], False),
        ([1, "a"], False),
        ([], False),  # пустой массив
        ([-1], False),  # не байт
        ([True], False),  # `true` — не число
        ({"x": 1}, False),
        (7, False),
    ],
)
def test_a195_message_forms(logs: Any, message: object, read: bool) -> None:
    """A195: `MESSAGE` — строка, массив чисел или массив строк; `null` и прочее — «строк
    журнала не прочитано: K», красное, в N не входит, «совпадений 0» нет."""
    logs.runner.journal.append(said("api", message))
    code, log = verify(logs, "--logs")
    found = rows(log)
    if read:
        assert (code, CLEAN.format(n=11) in found) == (0, True), log
    else:
        assert (code, NOT_READ.format(k=1) in found, "совпадений 0" in log) == (1, True, False)


def test_a195_secret_in_byte_array_message_is_found(logs: Any) -> None:
    """A195: секрет в `MESSAGE` массивом чисел — найден."""
    secret = value(logs, "POSTGRES_APP_PASSWORD")
    logs.runner.journal.append(said("api", list(f"\x1b {secret}".encode())))
    code, log = verify(logs, "--logs")
    hit = FOUND_LINE.format(name="POSTGRES_APP_PASSWORD", source="api", k=1)
    assert (code, hit in rows(log)) == (1, True), log


def test_a195_secret_in_second_part_of_string_array_is_found(logs: Any) -> None:
    """A195: секрет во второй части `MESSAGE` массивом строк — найден: разбирается весь массив,
    не первая часть."""
    secret = value(logs, "POSTGRES_APP_PASSWORD")
    logs.runner.journal.append(said("api", ["часть 1", f"часть 2 {secret}"]))
    code, log = verify(logs, "--logs")
    hit = FOUND_LINE.format(name="POSTGRES_APP_PASSWORD", source="api", k=1)
    assert (code, hit in rows(log)) == (1, True), log


def test_a195_line_separator_inside_message_is_one_record(logs: Any) -> None:
    """A195: ответ `journalctl` делится только по переводу строки: знак U+2028 внутри `MESSAGE` —
    та же запись, а не две непрочитанные части (вывод: JSON journalctl экранирует лишь
    управляющие знаки)."""
    logs.runner.journal.append(said("api", "до\u2028после"))
    code, log = verify(logs, "--logs")
    assert (code, CLEAN.format(n=11) in rows(log)) == (0, True), log


@pytest.mark.parametrize("state", ["не UTF-8", "каталог"])
def test_a195_run_log_of_the_window_not_read_is_not_read(logs: Any, state: str) -> None:
    """A195: журнал хода окна, что не прочитан (не UTF-8; на его месте каталог — не файл), —
    непрочитанная строка, красное, «совпадений 0» нет: поиск по нему не прошёл."""
    path = logs.paths.deploy_dir / IN_WINDOW
    if state == "каталог":
        path.mkdir()
    else:
        path.write_bytes(b"\xff\n")
    code, log = verify(logs, "--logs")
    assert (code, NOT_READ.format(k=1) in rows(log), "совпадений 0" in log) == (1, True, False), log


@pytest.mark.parametrize(
    "first",
    [
        "x up: начало".encode(),  # время не того вида
        "2026-12-8T20:00:00Z up: начало".encode(),  # день одной цифрой: миг есть, вид не тот
        "2026-12-08T25:00:00Z up: начало".encode(),  # вид тот, мига нет
        b"\xff",  # не UTF-8
    ],
    ids=["время не того вида", "день одной цифрой", "невозможное время", "не UTF-8"],
)
def test_a195_up_log_first_line_not_of_the_form_no_window(logs: Any, first: bytes) -> None:
    """A195: первая строка журнала `up` окна с временем не того вида, с невозможным временем
    («25:00:00») или не UTF-8 — «окна нет: первая строка …», красное, без трассы; `journalctl`
    не зовётся: окна без начала выката нет."""
    (logs.paths.deploy_dir / UP_LOG).write_bytes(first + b"\n")
    code, log = verify(logs, "--logs")
    assert (code, BAD_WINDOW.format(name=UP_LOG) in rows(log), asked(logs)) == (1, True, []), log


@pytest.mark.parametrize("raw", ["{", "[1]", '"строка"'])
def test_a195_answer_line_not_an_object_is_not_read(logs: Any, raw: str) -> None:
    """A195: строка ответа `journalctl`, что не объект JSON, — «не прочитано», не «чисто»."""
    logs.runner.journal.append(said("api", "x") | {rec.RAW: raw})
    code, log = verify(logs, "--logs")
    assert (code, NOT_READ.format(k=1) in rows(log)) == (1, True), log


@pytest.mark.parametrize(
    ("how", "k", "why"),
    [
        ({"ai-geo-audit-api": 1}, 1, BY_CODE.format(c=1)),
        ({"ai-geo-audit-api": None}, 1, NO_ANSWER),
        (
            {"ai-geo-audit-api": 1, "ai-geo-audit-web": None},
            2,
            " (journalctl: код 1; нет ответа за 30 с)",
        ),
        ({"": 2}, 8, BY_CODE.format(c=2)),  # семь сервисов и записи о подавлении
        ({"MESSAGE_ID=": 1}, 1, BY_CODE.format(c=1)),
        (
            {"ai-geo-audit-api": None, "MESSAGE_ID=": 1},
            2,
            " (journalctl: нет ответа за 30 с; код 1)",
        ),
    ],
    ids=[
        "код не 0",
        "нет ответа",
        "код и нет ответа",
        "каждый вызов — код 2",
        "записи о подавлении — код 1",
        "сервис и записи о подавлении",
    ],
)
def test_a195_journalctl_failure_is_not_read_with_its_code(
    logs: Any, monkeypatch: pytest.MonkeyPatch, how: dict[str, int | None], k: int, why: str
) -> None:
    """A195 (`spec.md:249`): код `journalctl` не 0 или нет ответа за предел — ответ мог
    оборваться: на вызов — непрочитанная строка, хоть строки ответа и разобраны; в строке «не
    прочитано» — код или предел, без текста ответа, одинаковая причина — раз; красное, «совпадений
    0» нет. Сбой вызова записей о подавлении — со своей причиной, после причин сервисов."""
    fail_journalctl(monkeypatch, logs, how)
    code, log = verify(logs, "--logs")
    found = rows(log)
    assert (code, NOT_READ.format(k=k) + why in found, "совпадений 0" in log) == (1, True, False), (
        log
    )


# --- A195: ts и не JSON у api и migrate ---


@pytest.mark.parametrize("service", JSON_SERVICES)
def test_a195_ts_not_utc_is_red_with_count(logs: Any, service: str) -> None:
    """A195: `ts` не на `+0000` и строка JSON без `ts` — красное с числом; поиск значений —
    свой: его строка «совпадений 0» остаётся."""
    logs.runner.journal += [
        said(service, good(ts="2026-12-08T15:00:01-0500")),
        said(service, good(ts="2026-12-08T20:00:02Z")),
        said(service, json.dumps({"event": "без ts"})),
    ]
    code, log = verify(logs, "--logs")
    found = rows(log)
    assert (code, TS_RED.format(k=3) in found, CLEAN.format(n=13) in found) == (1, True, True), log


def test_a195_ts_and_json_of_other_services_are_not_checked(logs: Any) -> None:
    """A195: db, redis и web — без `LOG_FORMAT=json`: ни `ts`, ни «строк не JSON»."""
    logs.runner.journal += [said(s, good(ts="2026-12-08T15:00:01-0500")) for s in ("db", "web")]
    logs.runner.journal.append(said("redis", "Ready to accept connections tcp"))
    code, log = verify(logs, "--logs")
    assert (code, "`ts`" in log, "не JSON" in log) == (0, False, False), log


@pytest.mark.parametrize("message", ["INFO: Uvicorn running", "5", "[1]"])
@pytest.mark.parametrize("service", JSON_SERVICES)
def test_a195_not_json_lines_are_told_not_red(logs: Any, service: str, message: str) -> None:
    """A195: строка не JSON у сервиса JSON — пояснение «строк не JSON: K», не красное."""
    logs.runner.journal.append(said(service, message))
    code, log = verify(logs, "--logs")
    found = rows(log)
    assert (code, NOT_JSON.format(k=1) in found, CLEAN.format(n=11) in found) == (0, True, True)


def test_a195_not_json_count_is_one_line_for_all_json_services(logs: Any) -> None:
    """A195: слова спеки — «строк не JSON: K» без имени сервиса: одна строка, K — по всем."""
    logs.runner.journal += [said("api", "a"), said("worker", "b"), said("migrate", "c")]
    code, log = verify(logs, "--logs")
    told = [row for row in rows(log) if "не JSON" in row]
    assert (code, told) == (0, [NOT_JSON.format(k=3)]), log


# --- A195: список поиска ---


def test_a195_every_server_name_is_searched_or_not(logs: Any) -> None:
    """A195: страж списка поиска — каждое имя блока «сервер» образца в поиске или в «не
    ищется»; новое имя без отнесения и имя, которого в блоке нет, — красный тест."""
    block = set(tool.server_block(logs.files, logs.paths))
    searched, skipped = set(tool.SEARCHED), set(tool.NOT_SEARCHED)
    assert (block - searched - skipped, searched & skipped, (searched | skipped) - block) == (
        set(),
        set(),
        set(),
    )


# --- A546: подавление ---

IN, LATER, BEFORE = "2026-12-08T20:00:40Z", "2026-12-08T20:00:50Z", "2026-12-08T19:59:00Z"


@pytest.mark.parametrize(
    ("drops", "n"),
    [
        ([(7, rec.DOCKER_UNIT, IN)], 7),
        ([(7, rec.DOCKER_UNIT, IN), (5, rec.DOCKER_UNIT, LATER)], 12),  # два пула — сумма (П1)
        ([(3, "cron.service", IN)], 0),  # другая служба машины
        ([(7, rec.DOCKER_UNIT, BEFORE)], 0),  # до окна
        ([], 0),
    ],
)
def test_a546_suppressed_lines_of_our_service(logs: Any, drops: list, n: int) -> None:
    """A546: красное «журнал неполный» вместо «совпадений 0»; без подавления своей службы в окне
    строки о нём нет."""
    logs.runner.journal += [rec.dropped_entry(k, at, unit) for k, unit, at in drops]
    code, log = verify(logs, "--logs")
    found = rows(log)
    red = n > 0
    assert (code, DROPPED.format(n=n) in found, "подавил" in log) == (int(red), red, red), log
    assert (CLEAN.format(n=10) in found) is not red


def test_a546_service_is_taken_from_our_records(logs: Any) -> None:
    """A546: служба — по `_SYSTEMD_UNIT` наших записей, не постоянной: docker другой установки."""
    unit = "snap.docker.dockerd.service"
    logs.runner.journal = [said(s, good(), _SYSTEMD_UNIT=unit) for s in SERVICES] + [
        rec.dropped_entry(4, IN, unit),
        rec.dropped_entry(9, IN, rec.DOCKER_UNIT),
    ]
    code, log = verify(logs, "--logs")
    assert (code, DROPPED.format(n=4) in rows(log)) == (1, True), log


@pytest.mark.parametrize("number", [None, "x", "-1"])
def test_a546_drop_record_without_number_is_not_read(logs: Any, number: object) -> None:
    """A546: запись о подавлении без числа — «не прочитано», строки «подавил» нет."""
    logs.runner.journal.append(rec.dropped_entry(number, IN))
    code, log = verify(logs, "--logs")
    assert (code, NOT_READ.format(k=1) in rows(log), "подавил" in log) == (1, True, False), log


def test_a546_drop_record_unit_not_a_string_is_not_read(logs: Any) -> None:
    """A546: служба записи о подавлении не строкой (повторённое поле) — «не прочитано», а не
    пропуск: подавление своей службы иначе прошло бы молча."""
    entry = rec.dropped_entry(7, IN) | {"OBJECT_SYSTEMD_UNIT": [rec.DOCKER_UNIT]}
    logs.runner.journal.append(entry)
    code, log = verify(logs, "--logs")
    assert (code, NOT_READ.format(k=1) in rows(log), "подавил" in log) == (1, True, False), log


# --- A196, A547: --journal ---


@pytest.mark.parametrize(
    ("generations", "drops", "line", "told"),
    [
        ((0, 1), 0, TWO_IDS.format(n=2), False),
        ((0, 1, 2), 0, TWO_IDS.format(n=3), False),  # число — счёт разных Id (ведущая, п. 7)
        ((0,), 0, ONE_ID, False),
        ((0,), 4, ONE_ID, True),
        ((0, 1), 4, TWO_IDS.format(n=2), False),  # два Id, зелёное — пояснения нет (`spec.md:116`)
        ((), 0, NO_API, False),
    ],
)
def test_a196_a547_journal_ids_of_api(
    logs: Any, generations: tuple[int, ...], drops: int, line: str, told: bool
) -> None:
    """A196, A547: разные Id api по имени контейнера: два и больше — «Id прежний и новый —
    N»; один — красное и, при подавлении, пояснение; ни одного — красное «журнала api нет»."""
    logs.runner.journal = [said("api", good(), generation=g) for g in generations]
    logs.runner.journal += [rec.dropped_entry(drops, IN)] if drops else []
    code, log = verify(logs, "--journal")
    by_name = [argv[-1] for argv in asked(logs) if argv[-1].startswith("CONTAINER_NAME=")]
    assert by_name == ["CONTAINER_NAME=ai-geo-audit-api-1"]
    red = len(generations) < 2
    assert (code, line in rows(log), DROPPED.format(n=drops) in log) == (int(red), True, told), log


@pytest.mark.parametrize("generations", [(0, 1), (0,), ()], ids=["два Id", "один Id", "Id нет"])
@pytest.mark.parametrize("fault", ["код не 0", "строка не объект", "Id не строкой"])
def test_a196_unread_line_is_red_at_any_number_of_ids(
    logs: Any, monkeypatch: pytest.MonkeyPatch, generations: tuple[int, ...], fault: str
) -> None:
    """A196 (`spec.md:249`): код `journalctl` не 0 по имени контейнера, строка ответа не объект
    JSON или запись без Id строкой — «строк журнала не прочитано: K», при коде — с ним, красное
    при любом числе Id; строка по Id — своя."""
    logs.runner.journal = [said("api", good(), generation=g) for g in generations]
    if fault == "код не 0":
        fail_journalctl(monkeypatch, logs, {"CONTAINER_NAME=": 1})
    else:
        over = {rec.RAW: "{"} if fault == "строка не объект" else {"CONTAINER_ID_FULL": None}
        logs.runner.journal.append(said("api", good(), generation=9) | over)
    code, log = verify(logs, "--journal")
    found = rows(log)
    line = TWO_IDS.format(n=2) if len(generations) > 1 else ONE_ID if generations else NO_API
    told = NOT_READ.format(k=1) + (BY_CODE.format(c=1) if fault == "код не 0" else "")
    assert (code, line in found, told in found) == (1, True, True), log


def test_a196_journalctl_no_answer_is_not_read_with_its_limit(
    logs: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A196 (`spec.md:249`): нет ответа `journalctl` по имени контейнера за предел — Id не
    видны: «журнала api нет» и «строк журнала не прочитано: 1» с пределом, красное, без трассы."""
    logs.runner.journal = [said("api", good(), generation=g) for g in (0, 1)]
    fail_journalctl(monkeypatch, logs, {"CONTAINER_NAME=": None})
    code, log = verify(logs, "--journal")
    found = rows(log)
    assert (code, NO_API in found, NOT_READ.format(k=1) + NO_ANSWER in found) == (1, True, True), (
        log
    )


def test_a547_two_ids_red_by_unread_with_drops_is_explained(logs: Any) -> None:
    """A547 (`spec.md:115–116`, прочтение ведущей 2026-12-09): при красном и N > 0 — пояснение, и
    при двух Id, когда красное — от непрочитанной строки; «при двух Id пояснения нет» — о
    зелёном."""
    logs.runner.journal = [said("api", good(), generation=g) for g in (0, 1)]
    logs.runner.journal += [
        said("api", "x", generation=1) | {rec.RAW: "{"},
        rec.dropped_entry(4, IN),
    ]
    code, log = verify(logs, "--journal")
    want = [TWO_IDS.format(n=2), NOT_READ.format(k=1), DROPPED.format(n=4)]
    assert (code, rows(log)[-4:-1]) == (1, want), log


@pytest.mark.parametrize(
    ("fault", "why"), [("запись без числа", ""), ("код не 0", BY_CODE.format(c=1))]
)
def test_a547_journal_alone_drop_record_not_read_is_not_read(
    logs: Any, monkeypatch: pytest.MonkeyPatch, fault: str, why: str
) -> None:
    """A547 (`spec.md:249`): `--journal` без `--logs` сам читает записи о подавлении; запись без
    числа или код этого вызова не 0 — строка журнала, что не прочитана: «строк журнала не
    прочитано: 1», при коде — с ним; пояснения нет."""
    logs.runner.journal = [said("api", good())]
    if fault == "код не 0":
        fail_journalctl(monkeypatch, logs, {"MESSAGE_ID=": 1})
    else:
        logs.runner.journal.append(rec.dropped_entry(None, IN))
    code, log = verify(logs, "--journal")
    found = rows(log)
    assert (code, ONE_ID in found, NOT_READ.format(k=1) + why in found) == (1, True, True), log
    assert "подавил" not in log


@pytest.mark.parametrize(
    ("generations", "line", "dropped"),
    [((0,), ONE_ID, 2), ((0, 1), TWO_IDS.format(n=2), 1)],
    ids=["один Id", "два Id"],
)
def test_a547_both_flags_read_drop_records_once(
    logs: Any, generations: tuple[int, ...], line: str, dropped: int
) -> None:
    """A547, «счётчик общий с `--logs`» (порча C2 третьей): при `--logs` и `--journal` вместе
    записи о подавлении читаются раз — `journalctl` с `MESSAGE_ID=` зовётся один раз;
    непрочитанная запись — в «не прочитано» раз; пояснение `--journal` — с тем же N при одном Id;
    при двух Id `--journal` зелёный — его пояснения нет, строка о подавлении — одна, от `--logs`
    (`spec.md:116`)."""
    logs.runner.journal += [said("api", good(), generation=g) for g in generations[1:]]
    logs.runner.journal += [rec.dropped_entry(4, IN), rec.dropped_entry(None, IN)]
    code, log = verify(logs, "--logs", "--journal")
    found = rows(log)
    by_id = [argv for argv in asked(logs) if argv[-1].startswith("MESSAGE_ID=")]
    assert len(by_id) == 1, by_id
    counts = (found.count(NOT_READ.format(k=1)), found.count(DROPPED.format(n=4)))
    assert (code, line in found, counts) == (1, True, (1, dropped)), log


def test_a196_no_api_container_no_journalctl(logs: Any) -> None:
    """A196: контейнера api нет — имени для `CONTAINER_NAME=` нет: «журнала api нет», красное,
    `journalctl` не зовётся."""
    without(logs, "ai-geo-audit-api-1")
    code, log = verify(logs, "--journal")
    assert (code, NO_API in rows(log), asked(logs)) == (1, True, []), log


# --- A548: хранилище ---


@pytest.mark.parametrize(("persistent", "line"), [(True, PERSISTENT), (False, VOLATILE)])
def test_a548_storage_line_after_the_count(logs: Any, persistent: bool, line: str) -> None:
    """A548: после «сверено строк» — строка хранилища, затем строка по записи; код, приговор и
    число прежние; без флагов `journalctl` не зовётся."""
    logs.storage = lambda: persistent
    code, log = verify(logs)
    assert (code, rows(log)[1:], asked(logs)) == (0, [*GREEN, line, NO_RECORD, "итог: ок"], [])


def test_a548_storage_line_inside_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A548: строка хранилища — и в сверке внутри `up`, перед «стек поднят»."""
    made = stack_ctx(tmp_path, monkeypatch)
    made.storage = lambda: False
    code, log = up(made, *GOOD)
    found = rows(log)
    at = found.index("сверено строк: 9, красных: 0")
    assert (code, found[at + 1 : at + 3]) == (0, [VOLATILE, END]), log


#: `machine-id` — 32 знака hex, выдуман повтором.
MID = "ab" * 16


@pytest.mark.parametrize(
    ("mid", "current", "run", "want"),
    [
        (MID + "\n", "system.journal", False, True),
        (MID + "\n", "system@0005-0001.journal", False, False),  # только архивный файл
        (MID + "\n", None, False, False),  # каталога машины нет
        (MID + "\n", "system.journal", True, False),  # пишется в /run — старые файлы (П3)
        (None, "system.journal", False, False),  # `machine-id` нет
        ("не hex\n", "system.journal", False, False),
    ],
)
def test_a548_persistent_by_current_journal_file(
    tmp_path: Path, mid: str | None, current: str | None, run: bool, want: bool
) -> None:
    """A548, решение 2026-12-08T14:51:31Z (П3): `system.journal` в
    `/var/log/journal/<machine-id>/` и нет `/run/log/journal/<machine-id>/`; `machine-id` не
    прочитан — «не постоянное»."""
    machine, disk, volatile = tmp_path / "machine-id", tmp_path / "var", tmp_path / "run"
    if mid is not None:
        machine.write_text(mid, encoding="utf-8")
    if current is not None:
        (disk / MID).mkdir(parents=True)
        (disk / MID / current).write_bytes(b"LPKSHHRH")
    if run:
        (volatile / MID).mkdir(parents=True)
    assert tool.journal_persistent(machine, disk, volatile) is want


@pytest.mark.parametrize("mid", ["x" * 32, "AB" * 16, "ab" * 15, "ab" * 17])
def test_a548_machine_id_not_32_hex_is_volatile_with_its_journal_file(
    tmp_path: Path, mid: str
) -> None:
    """A548 (порча S4 третьей): `machine-id` не 32 знака hex строчными — «не постоянное», хоть
    `system.journal` и лежит в каталоге под этим именем: такое имя — не id машины."""
    machine, disk, volatile = tmp_path / "machine-id", tmp_path / "var", tmp_path / "run"
    machine.write_text(mid + "\n", encoding="utf-8")
    (disk / mid).mkdir(parents=True)
    (disk / mid / "system.journal").write_bytes(b"LPKSHHRH")
    assert tool.journal_persistent(machine, disk, volatile) is False


def test_a548_storage_defaults_are_the_machine_paths() -> None:
    """A548: умолчания `journal_persistent` — пути машины литералом, не постоянными модуля (L317):
    `/etc/machine-id` (`plan.md:295`), `/var/log/journal` и `/run/log/journal` (`spec.md:119`,
    `spec.md:121`)."""
    defaults = [p.default for p in inspect.signature(tool.journal_persistent).parameters.values()]
    assert defaults == [Path("/etc/machine-id"), Path("/var/log/journal"), Path("/run/log/journal")]


def test_a548_context_reads_storage_from_the_machine() -> None:
    """A548: хранилище `Context` по умолчанию — с машины, `journal_persistent`."""
    assert tool.Context().storage is tool.journal_persistent
