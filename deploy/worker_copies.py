"""Копии сервисов для скрипта выката: число копий worker и запас его роста — ключи файла сервера,
что задаёт владелец; наложение копий для compose; предел ожидания `up --wait` по копиям; копии
сервисов итогового конфига, метки копий и их здоровье. Только стандартная библиотека.

Скрипт `deploy.py` берёт модуль из своей папки: `python3 -I` папку скрипта в путь импорта не
кладёт, скрипт дописывает её в конец пути сам. Вид отказа скрипта — здесь: функции копий
отказывают им же, а модуль скрипт не грузит.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any, Protocol


class RefusedError(Exception):
    """Отказ словами: причина и что делать; в тексте только имена и числа, без значений."""

    reported = False


#: Копии worker — ключ файла сервера (блок «сервер», «задаёт владелец»): выкат пишет из него
#: наложение копий, в основном файле compose числа копий нет.
COPIES_KEY = "AUDIT_PARALLEL_DEFAULT"
#: Запас роста worker — ключ файла сервера: доводом правил `--prod` (`--growth`) пулы базы
#: считаются на предел роста, а не только на копии.
GROWTH_KEY = "AUDIT_PARALLEL_MAX"
#: Ключи параметров аудита в блоке «сервер»: числа и списки чисел, не секреты — в журналах они
#: встречаются законно, поиск их не ищет.
AUDIT_KEYS = (
    "AUDIT_PAGE_LIMITS",
    "AUDIT_PAGE_LIMIT_DEFAULT",
    "AUDIT_PRIORITY_PAGES_MAX",
    "AUDIT_COMPETITORS_MAX",
    COPIES_KEY,
    GROWTH_KEY,
)
#: Пары прогноза срока в блоке «сервер» (Ч3.7): их читают api и worker.
FORECAST_KEYS = (
    "AUDIT_FORECAST_URGENT_BASE_SECONDS",
    "AUDIT_FORECAST_URGENT_PAGE_MS",
    "AUDIT_FORECAST_ECONOMY_BASE_SECONDS",
    "AUDIT_FORECAST_ECONOMY_PAGE_MS",
)
#: Числа блока «сервер», что поиск не ищет: параметры аудита, правило оценки (веса и доля), пауза
#: экономного обхода и предел разных `href` страницы worker, пары прогноза срока; с ними — площадки
#: профилей бренда: имена хостов не секрет.
NUMBER_KEYS = (
    *AUDIT_KEYS,
    "AUDIT_SCORE_WEIGHTS",
    "AUDIT_SCORE_MIDDLE_SHARE",
    "CRAWL_ECONOMY_PAUSE_SECONDS",
    "CRAWL_PAGE_HREFS_MAX",
    *FORECAST_KEYS,
    "AUDIT_PROFILE_HOSTS",
)
#: Значения владельца, что поиск в журналах не ищет: числа и путь к стоп-листу отчётов.
PLAIN_KEYS = (*NUMBER_KEYS, "REPORT_STOPLIST_HOST_FILE")
DIGITS_RE = re.compile(r"[0-9]+")
#: Предел памяти compose: число байт или с единицей.
LIMIT_RE = re.compile(r"([0-9]+)([kmg]?)b?")
#: Срок compose в ответе `config` — как в файле (`90s`) или вида Go (`1m30s`).
DURATION_RE = re.compile(r"(?:([0-9]+)h)?(?:([0-9]+)m)?(?:([0-9]+)s)?")


def owner_number(values: Mapping[str, str], key: str) -> int:
    """Целое больше нуля из ключа файла сервера, что задаёт владелец; иначе отказ с именем ключа,
    без значения."""
    raw = values.get(key)
    if raw is not None and DIGITS_RE.fullmatch(raw) and int(raw) > 0:
        return int(raw)
    why = "нет в файле сервера" if raw is None else "не целое больше нуля" if raw else "пусто"
    raise RefusedError(f"{key}: {why} — задаёт владелец, put-secret")


def copies_of(values: Mapping[str, str]) -> int:
    """Копий worker — из ключа файла сервера; негодный ключ — отказ до любого compose."""
    return owner_number(values, COPIES_KEY)


def copies_overlay(copies: int) -> bytes:
    """Наложение копий — JSON (для compose он тот же YAML): только `deploy.replicas` у worker."""
    return (json.dumps({"services": {"worker": {"deploy": {"replicas": copies}}}}) + "\n").encode()


def seconds_of(raw: object, what: str) -> int:
    """Срок compose в секундах; не разобран — отказ с именем поля."""
    found = DURATION_RE.fullmatch(raw) if isinstance(raw, str) else None
    if found is None or not any(found.groups()):
        raise RefusedError(f"срок {what} у worker не разобран — сверить с записями тестов")
    hours, minutes, secs = (int(part or 0) for part in found.groups())
    return hours * 3600 + minutes * 60 + secs


def wait_timeout(worker: Mapping[str, Any], copies: int) -> float:
    """Предел `up --wait`: копии worker пересоздаются по очереди — каждая ждёт мягкой остановки
    прежней (`stop_grace_period`), последняя — ещё старта и первой проверки здоровья
    (`start_period` и `interval`). Поля — из конфига своих файлов: больше копий — больший предел."""
    check = worker.get("healthcheck") or {}
    stop = seconds_of(worker.get("stop_grace_period"), "stop_grace_period")
    start = seconds_of(check.get("start_period"), "start_period")
    return float(copies * stop + start + seconds_of(check.get("interval"), "interval"))


def replicas(item: Mapping[str, Any]) -> int | None:
    """Копий сервиса — `deploy.replicas` конфига compose (в ответе — числом); не указано — одна,
    не число — `None`."""
    copies = (item.get("deploy") or {}).get("replicas", 1)
    return copies if type(copies) is int else None


def limit_bytes(raw: object) -> int | None:
    """Предел памяти compose, байт: число или с единицей `b`, `k`, `m`, `g` (`kb`, `mb`, `gb`)."""
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    found = LIMIT_RE.fullmatch(raw.strip().lower()) if isinstance(raw, str) else None
    return int(found[1]) << {"": 0, "k": 10, "m": 20, "g": 30}[found[2]] if found else None


def stack_limit(item: Mapping[str, Any]) -> int | None:
    """Предел сервиса в сумме нового стека — `mem_limit` × копий (A514 (4)); предел или число
    копий не читается — `None`."""
    limit, copies = limit_bytes(item.get("mem_limit")), replicas(item)
    return None if limit is None or copies is None else limit * copies


def services_with_copies(services: Mapping[str, Any], copies: int | None) -> dict[str, Any]:
    """Сервисы итогового конфига с копиями worker из ключа файла сервера: до первого `up`
    наложения нет, и счёт по конфигу дал бы одну копию; `None` — как в конфиге."""
    found = dict(services)
    if copies is not None and isinstance(found.get("worker"), dict):
        found["worker"] = found["worker"] | {"deploy": {"replicas": copies}}
    return found


def service_of(label: str) -> str:
    """Сервис по метке копии: `worker-2` → `worker` (в именах сервисов дефиса нет)."""
    return label.partition("-")[0]


class Healthy(Protocol):
    """Контейнер сверки — суду здоровья нужно лишь его здоровье."""

    @property
    def health(self) -> str: ...


def health_reasons(
    services: Mapping[str, Any], found: Mapping[str, Healthy], copies_set: bool
) -> tuple[list[str], str]:
    """Сверка здоровья: сервисы с проверкой здоровья без `disable` — из итогового конфига, не
    списком в коде; каждая копия — `healthy`: по здоровью, не по `Running` (копия в промежутке
    выход → старт — `Running` и `unhealthy`); копий — `deploy.replicas`. Без наложения копий
    worker — «сначала up»; копий по compose меньше одной или не число — своя причина, не «копий 0
    из 0»; число копий в строке не стоит. Ответ — причины и строка «ок»."""
    want = [
        name
        for name, item in sorted(services.items())
        if (check := (item or {}).get("healthcheck")) and not check.get("disable")
    ]
    reasons, fine = [], [f"ок — здоровы {len(want)} из {len(want)}"]
    for name in want:
        labels = sorted(label for label in found if service_of(label) == name)
        sick = [label for label in labels if found[label].health != "healthy"]
        reasons += [f"{label} — {found[label].health}" for label in sick]
        need = replicas(services[name])
        if name == "worker" and not copies_set:
            reasons.append(f"{name} — наложения копий нет — сначала up")
        elif need is None or need < 1:
            said = "не число" if need is None else need
            reasons.append(f"{name} — копий по compose {said}, нужно от 1")
        elif len(labels) != need:
            more = "больше" if len(labels) > need else "меньше"
            reasons.append(
                f"{name} — живых копий {more} заданного" if labels else f"{name} — нет контейнера"
            )
        elif need > 1:
            fine.append(f"{name} — копий как задано")
    return reasons, "; ".join(fine)
