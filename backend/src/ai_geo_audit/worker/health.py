"""Здоровье воркера (Ч3.2а, A506; Ч3.2б, A512): `python -m ai_geo_audit.worker.health` — воркер этой
жизни процесса зарегистрирован в очереди договора, и его признак жизни свежий; иначе код 1 и одна
строка без адреса и пароля. Имя воркера — из файла имени, его пишет вход до `work()` (с8): свежая
регистрация того же hostname от прежней жизни копии — не довод (L331). Проба делает то, что
потребитель (L149): читает регистрацию и признак жизни, а не `PING`. Разбор — функции, их зовут
тесты в процессе (L175); запрос — свой клиент без повторов, общий срок держит поток-демон и `join`
от вызова, а не предел сокета (L83, L148).
"""

from __future__ import annotations

import datetime
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import cast

from pydantic import ValidationError
from redis import Redis
from redis.exceptions import RedisError
from rq.utils import now, utcparse
from rq.worker import Worker
from rq.worker_registration import WORKERS_BY_QUEUE_KEY

from ai_geo_audit.queue.contract import QUEUE_NAME
from ai_geo_audit.refusal import invalid_settings

try:
    from ai_geo_audit import config
except ValidationError as invalid:
    raise SystemExit(invalid_settings("worker", invalid)) from None

#: Порог свежести признака жизни: вдвое реже самого редкого признака — страж A506 (7) держит
#: признак в простое и под задачей не реже раза в 60 с (т[М]1).
FRESHNESS_SECONDS = 120
#: Общий срок команды от вызова (A506 (5)).
HEALTH_SECONDS = 5
NOT_REGISTERED = f"воркер не зарегистрирован в очереди {QUEUE_NAME}"
STALE = f"признак жизни воркера старше {FRESHNESS_SECONDS} с"
NO_QUEUE = "очередь не ответила"


def read_name(path: Path) -> str | None:
    """Имя воркера этой жизни из файла имени; файла нет или он не читается — None."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def registration(client: Redis, name: str) -> dict[bytes, bytes]:
    """Регистрация воркера `name` в реестре очереди договора — поля его ключа rq; ключа нет в
    реестре или его срок истёк — пусто. Клиент без `decode_responses`: ключи и значения — байты."""
    key = Worker.redis_worker_namespace_prefix + name
    if not client.sismember(WORKERS_BY_QUEUE_KEY % QUEUE_NAME, key):
        return {}
    return cast("dict[bytes, bytes]", client.hgetall(key))


def heartbeat(registration: Mapping[bytes, bytes]) -> datetime.datetime | None:
    """Последний признак жизни регистрации; поля нет или оно не разбирается — None."""
    try:
        return utcparse(registration[b"last_heartbeat"].decode())
    except (KeyError, UnicodeDecodeError, ValueError):
        return None


def verdict(found: Mapping[bytes, bytes], at: datetime.datetime) -> str | None:
    """None — регистрация есть, смерти в ней нет и признак жизни на момент `at` не старше порога;
    иначе причина одной строкой."""
    if not found or b"death" in found:
        return NOT_REGISTERED
    beat = heartbeat(found)
    if beat is None or at - beat > datetime.timedelta(seconds=FRESHNESS_SECONDS):
        return STALE
    return None


def _probe(url: str, name: str, found: list[str | None]) -> None:
    """Запрос и разбор — в потоке `check`. Клиент из `from_url` без `retry`: у его соединения
    `Retry(NoBackoff(), 0)` (decisions, L147); сбой клиента — «очередь не ответила»."""
    try:
        client = Redis.from_url(url)
    except ValueError:
        found.append(NO_QUEUE)
        return
    try:
        found.append(verdict(registration(client, name), now()))
    except RedisError:
        found.append(NO_QUEUE)
    finally:
        client.close()


def check(url: str, name_file: Path) -> str | None:
    """Причина нездоровья воркера этой жизни или None — не дольше `HEALTH_SECONDS` от вызова:
    поток-демон, который не ответил к сроку, — «очередь не ответила». Файла имени нет — вход этой
    жизни имя не записал: «не зарегистрирован» без запроса к очереди."""
    name = read_name(name_file)
    if name is None:
        return NOT_REGISTERED
    found: list[str | None] = []
    probe = threading.Thread(target=_probe, args=(url, name, found), daemon=True)
    probe.start()
    probe.join(HEALTH_SECONDS)
    return found[0] if found else NO_QUEUE


def main() -> None:
    """Здоров — код 0 без вывода; иначе код 1 и одна строка причины."""
    problem = check(config.storage.redis_url.get_secret_value(), config.worker.name_file)
    if problem is not None:
        raise SystemExit(problem)


if __name__ == "__main__":
    main()
