"""Команда учёток (Ч1.8а, срез 2): `python -m ai_geo_audit.accounts` — `user-add` и `user-reset`,
коды выхода, вывод после фиксации, тревога «новый Админ», проверка старта процесса `accounts`.
Строки A600, A602, A605, A608, A612, A615 (проверка старта), A616 и команда строк A601, A603, A604,
A606, A607, A613 — их ядро в `test_accounts.py`; порядок входа и сбои около фиксации — без номера.
`main` — в процессе теста (порчи команды судят только его, L175): журналы, крючки и проверка
старта — заглушками, генератор разового пароля — подменный; подпроцессом `python -m` — отказ ядра
(L123) и проверка старта в бою. Ожидания — литералами спеки и плана (L317)."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import dbtools
import passtools
import pytest
import redis_fakes
import redistools
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from test_accounts import NOT_EMAILS, SECOND, THIRD, WEAK, drawing
from test_alerts_commands import process_env, run
from test_startup_checks import LONG, db, prod, queue

from ai_geo_audit import alerts, config
from ai_geo_audit.access import accounts, attempts, login
from ai_geo_audit.access.passwords import verify_password
from ai_geo_audit.access.refusals import LoginRefused, TooManyAttempts
from ai_geo_audit.accounts import __main__ as command
from ai_geo_audit.config import startup_checks as sc
from ai_geo_audit.config.login import LoginSettings
from ai_geo_audit.storage import build_engine

password_hash = passtools.password_hash
MP, Cap, Log = pytest.MonkeyPatch, pytest.CaptureFixture[str], pytest.LogCaptureFixture
Run = Callable[..., tuple[int, str, str]]
NL, MODULE = chr(10), "ai_geo_audit.accounts"
#: Выдачи подменного генератора: `T` — заведения, `T2` — следующего сброса.
T, T2 = SECOND, THIRD
ADD_A, A = ("user-add", "a@example.test", "--role", "admin"), ("a@example.test", "admin")
#: Слова действий спеки — в первой строке вывода; срок разового пароля — от времени записи.
ADDED, RESET, EXPIRY = "заведение учётки", "сброс пароля", timedelta(hours=72)
#: Отказы — слова спеки с подсказкой «что делать» (L36), строкой в поток ошибок.
BAD_EMAIL = "негодная почта — нужна почта вида имя@домен латиницей, до 254 знаков"
TAKEN = "почта занята — новый разовый пароль этой учётке: user-reset <почта>"
NO_ACCOUNT = "учётки нет — проверьте почту; завести: user-add <почта> --role <роль>"
FIRST_ADMIN = "сначала заведите Админа — первая учётка: user-add <почта> --role admin"
#: Сбои: три негодных выдачи; общий — тип без текста и без «не заведена» (L118, L205); вывод
#: после фиксации не принят; уборка после фиксации — строкой ERROR при коде 0.
NOT_ISSUED = "разовый пароль не выдан: три негодных подряд — ничего не изменено, повторите команду"
FAILED = "сбой RuntimeError — проверьте учётку, сброс — user-reset"
NOT_SHOWN = "учётка заведена, пароль не показан — user-reset <почта>"
NOT_SHOWN_RESET = "пароль сброшен, новый не показан — user-reset <почта>"
CLEANUP = "сбой уборки после фиксации: RuntimeError"
CLEANUP_REFUSED = "сбой уборки после отказа действия: RuntimeError"
#: Отказ разбора без `--role` — последняя строка argparse; роли — выбор `--role` в использовании.
REQUIRED = (
    "python -m ai_geo_audit.accounts user-add: error: the following arguments are required: --role"
)
#: «Что делать» тревоги «новый Админ» — слова спеки; отказ постановки пишет `queue_alert`.
TODO = "не вы — проверьте, у кого доступ к серверу, и сбросьте пароль этой учётки user-reset"
NOT_QUEUED = (
    "ТРЕВОГА НЕ ПОСТАВЛЕНА — соединение с Redis не открылось или оборвалось: ВНИМАНИЕ «новый Админ»"
)
#: Счётчик `id` — на 41: первая учётка — 42, а не номер строки (L250, L297).
SETVAL = "SELECT setval(pg_get_serial_sequence('users', 'id'), 41)"
SEED = "INSERT INTO users (email, password_hash, role) VALUES ($1, $2, $3)"
EMAILS, ENTRIES = "SELECT email, role FROM users ORDER BY id", "SELECT count(*) FROM audit_log"
#: Учётка и запись журнала парой: срок разового — от времени записи, время — внутри вызова.
MADE = (
    "SELECT u.id, u.email, u.role, u.must_change_password, u.otp_expires_at - j.at, j.author,"
    " j.action, j.subject, j.at BETWEEN $1 AND $2 FROM users u, audit_log j ORDER BY u.id, j.id"
)


def printed(action: str, user: int, role: str, shown: str) -> str:
    """Вывод удачной команды: что сделано — предмет и роль — и разовый пароль, по строке."""
    return f"{action}: user:{user}, роль {role}{NL}разовый пароль: {shown}{NL}"


def new_admin(user: int) -> list[str]:
    """Строки тревоги «новый Админ» об учётке `user`; время — `<ts>`."""
    head = ["[ai-geo-audit · dev] ВНИМАНИЕ: новый Админ", "Время: <ts>", f"Учётка: user:{user}"]
    return [*head, "Автор: консоль", "Заведён командой на сервере", f"Что делать: {TODO}"]


def made(user: int, email: str, role: str, action: str) -> list[tuple[Any, ...]]:
    """Ожидание `MADE`: учётка «сменить пароль» со сроком и одна запись консоли о ней."""
    return [(user, email, role, True, EXPIRY, "консоль", action, f"user:{user}", True)]


async def _fetch(query: str, *args: object) -> list[tuple[Any, ...]]:
    conn = await asyncpg.connect(dbtools._raw(dbtools.own_url()))
    try:
        return [tuple(row) for row in await conn.fetch(query, *args)]
    finally:
        await conn.close()


def fetch(query: str, *args: object) -> list[tuple[Any, ...]]:
    """Строки запроса к тестовой базе — своим соединением, вне цикла событий команды."""
    return asyncio.run(_fetch(query, *args))


def left() -> tuple[list[tuple[Any, ...]], int, list[list[str]]]:
    """После команды: учётки (почта, роль), число записей журнала и тревоги исходящих —
    помощником `redistools` (L150), время тревоги — `<ts>`."""
    raw = redistools.client(redistools.session_db()).lrange(alerts.OUTBOX, 0, -1)
    found = [r["text"].replace(r["ts"], "<ts>").split(NL) for r in map(json.loads, raw)]
    return fetch(EMAILS), fetch(ENTRIES)[0][0], found


def errors(caplog: Log) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]


def use(monkeypatch: MP, redis: str) -> None:
    """Адреса команды: база — тестовая, исходящие — `redis`."""
    storage = config.StorageSettings(database_url=dbtools.own_url(), redis_url=redis)
    monkeypatch.setattr(config, "storage", storage)


async def refused_commit(self: AsyncSession) -> None:
    raise RuntimeError("подмена: фиксация не прошла")


async def failed_cleanup(self: AsyncEngine, close: bool = True) -> None:
    await DISPOSE(self, close)
    raise RuntimeError("подмена: сбой уборки после фиксации")


class Closed(io.StringIO):
    """Вывод, который строк не принимает: канал закрыт."""

    def write(self, text: str) -> int:
        raise BrokenPipeError(32, "подмена: канал вывода закрыт")


DISPOSE = AsyncEngine.dispose
SHOWN_A, LEFT_A = (0, printed(ADDED, 42, "admin", T), ""), ([A], 1, [new_admin(42)])
#: Сбои около фиксации (L205): подмена, итог команды, что осталось, строки ERROR.
AROUND = {
    "at-commit": ((AsyncSession, "commit", refused_commit), (1, "", FAILED + NL), ([], 0, []), []),
    "cleanup": ((AsyncEngine, "dispose", failed_cleanup), SHOWN_A, LEFT_A, [CLEANUP]),
    "print": ((sys, "stdout", Closed()), (1, "", NOT_SHOWN + NL), LEFT_A, []),
}
#: Выдачи A613: со словом учётки, затем годная — напечатана вторая; три негодных подряд — сбой.
LEFT_V = ([("veter@example.test", "admin")], 1, [new_admin(42)])
DRAWS = {
    "second-draw": ((WEAK, SECOND, THIRD), (0, printed(ADDED, 42, "admin", SECOND), ""), LEFT_V),
    "three-weak": ((WEAK, WEAK, WEAK, SECOND), (1, "", NOT_ISSUED + NL), ([], 0, [])),
}


@pytest.fixture
def calls() -> list[str]:
    """Шаги входа команды по порядку."""
    return []


@pytest.fixture
def cli(
    committed: AsyncEngine, redis_url: str, calls: list[str], monkeypatch: MP, capsys: Cap
) -> Run:
    """Команда в процессе теста: журналы, крючки и проверка старта — заглушками, их порядок — в
    `calls` (настоящие — у подпроцессов); база и исходящие — тестовые, счётчик `id` — на 41;
    выдачи разового пароля — `T`, затем `T2`. Итог — код, вывод и поток ошибок."""
    monkeypatch.setattr(command, "setup_logging", lambda: calls.append("журналы"))
    monkeypatch.setattr(command, "guard_process", lambda: calls.append("крючки"))
    monkeypatch.setattr(command, "check_startup", lambda process: calls.append(f"старт {process}"))
    use(monkeypatch, redis_url)
    drawing(monkeypatch, T, T2)
    fetch(SETVAL)

    def call(*argv: str) -> tuple[int, str, str]:
        return command.main(list(argv)), *capsys.readouterr()

    return call


def test_a600_the_first_admin_is_shown_once_journaled_and_alerted(cli: Run) -> None:
    """A600: пустая база; `user-add a --role admin` — код 0, вывод после фиксации: учётка 42 и `T`
    по разу; «сменить пароль», срок — запись + 72 ч; в базе хеш `T`, самого `T` нет; запись консоли
    «заведение учётки» о `user:42`, время — внутри вызова; одна тревога «новый Админ» без почты."""
    before = datetime.now(UTC)
    result = cli(*ADD_A)
    pairs, hashes = fetch(MADE, before, datetime.now(UTC)), fetch("SELECT password_hash FROM users")
    assert (result, pairs, left()[2]) == (
        SHOWN_A,
        made(42, "a@example.test", "admin", "account_created"),
        [new_admin(42)],
    )
    assert ([verify_password(T, h) for (h,) in hashes], T in str(hashes)) == ([True], False)


def test_a601_the_first_account_must_be_an_admin(cli: Run) -> None:
    """A601 (команда): пустая база; `user-add m --role manager` — «сначала заведите Админа» с
    подсказкой, код 6; учёток, записей и тревог нет."""
    result = cli("user-add", "m@example.test", "--role", "manager")
    assert (result, left()) == ((6, "", FIRST_ADMIN + NL), ([], 0, []))


@pytest.mark.parametrize(
    ("role", "raised"),
    [("admin", [new_admin(43)]), ("manager", []), ("user", [])],
    ids=["admin", "manager", "user"],
)
def test_a602_with_an_admin_each_role_is_added_and_only_admin_raises_the_alert(
    cli: Run, password_hash: str, role: str, raised: list[list[str]]
) -> None:
    """A602: есть Админ `a` (учётка 42); `user-add n` с ролью — случай на каждую: код 0, у учётки
    43 своя роль, запись одна; тревога «новый Админ» — только у `admin`."""
    fetch(SEED, "a@example.test", password_hash, "admin")
    result = cli("user-add", "n@example.test", "--role", role)
    both = [A, ("n@example.test", role)]
    assert (result, left()) == ((0, printed(ADDED, 43, role, T), ""), (both, 1, raised))


def test_a603_the_email_from_the_command_line_is_stored_trimmed_in_lower_case(cli: Run) -> None:
    """A603 (команда): `user-add "  A@Example.TEST " --role admin` — код 0, почта в базе —
    `a@example.test`."""
    assert (cli("user-add", "  A@Example.TEST ", "--role", "admin"), left()[0]) == (SHOWN_A, [A])


def test_a604_a_taken_email_is_refused_with_its_code(cli: Run, password_hash: str) -> None:
    """A604 (команда): есть `a` Админом; `user-add A@EXAMPLE.TEST --role user` — «почта занята» с
    подсказкой, код 4; учётка одна, роль прежняя, записи и тревоги нет."""
    fetch(SEED, "a@example.test", password_hash, "admin")
    result = cli("user-add", "A@EXAMPLE.TEST", "--role", "user")
    assert (result, left()) == ((4, "", TAKEN + NL), ([A], 0, []))


def test_a605_without_a_role_the_parser_refuses_with_code_2_naming_the_roles(
    cli: Run, calls: list[str]
) -> None:
    """A605: `user-add a` без `--role` — отказ разбора, код 2, раньше журналов и проверки старта;
    использование в потоке ошибок называет три роли; свои коды команды — 3–6, ни один не 2."""
    code, out, err = cli("user-add", "a@example.test")
    codes = {accounts.BadEmail: 3, accounts.EmailTaken: 4, accounts.NoAccount: 5}
    codes |= {accounts.FirstAdminRequired: 6}
    found = (code, out, err.splitlines()[-1:], "{admin,manager,user}" in err, calls, command.CODES)
    assert found == (2, "", [REQUIRED], True, [], codes)


#: Справка команды целиком при ширине терминала 80 (L124): описание верхнего разбора называет три
#: роли значением и словом, подкоманды — своими строками.
#: Снято на Python 3.12: argparse другой версии пишет справку иначе — литерал переснять.
HELP_80 = (
    "usage: python -m ai_geo_audit.accounts [-h] команда ...\n"
    "\n"
    "Учётки на сервере: заведение и сброс пароля. Роли: admin — Админ, manager —\n"
    "Руководитель, user — Юзер.\n"
    "\n"
    "positional arguments:\n"
    "  команда\n"
    "    user-add    завести учётку с ролью и выдать разовый пароль\n"
    "    user-reset  выдать учётке новый разовый пароль\n"
    "\n"
    "options:\n"
    "  -h, --help    show this help message and exit\n"
)


def test_the_help_names_the_three_roles_with_code_0(capsys: Cap, monkeypatch: MP) -> None:
    """Без номера (L344, L124): `--help` — код 0, справка в вывод целиком, поток ошибок пуст;
    описание верхнего разбора называет три роли значением и словом — их сверит шаг оракула стека:
    общий `--help` подкоманд не раскрывает. Переносы строк справки — по ширине терминала: ширина
    закреплена (`COLUMNS`), вывод сверяется литералом целиком."""
    monkeypatch.setenv("COLUMNS", "80")
    code = command.main(["--help"])
    out, err = capsys.readouterr()
    assert (code, out, err) == (0, HELP_80, "")


@pytest.mark.parametrize("raw", list(NOT_EMAILS.values()), ids=list(NOT_EMAILS))
def test_a606_a_bad_email_is_refused_with_its_code(cli: Run, raw: str) -> None:
    """A606 (команда): `user-add не-почта --role admin` и почта из 255 знаков — «негодная почта» с
    подсказкой, код 3; введённой почты в выводе нет; учётки нет."""
    result = cli("user-add", raw, "--role", "admin")
    assert (result, left()) == ((3, "", BAD_EMAIL + NL), ([], 0, []))


def test_an_ascii_email_without_at_is_refused_with_its_own_code(cli: Run) -> None:
    """Без номера (форма почты при ASCII): `user-add a.example.test --role admin` — «негодная
    почта», свой код 3, а не общий сбой с кодом 1: без проверки ровно одной «@» разбор почты падал
    бы на распаковке; учётки нет."""
    result = cli("user-add", "a.example.test", "--role", "admin")
    assert (result, left()) == ((3, "", BAD_EMAIL + NL), ([], 0, []))


def test_a607_a_reset_shows_the_new_password_once_and_journals_it(
    cli: Run, monkeypatch: MP, password_hash: str
) -> None:
    """A607 (команда): есть `u` (учётка 42) с паролем `P`; `user-reset u` — код 0, сброс учётки
    42 и `T2` по разу; хеш — `T2`; «сменить пароль», срок заново — запись + 72 ч; запись консоли
    «сброс пароля», время — внутри вызова."""
    fetch(SEED, "u@example.test", password_hash, "user")
    drawing(monkeypatch, T2)
    before = datetime.now(UTC)
    result = cli("user-reset", "u@example.test")
    pairs, hashes = fetch(MADE, before, datetime.now(UTC)), fetch("SELECT password_hash FROM users")
    assert (result, pairs, [verify_password(T2, h) for (h,) in hashes]) == (
        (0, printed(RESET, 42, "user", T2), ""),
        made(42, "u@example.test", "user", "password_reset"),
        [True],
    )


def test_a608_a_reset_of_a_missing_account_is_refused_with_its_code(
    cli: Run, redis_url: str
) -> None:
    """A608: пустая база; `user-reset x` — «учётки нет» с подсказкой, код 5, записей нет; так же —
    подпроцессом `python -m`: класс отказа ядра ловится и там (L123)."""
    refused = (5, "", NO_ACCOUNT + NL)
    assert (cli("user-reset", "x@example.test"), left()) == (refused, ([], 0, []))
    env = process_env(DATABASE_URL=dbtools.own_url(), REDIS_URL=redis_url)
    ran = run(["-m", MODULE, "user-reset", "x@example.test"], env)
    assert (ran.returncode, ran.stdout, ran.stderr) == refused


def test_a612_the_passwords_are_in_no_log_record_argument_or_entry(cli: Run, caplog: Log) -> None:
    """A612: `user-add` и `user-reset` под перехватом логгера с уровня DEBUG — `T` и `T2` по разу в
    выводе своих команд; ни в записях лога с аргументами, ни в аргументах процесса, ни в журнале,
    ни в исходящих их нет."""
    caplog.set_level(logging.DEBUG)
    shown = [cli(*ADD_A)[1].count(T), cli("user-reset", "a@example.test")[1].count(T2)]
    seen = [*(repr(vars(r)) for r in caplog.records), *sys.argv, *sys.orig_argv, str(left())]
    seen.append(str(fetch("SELECT * FROM audit_log")))
    assert (shown, [p for p in (T, T2) if any(p in s for s in seen)]) == ([1, 1], [])


@pytest.mark.parametrize("case", list(DRAWS), ids=list(DRAWS))
def test_a613_a_weak_draw_gives_way_up_to_three_draws(cli: Run, monkeypatch: MP, case: str) -> None:
    """A613 (команда): почта `veter@example.test`; подменный генератор — пароль со словом «veter»,
    затем годный: напечатан второй, учётка заведена, код 0; три негодных подряд — сбой, код 1,
    отказ словами, пароль не напечатан, ни учётки, ни записи, ни тревоги."""
    draws, result, after = DRAWS[case]
    drawing(monkeypatch, *draws)
    assert (cli("user-add", "veter@example.test", "--role", "admin"), left()) == (result, after)


def test_a_bad_setting_at_import_is_refused_in_words_with_code_1() -> None:
    """Без номера (покрытие изменённого): негодная настройка при импорте команды — код 1, отказ
    словами с именем переменной, как у прочих команд; `Traceback` и введённого значения в выводе
    нет (L29, L30)."""
    bad = "not-an-environment"
    done = run(["-m", MODULE, "--help"], process_env(APP_ENV=bad))
    text = done.stdout + done.stderr
    assert done.returncode == 1, text
    assert "Процесс «accounts» не стартует" in text and "APP_ENV" in text
    assert "Traceback" not in text and bad not in text


def test_a615_the_startup_check_of_accounts_wants_the_app_role(monkeypatch: MP) -> None:
    """A615, проверка старта: в бою у процесса `accounts` адрес базы с ролью миграций — причина
    «нужна audit_app»; подпроцессом `python -m` — код 1, отказ целиком в поток ошибок, до базы;
    пароля адреса в нём нет."""
    env = {"DATABASE_URL": db(LONG), "REDIS_URL": queue(LONG)}
    why = "в адресе чужая роль базы — нужна audit_app"
    assert prod(monkeypatch, "accounts", **env) == [sc.Problem("DATABASE_URL", why)]
    ran = run(["-m", MODULE, *ADD_A], process_env(APP_ENV="prod", **env))
    head = "Процесс «accounts» не стартует в боевом режиме:"
    refused = (1, "", f"{head}{NL}  DATABASE_URL — {why}{NL}")
    assert (ran.returncode, ran.stdout, ran.stderr) == refused


@pytest.mark.parametrize("missing", ["DATABASE_URL", "REDIS_URL"])
def test_the_startup_check_of_accounts_names_a_missing_address(
    monkeypatch: MP, missing: str
) -> None:
    """Без номера (план, срез 2; L136, L138): в бою процессу `accounts` нужны адреса базы и
    очереди, оба — из списка api: нового входа compose нет; без одного — причина ровно у него,
    целиком."""
    env = {"DATABASE_URL": db(LONG, user="audit_app"), "REDIS_URL": queue(LONG)}
    del env[missing]
    explicit = "в бою задаётся явно: умолчание ведёт на машину разработчика"
    assert prod(monkeypatch, "accounts", **env) == [sc.Problem(missing, explicit)]
    assert sc.required("accounts") <= sc.required("api")


def test_a616_without_the_outbox_the_admin_is_added_with_code_0(
    cli: Run, monkeypatch: MP, caplog: Log
) -> None:
    """A616: исходящие недоступны — адрес Redis команды на закрытый порт; `user-add a --role
    admin` — учётка заведена, `T` напечатан, код 0; одна строка ERROR «ТРЕВОГА НЕ ПОСТАВЛЕНА» —
    её пишет `queue_alert`; в исходящих теста пусто."""
    use(monkeypatch, redis_fakes.url(redis_fakes.closed_port()))
    result = cli(*ADD_A)
    assert (result, left(), errors(caplog)) == (SHOWN_A, ([A], 1, []), [NOT_QUEUED])


def test_the_entry_sets_logs_hooks_and_the_startup_check_before_the_action(
    cli: Run, calls: list[str], monkeypatch: MP, capsys: Cap
) -> None:
    """Без номера (L55, L332): журналы, крючки процесса и проверка старта процесса `accounts` — по
    порядку и до выдачи разового пароля; тревога — после его вывода."""

    def queued(*args: object, **kwargs: object) -> bool:
        calls.append(f"тревога, пароль выведен: {T in capsys.readouterr().out}")
        return True

    monkeypatch.setattr(accounts, "draw", lambda: calls.append("выдача") or T)
    monkeypatch.setattr(alerts, "queue_alert", queued)
    steps = ["журналы", "крючки", "старт accounts", "выдача", "тревога, пароль выведен: True"]
    assert (cli(*ADD_A)[0], calls) == (0, steps)


@pytest.mark.parametrize("case", list(AROUND), ids=list(AROUND))
def test_failures_around_the_commit(cli: Run, monkeypatch: MP, caplog: Log, case: str) -> None:
    """Без номера (L205; план, «Test / eval strategy»): фиксация не прошла — код 1, общий отказ,
    ни пароля, ни учётки, ни тревоги; после фиксации бросила уборка — вывод, тревога и код 0 те
    же, строка ERROR; вывод строк не принял — «пароль не показан» и сброс, код 1, тревога есть."""
    (target, name, value), result, after, logged = AROUND[case]
    with monkeypatch.context() as patch:
        patch.setattr(target, name, value)
        got = cli(*ADD_A)
    assert (got, left(), errors(caplog)) == (result, after, logged)


def test_a_reset_whose_output_fails_says_so_in_its_own_words(cli: Run, monkeypatch: MP) -> None:
    """Без номера (L205): сброс — вывод строк не принял: «пароль сброшен, новый не показан» и шаг
    сброса, код 1 — слова сброса, а не заведения."""
    assert cli(*ADD_A)[0] == 0
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", Closed())
        got = cli("user-reset", "a@example.test")
    assert got == (1, "", NOT_SHOWN_RESET + NL)


def test_a_cleanup_failure_after_a_refusal_keeps_the_refusal(
    cli: Run, monkeypatch: MP, caplog: Log
) -> None:
    """Без номера (L118, L205): почта занята, а уборка движка после отказа бросила — отказ и его код
    те же («почта занята», 4), сбой уборки — строкой ERROR с типом, без текста."""
    assert cli(*ADD_A)[0] == 0
    with monkeypatch.context() as patch:
        patch.setattr(AsyncEngine, "dispose", failed_cleanup)
        got = cli(*ADD_A)
    assert (got, errors(caplog)) == ((4, "", TAKEN + NL), [CLEANUP_REFUSED])


#: Окно попыток Ч1.8б — умолчания спеки; адреса из документации (RFC 5737).
LIMITS = LoginSettings(attempts_limit=10, window_seconds=60)
AD1, AD2, U = "203.0.113.7", "198.51.100.2", "u@example.test"
WINDOW_LEFT = "окно попыток входа не снято, Redis не ответил — окно попыток сойдёт само"


async def _signed_in(redis: str, email: str, password: str, address: str) -> str:
    engine, client = build_engine("test", url=dbtools.own_url()), attempts.redis_client(redis)
    try:
        now = datetime.now(UTC)
        await login.login(engine, client, email, password, address, now=now, limits=LIMITS)
    except TooManyAttempts:
        return "предел"
    except LoginRefused:
        return "отказ"
    finally:
        await client.aclose()
        await engine.dispose()
    return "вход"


def signed_in(redis: str, email: str, password: str, address: str) -> str:
    """Попытка входа своим движком и клиентом вне цикла команды: «вход», «отказ» или «предел»."""
    return asyncio.run(_signed_in(redis, email, password, address))


def test_a637_a_reset_clears_the_email_window(
    cli: Run, monkeypatch: MP, redis_url: str, password_hash: str
) -> None:
    """A637: 10 неудач по `u` с `Ад1` — окно почты полно; `user-reset u` — неудачи подряд 0;
    `login(u, T2, Ад2)` — вход удачен: ключ почты снят."""
    fetch(SEED, U, password_hash, "user")
    assert [signed_in(redis_url, U, "неверный", AD1) for _ in range(10)] == ["отказ"] * 10
    assert signed_in(redis_url, U, "неверный", AD2) == "предел"
    drawing(monkeypatch, T2)
    assert cli("user-reset", U) == (0, printed(RESET, 42, "user", T2), "")
    assert fetch("SELECT failed_in_row FROM users") == [(0,)]
    assert signed_in(redis_url, U, T2, AD2) == "вход"


def test_a_reset_by_a_variant_of_the_email_clears_its_window(
    cli: Run, monkeypatch: MP, redis_url: str, password_hash: str
) -> None:
    """Без номера (правило почты Ч1.8): 10 неудач по `u` с `Ад1` — окно почты полно;
    `user-reset " U@EXAMPLE.TEST "` — та же учётка, окно `u` снято: `login(u, T2, Ад2)` — вход."""
    fetch(SEED, U, password_hash, "user")
    assert [signed_in(redis_url, U, "неверный", AD1) for _ in range(10)] == ["отказ"] * 10
    drawing(monkeypatch, T2)
    assert cli("user-reset", " U@EXAMPLE.TEST ") == (0, printed(RESET, 42, "user", T2), "")
    assert signed_in(redis_url, U, T2, AD2) == "вход"


def test_a637_without_redis_the_reset_is_done_and_the_window_is_left(
    cli: Run, password_hash: str
) -> None:
    """A637, второй случай: Redis недоступен; `user-reset u` подпроцессом `python -m` — новый
    пароль напечатан, код 0, неудачи подряд — 0; в потоке ошибок — «окно попыток сойдёт само»."""
    fetch(SEED, U, password_hash, "user")
    fetch("UPDATE users SET failed_in_row = 10")
    closed = redis_fakes.url(redis_fakes.closed_port())
    env = process_env(DATABASE_URL=dbtools.own_url(), REDIS_URL=closed)
    ran = run(["-m", MODULE, "user-reset", U], env)
    head = f"{RESET}: user:42, роль user{NL}разовый пароль: "
    assert (ran.returncode, ran.stdout.startswith(head), ran.stderr.splitlines()) == (
        0,
        True,
        [WINDOW_LEFT],
    )
    assert fetch("SELECT failed_in_row FROM users") == [(0,)]
