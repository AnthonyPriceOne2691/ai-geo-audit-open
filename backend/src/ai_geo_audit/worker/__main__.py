"""`python -m ai_geo_audit.worker`: журналы и крючки процесса, проверка старта, проверка очереди,
затем воркер. Отказы входа — словами, без трассировки, значений и адреса, как у `api/__main__.py`:
негодная настройка ловится на импорте конфига, недостающая в бою — проверкой старта, молчащая
очередь — своей проверкой со сроком (A501).
"""

from __future__ import annotations

import logging

from pydantic import ValidationError

from ai_geo_audit.refusal import invalid_settings

try:
    from ai_geo_audit import config
    from ai_geo_audit.config.startup_checks import ConfigError, check_startup
    from ai_geo_audit.logs.setup import guard_process, setup_logging
    from ai_geo_audit.reports import setting
    from ai_geo_audit.worker import service, wall
except ValidationError as invalid:
    raise SystemExit(invalid_settings("worker", invalid)) from None


log = logging.getLogger("ai_geo_audit.worker")

NO_FILES = "REPORT_STOPLIST_FILE: %s — файлы отчётов не выйдут"


def main() -> None:
    """Журналы и крючки — до проверки старта, проверка очереди — до воркера. Проба стены хоста
    (Ч4.1в) — после очереди: её тревога ложится туда. Главный процесс к базе не ходит. Негодный
    стоп-лист — строкой предупреждения: воркер работает и без него."""
    setup_logging()
    guard_process()
    try:
        check_startup("worker")
    except ConfigError as refusal:
        raise SystemExit(str(refusal)) from None
    if (problem := setting.problem()) is not None:
        log.warning(NO_FILES, problem)
    url = config.storage.redis_url.get_secret_value()
    if (problem := service.check_queue(url)) is not None:
        raise SystemExit(f"воркер: очередь не ответила — {problem}")
    wall.check_at_start()
    service.run(url, config.worker.name_file)


if __name__ == "__main__":
    main()
