"""`python -m ai_geo_audit.accounts` — учётки на сервере: `user-add <почта> --role <роль>` заводит
учётку, `user-reset <почта>` выдаёт ей новый разовый пароль. Зовут в контейнере api командой
`docker compose exec`.

Код 0 — сделано: в вывод две строки — что сделано (`user:<id>`, роль) и разовый пароль; 1 — сбой;
2 — отказ разбора (argparse); 3–6 — свои отказы (`CODES`): слова ядра с подсказкой «что делать» в
поток ошибок (L36). Порядок: разбор — до журналов и базы (A605); журналы и крючки — до работы (L54,
L55); проверка старта процесса `accounts`; действие — одной фиксацией в своём движке
(`build_engine`: параметры запроса в отказ базы не попадают); вывод — после фиксации; тревога
«новый Админ» — после вывода, вне цикла событий (L148). Пароль — только в вывод: ни в лог, ни в
аргументы, ни в журнал (A612). `user-reset` после вывода снимает окно попыток входа почты той же
функцией ключа, что у входа; Redis не ответил — в поток ошибок «окно попыток сойдёт само», код тот
же: сброс в базе уже зафиксирован.

Сбой после фиксации пароль не теряет (L205): сбой уборки движка — строкой ERROR при том же коде 0;
вывод не принял строк — «пароль не показан» и сброс, код 1; общий сбой — тип без текста исключения
(L118) и без «не заведена»: шага сбоя он не знает. Негодную настройку вход ловит вокруг импорта
(L30); классы отказа — в `access.accounts`: под `python -m` модуль исполняется как `__main__`
(L123)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_geo_audit.refusal import invalid_settings

try:
    from ai_geo_audit import alerts, config
    from ai_geo_audit.access import accounts, attempts, journal
    from ai_geo_audit.access.models import JournalAction, User
    from ai_geo_audit.access.refusals import LoginUnavailable
    from ai_geo_audit.access.rights import ROLE_WORDS, Role
    from ai_geo_audit.config.startup_checks import ConfigError, check_startup
    from ai_geo_audit.logs.setup import guard_process, setup_logging
    from ai_geo_audit.storage import build_engine, session_scope
except ValidationError as invalid:
    raise SystemExit(invalid_settings("accounts", invalid)) from None

PROG = "python -m ai_geo_audit.accounts"
#: Свои коды отказов — таблицей «исключение → код» (L200): 0 — сделано, 1 — сбой, 2 — отказ
#: разбора argparse (A605); своего кода 2 нет.
CODES: dict[type[accounts.AccountError], int] = {
    accounts.BadEmail: 3,
    accounts.EmailTaken: 4,
    accounts.NoAccount: 5,
    accounts.FirstAdminRequired: 6,
}
#: «Что делать» к словам отказа ядра (L36); разовый пароль не выдан — сбой, код 1.
_HINTS: dict[type[accounts.AccountError], str] = {
    accounts.BadEmail: f"нужна почта вида имя@домен латиницей, до {accounts.MAX_EMAIL} знаков",
    accounts.EmailTaken: "новый разовый пароль этой учётке: user-reset <почта>",
    accounts.NoAccount: "проверьте почту; завести: user-add <почта> --role <роль>",
    accounts.FirstAdminRequired: "первая учётка: user-add <почта> --role admin",
    accounts.OneTimeFailed: "ничего не изменено, повторите команду",
}
#: Общий сбой — тип без текста исключения (L118) и без «не заведена» (L205); вывод не принял
#: строк — у заведения и у сброса свои слова; сбой уборки после фиксации и после отказа — строкой
#: ERROR.
_FAILED = "сбой {} — проверьте учётку, сброс — user-reset"
_NOT_SHOWN = "учётка заведена, пароль не показан — user-reset <почта>"
_NOT_SHOWN_RESET = "пароль сброшен, новый не показан — user-reset <почта>"
_CLEANUP = "сбой уборки %s: %s"
#: Окно попыток почты не снято: Redis не ответил, сброс в базе уже есть.
_WINDOW_LEFT = "окно попыток входа не снято, Redis не ответил — окно попыток сойдёт само"
#: «Что делать» тревоги «новый Админ».
_TODO = "не вы — проверьте, у кого доступ к серверу, и сбросьте пароль этой учётки user-reset"
#: Логгер пакета: под `python -m` имя модуля — `__main__`.
_log = logging.getLogger(__package__)


def parser() -> argparse.ArgumentParser:
    """Разбор вызова. Роли — из `Role`: выбором `--role` и в описании верхнего разбора — общий
    `--help` подкоманд не раскрывает, а оракул стека зовёт именно его (A615)."""
    roles = ", ".join(f"{role} — {ROLE_WORDS[role]}" for role in Role)
    top = argparse.ArgumentParser(
        prog=PROG, description=f"Учётки на сервере: заведение и сброс пароля. Роли: {roles}."
    )
    verbs = top.add_subparsers(dest="verb", required=True, metavar="команда")
    add = verbs.add_parser("user-add", help="завести учётку с ролью и выдать разовый пароль")
    add.add_argument("email", metavar="почта")
    add.add_argument("--role", required=True, choices=[role.value for role in Role], help=roles)
    reset = verbs.add_parser("user-reset", help="выдать учётке новый разовый пароль")
    reset.add_argument("email", metavar="почта")
    return top


def main(argv: Sequence[str]) -> int:
    """`user-add` или `user-reset`: разбор, журналы и крючки, проверка старта, действие, вывод и
    тревога «новый Админ»; итог — код выхода."""
    try:
        call = parser().parse_args(argv)
    except SystemExit as stop:  # `--help` — код 0, отказ разбора — 2: текст напечатал argparse
        return 0 if stop.code == 0 else 2
    role = Role(call.role) if call.verb == "user-add" else None
    setup_logging()
    guard_process()
    try:
        check_startup("accounts")
        user, password = asyncio.run(_act(call.email, role))
    except ConfigError as refusal:
        sys.stderr.write(f"{refusal}\n")
        return 1
    except tuple(_HINTS) as refused:
        sys.stderr.write(f"{refused.text} — {_HINTS[type(refused)]}\n")
        return CODES.get(type(refused), 1)
    except Exception as failure:  # silent-ok: сбой — строкой со своим типом, без текста (L118)
        sys.stderr.write(_FAILED.format(type(failure).__name__) + "\n")
        return 1
    shown = _shown(user, password, added=role is not None)
    if role is None:
        _release(call.email)
    if role is Role.admin:
        _alert(user)
    return 0 if shown else 1


async def _act(email: str, role: Role | None) -> tuple[User, str]:
    """Действие одной фиксацией в своём движке; итог — учётка и разовый пароль. Сбой уборки движка
    — строкой ERROR, а не вместо итога: после отказа или сбоя действия они остаются своими, с
    кодом; после фиксации учётка уже в базе, а разовый пароль ещё не напечатан (L205)."""
    engine = build_engine("accounts")
    try:
        async with session_scope(engine) as session:
            done = await _change(session, email, role)
    except BaseException:
        await _dispose(engine, "после отказа действия")
        raise
    await _dispose(engine, "после фиксации")
    return done


async def _dispose(engine: AsyncEngine, when: str) -> None:
    """Уборка движка; её сбой — строкой ERROR с моментом `when` и типом, без текста (L118)."""
    try:
        await engine.dispose()
    except Exception as failure:  # след — строкой ERROR с типом, без текста (L118)
        _log.error(_CLEANUP, when, type(failure).__name__)


async def _change(session: AsyncSession, email: str, role: Role | None) -> tuple[User, str]:
    """Заведение учётки с ролью или, без роли, сброс пароля — от консоли; время записи и срока
    разового пароля — в момент действия."""
    now = datetime.now(UTC)
    if role is None:
        return await accounts.reset_password(session, email, now=now, author=journal.CONSOLE)
    return await accounts.add_account(session, email, role, now=now, author=journal.CONSOLE)


def _shown(user: User, password: str, *, added: bool) -> bool:
    """Две строки в вывод после фиксации: что сделано — `user:<id>` созданной или найденной учётки
    (L297) и роль — и разовый пароль. Вывод строк не принял — отказ «пароль не показан» с шагом
    сброса: учётка уже в базе (L205); у сброса — свои слова: учётку он не заводил."""
    action = JournalAction.account_created if added else JournalAction.password_reset
    done = f"{journal.WORDS[action]}: {journal.account(user.id)}, роль {user.role}"
    try:
        sys.stdout.write(f"{done}\nразовый пароль: {password}\n")
        sys.stdout.flush()
    except Exception:  # silent-ok: вывод не принял строк — отказ словами ниже, код 1 (L205)
        sys.stderr.write((_NOT_SHOWN if added else _NOT_SHOWN_RESET) + "\n")
        return False
    return True


def _release(email: str) -> None:
    """Снять окно попыток входа почты после сброса и вывода; Redis не ответил — строка в поток
    ошибок, код тот же: сброс в базе уже зафиксирован."""
    try:
        asyncio.run(_forget(email))
    except LoginUnavailable:
        sys.stderr.write(_WINDOW_LEFT + "\n")


async def _forget(email: str) -> None:
    """Снятие окна клиентом входа от `REDIS_URL` процесса; клиент закрыт и при отказе."""
    client = attempts.redis_client(config.storage.redis_url.get_secret_value())
    try:
        await attempts.forget_email(client, attempts.email_key(email))
    finally:
        await client.aclose()


def _alert(user: User) -> None:
    """Тревога «новый Админ» — после вывода, вне цикла событий (L148): учётка, автор и как заведён,
    «что делать»; почты и пароля нет, время ставит `queue_alert`. Не поставлена — строку ERROR
    пишет она же, код команды тот же (A616)."""
    lines = [f"Учётка: {journal.account(user.id)}", f"Автор: {journal.CONSOLE}"]
    alerts.queue_alert("ВНИМАНИЕ", "новый Админ", [*lines, "Заведён командой на сервере"], _TODO)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
