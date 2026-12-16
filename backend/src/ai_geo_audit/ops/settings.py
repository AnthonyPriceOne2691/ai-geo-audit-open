"""`python -m ai_geo_audit.ops.settings` — настройки и ключи на сервере (Ч1.12б): `set <имя>` пишет
настройку значением JSON из потока ввода, `rekey` перешифровывает ключи сервисов первой строкой
файла мастер-ключа. Зовут в контейнере api командой `docker compose exec -T`.

`set` — без знака правки: команда чинит и негодное в базе. `rekey` — одной фиксацией все строки, чей
мастер-ключ не текущий; повтор безопасен. Строка с именем вне реестра, что не открылась, названа, но
на код не влияет: вписать её заново негде, и читать её некому.

Код 0 — сделано; 1 — сбой, замка не дождались; 2 — отказ разбора (argparse); 3 — имя или значение не
годится; 4 — не открылся ключ реестра: остальные перешифрованы, прежнюю строку файла не снимать.
Порядок — как у `accounts`: разбор — до журналов и базы; журналы и крючки — до работы; проверка
старта api; действие с записью журнала от консоли — одной фиксацией в своём движке; вывод — после
неё. Сбой — тип без текста исключения: в тексте бывают значения. Сбой вывода — тоже код 1: повтор
обеих команд ничего не портит. Негодную настройку процесса вход ловит вокруг импорта.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Final

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_geo_audit.refusal import invalid_settings

try:
    from ai_geo_audit.access import journal
    from ai_geo_audit.access.models import JournalAction
    from ai_geo_audit.config.startup_checks import ConfigError, check_startup
    from ai_geo_audit.logs.setup import guard_process, setup_logging
    from ai_geo_audit.settings import changes, registry
    from ai_geo_audit.settings.values import SettingRefused
    from ai_geo_audit.storage import build_engine, session_scope
except ValidationError as invalid:
    raise SystemExit(invalid_settings("api", invalid)) from None

PROG: Final = "python -m ai_geo_audit.ops.settings"
REFUSED: Final = 3
UNREADABLE: Final = 4
NOT_JSON: Final = "значение — JSON из потока ввода: число, список пар или объект"
BUSY: Final = "настройки и ключи сейчас пишет другая правка: ждали {} с — повторите команду"
FAILED: Final = "сбой {} — проверьте и повторите команду"
LOST: Final = "{} — не открылся: верните прежнюю строку в файл или впишите ключ заново"
FOREIGN: Final = "{} — не открылся: сервис этот ключ не берёт"
#: Итог действия: код и строки вывода.
Outcome = tuple[int, list[str]]


def parser() -> argparse.ArgumentParser:
    """Разбор вызова: значение настройки — только потоком ввода, в аргументах его нет."""
    top = argparse.ArgumentParser(
        prog=PROG,
        description="Настройки и ключи на сервере: запись настройки и смена мастер-ключа.",
    )
    verbs = top.add_subparsers(dest="verb", required=True, metavar="команда")
    put = verbs.add_parser("set", help="записать настройку: значение — JSON из потока ввода")
    put.add_argument("name", metavar="имя")
    verbs.add_parser("rekey", help="перешифровать ключи первой строкой файла мастер-ключа")
    return top


def main(argv: Sequence[str]) -> int:
    """`set` или `rekey`: разбор, журналы и крючки, проверка старта, действие, вывод; итог — код."""
    try:
        call = parser().parse_args(argv)
    except SystemExit as stop:  # `--help` — код 0, отказ разбора — 2: текст напечатал argparse
        return 0 if stop.code == 0 else 2
    setup_logging()
    guard_process()
    try:
        check_startup("api")
        work = rekeyed if call.verb == "rekey" else writing(call.name, given())
        code, lines = asyncio.run(committed(work))
        sys.stdout.write("".join(f"{line}\n" for line in lines))
        sys.stdout.flush()
    except ConfigError as refusal:
        return refused(str(refusal), 1)
    except SettingRefused as refusal:
        return refused(str(refusal), REFUSED)
    except Exception as failure:  # silent-ok: сбой — строкой со своим типом, без текста
        if changes.waited_out(failure):
            return refused(BUSY.format(changes.LOCK_WAIT_SECONDS), 1)
        return refused(FAILED.format(type(failure).__name__), 1)
    return code


def refused(text: str, code: int) -> int:
    """Слова отказа — в поток ошибок; итог — код."""
    sys.stderr.write(f"{text}\n")
    return code


def given() -> object:
    """Значение из потока ввода; не JSON и пустой ввод — отказ значения, без введённого."""
    try:
        return json.loads(sys.stdin.read())
    except ValueError:
        raise SettingRefused(NOT_JSON) from None


async def committed(work: Callable[[AsyncSession], Awaitable[Outcome]]) -> Outcome:
    """Действие одной фиксацией в своём движке."""
    engine = build_engine("api")
    try:
        async with session_scope(engine) as session:
            return await work(session)
    finally:
        await engine.dispose()


def writing(name: str, value: object) -> Callable[[AsyncSession], Awaitable[Outcome]]:
    """Запись настройки `name`; то же значение — без записи и без строки журнала."""

    async def work(session: AsyncSession) -> Outcome:
        done = await changes.overwrite_setting(session, name, value)
        if done.written:
            subject = journal.setting(name)
            await note(session, JournalAction.setting_changed, subject, done.details())
        return 0, [said(done)]

    return work


async def rekeyed(session: AsyncSession) -> Outcome:
    """Перешифровка: счёт и имена тех, что не открылись; код 4 — среди них есть ключ реестра."""
    done = await changes.rekey(session)
    if done.done:
        await note(session, JournalAction.keys_rekeyed, None, done.details())
    count = f"перешифровано {len(done.done)}, уже текущим {done.current}"
    lines = [f"мастер-ключ {done.master_id}: {count}, не открылись {len(done.lost)}"]
    lines += [LOST.format(spec.word) for spec in done.lost]
    lines += [FOREIGN.format(name) for name in done.foreign]
    return UNREADABLE if done.lost else 0, lines


async def note(
    session: AsyncSession, action: JournalAction, subject: str | None, details: dict[str, object]
) -> None:
    """Запись журнала от консоли — в транзакции действия."""
    now = datetime.now(UTC)
    await journal.write(
        session, at=now, author=journal.CONSOLE, action=action, subject=subject, details=details
    )


def said(done: changes.SettingChange) -> str:
    """Строка вывода `set`: слово настройки, «было → стало» и версия; у списка — числа пар."""
    spec = registry.setting(done.name)
    assert spec is not None
    tail = f"версия {done.after.version}"
    if not done.written:
        return f"{spec.word}: без изменений; {tail}"
    was = None if done.before is None else done.before.value
    now = done.after.value
    if not isinstance(now, list):
        return f"{spec.word}: {'было негодное' if was is None else was} → {now}; {tail}"
    start = f"было {len(was)} пар" if isinstance(was, list) else "было негодное"
    added, removed = map(len, done.moved())
    return f"{spec.word}: {start}, стало {len(now)} — прибыло {added}, убыло {removed}; {tail}"


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
