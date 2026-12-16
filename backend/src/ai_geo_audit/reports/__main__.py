"""`python -m ai_geo_audit.reports rebuild <номер аудита>` — новая версия файла отчёта у «готов».

Зовут в контейнере worker командой `docker compose exec`: база, правило оценки и стоп-лист — его
окружением, поэтому и проверка старта — процесса `worker`. Код 0 — версия готова; 1 — версия
записана, но не выпущена; 2 — отказ словами или негодный вызов; 3 — сбой: версии нет, в поток ошибок
— класс исключения без его текста. Подробность причины (номер строки стоп-листа) — строкой ERROR
журнала. Негодную настройку вход ловит вокруг импорта, как у прочих команд.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from ai_geo_audit.refusal import invalid_settings

try:
    from ai_geo_audit.audits.domain import AuditRefusedError
    from ai_geo_audit.config.startup_checks import ConfigError, check_startup
    from ai_geo_audit.logs.setup import guard_process, setup_logging
    from ai_geo_audit.reports.assemble import NOT_OUT, Assembled, log
    from ai_geo_audit.reports.rebuild import RebuildRefusedError, rebuild
    from ai_geo_audit.storage import build_engine
except ValidationError as invalid:
    raise SystemExit(invalid_settings("reports", invalid)) from None

PROG = "python -m ai_geo_audit.reports"
READY, WITHHELD, REFUSED, FAILED = 0, 1, 2, 3
_READY = "версия {}: готов — {}, {} байт\n"
_WITHHELD = "версия {}: не выпущен — {}\n"
_FAILED = "сбой {} — версия не записана, повторите команду\n"


def parser() -> argparse.ArgumentParser:
    """Разбор вызова."""
    top = argparse.ArgumentParser(prog=PROG, description="Файлы отчётов на сервере.")
    verbs = top.add_subparsers(dest="verb", required=True, metavar="команда")
    verb = verbs.add_parser("rebuild", help="собрать новую версию файла законченного аудита")
    verb.add_argument("audit", type=int, metavar="номер", help="номер аудита")
    return top


def main(argv: Sequence[str]) -> int:
    """Разбор — до журналов и базы; итог — код выхода."""
    try:
        call = parser().parse_args(argv)
    except SystemExit as stop:  # `--help` — код 0, отказ разбора — 2: текст напечатал argparse
        return READY if stop.code == 0 else REFUSED
    setup_logging()
    guard_process()
    try:
        check_startup("worker")
        file = asyncio.run(_rebuilt(call.audit))
    except (ConfigError, AuditRefusedError, RebuildRefusedError) as refusal:
        sys.stderr.write(f"{refusal}\n")
        return REFUSED
    except Exception as failure:  # silent-ok: сбой — строкой со своим классом, без текста
        sys.stderr.write(_FAILED.format(type(failure).__name__))
        return FAILED
    if file.body is None:
        log.error(NOT_OUT, call.audit, file.version, file.detail)
        sys.stdout.write(_WITHHELD.format(file.version, file.reason))
        return WITHHELD
    sys.stdout.write(_READY.format(file.version, file.name, len(file.body)))
    return READY


async def _rebuilt(audit_id: int) -> Assembled:
    """Пересборка в своём движке без пула."""
    engine = build_engine("reports")
    try:
        return await rebuild(engine, audit_id)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
